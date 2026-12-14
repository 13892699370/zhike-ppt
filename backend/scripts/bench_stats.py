"""对 bench_results/{A,B,C}.json 做非参数比较，给出可诚实引用的统计结论。

用法（在 backend 目录下）：
  python scripts/bench_stats.py bench_results

输出：每个条件的完整排序样本（不只展示最快一次）+ Mann-Whitney U 双侧 p 值。
p 值用正态近似并做结（tie）校正；样本量很小时只作参考，不等于"证明无差异"。
"""

import json
import math
import sys
from pathlib import Path

METRICS = [
    ("total_s", lambda r: r["perf"]["total_ms"] / 1000.0, "总耗时(s)"),
    ("score", lambda r: r["quality"]["rule_score"], "规则分"),
    ("chars", lambda r: r["quality"]["avg_chars_per_page"], "每页字数"),
    ("lenfit", lambda r: r["quality"]["length_fit"], "字数达标率"),
    ("substance", lambda r: r["quality"]["avg_substance"], "内容充实度"),
]


def load(root: Path, cond: str):
    path = root / f"{cond}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return [r for r in data["runs"] if r.get("ok")]


def mann_whitney(a, b):
    """返回 (U, 双侧 p)。正态近似 + 结校正。"""
    n1, n2 = len(a), len(b)
    combined = sorted([(v, 0) for v in a] + [(v, 1) for v in b], key=lambda x: x[0])
    ranks = [0.0] * len(combined)
    tie_term = 0.0
    i = 0
    while i < len(combined):
        j = i
        while j + 1 < len(combined) and combined[j + 1][0] == combined[i][0]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[k] = avg_rank
        t = j - i + 1
        tie_term += t ** 3 - t
        i = j + 1
    r1 = sum(ranks[k] for k in range(len(combined)) if combined[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u = min(u1, n1 * n2 - u1)
    n = n1 + n2
    mu = n1 * n2 / 2.0
    sigma_sq = (n1 * n2 / 12.0) * ((n + 1) - tie_term / (n * (n - 1)))
    if sigma_sq <= 0:
        return u, 1.0
    z = (abs(u - mu) - 0.5) / math.sqrt(sigma_sq)
    p = 2.0 * (1.0 - 0.5 * (1.0 + math.erf(z / math.sqrt(2.0))))
    return u, max(0.0, min(1.0, p))


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "bench_results")
    conds = [c for c in ("A", "B", "C") if load(root, c)]
    data = {c: load(root, c) for c in conds}

    for key, getter, label in METRICS:
        print(f"\n== {label} ({key})")
        for c in conds:
            vals = sorted(round(getter(r), 2) for r in data[c])
            print(f"  {c} n={len(vals)} 样本={vals}")
        for i in range(len(conds)):
            for j in range(i + 1, len(conds)):
                a = [getter(r) for r in data[conds[i]]]
                b = [getter(r) for r in data[conds[j]]]
                u, p = mann_whitney(a, b)
                print(f"  {conds[i]} vs {conds[j]}: U={u:.1f} p={p:.3f}")


if __name__ == "__main__":
    main()
