"""Translate proposed responses into demand and potential gross profit in INR."""

from decimal import Decimal

import numpy as np

from ..schemas.customer import CustomerAction, CustomerEvent, CustomerProfile, CustomerProjection
from .state import BusinessState


def project_action(world: BusinessState, profile: CustomerProfile, ids: tuple[str, ...],
                   action: CustomerAction, days: int) -> CustomerProjection:
    if days < 1:
        raise ValueError("A customer round must have a positive duration.")
    history_days = (world.annual.end - world.annual.start).days + 1
    outcome = CustomerProjection(satisfaction_change=action.estimated_satisfaction_change)

    def add_sales(key, units):
        product = world.products[key]
        price = product.selling_price * (1 - profile.discount_rates.get(key, 0))
        outcome.revenue += units * price
        outcome.gross_profit += units * (price - product.purchase_cost)

    for key in ids:
        normal = Decimal(profile.annual_units.get(key, 0) * days) / history_days
        demand = normal * (1 + Decimal(str(action.estimated_demand_change)))
        outcome.units[key] = demand
        add_sales(key, demand)
        if action.action == "switch_product":
            alternative = action.alternative_product_id
            if (len(ids) != 1 or alternative not in world.products or alternative in ids
                    or world.products[alternative].category != world.products[key].category):
                raise ValueError("Invalid substitute product.")
            outcome.diverted_units[alternative] = normal - demand
            add_sales(alternative, normal - demand)
    return outcome


def combine_events(events: list[CustomerEvent], profiles: dict[str, CustomerProfile]) -> CustomerProjection:
    """Sum expected units, weighting sentiment by historical exposure and round length."""
    total = CustomerProjection()
    weights, shifts = [], []
    for event in events:
        outcome = event.outcome
        for target, source in [(total.units, outcome.units), (total.diverted_units, outcome.diverted_units)]:
            for key, units in source.items():
                target[key] = target.get(key, Decimal(0)) + units
        total.revenue += outcome.revenue
        total.gross_profit += outcome.gross_profit
        profile = profiles[event.segment]
        volume = sum(profile.annual_units.get(key, 0) for key in outcome.units)
        weights.append(volume * (event.end_day - event.start_day + 1))
        shifts.append(outcome.satisfaction_change)
    if sum(weights):
        total.satisfaction_change = float(np.average(shifts, weights=weights))
    return total
