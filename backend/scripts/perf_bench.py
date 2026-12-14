"""真实生成性能基准：真实调用 LLM，记录分阶段耗时与内容质量指标。

用法（在 backend 目录下）：
  python scripts/perf_bench.py --condition B --runs 3

条件：
  A 基线：不传推理参数、单次内容调用（与改动前完全一致）
  B 关闭推理模式
  C 关闭推理模式 + 分批并行（每批 4 页，并发 3）

注意：每次运行都会真实消耗 LLM 额度；生成的课件在统计后会被删除。
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

CONDITIONS = {
    "A": {"LLM_THINKING": "auto", "GENERATE_BATCH_SIZE": "0", "label": "基线（默认行为）"},
    "B": {"LLM_THINKING": "off", "GENERATE_BATCH_SIZE": "0", "label": "关闭推理模式"},
    "C": {"LLM_THINKING": "off", "GENERATE_BATCH_SIZE": "4", "label": "关闭推理 + 分批并行"},
}

TOPICS = {
    "simple": "小学数学：认识分数",
    "medium": "初中物理：牛顿第一定律",
    "code": "Python print() 入门教学",
}

REQUIRED_FIELDS = {
    "intro": ["scenario", "points"],
    "objectives": ["points"],
    "concept": ["explanation", "example", "points"],
    "code": ["code", "steps", "explanation"],
    "result": ["code", "points"],
    "case": ["scenario", "points"],
    "compare": ["compare"],
    "flow": ["flow"],
    "mistakes": ["mistakes"],
    "exercise": ["points"],
    "answer": ["solutions"],
    "summary": ["points"],
    "bullets": ["points"],
}

# 提示词对各版式文字量的要求（字），用于衡量内容是否写得足够充实
LENGTH_RANGES = {
    "intro": {"scenario": (80, 140), "points": (30, 60)},
    "objectives": {"points": (25, 50)},
    "concept": {"explanation": (80, 150), "example": (60, 120), "points": (30, 70)},
    "code": {"explanation": (40, 80), "steps": (30, 80)},
    "result": {"explanation": (30, 60), "points": (30, 80)},
    "case": {"scenario": (50, 100), "points": (30, 80)},
    "exercise": {"points": (30, 90)},
    "summary": {"points": (20, 45)},
    "bullets": {"points": (30, 70)},
}


def _length_fit(slide) -> list:
    """返回该页每个被检查字段是否落在提示词要求的字数区间内。"""
    ranges = LENGTH_RANGES.get(slide.layout)
    if not ranges:
        return []
    out = []
    for field, (lo, hi) in ranges.items():
        value = getattr(slide, field, None)
        if field in ("points", "steps"):
            if not value:
                out.append(0.0)
                continue
            out.append(sum(1 for p in value if lo <= len(p.text) <= hi) / len(value))
        elif isinstance(value, str):
            out.append(1.0 if lo <= len(value) <= hi else 0.0)
    return out


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--condition", choices=sorted(CONDITIONS), required=True)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--topics", default="simple,medium,code")
    p.add_argument("--out", default="bench_results")
    p.add_argument("--keep-decks", action="store_true")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    cond = CONDITIONS[args.condition]
    for key in ("LLM_THINKING", "GENERATE_BATCH_SIZE"):
        os.environ[key] = cond[key]
    os.environ.setdefault("GENERATE_MAX_PARALLEL", "3")

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

    from app import config, db, generator, jobs, perf, qc  # noqa: E402
    from app.schemas import DeckResponse  # noqa: E402

    db.init_db()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    def quality(deck: DeckResponse) -> dict:
        slides = deck.slides
        body = [s for s in slides if s.layout != "cover"]
        issues = qc.check_deck(deck)
        substance = [qc._substance(s) for s in body]

        completeness = []
        for s in body:
            required = REQUIRED_FIELDS.get(s.layout, [])
            if not required:
                continue
            present = sum(1 for f in required if getattr(s, f, None))
            completeness.append(present / len(required))

        layouts = {s.layout for s in slides}
        ex = [s for s in slides if s.layout == "exercise"]
        an = [s for s in slides if s.layout == "answer"]
        pair_ok = bool(ex and an) and len(ex[0].points) == len(an[0].solutions)

        fits = [v for s in body for v in _length_fit(s)]
        length_fit = sum(fits) / len(fits) if fits else 0.0

        chars = []
        for s in body:
            n = len(s.explanation or "") + len(s.scenario or "") + len(s.example or "")
            n += sum(len(p.text) for p in s.points) + sum(len(p.text) for p in s.steps)
            n += len(s.code.content) if s.code else 0
            chars.append(n)

        score = (
            30 * (1 - min(len(issues), 8) / 8)
            + 20 * (sum(1 for v in substance if v >= 3) / len(body) if body else 0)
            + 15 * (sum(completeness) / len(completeness) if completeness else 0)
            + 20 * length_fit
            + 5 * min(len(layouts) / 8, 1)
            + 10 * (1 if pair_ok else 0)
        )
        return {
            "slides": len(slides),
            "issues": len(issues),
            "issue_samples": issues[:5],
            "avg_substance": round(sum(substance) / len(substance), 2) if substance else 0,
            "empty_pages": sum(1 for v in substance if v < 2),
            "field_completeness": round(sum(completeness) / len(completeness), 3) if completeness else 0,
            "length_fit": round(length_fit, 3),
            "distinct_layouts": len(layouts),
            "avg_chars_per_page": round(sum(chars) / len(chars), 1) if chars else 0,
            "exercise_answer_match": pair_ok,
            "rule_score": round(score, 1),
        }

    results = []
    deck_ids = []
    topics = [t.strip() for t in args.topics.split(",") if t.strip()]

    for topic_key in topics:
        prompt = TOPICS[topic_key]
        for i in range(1, args.runs + 1):
            job = jobs.create(len(prompt))
            started = time.time()
            try:
                resp, run = asyncio.run(generator.run_pipeline(prompt, job))
                q = quality(resp)
                deck_ids.append(resp.id)
                (out_dir / f"{args.condition}-{topic_key}-{i}.deck.json").write_text(
                    resp.model_dump_json(), encoding="utf-8"
                )
                results.append({
                    "condition": args.condition,
                    "topic": topic_key,
                    "prompt": prompt,
                    "run": i,
                    "ok": True,
                    "deck_id": resp.id,
                    "perf": run,
                    "quality": q,
                })
                print(
                    f"[{args.condition}] {topic_key} #{i}: ok "
                    f"total={run['total_ms'] / 1000:.1f}s "
                    f"outline={run['stages']['outline']['ms'] / 1000:.1f}s "
                    f"content={run['stages']['content']['ms'] / 1000:.1f}s "
                    f"qc={run['stages']['quality_check']['ms'] / 1000:.1f}s "
                    f"calls={run['llm_call_count']} slides={q['slides']} "
                    f"issues={q['issues']} score={q['rule_score']}",
                    flush=True,
                )
            except Exception as e:  # noqa: BLE001
                code = getattr(e, "code", "error")
                results.append({
                    "condition": args.condition,
                    "topic": topic_key,
                    "prompt": prompt,
                    "run": i,
                    "ok": False,
                    "error_code": code,
                    "error": str(e)[:300],
                    "perf": job.rec.to_dict(),
                })
                print(f"[{args.condition}] {topic_key} #{i}: FAILED {code} {str(e)[:120]}", flush=True)

    if not args.keep_decks:
        for deck_id in deck_ids:
            try:
                db.delete_deck(deck_id)
                shutil.rmtree(config.DATA_DIR / deck_id, ignore_errors=True)
            except Exception as e:  # noqa: BLE001
                print(f"清理 {deck_id} 失败：{e}")

    payload = {
        "condition": args.condition,
        "label": cond["label"],
        "env": {
            "LLM_THINKING": cond["LLM_THINKING"],
            "GENERATE_BATCH_SIZE": cond["GENERATE_BATCH_SIZE"],
            "GENERATE_MAX_PARALLEL": os.environ["GENERATE_MAX_PARALLEL"],
            "LLM_MODEL": config.LLM_MODEL,
        },
        "runs": results,
        "summary": perf.summarize([r["perf"] for r in results]),
        "deleted_decks": [] if args.keep_decks else deck_ids,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    path = out_dir / f"{args.condition}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {path}（共 {len(results)} 次运行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
