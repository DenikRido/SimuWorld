"""Build historical financial periods for SmartRetail's complete calendar year."""

from calendar import isleap
from datetime import date
from decimal import Decimal
from itertools import groupby

import numpy as np

from .metrics import Financials
from .state import Department, Organization, Period, Store


def get_operating_expenses(
    organization: Organization, stores: list[Store], departments: list[Department]
) -> Decimal:
    """Monthly overhead, rent and payroll are independent cost components."""
    rent = sum(store.monthly_rent for store in stores)
    payroll = sum(department.monthly_payroll for department in departments)
    return organization.monthly_operating_cost + rent + payroll


def get_total_revenue(daily_sales: list[dict]) -> Decimal:
    return sum((row["revenue"] for row in daily_sales), Decimal(0))


def summarize_period(days: list[dict], expenses: Decimal) -> Period:
    volumes = np.array([row["units"] for row in days], dtype=np.int64)
    return Period(
        start=days[0]["date"],
        end=days[-1]["date"],
        transactions=sum(row["transactions"] for row in days),
        units_sold=int(volumes.sum()),
        mean_daily_units=float(volumes.mean()),
        daily_units_stddev=float(volumes.std()),
        financials=Financials(
            revenue=get_total_revenue(days),
            cogs=sum(row["cogs"] for row in days),
            operating_expenses=expenses,
        ),
    )


def build_baseline(daily_sales: list[dict], monthly_expenses: Decimal) -> tuple[Period, list[Period]]:
    if not daily_sales:
        raise ValueError("No sales found. Complete the Step 3 import first.")
    year = daily_sales[0]["date"].year
    # Step 2 generates sales on every date. Missing dates indicate incomplete history.
    if (daily_sales[0]["date"] != date(year, 1, 1)
            or daily_sales[-1]["date"] != date(year, 12, 31)
            or len(daily_sales) != 365 + int(isleap(year))):
        raise ValueError("Expected daily sales for one complete SmartRetail calendar year.")
    months = [
        summarize_period(list(days), monthly_expenses)
        for _, days in groupby(daily_sales, key=lambda row: row["date"].month)
    ]
    annual = summarize_period(daily_sales, monthly_expenses * len(months))
    return annual, months
