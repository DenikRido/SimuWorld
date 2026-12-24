from datetime import date, timedelta
from decimal import Decimal
from unittest import TestCase

from backend.app.simulation.baseline import build_baseline
from backend.app.simulation.metrics import (
    Financials, employee_workload, inventory_balance, sale_revenue,
)


class BusinessModelTests(TestCase):
    def test_round_each_discounted_receipt_to_paise(self):
        self.assertEqual(sale_revenue(Decimal("5.05"), 1, Decimal(10)), Decimal("4.55"))
        self.assertEqual(sale_revenue(Decimal(800), 2, Decimal(5)), Decimal("1520.00"))
        with self.assertRaises(ValueError):
            sale_revenue(Decimal(800), 2, Decimal(101))

    def test_zero_revenue_has_no_profit_margin(self):
        finances = Financials(revenue=0, cogs=0, operating_expenses=20)
        self.assertEqual(finances.operating_profit, -20)
        self.assertIsNone(finances.operating_margin_percent)

    def test_inventory_checks_receipts_and_sales(self):
        self.assertEqual(inventory_balance(10, 5, 7, 15), 8)
        with self.assertRaises(ValueError):
            inventory_balance(10, 6, 7, 15)
        with self.assertRaises(ValueError):
            inventory_balance(10, 5, 16, 15)

    def test_workload_can_exceed_capacity(self):
        self.assertEqual(employee_workload(50, 40), 1.25)
        with self.assertRaises(ValueError):
            employee_workload(50, 0)

    def test_calendar_months_and_fixed_expenses(self):
        days = [
            dict(date=date(2024, 1, 1) + timedelta(days=i), units=2, transactions=1,
                 revenue=Decimal("100"), cogs=Decimal("65"))
            for i in range(366)
        ]
        annual, months = build_baseline(days, Decimal("500"))
        self.assertEqual(len(months), 12)
        self.assertEqual(months[1].transactions, 29)
        self.assertEqual(annual.financials.operating_expenses, 6000)
        self.assertEqual(annual.financials.operating_profit, 6810)
        self.assertEqual(annual.financials.operating_margin_percent, Decimal("18.61"))
        self.assertEqual(sum(m.financials.operating_profit for m in months), 6810)
        with self.assertRaises(ValueError):
            build_baseline(days[1:], Decimal("500"))
