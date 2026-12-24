"""Only behavior is model-generated. The engine owns IDs, quantities and money."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CustomerAction(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    action: Literal["continue_purchasing", "reduce_purchases", "increase_purchases",
                    "switch_to_competitor", "switch_product", "delay_purchase", "stop_purchasing"]
    estimated_demand_change: float = Field(ge=-1, le=1)
    estimated_satisfaction_change: float = Field(ge=-1, le=1)
    alternative_product_id: str | None = None
    reason: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_behavior(self):
        change = self.estimated_demand_change
        if self.action == "continue_purchasing":
            valid = change == 0
        elif self.action == "increase_purchases":
            valid = change > 0
        elif self.action == "stop_purchasing":
            valid = change == -1
        else:
            valid = -1 <= change < 0
        if not valid:
            raise ValueError("Demand change conflicts with action.")
        if (self.action == "switch_product") != (self.alternative_product_id is not None):
            raise ValueError("Only switch_product requires an alternative ID.")
        return self


class CustomerProfile(BaseModel):
    segment: str
    population: int = Field(gt=0)
    monthly_income: Decimal
    monthly_spending: Decimal
    high_loyalty_share: float
    sensitive_share: float
    annual_units: dict[str, int]
    discount_rates: dict[str, Decimal]


class CustomerProjection(BaseModel):
    """Expected quantities can be fractional. Keep monetary precision until reporting."""

    units: dict[str, Decimal] = Field(default_factory=dict)
    diverted_units: dict[str, Decimal] = Field(default_factory=dict)
    revenue: Decimal = Decimal(0)
    gross_profit: Decimal = Decimal(0)
    satisfaction_change: float = 0

    @property
    def demand(self) -> Decimal:
        return sum(self.units.values(), Decimal(0))


class CustomerEvent(BaseModel):
    environment: Literal["baseline", "simulation"]
    segment: str
    start_day: int
    end_day: int
    tools: list[str]
    action: CustomerAction
    outcome: CustomerProjection
