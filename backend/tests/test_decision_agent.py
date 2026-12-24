"""Decision validation boundaries, independent of model sampling."""

from decimal import Decimal
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from pydantic import ValidationError

from backend.app.agents.decision_agent import validate_decision
from backend.app.schemas.decision import DecisionDraft, PriceDecision
from backend.app.simulation.environment import Environments
from backend.app.simulation.state import Product


class DecisionValidationTests(TestCase):
    def setUp(self):
        catalog = patch("backend.app.agents.decision_agent.queries")
        self.queries = catalog.start()
        self.addCleanup(catalog.stop)
        self.queries.get_product_categories.return_value = ["Electronics", "Household"]
        self.queries.get_products_by_category.return_value = [{"product_id": "P002"}]
        self.products = {
            key: Product(product_id=key, product_name=name, category="Electronics",
                         supplier_id="S001", selling_price=price, purchase_cost=500, units_sold=2)
            for key, name, price in [
                ("P001", "Wireless Mouse", 800), ("P002", "Keyboard", 1500),
                ("P003", "Headphones", 2000),
            ]
        }
        self.proposal = dict(
            decision_type="price_change", operation="increase", target_category="Electronics",
            percentage=15, simulation_days=30,
        )

    def analyze(self, request, **fields):
        return validate_decision(None, request, DecisionDraft(**(self.proposal | fields)), self.products)

    def test_typo_requires_confirmation_even_if_model_guessed_category(self):
        request = "Increase the prices of all keyboad products by 15% for 30 days."
        response = self.analyze(request)
        self.assertEqual(response.status, "clarification_required")
        self.assertIn("Keyboard (P002)", response.message)
        self.assertEqual(self.analyze(request + "\nelectronics").status, "clarification_required")
        corrected = self.analyze(response.corrected_request)
        self.assertIsNone(corrected.target_category)
        self.assertEqual(corrected.affected_products, ("P002",))
        self.queries.get_products_by_category.assert_not_called()

    def test_multiple_names_and_ids_are_deduplicated(self):
        result = self.analyze("Raise Wireless Mouse, p002 and keyboards by 15% for 30 days.",
                              target_products=["Wireless Mouse", "P002", "Keyboard"])
        self.assertEqual(result.affected_products, ("P001", "P002"))
        self.assertEqual(result.target_scope, "products")

    def test_spelling_on_second_product_does_not_trigger_partial_update(self):
        request = "Raise Keyboard and Wireles Mouse prices by 15% for 30 days."
        result = self.analyze(request, target_products=["Keyboard", "Wireless Mouse"])
        self.assertEqual(result.status, "clarification_required")
        self.assertIn("Wireless Mouse (P001)", result.message)
        confirmed = self.analyze(result.corrected_request, target_products=["Keyboard", "Wireless Mouse"])
        self.assertEqual(confirmed.affected_products, ("P001", "P002"))

    def test_exact_id_execution_is_atomic_and_keeps_baseline(self):
        worlds = Environments(SimpleNamespace(products=self.products), SimpleNamespace(products={}))
        worlds.change_prices(Decimal(15), product_ids=("P002", "P002"))
        self.assertEqual(worlds.simulation.products["P002"].selling_price, Decimal(1725))
        self.assertEqual(worlds.baseline.products["P002"].selling_price, Decimal(1500))
        self.assertEqual(worlds.simulation.products["P001"], self.products["P001"])
        self.assertEqual(worlds.simulation.products["P003"], self.products["P003"])
        for ids in [(), ("P001", "P099")]:
            with self.assertRaises(ValueError):
                worlds.change_prices(Decimal(10), product_ids=ids)
            self.assertEqual(worlds.simulation.products["P002"].selling_price, Decimal(1725))
        with self.assertRaises(ValueError):
            worlds.change_prices(Decimal(10), "Electronics", product_ids=("P002",))

    def test_category_typo_also_needs_confirmation(self):
        result = self.analyze("Increase Electonics prices by 15% for 30 days.")
        self.assertEqual(result.status, "clarification_required")
        self.assertIn("Electronics category", result.message)
        self.assertEqual(self.analyze(result.corrected_request).target_category, "Electronics")

    def test_mixed_or_unknown_targets_do_not_change_any_prices(self):
        for phrase, proposed in [
            ("Keyboard and Laptop", ["Keyboard", "Laptop"]),
            ("Keyboard and P099", ["Keyboard"]),
            ("Keyboard and Electronics", ["Keyboard"]),
            ("all products except Headphones", []),
            ("Keyboard", ["Headphones"]),
        ]:
            with self.subTest(phrase=phrase):
                result = self.analyze(f"Raise {phrase} by 15% for 30 days.", target_products=proposed)
                self.assertEqual(result.status, "clarification_required")

    def test_product_ids_come_from_catalog(self):
        result = self.analyze("Raise electronic product prices by 15% for 30 days.")
        self.assertIsInstance(result, PriceDecision)
        self.assertEqual(result.affected_products, ("P002",))
        self.assertEqual(result.signed_percent, Decimal("15"))
        self.queries.get_products_by_category.assert_called_once_with(None, "Electronics")
        with self.assertRaises(ValidationError):
            DecisionDraft(**self.proposal, affected_products=["invented"])

    def test_storewide_decrease(self):
        result = self.analyze("Reduce all product prices by 2.5 percent for 90 days.",
                              operation="decrease", target_category="all_products",
                              percentage=2.5, simulation_days=90)
        self.assertEqual(result.signed_percent, Decimal("-2.5"))
        self.queries.get_products_by_category.assert_called_once_with(None, None)

    def test_explicit_storewide_scope_can_have_null_category(self):
        result = self.analyze("Reduce all product prices by 5% for 90 days.",
                              operation="decrease", target_category=None,
                              percentage=5, simulation_days=90)
        self.assertEqual(result.target_category, "all_products")
        self.queries.get_products_by_category.assert_called_once_with(None, None)
        missing = self.analyze("Increase prices by 15% for 30 days.", target_category=None)
        self.assertEqual(missing.status, "clarification_required")

    def test_missing_numbers_cannot_be_invented(self):
        result = self.analyze("Increase electronics prices.")
        self.assertEqual(result.status, "clarification_required")
        self.assertIn("percentage", result.message)
        self.assertIn("days", result.message)
        self.queries.get_products_by_category.assert_not_called()

    def test_invalid_or_ambiguous_targets(self):
        for text, category in [
            ("all electronic products", "all_products"),
            ("toys", "Toys"),
            ("all toys", "all_products"),
            ("electronics and household products", "Electronics"),
            ("products", "Electronics"),
        ]:
            with self.subTest(text=text):
                result = self.analyze(f"Increase {text} by 15% for 30 days.", target_category=category)
                self.assertEqual(result.status, "clarification_required")
        self.queries.get_products_by_category.assert_not_called()

    def test_invalid_parameters_and_model_disagreement(self):
        for percent, days in [(0, 30), (100, 30), (5, 29), (5, 91)]:
            result = self.analyze(f"Cut electronics prices by {percent}% for {days} days.",
                                  operation="decrease", percentage=percent, simulation_days=days)
            self.assertEqual(result.status, "clarification_required")
        result = self.analyze("Raise electronics prices by 5% for 60 days.")
        self.assertEqual(result.status, "clarification_required")
        self.queries.get_products_by_category.assert_not_called()

    def test_unsupported_decision(self):
        result = self.analyze("Cut staff salaries by 15% for 30 days.", decision_type="unsupported")
        self.assertEqual(result.status, "unsupported")
        self.queries.get_products_by_category.assert_not_called()
