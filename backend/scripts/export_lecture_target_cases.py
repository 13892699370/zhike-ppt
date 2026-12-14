"""导出云端讲稿 target 规则测试所需的用例与真实 SlideView SSR 结果（只读）。

本脚本只做三件事：
1. 组装用例：批次 0.1 的人工矩阵（281）、人工契约（52）、历史课件全部页面（只读）、随机边界用例。
2. 用 backend/tests/ssr/render_slideview.cjs 对真实 frontend/components/SlideView.tsx 做 SSR，
   取出每页真实存在的 data-lecture-ref（唯一真值）。
3. 附带后端 allowed_targets 的结果，供云端 TypeScript 规则做逐例对照。

只读保证：
- 历史数据先把 data/zhike.db 复制到临时目录，再对副本用只读 URI 打开；生产库不建立任何连接。
- 不调用 init_db、不写任何表、不修改课件或讲稿、不调用 LLM。
- SSR 转译产物写入临时目录，不触碰前端源码。

用法（在 backend 目录下）：
    python scripts/export_lecture_target_cases.py --out <fixture.json> [--seed 20261213] [--random 400]
"""

import argparse
import hashlib
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "tests"))

from app.lecture import allowed_targets  # noqa: E402
from app.schemas import Slide  # noqa: E402
from target_cases import LAYOUTS, build_matrix_cases, required_cases  # noqa: E402

REAL_DB = BACKEND_DIR / "data" / "zhike.db"
SLIDEVIEW = REPO_ROOT / "frontend" / "components" / "SlideView.tsx"
RENDER_SCRIPT = BACKEND_DIR / "tests" / "ssr" / "render_slideview.cjs"
NODE_MODULES = REPO_ROOT / "frontend" / "node_modules"

AUDIENCE = "零基础学生"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validated(raw: Dict[str, Any]) -> Dict[str, Any]:
    """前端拿到的永远是后端校验后的数据，比对前先过一遍 Slide 校验。"""
    return Slide.model_validate(raw).model_dump()


def _python_targets(slide_json: Dict[str, Any]) -> Optional[List[str]]:
    try:
        return allowed_targets(Slide.model_validate(slide_json))
    except Exception:
        return None


def _case(name: str, group: str, slide: Dict[str, Any], deck_title: str,
          index: int = 0, total: int = 1, expected: Optional[List[str]] = None,
          python_targets: Optional[List[str]] = None) -> Dict[str, Any]:
    return {
        "name": name,
        "group": group,
        "slide": slide,
        "deckTitle": deck_title,
        "audience": AUDIENCE,
        "index": index,
        "total": total,
        "expected": expected,
        "pythonTargets": python_targets if python_targets is not None else _python_targets(slide),
    }


def build_matrix() -> List[Dict[str, Any]]:
    out = []
    for c in build_matrix_cases():
        slide = _validated(c["slide"])
        out.append(_case(c["name"], "matrix", slide, c["deckTitle"]))
    return out


def build_contract() -> List[Dict[str, Any]]:
    out = []
    for c in required_cases():
        slide = _validated(c["slide"])
        out.append(_case(c["name"], "contract", slide, c["deck_title"], expected=c["expected"]))
    return out


def build_history() -> List[Dict[str, Any]]:
    """历史课件的全部页面：云端生产读的就是 slides_json 原文，这里不做任何改写。"""
    if not REAL_DB.exists():
        return []
    tmp = Path(tempfile.mkdtemp(prefix="lecture_fixture_db_"))
    copy = tmp / "zhike.db"
    shutil.copy2(REAL_DB, copy)
    for ext in ("-wal", "-shm"):
        side = REAL_DB.with_name(REAL_DB.name + ext)
        if side.exists() and side.stat().st_size > 0:
            shutil.copy2(side, copy.with_name(copy.name + ext))

    conn = sqlite3.connect(f"file:{copy}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        decks = conn.execute(
            "SELECT id, title, slides_json FROM decks ORDER BY updated_at DESC"
        ).fetchall()
    finally:
        conn.close()

    out: List[Dict[str, Any]] = []
    for row in decks:
        slides = json.loads(row["slides_json"])
        for idx, slide in enumerate(slides):
            out.append(_case(
                f"{row['id']}::{idx}", "history", slide, row["title"],
                index=idx, total=len(slides),
            ))
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def _rand_text(rng: random.Random, prefix: str) -> str:
    return f"{prefix}{rng.randint(0, 999)}"


def _rand_points(rng: random.Random, n: int) -> List[Dict[str, Any]]:
    return [{"text": _rand_text(rng, "要点"), "highlight": rng.random() < 0.3} for _ in range(n)]


def build_random(count: int, seed: int) -> List[Dict[str, Any]]:
    """随机边界：字段有无、长度上下限、互斥字段同时存在、结构化数据空与非空。"""
    rng = random.Random(seed)
    out: List[Dict[str, Any]] = []
    attempts = 0
    while len(out) < count and attempts < count * 20:
        attempts += 1
        layout = rng.choice(LAYOUTS)
        raw: Dict[str, Any] = {"layout": layout, "title": _rand_text(rng, "标题")}
        if rng.random() < 0.15:
            raw["title"] = ""
        if rng.random() < 0.75:
            raw["points"] = _rand_points(rng, rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]))
        if rng.random() < 0.5:
            raw["steps"] = _rand_points(rng, rng.choice([0, 1, 2, 5, 6, 7, 9]))
        if rng.random() < 0.5:
            raw["flow"] = [{"label": _rand_text(rng, "步"), "desc": _rand_text(rng, "描述")}
                           for _ in range(rng.choice([0, 1, 4, 5, 6, 8]))]
        if rng.random() < 0.5:
            raw["mistakes"] = [{"wrong": _rand_text(rng, "错"), "fix": _rand_text(rng, "对"),
                                "why": _rand_text(rng, "因")}
                               for _ in range(rng.choice([0, 1, 3, 4, 5, 7]))]
        if rng.random() < 0.5:
            raw["solutions"] = [{"q": _rand_text(rng, "题"), "a": _rand_text(rng, "答"),
                                 "why": _rand_text(rng, "思")}
                                for _ in range(rng.choice([0, 1, 3, 4, 5, 7]))]
        if rng.random() < 0.5:
            raw["compare"] = {
                "a_name": "A", "b_name": "B",
                "rows": [{"aspect": _rand_text(rng, "维"), "a": "a", "b": "b"}
                         for _ in range(rng.choice([0, 1, 4, 5, 6, 8]))],
            }
        if rng.random() < 0.5:
            raw["code"] = {"language": "python", "content": "print(1)",
                           "output": "1" if rng.random() < 0.6 else None}
        for field in ("scenario", "example", "explanation", "note", "tagline", "subtitle"):
            if rng.random() < 0.4:
                raw[field] = _rand_text(rng, field)
        try:
            slide = _validated(raw)
        except Exception:
            continue
        out.append(_case(f"random::{len(out):04d}", "random", slide, "随机课件标题"))
    return out


def render_dom(cases: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    tmp = Path(tempfile.mkdtemp(prefix="lecture_fixture_ssr_"))
    cases_path = tmp / "cases.json"
    out_path = tmp / "dom_refs.json"
    payload = [{
        "name": c["name"], "slide": c["slide"], "deckTitle": c["deckTitle"],
        "audience": c["audience"], "index": c["index"], "total": c["total"],
    } for c in cases]
    cases_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    env["NODE_PATH"] = str(NODE_MODULES)
    proc = subprocess.run(
        ["node", str(RENDER_SCRIPT), str(cases_path), str(out_path), str(SLIDEVIEW), str(tmp)],
        capture_output=True, text=True, env=env, cwd=str(tmp),
    )
    if proc.returncode != 0:
        raise SystemExit(f"SSR 渲染失败：{proc.stderr}")
    dom = json.loads(out_path.read_text(encoding="utf-8"))
    shutil.rmtree(tmp, ignore_errors=True)
    return dom


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--random", type=int, default=400)
    parser.add_argument("--no-history", action="store_true", help="跳过历史课件（无数据库环境时使用）")
    args = parser.parse_args()

    cases: List[Dict[str, Any]] = []
    cases += build_matrix()
    cases += build_contract()
    if not args.no_history:
        cases += build_history()
    cases += build_random(args.random, args.seed)

    dom = render_dom(cases)
    for c in cases:
        info = dom.get(c["name"])
        if info is None:
            raise SystemExit(f"SSR 缺少用例：{c['name']}")
        c["dom"] = info["unique"]
        c["domDuplicates"] = info["duplicates"]

    fixture = {
        "meta": {
            "slideview_sha256": _sha256(SLIDEVIEW),
            "seed": args.seed,
            "random_count": args.random,
            "counts": {
                group: sum(1 for c in cases if c["group"] == group)
                for group in ("matrix", "contract", "history", "random")
            },
            "total": len(cases),
        },
        "cases": cases,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fixture, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"out": str(out), **fixture["meta"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
