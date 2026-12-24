"""Check the manager's actual words against the PostgreSQL catalog."""

import re
from difflib import SequenceMatcher

from ..schemas.decision import DecisionFeedback
from ..simulation.state import Product


def product_aliases(products: dict[str, Product]) -> dict[str, str]:
    aliases = {}
    for key, item in products.items():
        name = item.product_name.casefold()
        aliases[key.casefold()] = key
        aliases[name] = key
        if not any(char.isdigit() for char in name) and not name.endswith("s"):
            plural = name[:-5] + "mice" if name.endswith("mouse") else name + "s"
            aliases[plural] = key
    return aliases


def spelling_question(
    request: str, products: dict[str, Product], categories: list[str],
) -> DecisionFeedback | None:
    """Suggest a close spelling from the original text, even if Qwen silently fixed it."""
    words = list(re.finditer(r"\w+", request))
    labels = {item.product_name: key for key, item in products.items()}
    labels.update({category: None for category in categories})
    exact = set(product_aliases(products)) | {c.casefold() for c in categories}
    exact.update(("electronic", "grocery"))
    for i, first in enumerate(words):
        matches = []
        for label, key in labels.items():
            end = i + len(label.split())
            if end > len(words):
                continue
            last = words[end - 1]
            phrase = request[first.start():last.end()].casefold()
            if phrase in exact or len(phrase) < 4:
                continue
            score = SequenceMatcher(None, phrase, label.casefold()).ratio()
            if score >= 0.82:
                matches.append((score, label, key, last.end()))
        if matches:
            matches.sort(reverse=True)
            score, label, key, stop = matches[0]
            if len(matches) > 1 and score - matches[1][0] < 0.05:
                return DecisionFeedback(
                    status="clarification_required",
                    message="Several names are similar. Please specify the exact product ID or category.",
                )
            display = f"{label} ({key})" if key else f"the {label} category"
            return DecisionFeedback(
                status="clarification_required",
                message=f"Did you mean {display} instead of '{request[first.start():stop]}'?",
                corrected_request=request[:first.start()] + label + request[stop:],
            )
    return None


def selected_products(request: str, proposed: list[str], products: dict[str, Product]):
    """Return exact, deduplicated IDs or ask for a complete selection."""
    aliases = product_aliases(products)
    pattern = r"\b(?:" + "|".join(map(re.escape, sorted(aliases, key=len, reverse=True))) + r")\b"
    if not aliases:
        return ()
    matches = list(re.finditer(pattern, request.casefold()))
    selected = {aliases[match.group()] for match in matches}
    unknown = set(re.findall(r"\bp\d+\b", request.casefold())) - aliases.keys()
    for name in proposed:
        term = re.sub(r"\s+products?$", "", name.strip().casefold()).removeprefix("all ")
        if aliases.get(term) not in selected:
            unknown.add(name)
    if unknown:
        return DecisionFeedback(
            status="clarification_required",
            message=f"Please check these product names or IDs: {', '.join(sorted(unknown))}.",
        )
    return tuple(key for key in products if key in selected)
