"""历史课件与基准课件的只读质检回归。

默认只读：直接用 sqlite 只读 URI 打开真实数据库，不调用 init_db、不写任何表。
加 --api 时，把数据库复制到临时目录后用 TestClient 跑真实接口，
用于取得接口级耗时与响应，全程不触碰生产数据。

用法（在 backend 目录下）：
    python scripts/qc_regression.py
    python scripts/qc_regression.py --api
"""

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import config, db, qc_rules  # noqa: E402
from app.qc import check_deck  # noqa: E402
from app.schemas import DeckContent  # noqa: E402

REAL_DB = BACKEND_DIR / "data" / "zhike.db"
BENCH_DIR = BACKEND_DIR / "bench_results"


def _read_only_conn(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _deck_row(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"], "title": r["title"], "subtitle": r["subtitle"],
        "audience": r["audience"], "slides": json.loads(r["slides_json"]),
    }


def run_readonly() -> dict:
    conn = _read_only_conn(REAL_DB)
    decks = conn.execute("SELECT * FROM decks ORDER BY updated_at DESC").fetchall()
    results = []
    for r in decks:
        row = _deck_row(r)
        deck = qc_rules.deck_content_from_row(row)

        started = time.perf_counter()
        old = check_deck(deck)
        old_ms = (time.perf_counter() - started) * 1000

        started = time.perf_counter()
        new = qc_rules.check_deck_structured(deck, "qc_regression", row["id"])
        new_ms = (time.perf_counter() - started) * 1000

        lec_rows = [
            dict(x) for x in conn.execute(
                "SELECT deck_id, slide_index, segments_json, created_at FROM lectures "
                "WHERE deck_id=? ORDER BY slide_index", (row["id"],),
            ).fetchall()
        ]
        started = time.perf_counter()
        lecture_issues = qc_rules.check_lecture_targets(deck.slides, lec_rows, "qc_regression", row["id"])
        lecture_ms = (time.perf_counter() - started) * 1000

        by_check: dict = {}
        for it in new + lecture_issues:
            by_check[it.check] = by_check.get(it.check, 0) + 1

        results.append({
            "deck_id": row["id"],
            "title": row["title"],
            "slides": len(deck.slides),
            "old_issue_count": len(old),
            "new_issue_count": len(new),
            "lecture_rows": len(lec_rows),
            "lecture_segments": sum(len(json.loads(x["segments_json"])) for x in lec_rows),
            "invalid_targets": sum(1 for i in lecture_issues if i.check == "L1"),
            "lecture_cache_issues": sum(1 for i in lecture_issues if i.check == "L2"),
            "by_check": by_check,
            "old_ms": round(old_ms, 3),
            "new_ms": round(new_ms, 3),
            "lecture_ms": round(lecture_ms, 3),
            "match": len(old) == len(new),
        })
    conn.close()
    return results


def run_bench() -> dict:
    files = sorted(BENCH_DIR.glob("*.deck.json"))
    rows = []
    for path in files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        deck = DeckContent.model_validate(
            {"title": raw["title"], "subtitle": raw.get("subtitle"),
             "audience": raw.get("audience", ""), "slides": raw["slides"]}
        )
        old = check_deck(deck)
        new = qc_rules.check_deck_structured(deck, "qc_regression", raw["id"])
        rows.append({
            "file": path.name,
            "slides": len(deck.slides),
            "old_issue_count": len(old),
            "new_issue_count": len(new),
            "by_check": {it.check: sum(1 for x in new if x.check == it.check) for it in new},
            "match": len(old) == len(new),
        })
    return {"files": len(files), "rows": rows}


def run_api() -> list:
    """把真实数据库复制到临时目录，用真实接口跑一遍，验证只读约束并取得接口耗时。"""
    from fastapi.testclient import TestClient

    import app.main as main_module

    tmp = Path(tempfile.mkdtemp(prefix="qc_regression_"))
    try:
        shutil.copy2(REAL_DB, tmp / "zhike.db")
        db.DB_PATH = tmp / "zhike.db"
        config.DATA_DIR = tmp
        db.init_db()

        out = []
        with TestClient(main_module.app) as client:
            for row in db.list_decks():
                res = client.post(f"/api/decks/{row['id']}/qc", json={"mode": "rule_only"})
                body = res.json()
                detail = client.get(f"/api/qc/{body['report_id']}").json()
                out.append({
                    "deck_id": row["id"],
                    "status_code": res.status_code,
                    "report_id": body["report_id"],
                    "issue_count": body["issue_count"],
                    "duration_ms": body["duration_ms"],
                    "issues_returned": len(detail["issues"]),
                    "by_check": body["summary"]["by_check"],
                })
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", action="store_true", help="用真实接口跑临时数据库副本")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    decks = run_readonly()
    bench = run_bench()
    api = run_api() if args.api else None

    if args.json:
        print(json.dumps({"decks": decks, "bench": bench, "api": api}, ensure_ascii=False, indent=2))
        return 0

    print("== 历史课件（只读，未调用 init_db）==")
    for d in decks:
        print(
            f"{d['deck_id']} | {d['title']} | {d['slides']}页 | "
            f"旧规则 {d['old_issue_count']} | 新引擎 {d['new_issue_count']} | "
            f"讲解 {d['lecture_rows']}条/{d['lecture_segments']}段 | 非法target {d['invalid_targets']} | "
            f"{d['by_check']} | 旧 {d['old_ms']}ms 新 {d['new_ms']}ms 讲解 {d['lecture_ms']}ms | "
            f"一致={d['match']}"
        )
    print(
        "合计：旧 %d / 新 %d / 非法 target %d"
        % (
            sum(d["old_issue_count"] for d in decks),
            sum(d["new_issue_count"] for d in decks),
            sum(d["invalid_targets"] for d in decks),
        )
    )

    print("\n== 基准课件对照 ==")
    print("文件数：", bench["files"])
    mismatched = [r for r in bench["rows"] if not r["match"]]
    print("旧/新不一致的文件数：", len(mismatched))
    print("旧规则问题合计：", sum(r["old_issue_count"] for r in bench["rows"]))
    print("新引擎问题合计：", sum(r["new_issue_count"] for r in bench["rows"]))
    for r in bench["rows"]:
        if r["old_issue_count"] or r["new_issue_count"]:
            print(f"  {r['file']} | {r['slides']}页 | 旧 {r['old_issue_count']} | 新 {r['new_issue_count']} | {r['by_check']}")

    if api is not None:
        print("\n== 接口回归（临时数据库副本）==")
        for a in api:
            print(
                f"{a['deck_id']} | HTTP {a['status_code']} | issue_count {a['issue_count']} | "
                f"返回 {a['issues_returned']} 条 | {a['duration_ms']}ms | {a['by_check']}"
            )
        print("接口耗时合计(ms)：", round(sum(a["duration_ms"] for a in api), 3))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
