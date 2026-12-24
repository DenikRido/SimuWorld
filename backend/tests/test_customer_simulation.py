from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase

from pydantic import ValidationError

from backend.app.schemas.customer import CustomerAction, CustomerEvent, CustomerProfile
from backend.app.simulation.customer_outcomes import combine_events, project_action
from backend.app.simulation.state import Product
from backend.app.tools.customer_tools import customer_tools


def profile(segment, units):
    return CustomerProfile(
        segment=segment, population=50, monthly_income=30000, monthly_spending=2500,
        sensitive_share=0.5, high_loyalty_share=0.3, annual_units={"P1": units},
        discount_rates={"P1": Decimal("0.10")},
    )


def action(name, change, shift=0, substitute=None):
    return CustomerAction(
        action=name, estimated_demand_change=change, estimated_satisfaction_change=shift,
        reason="Test response to a changed selling price.", alternative_product_id=substitute,
    )


class CustomerTests(TestCase):
    def setUp(self):
        self.world = SimpleNamespace(
            annual=SimpleNamespace(start=date(2025, 1, 1), end=date(2025, 12, 31)),
            products={
                key: Product(product_id=key, product_name=name, selling_price=price,
                             category="Groceries", purchase_cost=50, supplier_id="S1", units_sold=365)
                for key, name, price in [("P1", "Tea", 100), ("P2", "Green Tea", 80)]
            },
        )
        self.large = profile("price_sensitive", 1095)
        self.small = profile("brand_loyal", 365)

    def event(self, group, response, start=1, days=7):
        return CustomerEvent(
            environment="simulation", segment=group.segment, start_day=start, end_day=start + days - 1,
            tools=["get_product_prices"], action=response,
            outcome=project_action(self.world, group, ("P1",), response, days),
        )

    def test_weight_by_actual_volume_and_preserve_discounts(self):
        events = [
            self.event(self.large, action("reduce_purchases", -0.2, -0.1)),
            self.event(self.small, action("continue_purchasing", 0)),
        ]
        total = combine_events(events, {p.segment: p for p in [self.small, self.large]})
        self.assertEqual(total.demand, Decimal("23.8"))
        self.assertEqual(total.revenue, Decimal("2142"))
        self.assertEqual(total.gross_profit, Decimal("952"))
        self.assertAlmostEqual(total.satisfaction_change, -0.075)

    def test_final_partial_week_and_no_compounding(self):
        response = action("reduce_purchases", -0.1)
        events = [self.event(self.small, response, start, min(7, 31-start))
                  for start in range(1, 31, 7)]
        total = combine_events(events, {self.small.segment: self.small})
        self.assertEqual(events[-1].end_day, 30)
        self.assertEqual(total.demand, 27)

    def test_multiple_products_keep_their_own_cost_and_discount(self):
        group = self.small.model_copy(deep=True)
        group.annual_units["P2"] = 730
        self.world.products["P2"].purchase_cost = Decimal(40)
        result = project_action(self.world, group, ("P1", "P2"),
                                action("increase_purchases", 0.25), 4)
        self.assertEqual(result.units, {"P1": 5, "P2": 10})
        self.assertEqual(result.revenue, 5 * 90 + 10 * 80)
        self.assertEqual(result.gross_profit, 5 * 40 + 10 * 40)

    def test_satisfaction_weights_partial_weeks_by_duration(self):
        first = self.event(self.large, action("continue_purchasing", 0, -0.2))
        second = self.event(self.large, action("continue_purchasing", 0, 0.25), 8, 2)
        combined = combine_events([first, second], {self.large.segment: self.large})
        self.assertAlmostEqual(combined.satisfaction_change, -0.1)

    def test_substitutions_keep_revenue_separate_from_selected_demand(self):
        event = self.event(self.small, action("switch_product", -1, substitute="P2"))
        self.assertEqual(event.outcome.demand, 0)
        self.assertEqual(event.outcome.diverted_units, {"P2": 7})
        self.assertEqual(event.outcome.revenue, 560)
        with self.assertRaises(ValueError):
            self.event(self.small, action("switch_product", -0.5, substitute="P9"))

    def test_invalid_actions(self):
        for name, delta in [("reduce_purchases", 0.25), ("stop_purchasing", -0.3),
                            ("continue_purchasing", 1), ("switch_product", -0.1),
                            ("increase_purchases", 1.1), ("other", 0)]:
            with self.subTest(name=name), self.assertRaises(ValidationError):
                action(name, delta)
        with self.assertRaises(ValidationError):
            action("continue_purchasing", 0, float("nan"))

    def test_memory_is_private_and_zero_history_has_zero_weight(self):
        baseline, simulation = [], []
        def memory_tool(events):
            tools = customer_tools(self.small, self.world, ("P1",), events)
            return next(t for t in tools if t.name == "get_agent_memory")
        left, right = memory_tool(baseline), memory_tool(simulation)
        simulation.append(self.event(self.small, action("delay_purchase", -0.1)))
        self.assertEqual(left.invoke({}), [])
        self.assertEqual(right.invoke({})[0]["action"], "delay_purchase")
        empty = profile("premium", 0)
        result = combine_events([self.event(empty, action("increase_purchases", 0.5, 0.1))],
                                {empty.segment: empty})
        self.assertEqual(result.demand, 0)
        self.assertEqual(result.satisfaction_change, 0)
