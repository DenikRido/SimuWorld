"""Validate the complete SmartRetail CSV snapshot before opening PostgreSQL."""

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd


# Ordered by foreign-key dependencies. Each key starts at the first column.
TABLES = {
    "organizations": (1, "organization_id organization_name industry monthly_operating_cost number_of_stores business_objective"),
    "stores": (3, "store_id organization_id store_name location monthly_rent customer_capacity"),
    "suppliers": (5, "supplier_id supplier_name delivery_time_days reliability_score minimum_order_quantity maximum_supply_capacity"),
    "products": (20, "product_id product_name category selling_price purchase_cost supplier_id demand_weight"),
    "competitors": (3, "competitor_id competitor_name market_share pricing_strategy promotion_frequency"),
    "competitor_prices": (60, "competitor_id product_id selling_price"),
    "customers": (1000, "customer_id customer_name store_id age monthly_income price_sensitivity brand_loyalty preferred_category average_monthly_spending"),
    "employees": (50, "employee_id employee_name store_id department designation monthly_salary working_hours_per_week productivity_score satisfaction_score"),
    "inventory": (60, "store_id product_id stock_quantity reorder_level maximum_capacity on_order_quantity expected_delivery"),
    "sales": (50000, "transaction_id date store_id customer_id product_id quantity unit_price discount_percent total_amount"),
}

INTEGERS = set("""
    number_of_stores customer_capacity delivery_time_days minimum_order_quantity
    maximum_supply_capacity demand_weight age working_hours_per_week stock_quantity
    reorder_level maximum_capacity on_order_quantity quantity
""".split())
SCORES = {"reliability_score", "market_share", "productivity_score", "satisfaction_score"}
DECIMALS = SCORES | set("""
    monthly_operating_cost monthly_rent selling_price purchase_cost monthly_income
    average_monthly_spending monthly_salary unit_price discount_percent total_amount
""".split())
POSITIVE = set("""
    number_of_stores customer_capacity delivery_time_days minimum_order_quantity
    maximum_supply_capacity demand_weight age working_hours_per_week maximum_capacity
    quantity selling_price purchase_cost monthly_salary unit_price
""".split())


def filename(table):
    return "organization.csv" if table == "organizations" else f"{table}.csv"


def reject(table, invalid, reason):
    if invalid.any():
        rows = ", ".join(str(i + 2) for i in invalid[invalid].index[:5])
        raise ValueError(f"{filename(table)}: {reason} ({invalid.sum()} rows, first at {rows})")


def read_table(directory: Path, table: str):
    count, fields = TABLES[table]
    path = directory / filename(table)
    data = pd.read_csv(path, dtype=str, keep_default_na=False, skip_blank_lines=False)
    if list(data.columns) != fields.split() or not isinstance(data.index, pd.RangeIndex):
        raise ValueError(f"{path.name}: expected columns {fields}")
    if len(data) != count:
        raise ValueError(f"{path.name}: expected {count} rows, found {len(data)}")
    key_size = 2 if table in ("inventory", "competitor_prices") else 1
    reject(table, data.duplicated(list(data.columns[:key_size])), "duplicate key")
    for field in data:
        values = data[field]
        if field != "expected_delivery":
            reject(table, values.str.strip().eq(""), f"missing {field}")
        if field in INTEGERS:
            reject(table, ~values.str.fullmatch(r"[0-9]{1,10}"), f"invalid integer {field}")
            data[field] = values.astype("int64")
            reject(table, data[field] > 2147483647, f"{field} exceeds integer range")
        elif field in DECIMALS:
            pattern = r"[0-9]{1,12}(\.[0-9]{1,2})?"
            reject(table, ~values.str.fullmatch(pattern), f"invalid nonnegative decimal {field}")
            data[field] = values.map(Decimal)
        elif field in ("date", "expected_delivery"):
            dates = pd.to_datetime(values, format="%Y-%m-%d", errors="coerce")
            reject(table, dates.isna() & values.ne(""), f"invalid {field}")
            data[field] = values.replace("", None)
        if field in POSITIVE:
            reject(table, data[field] <= 0, f"{field} must be positive")
        if field in SCORES:
            reject(table, data[field] > 1, f"{field} must be between 0 and 1")
    return data


def load_validated(directory: Path):
    tables = {name: read_table(directory, name) for name in TABLES}
    for parent in ("organizations", "stores", "suppliers", "products", "competitors", "customers"):
        key = tables[parent].columns[0]
        for name, frame in tables.items():
            if key in frame and name != parent:
                reject(name, ~frame[key].isin(tables[parent][key]), f"unknown {key}")

    org = tables["organizations"]
    reject("organizations", org.number_of_stores != len(tables["stores"]), "store count mismatch")
    suppliers = tables["suppliers"]
    reject("suppliers", suppliers.minimum_order_quantity > suppliers.maximum_supply_capacity,
           "minimum order exceeds capacity")
    products = tables["products"]
    reject("products", products.selling_price <= products.purchase_cost, "price must exceed cost")
    customers = tables["customers"]
    reject("customers", customers.age > 120, "invalid age")
    reject("customers", ~customers.preferred_category.isin(products.category), "unknown category")
    for field in ("price_sensitivity", "brand_loyalty"):
        reject("customers", ~customers[field].isin(["Low", "Medium", "High"]), f"invalid {field}")
    reject("employees", tables["employees"].working_hours_per_week > 168, "invalid working hours")

    inventory = tables["inventory"]
    reject("inventory", inventory.reorder_level > inventory.maximum_capacity, "invalid reorder level")
    reject("inventory", inventory.stock_quantity + inventory.on_order_quantity > inventory.maximum_capacity,
           "stock plus orders exceeds capacity")
    reject("inventory", inventory.on_order_quantity.gt(0) != inventory.expected_delivery.notna(),
           "delivery date must correspond to an outstanding order")

    sales = tables["sales"]
    store_by_customer = customers.set_index("customer_id").store_id
    reject("sales", sales.customer_id.map(store_by_customer) != sales.store_id, "wrong customer store")
    reject("sales", sales.discount_percent > 100, "discount exceeds 100%")
    prices = products.set_index("product_id").selling_price
    reject("sales", sales.product_id.map(prices) != sales.unit_price, "unit price differs from catalog")
    amounts = sales.unit_price * sales.quantity * (100 - sales.discount_percent) / 100
    expected = amounts.map(lambda value: value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    reject("sales", sales.total_amount != expected, "incorrect transaction total")
    return tables
