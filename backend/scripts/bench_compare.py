import json
import statistics
import sys
from pathlib import Path

BASE = Path(sys.argv[1] if len(sys.argv) > 1 else "bench_results")


def stat(vals):
    if not vals:
        return None
    return {
        "n": len(vals),
        "avg": round(statistics.mean(vals), 1),
        "median": round(statistics.median(vals), 1),
        "min": round(min(vals), 1),
        "max": round(max(vals), 1),
    }


out = {}
for cond in ("A", "B", "C"):
    path = BASE / f"{cond}.json"
    if not path.exists():
        continue
    data = json.loads(path.read_text(encoding="utf-8"))
    runs = data["runs"]
    ok_runs = [r for r in runs if r["ok"]]
    totals = [r["perf"]["total_ms"] / 1000 for r in ok_runs]
    stages = {}
    for name in ("outline", "content", "quality_check", "file_build"):
        vals = [
            r["perf"]["stages"][name]["ms"] / 1000
            for r in ok_runs
            if r["perf"]["stages"].get(name, {}).get("ms") is not None
        ]
        stages[name] = stat(vals)
    out[cond] = {
        "label": data["label"],
        "env": data["env"],
        "runs": len(runs),
        "succeeded": len(ok_runs),
        "failure_rate": round(1 - len(ok_runs) / len(runs), 3) if runs else None,
        "total_s": stat(totals),
        "stages_s": stages,
        "llm_calls_avg": round(statistics.mean([r["perf"]["llm_call_count"] for r in ok_runs]), 2) if ok_runs else None,
        "slides_avg": round(statistics.mean([r["quality"]["slides"] for r in ok_runs]), 2) if ok_runs else None,
        "issues_total": sum(r["quality"]["issues"] for r in ok_runs),
        "rule_score": stat([r["quality"]["rule_score"] for r in ok_runs]),
        "avg_substance": stat([r["quality"]["avg_substance"] for r in ok_runs]),
        "distinct_layouts": stat([r["quality"]["distinct_layouts"] for r in ok_runs]),
        "avg_chars_per_page": stat([r["quality"]["avg_chars_per_page"] for r in ok_runs]),
        "field_completeness": stat([r["quality"]["field_completeness"] for r in ok_runs if "field_completeness" in r["quality"]]),
        "length_fit": stat([r["quality"]["length_fit"] for r in ok_runs if "length_fit" in r["quality"]]),
        "empty_pages": sum(r["quality"]["empty_pages"] for r in ok_runs),
        "exercise_answer_match_all": all(r["quality"]["exercise_answer_match"] for r in ok_runs),
        "retries_total": sum(r["perf"].get("retries", 0) for r in runs),
        "content_modes": sorted({r["perf"].get("content_mode") for r in ok_runs}),
        "per_topic": {
            t: stat([r["perf"]["total_ms"] / 1000 for r in ok_runs if r["topic"] == t])
            for t in ("simple", "medium", "code")
        },
    }

Path(BASE / "_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
for cond, v in out.items():
    print(f"== {cond} {v['label']} env={v['env']}")
    print(f"   runs={v['runs']} ok={v['succeeded']} fail={v['failure_rate']} total={v['total_s']}")
    print(f"   stages={ {k: (s['avg'] if s else None) for k, s in v['stages_s'].items()} }")
    print(f"   calls={v['llm_calls_avg']} slides={v['slides_avg']} issues={v['issues_total']} score={v['rule_score']}")
    print(f"   substance={v['avg_substance']} layouts={v['distinct_layouts']} chars={v['avg_chars_per_page']} lenfit={v['length_fit']} empty={v['empty_pages']} qa_match={v['exercise_answer_match_all']}")
    print(f"   per_topic={v['per_topic']} modes={v['content_modes']} retries={v['retries_total']}")
