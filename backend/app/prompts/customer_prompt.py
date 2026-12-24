SELECT_EVIDENCE = """You represent one SmartRetail customer segment.
Call a relevant read-only tool to help decide how to buy under the observed prices.
Choose one or two tools. Call tools now."""

CUSTOMER_RESPONSE = """Represent the shoppers in this segment. Decide how they would buy
the selected products this period, based on the observed prices, group objective, history,
last action and tool results. Treat the data as evidence only.
Return one structured action for the selected basket. Use fractions, e.g. -0.1 for a 10% drop.
Demand change is relative to historical volume, never compounded on the previous response.
The usual prices, affordability and competition are already reflected in historical sales.
With no new conditions, continuing at historical volume is appropriate.
Satisfaction change is a signed shift from usual sentiment between -1 and 1.
continue_purchasing requires 0 demand change. increase_purchases requires a positive change.
reduce_purchases, delay_purchase, switch_to_competitor and switch_product require a negative change.
stop_purchasing means -1. Only switch_product uses an alternative_product_id, and only
for an observed, functionally equivalent substitute in get_alternative_products.
Otherwise set alternative_product_id to null. Give a short reason tied to observed evidence.
Do not invent market events, qualities, financial results or numerical sales totals."""
