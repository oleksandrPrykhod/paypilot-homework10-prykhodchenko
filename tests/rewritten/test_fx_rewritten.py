"""Тести, переписані вручну з відхилених згенерованих (L11, крок 5).

Очікувані значення — з таблиці тарифів app/engines/policy.py, без monkeypatch.
Номери R-01…R-19 — як у журналі рев'ю (ai-adoption-impact-report.md, розділ 5).
"""
import pytest

from app.engines import fx


# R-01 ← G-01
def test_mid_rate_cross_uses_real_policy_rates():
    assert fx.mid_rate("USD", "UAH") == pytest.approx(0.92 / 0.021)


# R-02 ← G-07
def test_tier1_exact_allowance_boundary():
    q = fx.quote(500, "EUR", "USD", "tier1")

    assert q.allowance_applied is True
    assert q.spread_pct == 0.0


# R-03 ← G-08
def test_tier1_just_above_allowance_charges_spread():
    q = fx.quote(500.01, "EUR", "USD", "tier1")

    assert q.allowance_applied is False
    assert q.spread_pct == 1.5


# R-04 ← G-09
def test_previous_allowance_usage_is_counted():
    q = fx.quote(300, "EUR", "USD", "tier2", allowance_used_eur=800)

    assert q.allowance_applied is False
    assert q.spread_pct == 0.9


# R-05 ← G-10
def test_allowance_uses_eur_equivalent_of_amount():
    within = fx.quote(500, "USD", "EUR", "tier1")
    above = fx.quote(600, "USD", "EUR", "tier1")

    assert within.allowance_applied is True
    assert above.allowance_applied is False


# R-06 ← G-12
def test_spread_override_is_used_above_allowance():
    q = fx.quote(600, "EUR", "EUR", "tier1", spread_pct_override=5.0)

    assert q.spread_pct == 5.0
    assert q.spread_amount == pytest.approx(30.0)


# R-07 ← G-13
def test_zero_spread_override_is_respected():
    q = fx.quote(600, "EUR", "EUR", "tier1", spread_pct_override=0.0)

    assert q.spread_pct == 0.0
    assert q.final_amount == pytest.approx(600.0)


# R-08 ← G-14
def test_spread_override_is_ignored_within_allowance():
    q = fx.quote(10, "EUR", "EUR", "tier1", spread_pct_override=5.0)

    assert q.spread_pct == 0.0
    assert q.spread_amount == 0.0


# R-09 ← G-15
def test_partial_allowance_charges_only_excess():
    q = fx.quote(
        200, "EUR", "EUR", "tier1",
        allowance_used_eur=400,
        partial_allowance=True
    )

    assert q.spread_amount == pytest.approx(1.5)
    assert q.final_amount == pytest.approx(198.5)


# R-10 ← G-16
def test_partial_allowance_exhausted_charges_full_amount():
    q = fx.quote(
        40, "EUR", "EUR", "tier1",
        allowance_used_eur=600,
        partial_allowance=True
    )

    assert q.spread_amount == pytest.approx(0.6)


# R-11 ← G-17
def test_partial_allowance_within_limit_has_no_spread():
    q = fx.quote(10, "EUR", "EUR", "tier1", partial_allowance=True)

    assert q.spread_amount == 0.0


# R-12 ← G-18
def test_partial_allowance_zero_amount_does_not_divide_by_zero():
    q = fx.quote(
        0, "EUR", "EUR", "tier1",
        allowance_used_eur=600,
        partial_allowance=True
    )

    assert q.spread_amount == 0.0
    assert q.final_amount == 0.0


# R-13 ← G-19
def test_without_partial_flag_full_spread_is_charged():
    q = fx.quote(200, "EUR", "EUR", "tier1", allowance_used_eur=400)

    assert q.spread_amount == pytest.approx(3.0)


# R-14 ← G-24
def test_swift_fee_is_flat_plus_percentage():
    q = fx.transfer_fee(1000, "swift")

    assert q["total_fee_eur"] == 18.0
    assert q["flat_fee_eur"] == 15.0


# R-15 ← G-25
def test_sepa_fee_uses_real_policy_tariff():
    q = fx.transfer_fee(1000, "sepa")

    assert q["total_fee_eur"] == 0.35


# R-16 ← G-26
def test_swift_zero_amount_charges_only_flat_fee():
    q = fx.transfer_fee(0, "swift")

    assert q["total_fee_eur"] == 15.0


# R-17 ← G-27
def test_swift_fee_rounds_to_two_decimal_places():
    q = fx.transfer_fee(333.333, "swift")

    assert q["total_fee_eur"] == 16.0


# R-18 ← G-06
def test_quote_unknown_currency_raises_value_error():
    with pytest.raises(ValueError, match="Unknown currency"):
        fx.quote(10, "EUR", "XXX", "tier1")


# R-19 ← G-23
def test_as_dict_keeps_non_float_values_and_all_fields():
    q = fx.FxQuote(
        "EUR", "USD", 10.0, 1.0869, "tier1",
        0.0, 500.0, 0.0, True, 10.869, 0.0, 10.869
    )

    d = q.as_dict()

    assert d["from_currency"] == "EUR"
    assert d["allowance_applied"] is True
    assert set(d) == set(fx.FxQuote.__dataclass_fields__)
