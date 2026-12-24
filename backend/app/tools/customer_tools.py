"""Read-only LangChain tools scoped to one segment and one environment."""

from langchain.tools import tool

from ..schemas.customer import CustomerEvent, CustomerProfile
from ..simulation.state import BusinessState


def alternatives(world: BusinessState, ids: tuple[str, ...]) -> dict[str, str]:
    # A basket-wide response cannot identify which item would be replaced.
    if len(ids) != 1:
        return {}
    source = world.products[ids[0]]
    return {
        key: item.product_name for key, item in world.products.items()
        if key != ids[0] and item.category == source.category
    }


def customer_tools(profile: CustomerProfile, world: BusinessState,
                   ids: tuple[str, ...], memory: list[CustomerEvent]):
    @tool
    def get_customer_segment() -> dict:
        """Get group size and fractions with high price sensitivity or loyalty."""
        return {"population": profile.population, "sensitive_share": round(profile.sensitive_share, 3),
                "high_loyalty_share": round(profile.high_loyalty_share, 3)}

    @tool
    def get_purchase_history() -> dict:
        """Get this group's historical annual units by selected product."""
        return {key: profile.annual_units.get(key, 0) for key in ids}

    @tool
    def get_customer_spending() -> dict:
        """Get monthly average income and spending per customer in INR."""
        return {"income": str(profile.monthly_income), "spending": str(profile.monthly_spending)}

    @tool
    def get_product_prices() -> dict:
        """Get current prices in this environment in INR."""
        return {key: str(world.products[key].selling_price) for key in ids}

    @tool
    def get_competitor_prices() -> dict:
        """Get competing prices in INR for each selected product."""
        return {key: [str(c.prices[key]) for c in world.competitors] for key in ids}

    @tool
    def get_alternative_products() -> dict:
        """List other items in the same category. Check functional fit before switching."""
        return {key: [name, str(world.products[key].selling_price)]
                for key, name in alternatives(world, ids).items()}

    @tool
    def get_discount_history() -> dict:
        """Get this segment's average discount fraction by selected product."""
        return {key: round(float(profile.discount_rates.get(key, 0)), 4) for key in ids}

    @tool
    def get_agent_memory() -> list:
        """Get this group's earlier actions, reasons and demand in this run."""
        return [
            {"day": event.end_day, "action": event.action.action, "reason": event.action.reason,
             "units": round(float(event.outcome.demand), 3)}
            for event in memory
        ]

    return [get_customer_segment, get_purchase_history, get_customer_spending,
            get_product_prices, get_competitor_prices, get_alternative_products,
            get_discount_history, get_agent_memory]
