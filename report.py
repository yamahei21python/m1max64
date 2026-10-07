#!/usr/bin/env python3
"""history.jsonl の定点観測レポート。

  python3 report.py           # 最新日の状況 + 最低価格の推移
  python3 report.py --stock   # 在庫数の推移
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HISTORY = Path(__file__).resolve().parent / "public" / "data" / "history.jsonl"


def cell_key(cell: str):
    """サイズ → SSD容量 → ランク(C→B→A) → 欠品→完全 の順に並べる。"""
    size, ssd, rank, cond = cell.split("/")
    m = re.match(r"(\d+)(GB|TB)", ssd)
    cap = int(m.group(1)) * (1000 if m.group(2) == "TB" else 1) if m else 0
    return (int(size.removesuffix("in")), cap,
            "CBA".index(rank) if rank in "CBA" else 9,
            0 if cond == "欠品" else 1)


def main() -> None:
    if not HISTORY.exists():
        print("no data yet (run scrape.py first)")
        return
    snaps = []
    for line in HISTORY.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            if d.get("type") == "snapshot":
                snaps.append(d)
    if not snaps:
        print("no snapshots")
        return

    dates = sorted({s["date"] for s in snaps})
    cells = sorted({s["cell"] for s in snaps}, key=cell_key)
    by = {s["cell"] + "|" + s["date"]: s for s in snaps}
    key = "stock" if "--stock" in sys.argv else "min"
    label = "在庫計" if key == "stock" else "最低価格"

    print(f"== 最新: {dates[-1]} ==")
    for c in cells:
        s = by.get(c + "|" + dates[-1])
        if s:
            print(f"  {c:20s} 最低{s['min']:>9,}円  最高{s['max']:>9,}円  "
                  f"在庫{s['stock']:>3}  {s['count']}品目")

    print(f"\n== {label}の推移 ==")
    print(f"{'date':10s}" + "".join(f"{c:>16s}" for c in cells))
    for d in dates:
        row = f"{d:10s}"
        for c in cells:
            s = by.get(c + "|" + d)
            v = f"{s[key]:,}" if s else "-"
            row += f"{v:>16s}"
        print(row)


if __name__ == "__main__":
    main()
