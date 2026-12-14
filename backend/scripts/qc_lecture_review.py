"""历史讲稿只读复核：L1 检出结果 vs 真实 SlideView SSR 的 data-lecture-ref。

只读：数据库用只读 URI 打开，不调用 init_db，不写任何表，不修改讲稿或课件。
SSR 产物写入临时目录，不触碰前端源码。

统计口径：
- 总讲稿段数
- target 在真实 DOM 中存在的段数 / 不存在的段数
- L1 检出数（run_lecture_check 产生的 L1 问题，按段落计数）
- 漏报数：DOM 中不存在但 L1 没有报出
- 误报数：L1 报出但 DOM 中真实存在

用法（在 backend 目录下）：
    python scripts/qc_lecture_review.py [--json out.json]
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import qc_rules  # noqa: E402

REAL_DB = BACKEND_DIR / "data" / "zhike.db"
SLIDEVIEW = REPO_ROOT / "frontend" / "components" / "SlideView.tsx"
RENDER_SCRIPT = BACKEND_DIR / "tests" / "ssr" / "render_slideview.cjs"
NODE_MODULES = REPO_ROOT / "frontend" / "node_modules"


def _read_only_conn(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _render_dom(cases: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    tmp = Path(tempfile.mkdtemp(prefix="qc_lecture_review_"))
    cases_path = tmp / "cases.json"
    out_path = tmp / "dom_refs.json"
    cases_path.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    env["NODE_PATH"] = str(NODE_MODULES)
    proc = subprocess.run(
        ["node", str(RENDER_SCRIPT), str(cases_path), str(out_path), str(SLIDEVIEW), str(tmp)],
        capture_output=True, text=True, env=env, cwd=str(tmp),
    )
    if proc.returncode != 0:
        raise SystemExit(f"SSR 渲染失败：{proc.stderr}")
    dom = json.loads(out_path.read_text(encoding="utf-8"))
    return {name: info["unique"] for name, info in dom.items()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", type=str, default="")
    args = parser.parse_args()

    conn = _read_only_conn(REAL_DB)
    decks = conn.execute("SELECT id, title, slides_json FROM decks ORDER BY updated_at DESC").fetchall()

    cases: List[Dict[str, Any]] = []
    per_deck: List[Dict[str, Any]] = []
    lecture_rows_by_deck: Dict[str, List[Dict[str, Any]]] = {}
    raw_slides_by_deck: Dict[str, List[Dict[str, Any]]] = {}

    for row in decks:
        deck_id = row["id"]
        slides = json.loads(row["slides_json"])
        raw_slides_by_deck[deck_id] = slides
        rows = [
            dict(r) for r in conn.execute(
                "SELECT deck_id, slide_index, segments_json, created_at FROM lectures "
                "WHERE deck_id=? ORDER BY slide_index", (deck_id,),
            ).fetchall()
        ]
        lecture_rows_by_deck[deck_id] = rows
        for r in rows:
            idx = r["slide_index"]
            if not isinstance(idx, int) or not (0 <= idx < len(slides)):
                continue
            cases.append({
                "name": f"{deck_id}::{idx}",
                # 前端拿到的是数据库里存的原始 slide JSON
                "slide": slides[idx],
                "deckTitle": row["title"],
                "audience": "零基础学生",
                "index": idx,
                "total": len(slides),
            })
    conn.close()

    dom = _render_dom(cases)

    total_segments = 0
    dom_present = 0
    dom_missing = 0
    l1_detected = 0
    missed = 0
    false_positive = 0
    details: List[Dict[str, Any]] = []

    for row in decks:
        deck_id = row["id"]
        rows = lecture_rows_by_deck[deck_id]
        if not rows:
            per_deck.append({"deck_id": deck_id, "title": row["title"], "rows": 0, "segments": 0})
            continue

        deck = qc_rules.deck_content_from_row({
            "title": row["title"], "slides": raw_slides_by_deck[deck_id],
        })
        outcome = qc_rules.run_lecture_check(deck.slides, rows, "qc_review", deck_id)
        l1_by_page: Dict[int, set] = {}
        for issue in outcome.issues:
            if issue.check != "L1":
                continue
            l1_by_page.setdefault(issue.page_index, set()).add(issue.evidence.segment_index)

        deck_segments = 0
        for r in rows:
            idx = r["slide_index"]
            try:
                segments = json.loads(r["segments_json"])
            except ValueError:
                continue
            if not isinstance(segments, list):
                continue
            dom_refs = set(dom.get(f"{deck_id}::{idx}", []))
            for j, seg in enumerate(segments):
                if not isinstance(seg, dict):
                    continue
                deck_segments += 1
                total_segments += 1
                target = seg.get("target")
                in_dom = isinstance(target, str) and target in dom_refs
                detected = j in l1_by_page.get(idx, set())
                if in_dom:
                    dom_present += 1
                else:
                    dom_missing += 1
                if detected:
                    l1_detected += 1
                if (not in_dom) and (not detected):
                    missed += 1
                    details.append({"deck_id": deck_id, "page": idx, "segment": j,
                                    "target": target, "kind": "漏报"})
                if in_dom and detected:
                    false_positive += 1
                    details.append({"deck_id": deck_id, "page": idx, "segment": j,
                                    "target": target, "kind": "误报"})
        per_deck.append({
            "deck_id": deck_id, "title": row["title"], "rows": len(rows),
            "segments": deck_segments,
        })

    result = {
        "decks": len(decks),
        "decks_with_lectures": sum(1 for d in per_deck if d["rows"]),
        "lecture_rows": sum(d["rows"] for d in per_deck),
        "total_segments": total_segments,
        "target_in_dom": dom_present,
        "target_not_in_dom": dom_missing,
        "l1_detected": l1_detected,
        "missed": missed,
        "false_positive": false_positive,
        "per_deck": per_deck,
        "details": details,
    }

    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if missed == 0 and false_positive == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
