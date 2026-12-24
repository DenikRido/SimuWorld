"""The LLM can request these read-only views of the current business snapshot."""

from langchain.tools import tool
from psycopg import Connection

from ..database import queries
from ..simulation.state import BusinessState


def decision_tools(conn: Connection, state: BusinessState):
    @tool
    def get_product_categories() -> list[str]:
        """List the exact category names in SmartRetail's catalog."""
        return queries.get_product_categories(conn)

    @tool
    def get_product_catalog() -> dict[str, str]:
        """List product IDs and full names to check one or more specific products or typos."""
        return {key: item.product_name for key, item in state.products.items()}

    @tool
    def get_products_by_category(category: str) -> list[dict]:
        """Look up IDs and names in one category. Use 'all_products' for the whole catalog."""
        target = None if category == "all_products" else category
        return [
            {"id": row["product_id"], "name": row["product_name"]}
            for row in queries.get_products_by_category(conn, target)
        ]

    @tool
    def get_product_prices() -> dict[str, str]:
        """Look up the current selling price in INR for every product ID."""
        return {key: str(product.selling_price) for key, product in state.products.items()}

    @tool
    def get_inventory_levels() -> dict[str, int]:
        """Get the total units on hand per product ID across all stores."""
        stock = dict.fromkeys(state.products, 0)
        for item in state.inventory:
            stock[item.product_id] += item.stock_quantity
        return stock

    @tool
    def get_business_metrics() -> dict:
        """Get the most recent historical annual financial metrics in INR."""
        return state.annual.financials.model_dump(mode="json")

    return [
        get_product_categories, get_product_catalog, get_products_by_category, get_product_prices,
        get_inventory_levels, get_business_metrics,
    ]
