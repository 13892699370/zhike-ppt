"""随机课件的新旧规则差分（批次 0.1 回归证据）。

对同一份课件分别运行：
- 旧规则 app.qc.check_deck（生成链路仍在使用）
- 新引擎 app.qc_rules.check_deck_structured

比较内容：
- 问题总数
- 每条规则命中次数
- 页面归属（页码）
- 整份课件级问题
- 关键判定条件（P3 字段与上限、P5/P6 实际值与上限、C9/C10 重复页、S4 题数）

S5 在新引擎里带页码，旧规则是整份课件级字符串；按任务要求，页码差异不算规则不兼容，
这里统一按整份课件级比较。

用法（在 backend 目录下）：
    python scripts/qc_differential.py --count 4000 --seed 20261211
"""

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app import qc_rules  # noqa: E402
from app.qc import check_deck  # noqa: E402

LAYOUTS = [
    "cover", "bullets", "code", "summary", "exercise", "intro", "objectives",
    "concept", "result", "case", "compare", "flow", "mistakes", "answer",
]
BODY_LAYOUTS = [x for x in LAYOUTS if x != "cover"]

TEXT_FIELDS = [
    ("explanation", 170), ("scenario", 160), ("example", 150), ("note", 100),
    ("tagline", 60), ("subtitle", 80), ("en_title", 60), ("category", 20), ("level", 20),
]

# 旧规则消息 → 检查编号
OLD_PATTERNS: List[Tuple[str, str]] = [
    ("封面缺少 tagline", "P1"),
    ("封面缺少标题", "P2"),
    ("内容空洞", "C1"),
    ("缺少页面标题", "P4"),
    ("代码缺少运行结果", "D1"),
    ("缺少逐行解析", "C2"),
    ("概念页缺少具体例子", "C3"),
    ("答案解析页缺少 solutions", "C4"),
    ("对比页缺少 compare.rows", "C5"),
    ("流程页缺少 flow", "C6"),
    ("常见错误页缺少 mistakes", "C7"),
    ("要点页缺少 points", "C8"),
    ("字被截断", "P3"),
    ("条，超过该版式可显示的", "P5"),
    ("行，超过该版式可显示的", "P6"),
    ("explanation 与第", "C9"),
    ("要点与第", "C10"),
    ("整份课件缺少课堂练习页", "S1"),
    ("整份课件缺少答案解析页", "S2"),
    ("练习后未紧跟答案解析页", "S3"),
    ("题，但第", "S4"),
    ("最后一页不是课程总结", "S5"),
    ("整份课件缺少概念讲解或实例演示页", "S6"),
]

PAGE_RE = re.compile(r"^第(\d+)页")
P3_RE = re.compile(r"：([a-z_]+) 超过 (\d+) 字被截断")
P5_RE = re.compile(r"要点 (\d+) 条，超过该版式可显示的 (\d+) 条")
P6_RE = re.compile(r"代码 (\d+) 行，超过该版式可显示的 (\d+) 行")
C9_RE = re.compile(r"explanation 与第(\d+)页重复")
C10_RE = re.compile(r"要点与第(\d+)页完全重复")
S4_RE = re.compile(r"练习 (\d+) 题，但第\d+页答案只有 (\d+) 题")


def rand_text(rng: random.Random, lo: int, hi: int) -> str:
    return "文" * rng.randint(lo, hi)


def gen_slide(rng: random.Random, layout: str, history: Dict[str, Any]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"layout": layout}

    if rng.random() < 0.9:
        s["title"] = f"标题{rng.randint(1, 999)}"
    else:
        s["title"] = ""

    if rng.random() < 0.85:
        n = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])
        s["points"] = [{"text": rand_text(rng, 5, 40)} for _ in range(n)]

    for field, limit in TEXT_FIELDS:
        r = rng.random()
        if r < 0.35:
            continue
        if r < 0.45:
            s[field] = ""
        elif r < 0.85:
            s[field] = rand_text(rng, 5, limit)
        else:
            s[field] = rand_text(rng, limit + 1, limit + 60)

    if rng.random() < 0.4:
        lines = rng.choice([1, 2, 5, 8, 10, 12, 14, 20, 25])
        code: Dict[str, Any] = {
            "language": "python",
            "content": "\n".join(f"print({i})" for i in range(lines)),
        }
        if rng.random() < 0.7:
            code["output"] = "out"
        s["code"] = code

    if rng.random() < 0.5:
        s["steps"] = [{"text": rand_text(rng, 5, 40)}
                      for _ in range(rng.choice([0, 1, 2, 3, 4, 6, 7]))]
    if rng.random() < 0.4:
        s["flow"] = [{"label": f"步{i}", "desc": rand_text(rng, 0, 20)}
                     for i in range(rng.choice([0, 1, 2, 5, 6]))]
    if rng.random() < 0.4:
        s["compare"] = {
            "a_name": "A", "b_name": "B",
            "rows": [{"aspect": f"维{i}", "a": "a", "b": "b"}
                     for i in range(rng.choice([0, 1, 2, 5, 6]))],
        }
    if rng.random() < 0.4:
        s["mistakes"] = [{"wrong": "w", "fix": "f", "why": "y"}
                         for _ in range(rng.choice([0, 1, 2, 4, 5]))]
    if rng.random() < 0.4:
        s["solutions"] = [{"q": "q", "a": "a", "why": "w"}
                          for _ in range(rng.choice([0, 1, 2, 4, 5]))]

    # 制造跨页重复，触发 C9 / C10
    if history.get("explanation") and rng.random() < 0.15:
        s["explanation"] = history["explanation"]
    if history.get("points") and rng.random() < 0.15:
        s["points"] = history["points"]

    if s.get("explanation"):
        history["explanation"] = s["explanation"]
    if s.get("points"):
        history["points"] = s["points"]
    return s


def gen_deck(rng: random.Random) -> Dict[str, Any]:
    n = rng.randint(1, 18)
    layouts = [rng.choice(BODY_LAYOUTS) for _ in range(n)]
    if rng.random() < 0.8:
        layouts[0] = "cover"
    if rng.random() < 0.6:
        layouts[-1] = "summary"
    # 制造 exercise → answer 相邻与不相邻两种情况
    for i in range(len(layouts) - 1):
        if layouts[i] == "exercise" and rng.random() < 0.7:
            layouts[i + 1] = "answer"
    history: Dict[str, Any] = {}
    slides = [gen_slide(rng, layout, history) for layout in layouts]
    title = "随机课件" if rng.random() < 0.9 else ""
    return {"title": title, "subtitle": None, "audience": "零基础学生", "slides": slides}


def classify_old(msg: str) -> Tuple[str, Optional[int], Dict[str, Any]]:
    check = None
    for needle, code in OLD_PATTERNS:
        if needle in msg:
            check = code
            break
    m = PAGE_RE.match(msg)
    page = int(m.group(1)) - 1 if m else None
    detail: Dict[str, Any] = {}
    if check == "P3":
        mm = P3_RE.search(msg)
        if mm:
            detail = {"field": mm.group(1), "limit": int(mm.group(2))}
    elif check == "P5":
        mm = P5_RE.search(msg)
        if mm:
            detail = {"actual": int(mm.group(1)), "limit": int(mm.group(2))}
    elif check == "P6":
        mm = P6_RE.search(msg)
        if mm:
            detail = {"actual": int(mm.group(1)), "limit": int(mm.group(2))}
    elif check == "C9":
        mm = C9_RE.search(msg)
        if mm:
            detail = {"other_page_index": int(mm.group(1)) - 1}
    elif check == "C10":
        mm = C10_RE.search(msg)
        if mm:
            detail = {"other_page_index": int(mm.group(1)) - 1}
    elif check == "S4":
        mm = S4_RE.search(msg)
        if mm:
            detail = {"questions": int(mm.group(1)), "answers": int(mm.group(2))}
    return check or "UNKNOWN", page, detail


def classify_new(issue) -> Tuple[str, Optional[int], Dict[str, Any]]:
    detail: Dict[str, Any] = {}
    ev = issue.evidence
    if issue.check == "P3":
        detail = {"field": (ev.field or "").split(".")[-1], "limit": ev.limit}
    elif issue.check in ("P5", "P6"):
        detail = {"actual": ev.actual, "limit": ev.limit}
    elif issue.check in ("C9", "C10"):
        detail = {"other_page_index": ev.other_page_index}
    elif issue.check == "S4":
        nums = re.findall(r"(\d+) 题", ev.actual_value or "")
        if len(nums) == 2:
            detail = {"questions": int(nums[0]), "answers": int(nums[1])}
    return issue.check, issue.page_index, detail


def normalize(check: str, page: Optional[int], detail: Dict[str, Any]) -> Tuple:
    # S5 旧规则没有页码，统一按整份课件级比较
    if check == "S5":
        page = None
    return check, page, tuple(sorted(detail.items()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=20261211)
    parser.add_argument("--json", type=str, default="")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    old_total = new_total = 0
    old_by_check: Counter = Counter()
    new_by_check: Counter = Counter()
    mismatched_decks: List[Dict[str, Any]] = []
    unknown_old: List[str] = []
    decks_with_issues = 0
    page_mismatch: List[Dict[str, Any]] = []
    detail_mismatch: List[Dict[str, Any]] = []
    old_ms = new_ms = 0.0

    for i in range(args.count):
        raw = gen_deck(rng)
        deck = qc_rules.deck_content_from_row(raw)

        t0 = time.perf_counter()
        old_msgs = check_deck(deck)
        old_ms += (time.perf_counter() - t0) * 1000

        t0 = time.perf_counter()
        new_issues = qc_rules.check_deck_structured(deck, "qc_diff", f"deck_{i}")
        new_ms += (time.perf_counter() - t0) * 1000

        old_items = []
        for msg in old_msgs:
            check, page, detail = classify_old(msg)
            if check == "UNKNOWN":
                unknown_old.append(msg)
            old_items.append(normalize(check, page, detail))
            old_by_check[check] += 1

        new_items = []
        for issue in new_issues:
            check, page, detail = classify_new(issue)
            new_items.append(normalize(check, page, detail))
            new_by_check[check] += 1

        old_total += len(old_items)
        new_total += len(new_items)
        if old_items or new_items:
            decks_with_issues += 1

        if len(old_items) != len(new_items):
            mismatched_decks.append({
                "index": i, "slides": len(deck.slides),
                "old": len(old_items), "new": len(new_items),
                "old_only": [x for x in old_items if x not in new_items][:6],
                "new_only": [x for x in new_items if x not in old_items][:6],
            })
            continue

        if Counter(old_items) != Counter(new_items):
            # 先区分是页码差异还是判定条件差异
            old_pages = Counter((c, p) for c, p, _ in old_items)
            new_pages = Counter((c, p) for c, p, _ in new_items)
            if old_pages != new_pages:
                page_mismatch.append({
                    "index": i,
                    "old_only": [x for x in old_pages.items() if x not in new_pages.items()][:6],
                    "new_only": [x for x in new_pages.items() if x not in old_pages.items()][:6],
                })
            else:
                detail_mismatch.append({
                    "index": i,
                    "old_only": [x for x in old_items if x not in new_items][:6],
                    "new_only": [x for x in new_items if x not in old_items][:6],
                })

    result = {
        "decks": args.count,
        "seed": args.seed,
        "decks_with_issues": decks_with_issues,
        "old_issue_total": old_total,
        "new_issue_total": new_total,
        "count_mismatch_decks": len(mismatched_decks),
        "page_attribution_mismatch_decks": len(page_mismatch),
        "detail_mismatch_decks": len(detail_mismatch),
        "unclassified_old_messages": len(unknown_old),
        "old_by_check": dict(sorted(old_by_check.items())),
        "new_by_check": dict(sorted(new_by_check.items())),
        "old_ms_total": round(old_ms, 2),
        "new_ms_total": round(new_ms, 2),
        "old_ms_avg": round(old_ms / args.count, 4),
        "new_ms_avg": round(new_ms / args.count, 4),
        "samples": {
            "count_mismatch": mismatched_decks[:5],
            "page_mismatch": page_mismatch[:5],
            "detail_mismatch": detail_mismatch[:5],
            "unclassified_old": unknown_old[:5],
        },
    }

    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    ok = (
        result["count_mismatch_decks"] == 0
        and result["page_attribution_mismatch_decks"] == 0
        and result["detail_mismatch_decks"] == 0
        and result["unclassified_old_messages"] == 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
