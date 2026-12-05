"""Згенеровані unit-тести для app/engines/fx.py.

Константи policy підмінюються фіксованими значеннями, щоб тести
не залежали від реальної конфігурації тарифів.
"""
import pytest

from app.engines import fx, policy


@pytest.fixture(autouse=True)
def fake_policy(monkeypatch):
    rates = {"EUR": 1.0, "USD": 0.5, "UAH": 0.025}
    monkeypatch.setattr(policy, "RATES_TO_EUR", rates)
    monkeypatch.setattr(policy, "TIERS", {"free": 0, "pro": 1})
    monkeypatch.setattr(policy, "FX_FREE_MONTHLY_ALLOWANCE_EUR",
                        {"free": 100.0, "pro": 1000.0})
    monkeypatch.setattr(policy, "FX_SPREAD_PCT", {"free": 2.0, "pro": 0.5})
    monkeypatch.setattr(policy, "TRANSFER_FEES",
                        {"sepa": (0.0, 0.0), "swift": (5.0, 0.1)})
    monkeypatch.setattr(policy, "to_eur",
                        lambda amount, cur: amount * rates[cur])


# ---------- mid_rate ----------

def test_mid_rate_cross():
    assert fx.mid_rate("USD", "UAH") == pytest.approx(20.0)


def test_mid_rate_same_currency_is_one():
    assert fx.mid_rate("EUR", "EUR") == 1.0


def test_mid_rate_inverse():
    assert fx.mid_rate("USD", "EUR") * fx.mid_rate("EUR", "USD") == pytest.approx(1.0)


@pytest.mark.parametrize("a,b", [("XXX", "EUR"), ("EUR", "XXX")])
def test_mid_rate_unknown_currency(a, b):
    with pytest.raises(ValueError, match="Unknown currency: XXX"):
        fx.mid_rate(a, b)


# ---------- quote ----------

def test_quote_unknown_tier():
    with pytest.raises(ValueError, match="Unknown tier"):
        fx.quote(10, "EUR", "USD", "vip")


def test_quote_unknown_currency_propagates():
    with pytest.raises(ValueError, match="Unknown currency"):
        fx.quote(10, "EUR", "XXX", "free")


def test_quote_within_allowance_no_spread():
    q = fx.quote(100, "EUR", "USD", "free")  # 100 EUR == ліміт
    assert q.allowance_applied is True
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0
    assert q.gross_amount == pytest.approx(200.0)
    assert q.final_amount == q.gross_amount


def test_quote_just_over_allowance_charges_full_spread():
    q = fx.quote(100.01, "EUR", "USD", "free")
    assert q.allowance_applied is False
    assert q.spread_pct == 2.0
    assert q.spread_amount == pytest.approx(q.gross_amount * 0.02)
    assert q.final_amount == pytest.approx(q.gross_amount * 0.98)


def test_quote_allowance_used_before_counts():
    q = fx.quote(60, "EUR", "EUR", "free", allowance_used_eur=50)
    assert q.allowance_applied is False
    assert q.allowance_used_before_eur == 50
    assert q.allowance_total_eur == 100.0


def test_quote_allowance_converts_amount_to_eur():
    # 150 USD == 75 EUR, у межах ліміту 100
    assert fx.quote(150, "USD", "EUR", "free").allowance_applied is True
    # 250 USD == 125 EUR, понад ліміт
    assert fx.quote(250, "USD", "EUR", "free").allowance_applied is False


def test_quote_tier_changes_spread():
    free = fx.quote(500, "EUR", "EUR", "free")
    pro = fx.quote(500, "EUR", "EUR", "pro")  # 500 < 1000 -> безкоштовно
    assert free.spread_pct == 2.0
    assert pro.spread_pct == 0.0
    over_pro = fx.quote(2000, "EUR", "EUR", "pro")
    assert over_pro.spread_pct == 0.5


def test_quote_spread_override_used_when_over_allowance():
    q = fx.quote(500, "EUR", "EUR", "free", spread_pct_override=5.0)
    assert q.spread_pct == 5.0
    assert q.spread_amount == pytest.approx(25.0)


def test_quote_spread_override_zero_is_respected():
    q = fx.quote(500, "EUR", "EUR", "free", spread_pct_override=0.0)
    assert q.spread_pct == 0.0
    assert q.final_amount == pytest.approx(500.0)


def test_quote_spread_override_ignored_within_allowance():
    q = fx.quote(10, "EUR", "EUR", "free", spread_pct_override=5.0)
    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0


def test_quote_partial_allowance_charges_only_excess():
    # used 80, amount 40 -> remaining 20, charged 20 з 40 = 50%
    q = fx.quote(40, "EUR", "EUR", "free", allowance_used_eur=80,
                 partial_allowance=True)
    assert q.allowance_applied is False
    assert q.spread_amount == pytest.approx(40 * 0.5 * 0.02)
    assert q.final_amount == pytest.approx(40 - 0.4)


def test_quote_partial_allowance_exhausted_charges_everything():
    q = fx.quote(40, "EUR", "EUR", "free", allowance_used_eur=150,
                 partial_allowance=True)
    assert q.spread_amount == pytest.approx(40 * 0.02)


def test_quote_partial_allowance_noop_when_within():
    q = fx.quote(10, "EUR", "EUR", "free", partial_allowance=True)
    assert q.spread_amount == 0.0


def test_quote_partial_allowance_zero_amount_no_division_error():
    q = fx.quote(0, "EUR", "EUR", "free", allowance_used_eur=150,
                 partial_allowance=True)
    assert q.spread_amount == 0.0
    assert q.final_amount == 0.0


def test_quote_without_partial_flag_full_spread_on_excess():
    q = fx.quote(40, "EUR", "EUR", "free", allowance_used_eur=80)
    assert q.spread_amount == pytest.approx(40 * 0.02)


def test_quote_final_equals_gross_minus_spread():
    q = fx.quote(777.77, "USD", "UAH", "free")
    assert q.final_amount == pytest.approx(q.gross_amount - q.spread_amount)
    assert q.mid_rate == pytest.approx(20.0)


def test_quote_echoes_inputs():
    q = fx.quote(10, "USD", "UAH", "pro")
    assert (q.from_currency, q.to_currency, q.amount, q.tier) == (
        "USD", "UAH", 10, "pro")


# ---------- FxQuote.as_dict ----------

def test_as_dict_rounds_floats_to_6_places():
    q = fx.FxQuote("EUR", "USD", 1.0, 1.23456789, "free", 0.0, 100.0, 0.0,
                   True, 1.23456789, 0.0, 1.23456789)
    d = q.as_dict()
    assert d["mid_rate"] == 1.234568
    assert d["gross_amount"] == 1.234568


def test_as_dict_keeps_non_floats():
    d = fx.quote(10, "EUR", "USD", "free").as_dict()
    assert d["from_currency"] == "EUR"
    assert d["allowance_applied"] is True
    assert set(d) == set(fx.FxQuote.__dataclass_fields__)


# ---------- transfer_fee ----------

def test_transfer_fee_flat_plus_percent():
    r = fx.transfer_fee(1000, "swift")
    assert r["total_fee_eur"] == 6.0  # 5 + 1000 * 0.1%
    assert r["flat_fee_eur"] == 5.0
    assert r["percent_fee"] == 0.1
    assert r["amount_eur"] == 1000
    assert r["transfer_type"] == "swift"


def test_transfer_fee_free_type():
    assert fx.transfer_fee(1000, "sepa")["total_fee_eur"] == 0.0


def test_transfer_fee_zero_amount_is_flat_only():
    assert fx.transfer_fee(0, "swift")["total_fee_eur"] == 5.0


def test_transfer_fee_rounds_to_2_places():
    assert fx.transfer_fee(333.333, "swift")["total_fee_eur"] == 5.33


def test_transfer_fee_unknown_type():
    with pytest.raises(ValueError, match="Unknown transfer type"):
        fx.transfer_fee(10, "carrier-pigeon")
