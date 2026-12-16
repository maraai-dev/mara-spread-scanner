"""Find the best buy-here / sell-there spread per coin and label the traps."""
from __future__ import annotations

from dataclasses import dataclass, field

from .exchanges import FEES, Quote, Status

DIFFERENT_TOKEN = 0.25      # a gross gap above this is almost never a real arb
THIN_BOOK = 0.02            # own bid/ask gap above this = you can't fill size at the quote


@dataclass
class Opportunity:
    coin: str
    buy_on: str
    sell_on: str
    ask: float
    bid: float
    gross: float
    net: float
    vol_buy: float
    vol_sell: float
    flags: list[str] = field(default_factory=list)
    verdict: str = ""          # "ok", "check", "trap"


def best_pair(quotes: dict[str, Quote]) -> tuple[str, str] | None:
    """Exchange with the lowest ask and a different exchange with the highest bid."""
    if len(quotes) < 2:
        return None
    by_ask = sorted(quotes, key=lambda e: quotes[e].ask)
    by_bid = sorted(quotes, key=lambda e: -quotes[e].bid)
    best = None
    for a in by_ask[:3]:
        for b in by_bid[:3]:
            if a != b:
                g = quotes[b].bid / quotes[a].ask
                if best is None or g > best[2]:
                    best = (a, b, g)
    return (best[0], best[1]) if best else None


def contracts_conflict(maps: list[dict[str, str]]) -> bool:
    """True when two exchanges publish an address for the same chain and they never match.
    Different chains legitimately have different addresses, so only shared chains count."""
    maps = [m for m in maps if m]
    for i in range(len(maps)):
        for j in range(i + 1, len(maps)):
            shared = set(maps[i]) & set(maps[j])
            if shared and all(maps[i][c] != maps[j][c] for c in shared):
                return True
    return False


def assess(op: Opportunity, quotes: dict[str, Quote], status: dict[str, dict[str, Status]]) -> Opportunity:
    flags, trap = [], False
    if op.gross > DIFFERENT_TOKEN:
        flags.append("gap too big: different token or frozen market?")
        trap = True
    for ex, q in ((op.buy_on, quotes[op.buy_on]), (op.sell_on, quotes[op.sell_on])):
        if q.ask / q.bid - 1 > THIN_BOOK:
            flags.append(f"thin book on {ex}")
    st_buy = status.get(op.buy_on, {}).get(op.coin)
    st_sell = status.get(op.sell_on, {}).get(op.coin)
    if st_buy and not st_buy.withdraw:
        flags.append(f"withdrawals closed on {op.buy_on}")
        trap = True
    if st_sell and not st_sell.deposit:
        flags.append(f"deposits closed on {op.sell_on}")
        trap = True
    # same ticker, different contract: only checkable when two exchanges publish addresses
    if contracts_conflict([s[op.coin].contracts for s in status.values() if op.coin in s]):
        flags.append("contract addresses differ between exchanges")
        trap = True
    unknown = [e for e in (op.buy_on, op.sell_on) if e not in status]
    if unknown and not trap:
        flags.append("deposit/withdraw status unknown on " + ", ".join(unknown))
    op.flags = flags
    op.verdict = "trap" if trap else ("ok" if not flags else "check")
    return op


def scan(tickers: dict[str, dict[str, Quote]], status: dict[str, dict[str, Status]],
         min_volume: float = 50_000, min_net: float = 0.0) -> list[Opportunity]:
    coins: dict[str, dict[str, Quote]] = {}
    for ex, book in tickers.items():
        for coin, q in book.items():
            if q.volume_usd >= min_volume:
                coins.setdefault(coin, {})[ex] = q
    out = []
    for coin, quotes in coins.items():
        pair = best_pair(quotes)
        if not pair:
            continue
        a, b = pair
        gross = quotes[b].bid / quotes[a].ask - 1
        net = (quotes[b].bid * (1 - FEES[b])) / (quotes[a].ask * (1 + FEES[a])) - 1
        if net < min_net:
            continue
        op = Opportunity(coin, a, b, quotes[a].ask, quotes[b].bid, gross, net, quotes[a].volume_usd, quotes[b].volume_usd)
        out.append(assess(op, quotes, status))
    return sorted(out, key=lambda o: -o.net)
