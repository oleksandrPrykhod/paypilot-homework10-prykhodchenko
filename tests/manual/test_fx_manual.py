"""Ручний baseline L11 (крок 1). Пишіть тести тут, асистента не відкривайте.

Модуль під тестом: app/engines/fx.py — функція fx.quote(...).
Очікувані значення беріть із таблиці тарифів app/engines/policy.py,
а не з виводу самої функції.

    fx.quote(amount, from_currency, to_currency, tier, allowance_used_eur=0.0)
    tier: "tier1" | "tier2" | "tier3"
    повертає FxQuote: spread_pct, allowance_applied, gross_amount,
                      spread_amount, final_amount, ...
"""
import pytest

from app.engines import fx

def test_tier1_within_free_allowance():
    q = fx.quote(100, "EUR", "USD", "tier1")
    assert q.spread_pct == 0.0


def test_tier1_charges_1_5_percent_above_500():
    q = fx.quote(600, "EUR", "USD", "tier1")
    assert q.spread_pct == 1.5


@pytest.mark.parametrize(
    "tier, amount, expected_spread",
    [
        ("tier1", 600, 1.5),
        ("tier2", 1200, 0.9),
        ("tier3", 6000, 0.5),
    ],
)
def test_spread_depends_on_tier(tier, amount, expected_spread):
    q = fx.quote(amount, "EUR", "USD", tier)
    assert q.spread_pct == expected_spread


def test_allowance_already_used_this_month_is_counted():
    q = fx.quote(300, "EUR", "USD", "tier2", allowance_used_eur=800)
    assert q.spread_pct == 0.9


def test_spread_is_subtracted_from_gross():
    q = fx.quote(2000, "EUR", "USD", "tier2")
    assert q.gross_amount == pytest.approx(2000 / 0.92)
    assert q.final_amount == pytest.approx(q.gross_amount * (1 - 0.009))


def test_tier3_within_free_allowance():
    q = fx.quote(4000, "EUR", "USD", "tier3")
    assert q.spread_pct == 0.0
