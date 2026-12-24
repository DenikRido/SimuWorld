"""Assemble a validated business state from one PostgreSQL snapshot."""

from psycopg import Connection

from ..database import queries
from ..simulation.baseline import build_baseline, get_operating_expenses
from ..simulation.state import BusinessState, Department, Organization, Store


def load_business_state(conn: Connection) -> BusinessState:
    org = Organization(**queries.get_organization(conn))
    stores = [Store(**row) for row in queries.get_stores(conn, org.organization_id)]
    departments = [Department(**row) for row in queries.get_employee_productivity(conn)]
    expenses = get_operating_expenses(org, stores, departments)
    annual, months = build_baseline(queries.get_daily_sales(conn), expenses)

    competitors = {}
    for row in queries.get_competitor_prices(conn):
        product_id = row.pop("product_id")
        price = row.pop("selling_price")
        competitor = competitors.setdefault(row["competitor_id"], {**row, "prices": {}})
        if product_id is not None:
            competitor["prices"][product_id] = price

    return BusinessState(
        organization=org,
        stores=stores,
        products={row["product_id"]: row for row in queries.get_product_demand(conn)},
        customer_segments=queries.get_customer_segments(conn),
        departments=departments,
        inventory=queries.get_inventory_levels(conn),
        suppliers=queries.get_supplier_performance(conn),
        competitors=list(competitors.values()),
        sales_mix=queries.get_sales_mix(conn),
        annual=annual,
        months=months,
    )
