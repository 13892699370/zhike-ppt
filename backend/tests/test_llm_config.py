"""模型参数配置测试：推理模式必须可控、兼容，且配置错误不能让生成失败。"""

import pytest

from app import config, llm

OK_BODY = {
    "choices": [{"message": {"content": '{"ok": 1}'}, "finish_reason": "stop"}],
    "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "completion_tokens_details": {"reasoning_tokens": 3},
        "prompt_tokens_details": {"cached_tokens": 7},
    },
}


class FakeResponse:
    def __init__(self, status_code=200, data=None, text=""):
        self.status_code = status_code
        self._data = data if data is not None else OK_BODY
        self.text = text

    def json(self):
        return self._data


class FakeClient:
    def __init__(self, responses, bodies):
        # 与生产代码一致：多次调用共享同一份响应序列，才能验证跨调用的降级记忆
        self.responses = responses
        self.bodies = bodies

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None, headers=None):
        self.bodies.append(json)
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


class NoSleep:
    @staticmethod
    async def sleep(_seconds):
        return None


@pytest.fixture()
def llm_env(monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setattr(config, "LLM_MODEL", "model-x")
    monkeypatch.setattr(config, "LLM_THINKING", "auto")
    monkeypatch.setattr(llm, "_UNSUPPORTED_THINKING_MODELS", set())
    monkeypatch.setattr(llm, "asyncio", NoSleep)
    for name in ("LLM_THINKING_OUTLINE", "LLM_THINKING_CONTENT",
                 "LLM_THINKING_REPAIR", "LLM_THINKING_LECTURE"):
        monkeypatch.delenv(name, raising=False)

    def install(responses):
        bodies: list = []
        monkeypatch.setattr(llm.httpx, "AsyncClient", lambda **kw: FakeClient(responses, bodies))
        return bodies

    return install


def call(system="s", user="u", **kwargs):
    import asyncio

    return asyncio.run(llm.chat_json(system, user, **kwargs))


def test_default_mode_sends_no_thinking_parameter(llm_env):
    bodies = llm_env([FakeResponse()])

    assert call() == {"ok": 1}
    assert "chat_template_kwargs" not in bodies[0]


def test_off_mode_disables_thinking(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    bodies = llm_env([FakeResponse()])

    call()
    assert bodies[0]["chat_template_kwargs"] == {"enable_thinking": False}


def test_on_mode_enables_thinking(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "on")
    bodies = llm_env([FakeResponse()])

    call()
    assert bodies[0]["chat_template_kwargs"] == {"enable_thinking": True}


def test_invalid_mode_falls_back_to_default_behaviour(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "yes-please")
    bodies = llm_env([FakeResponse()])

    assert call() == {"ok": 1}
    assert "chat_template_kwargs" not in bodies[0]


def test_purpose_specific_mode_overrides_global(llm_env, monkeypatch):
    monkeypatch.setenv("LLM_THINKING_CONTENT", "off")
    bodies = llm_env([FakeResponse(), FakeResponse()])

    call(purpose="outline")
    call(purpose="content")

    assert "chat_template_kwargs" not in bodies[0]
    assert bodies[1]["chat_template_kwargs"] == {"enable_thinking": False}


def test_model_without_thinking_support_is_never_forced(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    bodies = llm_env([FakeResponse(400, {}, "unknown field chat_template_kwargs"), FakeResponse()])
    seen = []

    result = call(on_call=lambda **kw: seen.append(kw))

    assert result == {"ok": 1}                       # 配置错误不会让生成失败
    assert "chat_template_kwargs" in bodies[0]
    assert "chat_template_kwargs" not in bodies[1]    # 第二次请求已退回默认行为
    assert "model-x" in llm._UNSUPPORTED_THINKING_MODELS
    assert seen[-1]["thinking_applied"] is False
    assert seen[-1]["retries"] == 1


def test_unsupported_model_is_remembered_for_later_calls(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_THINKING", "off")
    bodies = llm_env([
        FakeResponse(400, {}, "bad param"),                      # 报错信息看不出原因
        FakeResponse(400, {}, "unknown field chat_template_kwargs"),
        FakeResponse(),
        FakeResponse(),
    ])

    assert call() == {"ok": 1}
    assert call() == {"ok": 1}

    assert len(bodies) == 4
    assert "chat_template_kwargs" not in bodies[3]    # 之后不再白跑一次 400
    assert "model-x" in llm._UNSUPPORTED_THINKING_MODELS


def test_response_format_is_dropped_when_unsupported(llm_env):
    bodies = llm_env([FakeResponse(400, {}, "response_format not supported"), FakeResponse()])

    assert call() == {"ok": 1}
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]


def test_server_error_is_retried_once(llm_env):
    bodies = llm_env([FakeResponse(500, {}, "boom"), FakeResponse()])

    assert call() == {"ok": 1}
    assert len(bodies) == 2


def test_repeated_server_error_fails_with_llm_error(llm_env):
    llm_env([FakeResponse(503, {}, "boom")])

    with pytest.raises(llm.LLMError) as exc:
        call()
    assert exc.value.code == "llm_error"


def test_rate_limit_maps_to_rate_limit_error(llm_env):
    llm_env([FakeResponse(429, {}, "slow down")])

    with pytest.raises(llm.LLMError) as exc:
        call()
    assert exc.value.code == "llm_rate_limit"


def test_truncated_output_is_detected(llm_env):
    truncated = {
        "choices": [{"message": {"content": '{"ok": 1}'}, "finish_reason": "length"}],
        "usage": {},
    }
    llm_env([FakeResponse(200, truncated)])

    with pytest.raises(llm.LLMError) as exc:
        call()
    assert exc.value.code == "llm_truncated"


def test_usage_tokens_are_reported_to_callback(llm_env):
    llm_env([FakeResponse()])
    seen = []

    call(on_call=lambda **kw: seen.append(kw))

    assert seen[0]["ok"] is True
    assert seen[0]["prompt_tokens"] == 10
    assert seen[0]["completion_tokens"] == 5
    assert seen[0]["reasoning_tokens"] == 3
    assert seen[0]["cached_prompt_tokens"] == 7
    assert seen[0]["thinking_mode"] == "auto"
    assert seen[0]["model"] == "model-x"


def test_missing_api_key_raises_before_any_request(llm_env, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")

    with pytest.raises(llm.LLMError) as exc:
        call()
    assert exc.value.code == "ai_not_configured"
