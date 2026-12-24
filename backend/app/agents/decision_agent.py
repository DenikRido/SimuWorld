"""Validate the local model's proposed parameters against the request and catalog."""

import re
from decimal import Decimal

from ..database import queries
from ..schemas.decision import ALL_PRODUCTS, DecisionDraft, DecisionFeedback, PriceDecision
from ..simulation.state import Product
from .catalog import selected_products, spelling_question


def clarify(question: str) -> DecisionFeedback:
    return DecisionFeedback(status="clarification_required", message=question)


def mentioned_categories(request: str, categories: list[str]) -> list[str]:
    aliases = {"Electronics": r"electronics?", "Groceries": r"grocer(?:y|ies)"}
    return [
        name for name in categories
        if re.search(r"\b" + aliases.get(name, re.escape(name)) + r"\b", request, re.I)
    ]


def validate_decision(
    conn, request: str, draft: DecisionDraft, products: dict[str, Product],
) -> PriceDecision | DecisionFeedback:
    if draft.decision_type == "unsupported":
        return DecisionFeedback(
            status="unsupported",
            message="SimuWorld currently supports percentage changes to product selling prices only.",
        )
    categories = queries.get_product_categories(conn)
    correction = spelling_question(request, products, categories)
    if correction:
        return correction
    if draft.decision_type == "ambiguous":
        return clarify("Please give one price change for named products, one category or all products.")

    # Require explicit numeric evidence. Even a well-formed model response can fill in defaults.
    percentages = re.findall(r"(?<![\w.+-])(\d+(?:\.\d+)?)\s*(?:%|percent\b)", request, re.I)
    days = re.findall(r"(?<![\w.+-])(\d+)[ -]*days?\b", request, re.I)
    questions = []
    if not draft.operation:
        questions.append("Should prices increase or decrease?")
    if len(percentages) != 1 or draft.percentage is None:
        questions.append("By what percentage (for example, 10%)?")
    elif Decimal(percentages[0]) != Decimal(str(draft.percentage)) or draft.percentage <= 0:
        questions.append("Please specify one positive percentage.")
    elif draft.operation == "decrease" and draft.percentage >= 100:
        questions.append("What decrease below 100% should I apply?")
    if (len(days) != 1 or draft.simulation_days is None
            or int(days[0]) != draft.simulation_days or not 30 <= draft.simulation_days <= 90):
        questions.append("How long should the simulation run (30 to 90 days)?")

    selected = selected_products(request, draft.target_products, products)
    if isinstance(selected, DecisionFeedback):
        return selected
    target = (draft.target_category or "").strip().casefold()
    category = next((c for c in categories if c.casefold() == target), None)
    mentioned = mentioned_categories(request, categories)
    storewide = re.search(
        r"\b((all|every) (product|item|price)s?|store-?wide|entire (store|catalog)|across the board)\b",
        request, re.I,
    )
    if re.search(r"\b(except|excluding|but not|other than)\b", request, re.I):
        return clarify("Please list only the products to include in this change.")
    if selected:
        if mentioned or storewide:
            return clarify("Please list only the products to change, or choose one entire category.")
    elif storewide:
        # A storewide request has no single category. Qwen may leave that field null.
        if mentioned or target not in {"", "all", "all products", ALL_PRODUCTS}:
            questions.append("Should this apply to all products or one category?")
    elif not category or mentioned != [category]:
        questions.append(f"Which product names, IDs, category ({', '.join(categories)}) or all products?")
    if questions:
        return clarify(" ".join(questions))

    if not selected:
        rows = queries.get_products_by_category(conn, category)
        selected = tuple(row["product_id"] for row in rows)
        if not selected:
            return clarify("The selected category has no products. Which category should I use?")
        category = category or ALL_PRODUCTS
    else:
        category = None
    return PriceDecision(
        operation=draft.operation,
        percentage=Decimal(percentages[0]),
        simulation_days=draft.simulation_days,
        target_category=category,
        affected_products=selected,
    )
