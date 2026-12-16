import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from spreadscan.exchanges import Quote, Status, _q, chain_key  # noqa: E402
from spreadscan.scan import best_pair, contracts_conflict, scan  # noqa: E402


def Q(bid, ask, vol=1e6):
    return Quote(bid, ask, vol)


def test_best_pair_uses_different_exchanges():
    q = {"a": Q(99, 100), "b": Q(104, 105), "c": Q(101, 102)}
    assert best_pair(q) == ("a", "b")


def test_net_includes_taker_fees_both_sides():
    ops = scan({"binance": {"X": Q(99.9, 100)}, "okx": {"X": Q(101, 101.1)}}, {}, min_net=-1)
    op = ops[0]
    assert op.buy_on == "binance" and op.sell_on == "okx"
    assert abs(op.gross - 0.01) < 1e-9
    assert abs(op.net - (101 * 0.999 / (100 * 1.001) - 1)) < 1e-9


def test_min_net_and_volume_filters():
    t = {"binance": {"X": Q(99.9, 100), "Y": Q(9.99, 10, vol=10)}, "okx": {"X": Q(100.1, 100.2), "Y": Q(11, 11.01)}}
    assert scan(t, {}, min_volume=1000, min_net=0.003) == []


def test_huge_gap_is_a_trap():
    op = scan({"binance": {"X": Q(0.99, 1)}, "okx": {"X": Q(5, 5.01)}}, {}, min_net=0)[0]
    assert op.verdict == "trap"


def test_closed_withdrawals_on_buy_side_is_a_trap():
    status = {"gate": {"X": Status(deposit=True, withdraw=False)}, "kucoin": {"X": Status(True, True)}}
    op = scan({"gate": {"X": Q(99.9, 100)}, "kucoin": {"X": Q(102, 102.1)}}, status, min_net=0)[0]
    assert op.verdict == "trap" and "withdrawals closed on gate" in op.flags


def test_clean_spread_with_known_status_is_ok():
    status = {"gate": {"X": Status(True, True)}, "kucoin": {"X": Status(True, True)}}
    op = scan({"gate": {"X": Q(99.95, 100)}, "kucoin": {"X": Q(102, 102.05)}}, status, min_net=0)[0]
    assert op.verdict == "ok" and op.flags == []


def test_unknown_status_needs_checking():
    op = scan({"binance": {"X": Q(99.95, 100)}, "okx": {"X": Q(102, 102.05)}}, {}, min_net=0)[0]
    assert op.verdict == "check"


def test_contracts_only_conflict_on_shared_chain():
    assert not contracts_conflict([{"eth": "0xa"}, {"bsc": "0xb"}])
    assert not contracts_conflict([{"eth": "0xa", "bsc": "0xb"}, {"eth": "0xa"}])
    assert contracts_conflict([{"eth": "0xa"}, {"eth": "0xc"}])


def test_chain_aliases():
    assert chain_key("ERC20") == chain_key("eth")
    assert chain_key("BEP20") == chain_key("BSC")


def test_bad_quotes_are_dropped():
    assert _q("0", "1", "5") is None
    assert _q("1", "abc", "5") is None
    assert _q("1", "1.01", "5").ask == 1.01
