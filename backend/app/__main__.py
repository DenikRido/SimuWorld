"""Show the historical baseline, replay prices or interpret a manager's decision."""

import argparse
import sys
from decimal import Decimal, DecimalException
from getpass import getpass

import psycopg

from .database.connection import business_snapshot
from .services.data_service import load_business_state
from .simulation.environment import Environments, replay_sales
from .simulation.state import BusinessState


def print_baseline(state: BusinessState):
    annual, latest = state.annual, state.months[-1]
    print(f"\n{state.organization.organization_name} | {annual.start} to {annual.end} | INR")
    month_label = latest.start.strftime("%b %Y")
    print(f"{'Historical performance':<24}{annual.start.year:>18}{month_label:>18}")
    for label, field in [
        ("Revenue", "revenue"), ("Cost of goods sold", "cogs"),
        ("Gross profit", "gross_profit"), ("Operating expenses", "operating_expenses"),
        ("Operating profit", "operating_profit"),
    ]:
        year = getattr(annual.financials, field)
        month = getattr(latest.financials, field)
        print(f"{label:<24}{year:>18,.2f}{month:>18,.2f}")
    print(f"{'Transactions':<24}{annual.transactions:>18,}{latest.transactions:>18,}")
    print(f"{'Units sold':<24}{annual.units_sold:>18,}{latest.units_sold:>18,}")
    if annual.financials.operating_margin_percent is not None:
        print(f"Annual operating margin: {annual.financials.operating_margin_percent}%")
    print(f"Daily units sold: mean {annual.mean_daily_units:.2f}, "
          f"standard deviation {annual.daily_units_stddev:.2f}")

    customers = sum(s.customers for s in state.customer_segments)
    active = sum(s.active for s in state.customer_segments)
    employees = sum(d.employees for d in state.departments)
    hours = sum(d.weekly_hours for d in state.departments)
    print(f"\n{len(state.stores)} stores | {len(state.products)} products | "
          f"{len(state.suppliers)} suppliers | {len(state.competitors)} competitors")
    print(f"Customers: {customers:,} registered, {active:,} active during the year")
    print(f"Staff: {employees} employees, {hours:,} available hours per week")
    stock = sum(item.stock_quantity for item in state.inventory)
    pending = sum(item.on_order_quantity for item in state.inventory)
    print(f"Closing inventory: {stock:,} units on hand, {pending:,} on order")


def run_decision(request, password, verify, customers=False):
    from openai import OpenAIError

    from .core.llm import decision_model
    from .schemas.decision import PriceDecision
    from .workflows.decision_graph import build_decision_graph

    interactive = request == ""
    if interactive:
        request = input("Business decision: ").strip()
    if not request.strip():
        raise ValueError("Please enter a business decision.")
    model = decision_model()
    while True:
        with business_snapshot(password=password) as conn:
            original = load_business_state(conn)
            worlds = Environments.from_state(original)
            graph = build_decision_graph(model, conn, worlds)
            try:
                output = graph.invoke({"request": request})
            except OpenAIError as exc:
                raise ValueError(f"Local LM Studio request failed: {exc}") from exc
            if customers and isinstance(output["result"], PriceDecision):
                from .simulation.customer_segmentation import get_customer_profiles
                profiles = get_customer_profiles(conn)
        result = output["result"]
        print("Tools used:", ", ".join(message.name for message in output["evidence"]))
        print(result.model_dump_json(indent=2))
        if isinstance(result, PriceDecision):
            print(f"\nSimulation day 0 | Planned duration: {result.simulation_days} days")
            for key in result.affected_products:
                before = worlds.baseline.products[key]
                after = worlds.simulation.products[key]
                print(f"{key} {before.product_name}: INR {before.selling_price:,.2f} -> {after.selling_price:,.2f}")
        elif worlds.simulation != original:
            raise ValueError("An unvalidated request changed the simulation.")

        if customers and isinstance(result, PriceDecision):
            from .services.customer_service import run_customers
            try:
                run_customers(model, worlds, profiles, result, password)
            except OpenAIError as exc:
                raise ValueError(f"Local LM Studio customer request failed: {exc}") from exc
        if verify:
            verify_snapshot(password, original, worlds)
        if not interactive or result.status != "clarification_required":
            return result
        if result.corrected_request:
            answer = input("Confirm correction (yes/no, /restart): ").strip().casefold()
            while answer not in {"yes", "y", "no", "n", "", "/restart"}:
                answer = input("Please enter yes, no or /restart: ").strip().casefold()
            if answer in {"yes", "y"}:
                request = result.corrected_request
                continue
            if answer != "/restart":
                return result
            request = input("Business decision: ").strip()
            if not request:
                return
            continue
        details = input("Additional details (/restart to replace the request, Enter to cancel): ").strip()
        if not details:
            return
        if details.casefold() == "/restart":
            request = input("Business decision: ").strip()
            if not request:
                return
        else:
            request += "\n" + details


def verify_snapshot(password, original, worlds):
    with business_snapshot(password=password) as conn:
        current = load_business_state(conn)
    baseline = worlds.baseline.model_copy(update={"simulation_day": 0, "customer_projection": None})
    if current != original or baseline != original:
        raise ValueError("Baseline or database snapshot changed during the comparison.")
    print("\nVerified: baseline business data and fresh PostgreSQL snapshot match the original.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--password", action="store_true", help="Prompt privately for PostgreSQL password")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--price-change", type=Decimal, help="Percentage relative to the original price")
    mode.add_argument("--decision", nargs="?", const="", help="Analyze a request with LM Studio, or ask interactively")
    parser.add_argument("--customers", action="store_true", help="Run both customer environments after --decision")
    parser.add_argument("--category", help="Restrict the change to one category (default: all products)")
    parser.add_argument("--verify", action="store_true", help="Recheck state against a fresh database read")
    args = parser.parse_args()
    if args.category is not None and args.price_change is None:
        parser.error("--category requires --price-change")
    if args.customers and args.decision is None:
        parser.error("--customers requires --decision")

    password = getpass("PostgreSQL password: ") if args.password else None
    if args.decision is not None:
        return run_decision(args.decision, password, args.verify, args.customers)
    with business_snapshot(password=password) as conn:
        original = load_business_state(conn)
    worlds = Environments.from_state(original)
    baseline = replay_sales(worlds.baseline)
    if baseline != original.annual.financials:
        raise ValueError("Replayed receipts differ from historical totals. Check catalog prices and costs.")
    print_baseline(original)

    if args.price_change is not None:
        worlds.change_prices(args.price_change, args.category)
        scenario = replay_sales(worlds.simulation)
        print(f"\nPrice change: {args.price_change:+}% on {args.category or 'all products'}")
        print("Historical replay with fixed quantities, discounts and costs")
        for key, product in worlds.simulation.products.items():
            before = worlds.baseline.products[key].selling_price
            if product.selling_price != before:
                print(f"{product.product_name:<26} {before:>10,.2f} -> {product.selling_price:>10,.2f}")
        print(f"Replay revenue: INR {scenario.revenue:,.2f}")
        print(f"Replay operating profit: INR {scenario.operating_profit:,.2f}")
        print(f"Operating profit change: INR {scenario.operating_profit - baseline.operating_profit:+,.2f}")

    if args.verify:
        verify_snapshot(password, original, worlds)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, DecimalException, psycopg.Error) as exc:
        sys.exit(f"SimuWorld failed: {exc}")
