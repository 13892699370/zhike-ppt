"""SQLite 持久层：课程元数据与讲稿缓存。PPTX 文件仍保存在 data/{id}/course.pptx。"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from . import config

DB_PATH = config.DATA_DIR / "zhike.db"
_lock = threading.Lock()

LEGACY_OWNER = "legacy"
LIST_LIMIT = 500
PERF_KEEP = 500


@contextmanager
def _session() -> Iterator[sqlite3.Connection]:
    """串行化写入并在用完后真正关闭连接（sqlite3 的 with 只管事务，不会关闭）。"""
    with _lock:
        conn = sqlite3.connect(DB_PATH, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    with _session() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS decks (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL,
                title TEXT NOT NULL,
                subtitle TEXT,
                audience TEXT NOT NULL DEFAULT '',
                prompt TEXT NOT NULL DEFAULT '',
                slide_count INTEGER NOT NULL DEFAULT 0,
                slides_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_decks_owner ON decks(owner_id, updated_at DESC);
            CREATE TABLE IF NOT EXISTS lectures (
                deck_id TEXT NOT NULL,
                slide_index INTEGER NOT NULL,
                segments_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (deck_id, slide_index)
            );
            CREATE TABLE IF NOT EXISTS perf_runs (
                task_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                model TEXT NOT NULL DEFAULT '',
                thinking_mode TEXT NOT NULL DEFAULT '',
                prompt_chars INTEGER NOT NULL DEFAULT 0,
                ok INTEGER,
                error_code TEXT,
                slides INTEGER NOT NULL DEFAULT 0,
                deck_id TEXT,
                content_mode TEXT,
                total_ms REAL,
                retries INTEGER NOT NULL DEFAULT 0,
                llm_call_count INTEGER NOT NULL DEFAULT 0,
                stages_json TEXT NOT NULL,
                llm_calls_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_perf_created ON perf_runs(created_at DESC);
            CREATE TABLE IF NOT EXISTS qc_reports (
                report_id TEXT PRIMARY KEY,
                deck_id TEXT NOT NULL,
                deck_fingerprint TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                rule_version TEXT NOT NULL DEFAULT '',
                summary_json TEXT NOT NULL,
                coverage_json TEXT NOT NULL,
                issue_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                duration_ms REAL
            );
            CREATE INDEX IF NOT EXISTS idx_qc_reports_deck ON qc_reports(deck_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS qc_issues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id TEXT NOT NULL,
                issue_id TEXT NOT NULL,
                deck_id TEXT,
                dimension TEXT NOT NULL,
                check_code TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                source TEXT NOT NULL,
                page_index INTEGER,
                ref TEXT,
                ref_present INTEGER,
                evidence_json TEXT NOT NULL,
                what TEXT NOT NULL,
                why TEXT NOT NULL,
                suggestion TEXT NOT NULL,
                fix_level TEXT NOT NULL,
                confidence REAL NOT NULL,
                rule_id TEXT NOT NULL,
                rule_version TEXT NOT NULL,
                UNIQUE (report_id, issue_id)
            );
            CREATE INDEX IF NOT EXISTS idx_qc_issues_report ON qc_issues(report_id);
            CREATE INDEX IF NOT EXISTS idx_qc_issues_severity ON qc_issues(report_id, severity, page_index);
            """
        )
    _migrate_files()


def _migrate_files() -> None:
    """把早期纯文件存储的课件导入数据库（归入 legacy，所有用户可见）。"""
    with _session() as conn:
        for deck_dir in sorted(config.DATA_DIR.iterdir()):
            meta = deck_dir / "deck.json"
            if not deck_dir.is_dir() or not meta.exists():
                continue
            exists = conn.execute("SELECT 1 FROM decks WHERE id=?", (deck_dir.name,)).fetchone()
            if exists:
                continue
            try:
                raw = json.loads(meta.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            slides = raw.get("slides", [])
            conn.execute(
                "INSERT INTO decks (id, owner_id, title, subtitle, audience, prompt, slide_count, slides_json, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    raw["id"], LEGACY_OWNER, raw.get("title", "未命名课程"), raw.get("subtitle"),
                    raw.get("audience", ""), raw.get("prompt", ""), len(slides),
                    json.dumps(slides, ensure_ascii=False),
                    raw.get("created_at", now_iso()), raw.get("created_at", now_iso()),
                ),
            )


def save_deck(
    deck_id: str, owner_id: str, title: str, subtitle: Optional[str], audience: str,
    prompt: str, slides: List[Dict[str, Any]], created_at: str,
) -> None:
    with _session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO decks (id, owner_id, title, subtitle, audience, prompt, slide_count, slides_json, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (deck_id, owner_id, title, subtitle, audience, prompt, len(slides),
             json.dumps(slides, ensure_ascii=False), created_at, created_at),
        )


def list_decks() -> List[Dict[str, Any]]:
    with _session() as conn:
        # 只取首页 JSON，避免把每份课件的完整 slides_json 传回 Python 再解析
        rows = conn.execute(
            "SELECT id, title, subtitle, audience, slide_count, created_at, updated_at, "
            "json_extract(slides_json, '$[0]') AS cover_json "
            "FROM decks ORDER BY updated_at DESC LIMIT ?",
            (LIST_LIMIT,),
        ).fetchall()
    out = []
    for r in rows:
        out.append(
            {
                "id": r["id"], "title": r["title"], "subtitle": r["subtitle"],
                "audience": r["audience"], "slide_count": r["slide_count"],
                "created_at": r["created_at"], "updated_at": r["updated_at"],
                "cover_slide": json.loads(r["cover_json"]) if r["cover_json"] else None,
            }
        )
    return out


def get_deck(deck_id: str) -> Optional[Dict[str, Any]]:
    with _session() as conn:
        r = conn.execute("SELECT * FROM decks WHERE id=?", (deck_id,)).fetchone()
    if not r:
        return None
    return {
        "id": r["id"], "owner_id": r["owner_id"], "title": r["title"],
        "subtitle": r["subtitle"], "audience": r["audience"], "prompt": r["prompt"],
        "slide_count": r["slide_count"], "slides": json.loads(r["slides_json"]),
        "created_at": r["created_at"], "updated_at": r["updated_at"],
    }


def rename_deck(deck_id: str, title: str) -> bool:
    with _session() as conn:
        cur = conn.execute(
            "UPDATE decks SET title=?, updated_at=? WHERE id=?", (title, now_iso(), deck_id)
        )
        return cur.rowcount > 0


def delete_deck(deck_id: str) -> bool:
    with _session() as conn:
        cur = conn.execute("DELETE FROM decks WHERE id=?", (deck_id,))
        conn.execute("DELETE FROM lectures WHERE deck_id=?", (deck_id,))
        return cur.rowcount > 0


def touch_deck(deck_id: str) -> None:
    with _session() as conn:
        conn.execute("UPDATE decks SET updated_at=? WHERE id=?", (now_iso(), deck_id))


def get_lecture(deck_id: str, slide_index: int) -> Optional[List[Dict[str, Any]]]:
    with _session() as conn:
        r = conn.execute(
            "SELECT segments_json FROM lectures WHERE deck_id=? AND slide_index=?",
            (deck_id, slide_index),
        ).fetchone()
    return json.loads(r["segments_json"]) if r else None


def save_lecture(deck_id: str, slide_index: int, segments: List[Dict[str, Any]]) -> None:
    with _session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO lectures (deck_id, slide_index, segments_json, created_at) VALUES (?,?,?,?)",
            (deck_id, slide_index, json.dumps(segments, ensure_ascii=False), now_iso()),
        )


def list_lectures(deck_id: str) -> List[Dict[str, Any]]:
    """一次读取某份课件的全部讲解缓存（原始 JSON 字符串，解析交给调用方）。"""
    with _session() as conn:
        rows = conn.execute(
            "SELECT deck_id, slide_index, segments_json, created_at FROM lectures "
            "WHERE deck_id=? ORDER BY slide_index",
            (deck_id,),
        ).fetchall()
    return [
        {
            "deck_id": r["deck_id"],
            "slide_index": r["slide_index"],
            "segments_json": r["segments_json"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def save_perf_run(run: Dict[str, Any]) -> None:
    """保存一次生成任务的性能记录，并按条数上限淘汰最旧记录。"""
    with _session() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO perf_runs (task_id, created_at, model, thinking_mode, prompt_chars, ok, "
            "error_code, slides, deck_id, content_mode, total_ms, retries, llm_call_count, stages_json, llm_calls_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                run["task_id"],
                datetime.fromtimestamp(run["created_at"], timezone.utc).isoformat(),
                run.get("model", ""),
                run.get("thinking_mode", ""),
                int(run.get("prompt_chars", 0)),
                None if run.get("ok") is None else int(bool(run["ok"])),
                run.get("error_code"),
                int(run.get("slides", 0)),
                run.get("deck_id"),
                run.get("content_mode"),
                run.get("total_ms"),
                int(run.get("retries", 0)),
                int(run.get("llm_call_count", 0)),
                json.dumps(run.get("stages", {}), ensure_ascii=False),
                json.dumps(run.get("llm_calls", []), ensure_ascii=False),
            ),
        )
        conn.execute(
            "DELETE FROM perf_runs WHERE task_id NOT IN "
            "(SELECT task_id FROM perf_runs ORDER BY created_at DESC LIMIT ?)",
            (PERF_KEEP,),
        )


def _perf_row(r: sqlite3.Row) -> Dict[str, Any]:
    return {
        "task_id": r["task_id"],
        "created_at": r["created_at"],
        "model": r["model"],
        "thinking_mode": r["thinking_mode"],
        "prompt_chars": r["prompt_chars"],
        "ok": None if r["ok"] is None else bool(r["ok"]),
        "error_code": r["error_code"],
        "slides": r["slides"],
        "deck_id": r["deck_id"],
        "content_mode": r["content_mode"],
        "total_ms": r["total_ms"],
        "retries": r["retries"],
        "llm_call_count": r["llm_call_count"],
        "stages": json.loads(r["stages_json"]),
        "llm_calls": json.loads(r["llm_calls_json"]),
    }


def list_perf_runs(limit: int = 50) -> List[Dict[str, Any]]:
    with _session() as conn:
        rows = conn.execute(
            "SELECT * FROM perf_runs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_perf_row(r) for r in rows]


def get_perf_run(task_id: str) -> Optional[Dict[str, Any]]:
    with _session() as conn:
        r = conn.execute("SELECT * FROM perf_runs WHERE task_id=?", (task_id,)).fetchone()
    return _perf_row(r) if r else None


def save_qc_report(report: Dict[str, Any], issues: List[Dict[str, Any]]) -> None:
    """报告与问题在同一个事务里落库；任一步失败则整体回滚，不留半份报告。

    只写 qc_reports / qc_issues，不触碰 decks / lectures / perf_runs。
    """
    with _session() as conn:
        conn.execute(
            "INSERT INTO qc_reports (report_id, deck_id, deck_fingerprint, mode, status, rule_version, "
            "summary_json, coverage_json, issue_count, created_at, duration_ms) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                report["report_id"],
                report["deck_id"],
                report["deck_fingerprint"],
                report["mode"],
                report["status"],
                report.get("rule_version", ""),
                json.dumps(report.get("summary", {}), ensure_ascii=False),
                json.dumps(report.get("coverage", {}), ensure_ascii=False),
                int(report.get("issue_count", 0)),
                report["created_at"],
                report.get("duration_ms"),
            ),
        )
        conn.executemany(
            "INSERT INTO qc_issues (report_id, issue_id, deck_id, dimension, check_code, severity, "
            "status, source, page_index, ref, ref_present, evidence_json, what, why, suggestion, "
            "fix_level, confidence, rule_id, rule_version) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    report["report_id"],
                    it["issue_id"],
                    it.get("deck_id"),
                    it["dimension"],
                    it["check"],
                    it["severity"],
                    it["status"],
                    it["source"],
                    it.get("page_index"),
                    it.get("ref"),
                    None if it.get("ref_present") is None else int(bool(it["ref_present"])),
                    json.dumps(it["evidence"], ensure_ascii=False),
                    it["what"],
                    it["why"],
                    it["suggestion"],
                    it["fix_level"],
                    float(it["confidence"]),
                    it["rule_id"],
                    it["rule_version"],
                )
                for it in issues
            ],
        )


def get_qc_report(report_id: str) -> Optional[Dict[str, Any]]:
    """按 report_id 读取完整报告与问题列表；报告不存在时返回 None。"""
    with _session() as conn:
        r = conn.execute("SELECT * FROM qc_reports WHERE report_id=?", (report_id,)).fetchone()
        if not r:
            return None
        rows = conn.execute(
            "SELECT * FROM qc_issues WHERE report_id=? ORDER BY id", (report_id,)
        ).fetchall()
    return {
        "report_id": r["report_id"],
        "deck_id": r["deck_id"],
        "deck_fingerprint": r["deck_fingerprint"],
        "mode": r["mode"],
        "status": r["status"],
        "rule_version": r["rule_version"],
        "issue_count": r["issue_count"],
        "duration_ms": r["duration_ms"],
        "created_at": r["created_at"],
        "coverage": json.loads(r["coverage_json"]),
        "summary": json.loads(r["summary_json"]),
        "issues": [
            {
                "issue_id": row["issue_id"],
                "report_id": row["report_id"],
                "deck_id": row["deck_id"],
                "dimension": row["dimension"],
                "check": row["check_code"],
                "severity": row["severity"],
                "status": row["status"],
                "source": row["source"],
                "page_index": row["page_index"],
                "ref": row["ref"],
                "ref_present": None if row["ref_present"] is None else bool(row["ref_present"]),
                "what": row["what"],
                "evidence": json.loads(row["evidence_json"]),
                "why": row["why"],
                "suggestion": row["suggestion"],
                "fix_level": row["fix_level"],
                "confidence": row["confidence"],
                "rule_id": row["rule_id"],
                "rule_version": row["rule_version"],
            }
            for row in rows
        ],
    }