"""Generate one year of linked, synthetic SmartRetail data in INR."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker


DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / "datasets"
DATES = pd.date_range("2025-01-01", "2025-12-31")
TRANSACTIONS = 50_000


def identifiers(prefix, count):
    return [f"{prefix}{i:03d}" for i in range(1, count + 1)]


def business_tables(rng):
    organization = pd.DataFrame([{
        "organization_id": "ORG001", "organization_name": "SmartRetail",
        "industry": "Retail", "monthly_operating_cost": 500000,
        "number_of_stores": 3, "business_objective": "Profit maximization",
    }])
    stores = pd.DataFrame({
        "store_id": identifiers("ST", 3),
        "organization_id": "ORG001",
        "store_name": ["SmartRetail Central", "SmartRetail East", "SmartRetail North"],
        "location": ["Coimbatore", "Chennai", "Madurai"],
        "monthly_rent": [50000, 85000, 45000],
        "customer_capacity": [200, 260, 180],
    })
    suppliers = pd.DataFrame([
        ("S001", "Circuit Grove", 5, .92, 10, 1200),
        ("S002", "Harvest Lane", 2, .96, 20, 3000),
        ("S003", "Everyday Home", 4, .90, 15, 2000),
        ("S004", "Petal Care", 3, .94, 10, 1600),
        ("S005", "Paper Orchard", 6, .86, 10, 1200),
    ], columns=["supplier_id", "supplier_name", "delivery_time_days",
                "reliability_score", "minimum_order_quantity", "maximum_supply_capacity"])

    products = pd.DataFrame([
        ("Wireless Mouse", "Electronics", 800, 500, "S001", 1),
        ("Keyboard", "Electronics", 1500, 940, "S001", 1),
        ("Headphones", "Electronics", 2000, 1200, "S001", 1),
        ("Bluetooth Speaker", "Electronics", 3500, 2050, "S001", 1),
        ("Rice 10 kg", "Groceries", 950, 680, "S002", 12),
        ("Coffee 500 g", "Groceries", 720, 450, "S002", 10),
        ("Cooking Oil 5 L", "Groceries", 950, 740, "S002", 13),
        ("Almonds 1 kg", "Groceries", 1250, 860, "S002", 6),
        ("Laundry Powder 5 kg", "Household", 1150, 710, "S003", 9),
        ("Dishwash Gel 2 L", "Household", 520, 295, "S003", 8),
        ("Floor Cleaner 3 L", "Household", 650, 380, "S003", 6),
        ("Cotton Bath Towel Set", "Household", 1590, 800, "S003", 3),
        ("Shampoo 1 L", "Personal Care", 990, 540, "S004", 7),
        ("Soap 8 Pack", "Personal Care", 420, 235, "S004", 9),
        ("Skin Care Kit", "Personal Care", 1650, 780, "S004", 5),
        ("Sunscreen 150 ml", "Personal Care", 990, 530, "S004", 4),
        ("Notebook 6 Pack", "Stationery", 480, 255, "S005", 5),
        ("Artist Pencil Set", "Stationery", 890, 470, "S005", 3),
        ("A4 Paper 5 Reams", "Stationery", 1750, 1190, "S005", 2),
        ("Hardcover Sketchbook", "Stationery", 620, 325, "S005", 2),
    ], columns=["product_name", "category", "selling_price", "purchase_cost",
                "supplier_id", "demand_weight"])
    products.insert(0, "product_id", identifiers("P", len(products)))

    competitors = pd.DataFrame([
        ("CP001", "Value Basket", .20, "Low cost", "Weekly"),
        ("CP002", "Town Market", .16, "Competitive", "Monthly"),
        ("CP003", "Select Aisle", .09, "Premium", "Quarterly"),
    ], columns=["competitor_id", "competitor_name", "market_share",
                "pricing_strategy", "promotion_frequency"])
    competitor_prices = competitors[["competitor_id"]].merge(
        products[["product_id", "selling_price"]], how="cross"
    )
    multiplier = competitor_prices.competitor_id.map({"CP001": .94, "CP002": 1, "CP003": 1.09})
    competitor_prices["selling_price"] = (
        competitor_prices.selling_price * multiplier * rng.uniform(.97, 1.03, len(multiplier))
    ).round().astype(int)
    return {
        "organization": organization, "stores": stores, "suppliers": suppliers,
        "products": products, "competitors": competitors, "competitor_prices": competitor_prices,
    }


def customer_profiles(rng, fake, stores, products):
    size = 1000
    income = rng.lognormal(np.log(40000), .55, size).clip(12000, 200000).round(-2).astype(int)
    sensitivity = rng.normal(0, .8, size) - np.log(income / 40000)
    return pd.DataFrame({
        "customer_id": identifiers("C", size),
        "customer_name": [fake.name() for _ in range(size)],
        "store_id": rng.choice(stores.store_id, size, p=[.34, .39, .27]),
        "age": rng.integers(18, 76, size),
        "monthly_income": income,
        "price_sensitivity": np.select(
            [sensitivity > .35, sensitivity < -.5], ["High", "Low"], default="Medium"
        ),
        "brand_loyalty": rng.choice(["Low", "Medium", "High"], size, p=[.3, .45, .25]),
        "preferred_category": rng.choice(products.category.unique(), size),
    })


def employee_profiles(rng, fake, stores):
    departments = [
        ("Sales", "Sales Executive", 20, 25000),
        ("Inventory", "Stock Associate", 10, 22000),
        ("Customer Support", "Support Associate", 8, 26000),
        ("Administration", "Administrator", 6, 34000),
        ("Management", "Store Manager", 6, 55000),
    ]
    staff = []
    for department, role, count, salary in departments:
        for i in range(count):
            satisfaction = np.clip(rng.normal(.78, .12), .3, 1)
            productivity = np.clip(.48 + .44 * satisfaction + rng.normal(0, .07), .4, 1)
            staff.append({
                "employee_id": f"E{len(staff) + 1:03d}", "employee_name": fake.name(),
                "store_id": stores.store_id.iloc[i % len(stores)],
                "department": department, "designation": role,
                "monthly_salary": int(round(salary * rng.uniform(.85, 1.15), -2)),
                "working_hours_per_week": rng.choice([40, 42, 45, 48]),
                "productivity_score": round(productivity, 2),
                "satisfaction_score": round(satisfaction, 2),
            })
    return pd.DataFrame(staff)


def purchase_weights(customers, products):
    """Relative purchase frequency for each customer and product pair."""
    loyalty = customers.brand_loyalty.map({"Low": .55, "Medium": 1, "High": 1.7})
    preferred = customers.preferred_category.to_numpy()[:, None] == products.category.to_numpy()
    premium = products.selling_price.to_numpy() >= 1200
    income_factor = customers.monthly_income.to_numpy()[:, None] / 40000
    choices = products.demand_weight.to_numpy() * np.where(preferred, 2.5, 1)
    choices *= np.where(premium, income_factor, 1)
    frequency = loyalty.to_numpy()[:, None] * np.sqrt(income_factor)
    return frequency * choices / choices.sum(axis=1, keepdims=True)


def generate_history(rng, stores, products, suppliers, customers):
    # Synthetic festival windows for Pongal, Diwali and year-end shopping.
    festive = (
        ((DATES.month == 1) & (DATES.day <= 16))
        | ((DATES.month == 10) & (DATES.day >= 10) & (DATES.day <= 22))
        | ((DATES.month == 12) & (DATES.day >= 20))
    )
    traffic = np.where(festive, 1.65, 1) * np.where(DATES.weekday >= 5, 1.25, 1)
    branch_share = customers.store_id.value_counts().reindex(stores.store_id).to_numpy()
    weights = np.outer(branch_share, traffic)
    counts = rng.multinomial(TRANSACTIONS, weights.ravel() / weights.sum()).reshape(weights.shape)

    product_ids = products.product_id.to_numpy()
    prices = products.selling_price.to_numpy()
    single_unit = (products.category.to_numpy() == "Electronics") | (prices >= 1500)
    terms = suppliers.set_index("supplier_id").loc[products.supplier_id]
    lead_days = terms.delivery_time_days.to_numpy()
    minimum = terms.minimum_order_quantity.to_numpy()
    reliability = terms.reliability_score.to_numpy()
    sales = []
    inventory = []
    for store_id, daily_counts in zip(stores.store_id, counts):
        local = customers[customers.store_id == store_id]
        customer_ids = local.customer_id.to_numpy()
        base = purchase_weights(local, products)
        response = local.price_sensitivity.map({"Low": .5, "Medium": 3, "High": 10})
        response = response.to_numpy()[:, None]

        # Durable and high-ticket goods sell singly. Other orders average 1.8 units.
        expected_units = np.where(single_unit, 1, 1.8)
        daily_units = base.sum(axis=0) / base.sum() * daily_counts.mean() * expected_units
        reorder = np.ceil(daily_units * (lead_days + 2)).astype(int)
        capacity = reorder + np.maximum(minimum, np.ceil(10 * daily_units).astype(int))
        stock = capacity.copy()
        due = np.full(len(products), -1)
        pending = np.zeros(len(products), dtype=int)

        for day, (date, count) in enumerate(zip(DATES, daily_counts)):
            arrived = due == day
            stock[arrived] += pending[arrived]
            pending[arrived] = 0
            due[arrived] = -1

            # A promotion has the same price for everyone at this store that day.
            promo = rng.random(len(products)) < (.35 if festive[day] else .12)
            discounts = promo * rng.choice([5, 10, 15], len(products))
            demand = base * (1 + response * discounts / 100)
            demand[:, stock == 0] = 0
            choices = rng.choice(demand.size, size=count, p=demand.ravel() / demand.sum())
            quantities = rng.choice([1, 2, 3], size=count, p=[.4, .4, .2])
            for choice, units in zip(choices, quantities):
                customer, product = divmod(choice, len(products))
                if stock[product] == 0:
                    # A product sold out earlier today. Select an available substitute.
                    alternatives = demand[customer] * (stock > 0)
                    product = rng.choice(len(products), p=alternatives / alternatives.sum())
                quantity = 1 if single_unit[product] else min(units, stock[product])
                stock[product] -= quantity
                discount = discounts[product]
                amount_paise = quantity * prices[product] * (100 - discount)
                sales.append((
                    f"T{len(sales) + 1:05d}", date, store_id, customer_ids[customer],
                    product_ids[product], quantity, prices[product], discount, amount_paise,
                ))

            order = (stock <= reorder) & (pending == 0)
            delayed = rng.random(len(products)) > reliability
            delay = delayed * rng.integers(1, 5, len(products))
            due[order] = (day + lead_days + delay)[order]
            pending[order] = capacity[order] - stock[order]

        for i, product_id in enumerate(product_ids):
            delivery = DATES[0] + pd.Timedelta(days=int(due[i])) if pending[i] else None
            inventory.append({
                "store_id": store_id, "product_id": product_id, "stock_quantity": stock[i],
                "reorder_level": reorder[i], "maximum_capacity": capacity[i],
                "on_order_quantity": pending[i], "expected_delivery": delivery,
            })

    sales = pd.DataFrame(sales, columns=[
        "transaction_id", "date", "store_id", "customer_id", "product_id",
        "quantity", "unit_price", "discount_percent", "amount_paise",
    ])
    spending = sales.groupby("customer_id").amount_paise.sum()
    customers["average_monthly_spending"] = customers.customer_id.map(spending).fillna(0) / 1200
    sales["total_amount"] = sales.pop("amount_paise") / 100
    return sales.sort_values("date", kind="stable"), pd.DataFrame(inventory)


def generate(seed):
    rng = np.random.default_rng(seed)
    fake = Faker("en_IN")
    fake.seed_instance(seed)
    tables = business_tables(rng)
    stores, products = tables["stores"], tables["products"]
    customers = customer_profiles(rng, fake, stores, products)
    tables["customers"] = customers
    tables["employees"] = employee_profiles(rng, fake, stores)
    tables["sales"], tables["inventory"] = generate_history(
        rng, stores, products, tables["suppliers"], customers
    )
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    tables = generate(args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        path = args.output_dir / f"{name}.csv"
        table.to_csv(path, index=False, float_format="%.2f", lineterminator="\n")
        print(f"{path.name}: {len(table):,} rows")


if __name__ == "__main__":
    main()
