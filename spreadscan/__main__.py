"""Command line: python -m spreadscan [--min-volume 50000] [--min-net 0.003] [--top 25] [--save]"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .exchanges import FEES, fetch_all
from .scan import scan

ROOT = Path(__file__).resolve().parent.parent
ICON = {"ok": "✅", "check": "⚠️", "trap": "❌"}


def fmt_price(x: float) -> str:
    return f"{x:.6g}"


def fmt_usd(x: float) -> str:
    return f"${x/1e6:.1f}M" if x >= 1e6 else f"${x/1e3:.0f}K"


def report(ops, tickers, errors, a, now) -> tuple[str, str]:
    counts = Counter(o.verdict for o in ops)
    big = [o for o in ops if o.net >= 0.01]
    big_counts = Counter(o.verdict for o in big)
    coins = len({c for t in tickers.values() for c, q in t.items() if q.volume_usd >= a.min_volume})
    head = [
        f"Mara AI spread scan · {now:%Y-%m-%d %H:%M} UTC",
        f"exchanges: {', '.join(sorted(tickers))}" + (f" · failed: {', '.join(errors)}" if errors else ""),
        f"coins with ≥ {fmt_usd(a.min_volume)} 24h volume on an exchange: {coins}",
        f"spreads ≥ {a.min_net*100:.1f}% after taker fees: {len(ops)}  "
        f"(✅ {counts['ok']}  ⚠️ {counts['check']}  ❌ {counts['trap']})",
        f"of those ≥ 1.0%: {len(big)}  (✅ {big_counts['ok']}  ⚠️ {big_counts['check']}  ❌ {big_counts['trap']})",
    ]
    rows = [(ICON[o.verdict], o.coin, o.buy_on, fmt_price(o.ask), o.sell_on, fmt_price(o.bid),
             f"{o.gross*100:+.2f}%", f"{o.net*100:+.2f}%", fmt_usd(min(o.vol_buy, o.vol_sell)), "; ".join(o.flags))
            for o in ops[:a.top]]
    cols = ["", "coin", "buy on", "ask", "sell on", "bid", "gross", "net", "min vol", "notes"]

    widths = [max(len(str(c)), *(len(str(r[i])) for r in rows)) if rows else len(c) for i, c in enumerate(cols)]
    line = lambda r: "  ".join(str(v).ljust(w) for v, w in zip(r, widths)).rstrip()  # noqa: E731
    text = "\n".join(head + ["", line(cols), line(["-" * w for w in widths])] + [line(r) for r in rows])

    md = ["# Spread snapshot", "", *[f"- {h}" for h in head[1:]], "",
          f"_{head[0]} · taker fees: " + ", ".join(f"{k} {v*100:.2f}%" for k, v in FEES.items()) +
          " · withdrawal fees and transfer time not included_", "",
          "| | coin | buy on | ask | sell on | bid | gross | net | min 24h vol | notes |",
          "|---|---|---|---:|---|---:|---:|---:|---:|---|"]
    md += ["| " + " | ".join(str(v) for v in r) + " |" for r in rows]
    return text, "\n".join(md)


def main():
    ap = argparse.ArgumentParser(prog="spreadscan", description="Cross-exchange spot spreads with trap filters.")
    ap.add_argument("--min-volume", type=float, default=50_000, help="min 24h USDT volume per exchange (default 50k)")
    ap.add_argument("--min-net", type=float, default=0.003, help="min spread after taker fees (default 0.003 = 0.3%%)")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--only-ok", action="store_true", help="hide traps and unchecked rows")
    ap.add_argument("--save", action="store_true", help="write snapshots/ and SNAPSHOT.md")
    a = ap.parse_args()

    now = datetime.now(timezone.utc)
    tickers, status, errors = fetch_all()
    ops = scan(tickers, status, a.min_volume, a.min_net)
    shown = [o for o in ops if o.verdict == "ok"] if a.only_ok else ops
    text, md = report(shown, tickers, errors, a, now)
    print(text)
    if a.save:
        snap = ROOT / "snapshots"
        snap.mkdir(exist_ok=True)
        (ROOT / "SNAPSHOT.md").write_text(md, encoding="utf-8")
        (snap / f"{now:%Y-%m-%d_%H%M}.json").write_text(json.dumps({
            "time": now.isoformat(timespec="seconds"), "errors": errors,
            "opportunities": [o.__dict__ for o in ops],
        }, indent=1), encoding="utf-8")
        print(f"\nsaved SNAPSHOT.md and snapshots/{now:%Y-%m-%d_%H%M}.json")


if __name__ == "__main__":
    main()
