"""Business arithmetic. Currency amounts are in rupees, rounded to paise."""

from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, ConfigDict, Field, computed_field


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sale_revenue(unit_price: Decimal, quantity: int, discount_percent: Decimal) -> Decimal:
    if unit_price < 0 or quantity < 0 or not 0 <= discount_percent <= 100:
        raise ValueError("Invalid price, quantity or discount.")
    return money(unit_price * quantity * (100 - discount_percent) / 100)


def inventory_balance(stock: int, received: int, sold: int, capacity: int) -> int:
    if min(stock, received, sold, capacity) < 0 or stock + received > capacity:
        raise ValueError("Invalid stock or delivery exceeds storage capacity.")
    if sold > stock + received:
        raise ValueError("Sales exceed available inventory.")
    return stock + received - sold


def employee_workload(required_hours: float, available_hours: float) -> float:
    """Return a ratio. Values above 1 indicate more work than available hours."""
    if available_hours <= 0 or required_hours < 0:
        raise ValueError("Available hours must be positive and required hours nonnegative.")
    return required_hours / available_hours


class Financials(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    revenue: Decimal = Field(ge=0)
    cogs: Decimal = Field(ge=0)
    operating_expenses: Decimal = Field(ge=0)

    @computed_field
    @property
    def gross_profit(self) -> Decimal:
        return self.revenue - self.cogs

    @computed_field
    @property
    def operating_profit(self) -> Decimal:
        return self.gross_profit - self.operating_expenses

    @computed_field
    @property
    def operating_margin_percent(self) -> Decimal | None:
        if not self.revenue:
            return None
        return money(100 * self.operating_profit / self.revenue)
