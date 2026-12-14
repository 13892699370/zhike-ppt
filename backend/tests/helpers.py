"""测试用假数据与假 LLM：不触网、不消耗额度。"""

import asyncio
import json
import re
from typing import Any, Dict, List, Optional

from app.llm import LLMError

BATCH_MARK = "本次只生成下列"


def t(base: str, min_len: int) -> str:
    while len(base) < min_len:
        base += "补"
    return base


def build_slides() -> List[Dict[str, Any]]:
    """11 页、无质检问题的课件内容。"""
    return [
        {"layout": "cover", "title": "封面页", "theme": "code", "en_title": "Basics",
         "category": "编程入门", "level": "零基础", "tagline": t("一句话核心介绍", 20)},
        {"layout": "intro", "title": "情境导入", "scenario": t("生活场景描述", 35),
         "points": [{"text": t("导入要点一", 18)}, {"text": t("导入要点二", 18)}]},
        {"layout": "concept", "title": "核心概念", "explanation": t("概念解释", 25),
         "example": t("具体例子", 25),
         "points": [{"text": t("概念要点一", 18)}, {"text": t("概念要点二", 18)}]},
        {"layout": "code", "title": "代码讲解", "explanation": t("代码解释", 25),
         "code": {"language": "python", "content": "print('hi')", "output": "hi"},
         "steps": [{"text": t("解析一", 18)}, {"text": t("解析二", 18)}, {"text": t("解析三", 18)}]},
        {"layout": "result", "title": "结果分析", "explanation": t("结果总述", 25),
         "code": {"language": "python", "content": "print(1+1)", "output": "2"},
         "points": [{"text": t("结果要点一", 18)}, {"text": t("结果要点二", 18)}]},
        {"layout": "case", "title": "完整案例", "scenario": t("案例背景", 35),
         "code": {"language": "python", "content": "print('case')", "output": "case"},
         "points": [{"text": t("案例分析一", 18)}, {"text": t("案例分析二", 18)}],
         "note": t("案例小结", 12)},
        {"layout": "compare", "title": "对比辨析",
         "compare": {"a_name": "写法A", "b_name": "写法B",
                     "rows": [{"aspect": "维度一", "a": "A的表现", "b": "B的表现"},
                              {"aspect": "维度二", "a": "A的表现", "b": "B的表现"},
                              {"aspect": "维度三", "a": "A的表现", "b": "B的表现"}]},
         "note": t("如何选择", 12)},
        {"layout": "mistakes", "title": "常见错误",
         "mistakes": [{"wrong": "错误写法一", "fix": "正确写法一", "why": t("原因一", 20)},
                      {"wrong": "错误写法二", "fix": "正确写法二", "why": t("原因二", 20)}]},
        {"layout": "exercise", "title": "课堂练习",
         "points": [{"text": t("练习题一", 18)}, {"text": t("练习题二", 18)}],
         "note": t("完成提示", 12)},
        {"layout": "answer", "title": "答案解析",
         "solutions": [{"q": "练习题一", "a": "答案一", "why": t("解析一", 20)},
                       {"q": "练习题二", "a": "答案二", "why": t("解析二", 20)}]},
        {"layout": "summary", "title": "课程总结",
         "points": [{"text": t("小结一", 18)}, {"text": t("小结二", 18)},
                    {"text": t("小结三", 18)}, {"text": t("小结四", 18)}]},
    ]


SLIDES = build_slides()
SLIDE_BY_TITLE = {s["title"]: s for s in SLIDES}


def outline_json() -> Dict[str, Any]:
    return {
        "title": "测试课程",
        "subtitle": "副标题",
        "audience": "零基础学生",
        "goals": ["目标一", "目标二"],
        "slides": [
            {"title": s["title"], "purpose": f"学会{s['title']}", "layout": s["layout"]}
            for s in SLIDES
        ],
    }


def deck_json() -> Dict[str, Any]:
    return {
        "title": "测试课程",
        "subtitle": "副标题",
        "audience": "零基础学生",
        "slides": json.loads(json.dumps(SLIDES)),
    }


def batch_subset(user: str) -> Optional[List[Dict[str, Any]]]:
    """从分批请求里还原本次要生成的页面（按大纲标题匹配）。"""
    if BATCH_MARK not in user:
        return None
    idx = user.index('[{"title"')
    subset, _ = json.JSONDecoder().raw_decode(user, idx)
    return [SLIDE_BY_TITLE[s["title"]] for s in subset]


class FakeLLM:
    """记录每次调用，并可按批次注入失败。"""

    def __init__(self, *, fail_times: Optional[Dict[str, int]] = None,
                 fail_purposes: Optional[Dict[str, int]] = None,
                 delay: float = 0.0):
        self.calls: List[Dict[str, Any]] = []
        self.fail_times = dict(fail_times or {})
        self.fail_purposes = dict(fail_purposes or {})
        self.delay = delay
        self.in_flight = 0
        self.max_in_flight = 0

    async def __call__(self, system: str, user: str, *, purpose: str = "generic", on_call=None):
        subset = batch_subset(user)
        key = subset[0]["title"] if subset else purpose
        self.calls.append({"purpose": purpose, "key": key, "batch": subset is not None})

        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
        finally:
            self.in_flight -= 1

        if on_call is not None:
            on_call(purpose=purpose, model="fake-model", thinking_mode="auto",
                    thinking_applied=False, ms=1.0, ok=True, retries=0,
                    prompt_tokens=100, completion_tokens=200, reasoning_tokens=0,
                    cached_prompt_tokens=50)

        remaining = self.fail_purposes.get(purpose, 0)
        if remaining:
            self.fail_purposes[purpose] = remaining - 1
            raise LLMError("llm_rate_limit", "AI 服务限流")

        remaining = self.fail_times.get(key, 0)
        if remaining:
            self.fail_times[key] = remaining - 1
            raise LLMError("llm_rate_limit", "AI 服务限流")

        if purpose == "outline":
            return outline_json()
        if purpose == "repair":
            return deck_json()
        if subset is not None:
            return {"slides": json.loads(json.dumps(subset))}
        return deck_json()

    def count(self, key: str) -> int:
        return sum(1 for c in self.calls if c["key"] == key)

    def purposes(self) -> List[str]:
        return [c["purpose"] for c in self.calls]


def batch_count(user: str) -> int:
    m = re.search(r"slides 长度必须为 (\d+)", user)
    return int(m.group(1)) if m else 0
