"""Deterministic, mutually exclusive groups derived from the business snapshot."""

from ..schemas.customer import CustomerProfile


OBJECTIVES = {
    "budget_constrained": "Keep purchases affordable within a tight household budget.",
    "price_sensitive": "Prioritize the best price and consider discounts and competitors.",
    "brand_loyal": "Value continuity with SmartRetail while considering affordability.",
    "premium": "Prioritize convenience and preferred products over small price differences.",
    "quality_focused": "Prioritize product fit and value. Quality data is unavailable.",
}


def get_customer_profiles(conn) -> list[CustomerProfile]:
    # Membership is assigned before joining sales so frequent shoppers cannot
    # skew population, income or loyalty averages.
    rows = conn.execute("""
        WITH ranked AS (
            SELECT *, ntile(5) OVER (ORDER BY monthly_income, customer_id) AS income_band
            FROM public.customers
        ), members AS (
            SELECT *, CASE
                WHEN income_band = 1 THEN 'budget_constrained'
                WHEN price_sensitivity = 'High' THEN 'price_sensitive'
                WHEN brand_loyalty = 'High' THEN 'brand_loyal'
                WHEN income_band = 5 AND price_sensitivity = 'Low' THEN 'premium'
                ELSE 'quality_focused'
            END AS segment FROM ranked
        ), profiles AS (
            SELECT segment, count(*) AS population,
                   round(avg(monthly_income), 2) AS monthly_income,
                   round(avg(average_monthly_spending), 2) AS monthly_spending,
                   avg((brand_loyalty = 'High')::int) AS high_loyalty_share,
                   avg((price_sensitivity = 'High')::int) AS sensitive_share
            FROM members GROUP BY segment
        ), purchases AS (
            SELECT segment, product_id, sum(quantity) AS units,
                   sum(discount_percent * quantity) / (100 * sum(quantity)) AS discount
            FROM members JOIN public.sales USING (customer_id)
            GROUP BY segment, product_id
        )
        SELECT profiles.*, product_id, units, discount
        FROM profiles LEFT JOIN purchases USING (segment)
        ORDER BY segment, product_id
    """).fetchall()
    profiles = {}
    for row in rows:
        key, units, discount = row.pop("product_id"), row.pop("units"), row.pop("discount")
        segment = row["segment"]
        if segment not in profiles:
            profiles[segment] = CustomerProfile(**row, annual_units={}, discount_rates={})
        if key:
            profiles[segment].annual_units[key] = units
            profiles[segment].discount_rates[key] = discount
    if profiles.keys() != OBJECTIVES.keys():
        raise ValueError("The snapshot must contain customers in all five behavioral groups.")
    return list(profiles.values())
