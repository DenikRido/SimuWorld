"""Read-only SQL for the single SmartRetail organization."""


def get_organization(conn):
    rows = conn.execute("""
        SELECT organization_id, organization_name, industry, business_objective,
               monthly_operating_cost, number_of_stores
        FROM public.organizations
    """).fetchall()
    if len(rows) != 1:
        raise ValueError("Expected exactly one organization in simuworld.")
    return rows[0]


def get_stores(conn, organization_id):
    return conn.execute("""
        SELECT store_id, store_name, location, monthly_rent, customer_capacity
        FROM public.stores WHERE organization_id = %s ORDER BY store_id
    """, (organization_id,)).fetchall()


def get_daily_sales(conn):
    # total_amount already includes each transaction's discount.
    return conn.execute("""
        SELECT s.date, count(*) AS transactions, sum(s.quantity) AS units,
               sum(s.total_amount) AS revenue, sum(s.quantity * p.purchase_cost) AS cogs
        FROM public.sales s JOIN public.products p USING (product_id)
        GROUP BY s.date ORDER BY s.date
    """).fetchall()


def get_product_demand(conn):
    return conn.execute("""
        SELECT p.product_id, p.product_name, p.category, p.supplier_id,
               p.selling_price, p.purchase_cost, coalesce(sum(s.quantity), 0) AS units_sold
        FROM public.products p LEFT JOIN public.sales s USING (product_id)
        GROUP BY p.product_id ORDER BY p.product_id
    """).fetchall()


def get_product_categories(conn):
    return [
        row["category"] for row in conn.execute(
            "SELECT DISTINCT category FROM public.products ORDER BY category"
        )
    ]


def get_products_by_category(conn, category: str | None):
    """None explicitly requests the complete catalog."""
    return conn.execute("""
        SELECT product_id, product_name, category, selling_price
        FROM public.products
        WHERE %s::text IS NULL OR lower(category) = lower(%s)
        ORDER BY product_id
    """, (category, category)).fetchall()


def get_sales_mix(conn):
    # Group identical transactions so repricing retains per-sale rounding.
    return conn.execute("""
        SELECT product_id, quantity, discount_percent, count(*) AS transactions
        FROM public.sales
        GROUP BY product_id, quantity, discount_percent
        ORDER BY product_id, quantity, discount_percent
    """).fetchall()


def get_customer_segments(conn):
    return conn.execute("""
        WITH purchases AS (
            SELECT customer_id, sum(quantity) AS units, sum(total_amount) AS spending
            FROM public.sales GROUP BY customer_id
        )
        SELECT c.price_sensitivity, count(*) AS customers, count(p.customer_id) AS active,
               coalesce(sum(p.units), 0)::bigint AS units_sold,
               coalesce(sum(p.spending), 0) AS spending
        FROM public.customers c LEFT JOIN purchases p USING (customer_id)
        GROUP BY c.price_sensitivity ORDER BY c.price_sensitivity
    """).fetchall()


def get_employee_productivity(conn):
    return conn.execute("""
        SELECT department, count(*) AS employees, sum(monthly_salary) AS monthly_payroll,
               sum(working_hours_per_week) AS weekly_hours,
               avg(productivity_score) AS productivity, avg(satisfaction_score) AS satisfaction
        FROM public.employees GROUP BY department ORDER BY department
    """).fetchall()


def get_inventory_levels(conn):
    return conn.execute("""
        SELECT store_id, product_id, stock_quantity, reorder_level, maximum_capacity,
               on_order_quantity, expected_delivery
        FROM public.inventory ORDER BY store_id, product_id
    """).fetchall()


def get_supplier_performance(conn):
    return conn.execute("""
        SELECT supplier_id, supplier_name, delivery_time_days, reliability_score,
               minimum_order_quantity, maximum_supply_capacity
        FROM public.suppliers ORDER BY supplier_id
    """).fetchall()


def get_competitor_prices(conn):
    return conn.execute("""
        SELECT c.competitor_id, c.competitor_name, c.market_share, c.pricing_strategy,
               c.promotion_frequency, p.product_id, p.selling_price
        FROM public.competitors c LEFT JOIN public.competitor_prices p USING (competitor_id)
        ORDER BY c.competitor_id, p.product_id
    """).fetchall()
