"""Public market data from six exchanges. No API keys.

Every ticker fetcher returns {BASE: Quote} for spot pairs quoted in USDT.
Status fetchers return {BASE: Status} where the exchange publishes it without auth."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import requests

TIMEOUT = 20


@dataclass
class Quote:
    bid: float
    ask: float
    volume_usd: float


@dataclass
class Status:
    deposit: bool
    withdraw: bool
    contracts: dict[str, str] = field(default_factory=dict)   # normalised chain -> contract address


# taker fee per side, standard tier, spot (check your own account tier)
CHAIN_ALIASES = {"arbevm": "arbitrum", "arb": "arbitrum", "baseevm": "base", "opeth": "optimism",
                 "op": "optimism", "avax_c": "avaxc", "avax-c": "avaxc", "pol": "matic", "polygon": "matic",
                 "bep20": "bsc", "erc20": "eth", "trc20": "trx"}


def chain_key(name: str) -> str:
    n = (name or "").strip().lower()
    return CHAIN_ALIASES.get(n, n)


FEES = {"binance": 0.001, "bybit": 0.001, "okx": 0.001, "kucoin": 0.001, "gate": 0.002, "mexc": 0.0005}


def _get(url, params=None):
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=TIMEOUT, headers={"User-Agent": "mara-spread-scanner"})
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def _q(bid, ask, vol) -> Quote | None:
    try:
        b, a, v = float(bid or 0), float(ask or 0), float(vol or 0)
    except (TypeError, ValueError):
        return None
    return Quote(b, a, v) if b > 0 and a > 0 and a >= b * 0.5 else None


def _usdt(pairs, split):
    out = {}
    for sym, bid, ask, vol in pairs:
        base = split(sym)
        if base and (q := _q(bid, ask, vol)):
            out[base] = q
    return out


def binance():
    data = _get("https://api.binance.com/api/v3/ticker/24hr")
    return _usdt(((x["symbol"], x["bidPrice"], x["askPrice"], x["quoteVolume"]) for x in data),
                 lambda s: s[:-4] if s.endswith("USDT") else None)


def bybit():
    data = _get("https://api.bybit.com/v5/market/tickers", {"category": "spot"})["result"]["list"]
    return _usdt(((x["symbol"], x["bid1Price"], x["ask1Price"], x["turnover24h"]) for x in data),
                 lambda s: s[:-4] if s.endswith("USDT") else None)


def okx():
    data = _get("https://www.okx.com/api/v5/market/tickers", {"instType": "SPOT"})["data"]
    # volCcy24h is in quote currency for spot
    return _usdt(((x["instId"], x["bidPx"], x["askPx"], x["volCcy24h"]) for x in data),
                 lambda s: s[:-5] if s.endswith("-USDT") else None)


def kucoin():
    data = _get("https://api.kucoin.com/api/v1/market/allTickers")["data"]["ticker"]
    return _usdt(((x["symbol"], x["buy"], x["sell"], x["volValue"]) for x in data),
                 lambda s: s[:-5] if s.endswith("-USDT") else None)


def gate():
    data = _get("https://api.gateio.ws/api/v4/spot/tickers")
    return _usdt(((x["currency_pair"], x["highest_bid"], x["lowest_ask"], x["quote_volume"]) for x in data),
                 lambda s: s[:-5] if s.endswith("_USDT") else None)


def mexc():
    data = _get("https://api.mexc.com/api/v3/ticker/24hr")
    return _usdt(((x["symbol"], x["bidPrice"], x["askPrice"], x["quoteVolume"]) for x in data),
                 lambda s: s[:-4] if s.endswith("USDT") else None)


def gate_status():
    out = {}
    for c in _get("https://api.gateio.ws/api/v4/spot/currencies"):
        if c.get("delisted"):
            continue
        base = c["currency"].split("_")[0]          # Gate lists per-chain entries like USDT_TRX
        chains = c.get("chains") or []
        dep = any(not ch.get("deposit_disabled") for ch in chains) if chains else not c.get("deposit_disabled")
        wd = any(not ch.get("withdraw_disabled") for ch in chains) if chains else not c.get("withdraw_disabled")
        addrs = {chain_key(ch["name"]): ch["addr"].lower() for ch in chains if ch.get("addr")}
        prev = out.get(base)
        if prev:
            prev.deposit |= dep
            prev.withdraw |= wd
            prev.contracts.update(addrs)
        else:
            out[base] = Status(dep, wd, addrs)
    return out


def kucoin_status():
    out = {}
    for c in _get("https://api.kucoin.com/api/v3/currencies")["data"]:
        chains = c.get("chains") or []
        out[c["currency"]] = Status(
            any(ch.get("isDepositEnabled") for ch in chains),
            any(ch.get("isWithdrawEnabled") for ch in chains),
            {chain_key(ch.get("chainId") or ch.get("chainName")): ch["contractAddress"].lower()
             for ch in chains if ch.get("contractAddress")},
        )
    return out


TICKERS = {"binance": binance, "bybit": bybit, "okx": okx, "kucoin": kucoin, "gate": gate, "mexc": mexc}
STATUS = {"gate": gate_status, "kucoin": kucoin_status}


def fetch_all(exchanges=None):
    """Fetch tickers and statuses in parallel. Failed exchanges are reported, not fatal."""
    names = exchanges or list(TICKERS)
    jobs = {("t", n): TICKERS[n] for n in names} | {("s", n): STATUS[n] for n in names if n in STATUS}
    tickers, status, errors = {}, {}, {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futs = {k: pool.submit(f) for k, f in jobs.items()}
        for (kind, name), fut in futs.items():
            try:
                (tickers if kind == "t" else status)[name] = fut.result()
            except Exception as e:  # noqa: BLE001
                errors[f"{name} {'tickers' if kind == 't' else 'status'}"] = e.__class__.__name__
    return tickers, status, errors
