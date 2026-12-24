"""Validated day-zero state for one retail business."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, PositiveInt, model_validator

from ..schemas.customer import CustomerProjection
from .metrics import Financials, inventory_balance


Amount = Annotated[Decimal, Field(ge=0, decimal_places=2)]
Price = Annotated[Decimal, Field(gt=0, decimal_places=2)]
Score = Annotated[Decimal, Field(ge=0, le=1)]


class StateModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)


class Organization(StateModel):
    organization_id: str
    organization_name: str
    industry: str
    business_objective: str
    monthly_operating_cost: Amount
    number_of_stores: PositiveInt


class Store(StateModel):
    store_id: str
    store_name: str
    location: str
    monthly_rent: Amount
    customer_capacity: PositiveInt


class Product(StateModel):
    product_id: str
    product_name: str
    category: str
    supplier_id: str
    selling_price: Price
    purchase_cost: Price
    units_sold: NonNegativeInt


class SalesGroup(StateModel):
    product_id: str
    quantity: PositiveInt
    discount_percent: Annotated[Decimal, Field(ge=0, le=100)]
    transactions: PositiveInt


class CustomerSegment(StateModel):
    price_sensitivity: Literal["Low", "Medium", "High"]
    customers: PositiveInt
    active: NonNegativeInt
    units_sold: NonNegativeInt
    spending: Amount


class Department(StateModel):
    department: str
    employees: PositiveInt
    monthly_payroll: Amount
    weekly_hours: PositiveInt
    productivity: Score
    satisfaction: Score


class InventoryItem(StateModel):
    store_id: str
    product_id: str
    stock_quantity: NonNegativeInt
    reorder_level: NonNegativeInt
    maximum_capacity: PositiveInt
    on_order_quantity: NonNegativeInt
    expected_delivery: date | None

    @model_validator(mode="after")
    def check_stock(self):
        inventory_balance(self.stock_quantity, self.on_order_quantity, 0, self.maximum_capacity)
        if self.reorder_level > self.maximum_capacity:
            raise ValueError("Reorder level exceeds capacity.")
        if bool(self.on_order_quantity) != (self.expected_delivery is not None):
            raise ValueError("Delivery date must match an outstanding order.")
        return self


class Supplier(StateModel):
    supplier_id: str
    supplier_name: str
    delivery_time_days: PositiveInt
    reliability_score: Score
    minimum_order_quantity: PositiveInt
    maximum_supply_capacity: PositiveInt


class Competitor(StateModel):
    competitor_id: str
    competitor_name: str
    market_share: Score
    pricing_strategy: str
    promotion_frequency: str
    prices: dict[str, Price]


class Period(StateModel):
    start: date
    end: date
    transactions: PositiveInt
    units_sold: PositiveInt
    mean_daily_units: float
    daily_units_stddev: float
    financials: Financials


class BusinessState(StateModel):
    simulation_day: NonNegativeInt = 0
    customer_projection: CustomerProjection | None = None
    organization: Organization
    stores: list[Store]
    products: dict[str, Product]
    customer_segments: list[CustomerSegment]
    departments: list[Department]
    inventory: list[InventoryItem]
    suppliers: list[Supplier]
    competitors: list[Competitor]
    sales_mix: list[SalesGroup]
    annual: Period
    months: list[Period]

    @model_validator(mode="after")
    def check_snapshot(self):
        if len(self.stores) != self.organization.number_of_stores:
            raise ValueError("Store count differs from the organization record.")
        if not all((self.products, self.customer_segments, self.departments,
                    self.suppliers, self.competitors, self.sales_mix)):
            raise ValueError("The SmartRetail snapshot is incomplete.")
        if len(self.inventory) != len(self.products) * len(self.stores):
            raise ValueError("Expected inventory for each store and product.")
        if any(c.prices.keys() != self.products.keys() for c in self.competitors):
            raise ValueError("Missing competitor prices.")
        if sum(p.units_sold for p in self.products.values()) != self.annual.units_sold:
            raise ValueError("Product volumes differ from annual sales.")
        if sum(s.spending for s in self.customer_segments) != self.annual.financials.revenue:
            raise ValueError("Customer spending differs from annual revenue.")
        return self
