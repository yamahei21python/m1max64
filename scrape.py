#!/usr/bin/env python3
"""イオシス「MacBook Pro M1」検索結果を取得し、M1 Max 64GB機を定点観測する。

public/data/history.jsonl に1日1回だけ追記する（冪等）:
  item     … 品目レベル（gn・価格・在庫）
  snapshot … セル別集計（サイズ/SSD/ランク/付属品）
"""
from __future__ import annotations

import html
import json
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEARCH_URL = "https://iosys.co.jp/items?q=MacBook+Pro+M1&min=0&page={}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
}
JST = timezone(timedelta(hours=9))
HISTORY = Path(__file__).resolve().parent / "public" / "data" / "history.jsonl"
CARD_RE = re.compile(r'<li class="col-lg-3 col-md-3 col-sm-4 col-xs-6 item">(.*?)</li>', re.S)


def fetch(page: int) -> str:
    req = urllib.request.Request(SEARCH_URL.format(page), headers=HEADERS)
    last: Exception | None = None
    for _ in range(2):  # 1回だけリトライ
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3)
    raise last  # type: ignore[misc]


def parse(page_html: str) -> list[dict]:
    cards = []
    for block in CARD_RE.findall(page_html):
        card = {}
        for f in ("gn", "name", "rank", "spec", "url"):
            m = re.search(rf'name="{f}" value="([^"]*)"', block)
            card[f] = html.unescape(m.group(1)) if m else ""
        card["url"] = "https://iosys.co.jp" + card["url"] if card["url"] else ""
        m = re.search(r"在庫数：(\d+)", block)
        card["stock"] = int(m.group(1)) if m else 0
        m = re.search(r'<div class="price">\s*<p>([\d,]+)', block)
        card["price"] = int(m.group(1).replace(",", "")) if m else 0
        cards.append(card)
    return cards


def cell_of(card: dict) -> str | None:
    """観測セルキー。64GBのApple M1系MacBook Pro以外は None。"""
    if "RAM:64GB" not in card["spec"]:
        return None
    cpu = re.search(r"CPU:(.+?) RAM:", card["spec"])
    if not cpu or not cpu.group(1).startswith("Apple M1"):
        return None
    size = "14" if "14インチ" in card["name"] else "16" if "16インチ" in card["name"] else "?"
    ssd = re.search(r"SSD:(\S+)", card["spec"])
    if not ssd or not card["price"]:
        return None  # パース不能・価格不明は捨てて集計を歪めない
    # ランクはABC以外（新ランク・新品等）でも落ちないよう生の文字列をそのまま採用
    m = re.search(r"([A-Z]+)ランク", card["rank"])
    rank = (m.group(1) if m else card["rank"] or "?").replace("/", "-")
    acc = "欠品" if "欠品" in card["name"] else "完全"
    return f"{size}in/{ssd.group(1)}/{rank}/{acc}"


def main() -> None:
    now = datetime.now(JST)
    today = now.strftime("%Y-%m-%d")
    slot = "am" if now.hour < 12 else "pm"  # 朝5時台→am, 夜20時台→pm
    if HISTORY.exists() and any(
        f'"date": "{today}"' in line and f'"slot": "{slot}"' in line
        for line in HISTORY.read_text().splitlines()
    ):
        print(f"already recorded: {today} {slot}")
        return

    cards = []
    for page in range(1, 6):
        cards.extend(parse(fetch(page)))
        time.sleep(1)  # サーバーに負荷をかけない

    groups: dict[str, dict] = {}
    lines = []
    for c in cards:
        key = cell_of(c)
        if key is None:
            continue
        g = groups.setdefault(key, {"min": c["price"], "max": c["price"], "stock": 0, "count": 0})
        g["min"] = min(g["min"], c["price"])
        g["max"] = max(g["max"], c["price"])
        g["stock"] += c["stock"]
        g["count"] += 1
        lines.append(json.dumps(
            {"date": today, "slot": slot, "type": "item", "gn": c["gn"], "cell": key,
             "name": c["name"], "price": c["price"], "stock": c["stock"],
             "url": c["url"]},
            ensure_ascii=False))
    for key in sorted(groups):
        lines.append(json.dumps(
            {"date": today, "slot": slot, "type": "snapshot", "cell": key, **groups[key]},
            ensure_ascii=False))

    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    total = sum(g["count"] for g in groups.values())
    print(f"{today}: {len(cards)}件取得 → 64GB対象 {total}品目 / {len(groups)}セル")


if __name__ == "__main__":
    main()
