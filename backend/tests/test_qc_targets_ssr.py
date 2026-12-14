"""H1 独立对照：真实 SlideView.tsx 的 SSR 结果 vs 后端 allowed_targets。

本测试不修改 SlideView.tsx，只读取并转译它；转译产物写入 pytest 临时目录。
依赖 frontend/node_modules 里已有的 react / react-dom / sucrase，不新增前端依赖。

环境不满足（没有 node 或缺少依赖）时跳过，并在报告里如实说明未执行。
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from target_cases import build_matrix_cases

from app.lecture import allowed_targets
from app.schemas import Slide

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND = REPO_ROOT / "frontend"
SLIDEVIEW = FRONTEND / "components" / "SlideView.tsx"
RENDER_SCRIPT = Path(__file__).resolve().parent / "ssr" / "render_slideview.cjs"
NODE_MODULES = FRONTEND / "node_modules"
REQUIRED_MODULES = ["react", "react-dom", "sucrase"]


def _skip_reason():
    if not SLIDEVIEW.exists():
        return f"找不到 {SLIDEVIEW}"
    if shutil.which("node") is None:
        return "没有可用的 node"
    for name in REQUIRED_MODULES:
        if not (NODE_MODULES / name).exists():
            return f"frontend/node_modules 缺少 {name}"
    return None


@pytest.fixture(scope="module")
def dom_refs(tmp_path_factory):
    reason = _skip_reason()
    if reason:
        pytest.skip(reason)

    workdir = tmp_path_factory.mktemp("ssr")
    cases_path = workdir / "cases.json"
    out_path = workdir / "dom_refs.json"

    payload = []
    backend = {}
    for case in build_matrix_cases():
        slide = Slide.model_validate(case["slide"])
        # 前端拿到的是后端校验后的数据
        payload.append({**case, "slide": slide.model_dump()})
        backend[case["name"]] = allowed_targets(slide)
    cases_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    env["NODE_PATH"] = str(NODE_MODULES)
    proc = subprocess.run(
        ["node", str(RENDER_SCRIPT), str(cases_path), str(out_path), str(SLIDEVIEW), str(workdir)],
        capture_output=True, text=True, env=env, cwd=str(workdir),
    )
    assert proc.returncode == 0, proc.stderr
    dom = json.loads(out_path.read_text(encoding="utf-8"))
    return backend, dom


def test_backend_targets_equal_real_dom_refs(dom_refs):
    backend, dom = dom_refs
    over, under = [], []
    for name, refs in backend.items():
        dom_refs_for_page = set(dom[name]["unique"])
        backend_set = set(refs)
        if backend_set - dom_refs_for_page:
            over.append((name, sorted(backend_set - dom_refs_for_page)))
        if dom_refs_for_page - backend_set:
            under.append((name, sorted(dom_refs_for_page - backend_set)))

    assert over == [], f"后端多报 {len(over)} 例：{over[:10]}"
    assert under == [], f"后端少报 {len(under)} 例：{under[:10]}"


def test_dom_never_renders_duplicate_refs(dom_refs):
    _, dom = dom_refs
    duplicated = {name: info["all"] for name, info in dom.items() if info["duplicates"]}
    assert duplicated == {}


def test_every_backend_layout_is_covered_by_ssr(dom_refs):
    backend, _ = dom_refs
    layouts = {name.split("::")[0] for name in backend}
    for layout in ("cover", "bullets", "code", "summary", "exercise", "intro", "objectives",
                   "concept", "result", "case", "compare", "flow", "mistakes", "answer"):
        assert any(name.startswith(layout) for name in backend), layout
    assert layouts >= {"cover", "bullets", "code", "summary", "exercise", "intro", "objectives",
                       "concept", "result", "case", "compare", "flow", "mistakes", "answer"}


def test_ssr_case_count_is_reported(dom_refs):
    backend, dom = dom_refs
    assert len(backend) == len(dom) == len(build_matrix_cases())
