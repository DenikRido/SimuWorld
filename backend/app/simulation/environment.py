"""Independent day-zero environments and a fixed-volume pricing comparison."""

from dataclasses import dataclass
from decimal import Decimal

from .metrics import Financials, money, sale_revenue
from .state import BusinessState


@dataclass(frozen=True)
class Environments:
    baseline: BusinessState
    simulation: BusinessState

    @classmethod
    def from_state(cls, original: BusinessState):
        return cls(original.model_copy(deep=True), original.model_copy(deep=True))

    def change_prices(
        self, percent: Decimal, category: str | None = None, *, product_ids: tuple[str, ...] | None = None,
    ) -> None:
        """Set prices relative to baseline, so editing a scenario never compounds changes."""
        if not percent.is_finite() or percent <= -100:
            raise ValueError("Price change must be a finite percentage greater than -100.")
        if product_ids is not None and category is not None:
            raise ValueError("Choose a category or specific products.")
        products = {key: item.model_copy() for key, item in self.baseline.products.items()}
        if product_ids is None:
            product_ids = tuple(
                key for key, item in products.items()
                if category is None or item.category.casefold() == category.strip().casefold()
            )
        if not product_ids or not set(product_ids).issubset(products):
            raise ValueError("The price change requires a nonempty selection of known products.")
        for key in set(product_ids):
            item = products[key]
            item.selling_price = money(item.selling_price * (100 + percent) / 100)
        self.simulation.products = products


def replay_sales(state: BusinessState) -> Financials:
    """Price the original basket with the state's catalog, holding sales volume fixed."""
    revenue = Decimal(0)
    cogs = Decimal(0)
    for group in state.sales_mix:
        product = state.products[group.product_id]
        receipt = sale_revenue(product.selling_price, group.quantity, group.discount_percent)
        revenue += receipt * group.transactions
        cogs += product.purchase_cost * group.quantity * group.transactions
    return Financials(
        revenue=revenue,
        cogs=cogs,
        operating_expenses=state.annual.financials.operating_expenses,
    )
