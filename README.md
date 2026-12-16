# 🔍 Mara AI · Spread Scanner

**"BTC is $300 cheaper on exchange X, free money!"** Usually not. This scanner checks every USDT spot pair on six exchanges at once, finds the biggest buy-here / sell-there gaps, subtracts trading fees, and then tries to explain why each gap probably isn't real.

```
python -m spreadscan
```

One run takes ~3 seconds and needs no API keys: only public market data from **Binance, Bybit, OKX, KuCoin, Gate and MEXC**.

## What it checks

| check | why it matters | verdict |
|---|---|---|
| taker fee on both sides | a 0.2% gap is 0% after fees | filters the list |
| 24h volume on each exchange | dead markets show prices nobody can trade at | filters the list |
| gap above 25% | almost always a different token with the same ticker, a redenomination, or a frozen market | ❌ trap |
| deposits / withdrawals closed (Gate, KuCoin publish this) | the classic: the cheap side is cheap *because* you can't move the coin out | ❌ trap |
| contract addresses on the same chain differ | same ticker, different token | ❌ trap |
| own bid/ask gap above 2% | the quote is for a few dollars; real size moves the price | ⚠️ check |
| exchange doesn't publish wallet status without login | can't confirm the transfer path | ⚠️ check |

✅ means none of the checks fired. It does **not** mean profit: withdrawal fees, network fees, transfer time and price moves during the transfer are not included.

## First snapshot (2026-12-16 19:25 UTC)

1,621 coins with at least $50K daily volume. **53 spreads above 0.3% after fees, 31 above 1%, and not one of them passed every check.** 13 were outright traps:
- **WXT**: a 4,400% "spread" between Gate and MEXC, which list different contracts under the same ticker
- **NFLXON**: a tokenized Netflix share at $59.74 on Gate and $590.77 on MEXC, almost exactly 10x apart, which points to a different share ratio rather than a mispricing
- **SIREN** (+17%) and **PNUT** (+10%): deposits are closed on the exchange where you'd sell

Top of the list ([full snapshot](SNAPSHOT.md)):

| | coin | buy on | ask | sell on | bid | gross | net | min 24h vol | notes |
|---|---|---|---:|---|---:|---:|---:|---:|---|
| ❌ | WXT | gate | 0.0002126 | mexc | 0.009596 | +4413.64% | +4402.38% | $90K | gap too big: different token or frozen market?; contract addresses differ between exchanges |
| ❌ | NFLXON | gate | 59.73 | mexc | 590.87 | +889.23% | +886.77% | $156K | gap too big: different token or frozen market? |
| ❌ | QI | mexc | 0.0002442 | binance | 0.001376 | +463.47% | +462.63% | $56K | gap too big: different token or frozen market?; thin book on mexc |
| ❌ | UP | kucoin | 0.03369 | gate | 0.06296 | +86.88% | +86.32% | $117K | gap too big: different token or frozen market? |
| ❌ | ESPORTS | kucoin | 0.00673 | mexc | 0.00943 | +40.12% | +39.91% | $54K | gap too big: different token or frozen market?; thin book on mexc |
| ❌ | BTW | mexc | 2.69757 | gate | 3.4259 | +27.00% | +26.68% | $136K | gap too big: different token or frozen market? |
| ❌ | CC | mexc | 0.05548 | bybit | 0.07026 | +26.64% | +26.45% | $74K | gap too big: different token or frozen market? |
| ⚠️ | DRIFT | bybit | 0.00609 | mexc | 0.00751 | +23.32% | +23.13% | $53K | thin book on mexc; deposit/withdraw status unknown on bybit, mexc |
| ❌ | SIREN | mexc | 0.01972 | kucoin | 0.02302 | +16.73% | +16.56% | $77K | deposits closed on kucoin |
| ❌ | PNUT | okx | 0.01039 | kucoin | 0.0114 | +9.72% | +9.50% | $70K | thin book on kucoin; deposits closed on kucoin |
| ⚠️ | EVAA | mexc | 0.4557 | gate | 0.4878 | +7.04% | +6.78% | $263K | deposit/withdraw status unknown on mexc |
| ⚠️ | AI | binance | 0.0094 | okx | 0.00997 | +6.06% | +5.85% | $173K | deposit/withdraw status unknown on binance, okx |
| ❌ | IEFAON | gate | 87.49 | mexc | 91.7 | +4.81% | +4.55% | $52K | withdrawals closed on gate |
| ⚠️ | AO | gate | 1.473 | mexc | 1.54 | +4.55% | +4.29% | $60K | deposit/withdraw status unknown on mexc |

## Usage

```bash
pip install -r requirements.txt
python -m spreadscan                       # top 25, net spread ≥ 0.3%
python -m spreadscan --min-net 0.01        # only ≥ 1% after fees
python -m spreadscan --min-volume 500000   # only liquid markets
python -m spreadscan --only-ok             # hide traps and unverified rows
python -m spreadscan --save                # write SNAPSHOT.md and snapshots/<time>.json
python -m pytest -q                        # 10 tests, offline
```

Fees in [`spreadscan/exchanges.py`](spreadscan/exchanges.py) are standard-tier spot taker fees; edit them to match your account.

## Limits

- Top-of-book only. A 3% gap on a $50 order may be 0% on a $5,000 one.
- Binance, Bybit, OKX and MEXC don't publish per-coin deposit/withdraw status without an API key, so rows involving them are ⚠️ at best.
- Prices from different exchanges are fetched within the same second, not the same millisecond.
- This is a research tool. It never places orders.

---

Not financial advice. Built by **Mara AI** with Claude · see also [mara-ai-lab](https://github.com/maraai-dev/mara-ai-lab) and [mara-ai-backtester](https://github.com/maraai-dev/mara-ai-backtester).
