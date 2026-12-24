"""Model proposals and the stricter decision contract used by the simulation."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_serializer, model_validator


Operation = Literal["increase", "decrease"]
ALL_PRODUCTS = "all_products"


class DecisionDraft(BaseModel):
    """Report the manager's intent. Leave missing details null."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    decision_type: Literal["price_change", "unsupported", "ambiguous"]
    operation: Operation | None = None
    target_category: str | None = Field(
        default=None, description="One catalog category, all_products for an explicit storewide request, or null."
    )
    target_products: list[str] = Field(
        default_factory=list, description="Individual names or IDs, copied from the request, including typos."
    )
    percentage: float | None = Field(default=None, description="Positive magnitude, e.g. 15 for 15%.")
    simulation_days: int | None = None


class PriceDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    status: Literal["validated"] = "validated"
    decision_type: Literal["price_change"] = "price_change"
    operation: Operation
    target_category: str | None = Field(min_length=1)
    percentage: Decimal = Field(gt=0)
    simulation_days: int = Field(ge=30, le=90)
    affected_products: tuple[str, ...] = Field(min_length=1)
    affected_stakeholders: tuple[str, ...] = ("customers", "employees", "suppliers", "competitors")

    @field_serializer("percentage", when_used="json")
    def numeric_percent(self, value: Decimal) -> float:
        return float(value)

    @model_validator(mode="after")
    def validate_reduction(self):
        if self.operation == "decrease" and self.percentage >= 100:
            raise ValueError("A decrease must leave a positive selling price.")
        return self

    @property
    def signed_percent(self) -> Decimal:
        return self.percentage if self.operation == "increase" else -self.percentage

    @computed_field
    @property
    def target_scope(self) -> str:
        if self.target_category is None:
            return "products"
        return "all_products" if self.target_category == ALL_PRODUCTS else "category"


class DecisionFeedback(BaseModel):
    status: Literal["clarification_required", "unsupported"]
    message: str
    corrected_request: str | None = Field(default=None, exclude=True)
