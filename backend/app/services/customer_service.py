"""Run paired groups in weekly rounds, with no shared agent history."""

from ..agents.customer_agent import CustomerAgent
from ..database.customer_history import customer_run, record_round
from ..schemas.customer import CustomerProfile, CustomerProjection
from ..schemas.decision import PriceDecision
from ..simulation.customer_outcomes import combine_events
from ..simulation.environment import Environments
from ..workflows.customer_graph import build_customer_graph


def print_comparison(baseline: CustomerProjection, simulation: CustomerProjection):
    print("\nSelected products | conditional estimates at historical sales rates")
    print(f"{'Metric':<32}{'Baseline':>15}{'Simulation':>15}{'Difference':>15}")
    for label, before, after in [
        ("Demand (units)", baseline.demand, simulation.demand),
        ("Substitute units", sum(baseline.diverted_units.values()), sum(simulation.diverted_units.values())),
        ("Satisfaction shift (points)", 100 * baseline.satisfaction_change, 100 * simulation.satisfaction_change),
        ("Potential revenue (INR)", baseline.revenue, simulation.revenue),
        ("Potential gross profit (INR)", baseline.gross_profit, simulation.gross_profit),
    ]:
        print(f"{label:<32}{before:>15,.2f}{after:>15,.2f}{after - before:>+15,.2f}")
    if baseline.demand:
        print(f"Demand vs baseline: {100 * (simulation.demand / baseline.demand - 1):+.2f}%")
    print("Assumes sufficient stock. Financial totals include any in-store substitutions.")


def run_customers(model, worlds: Environments, profiles: list[CustomerProfile],
                  decision: PriceDecision, password):
    original = worlds.baseline
    ids = decision.affected_products
    by_segment = {p.segment: p for p in profiles}
    if len(by_segment) != 5 or sum(p.population for p in profiles) != sum(
        s.customers for s in original.customer_segments
    ):
        raise ValueError("Customer population does not reconcile with the snapshot.")
    for key in ids:
        if sum(p.annual_units.get(key, 0) for p in profiles) != original.products[key].units_sold:
            raise ValueError(f"Customer purchase history differs from annual units for {key}.")

    prices = {key: original.products[key].selling_price for key in ids}
    environments = {"baseline": original, "simulation": worlds.simulation}
    agents = [
        CustomerAgent(model, name, world, profile, ids, prices)
        for name, world in environments.items() for profile in profiles
    ]
    graph = build_customer_graph()
    with customer_run(password, decision, profiles) as (conn, run_id):
        print(f"\nCustomer simulation {run_id}")
        print(" | ".join(f"{p.segment}: {p.population}" for p in profiles))
        for start in range(0, decision.simulation_days, 7):
            days = min(7, decision.simulation_days - start)
            print(f"Days {start + 1}-{start + days}: running 10 agents...", flush=True)
            outputs = graph.batch(
                [{"agent": agent, "days": days} for agent in agents],
                config={"max_concurrency": 4},
            )
            events = [output["event"] for output in outputs]
            # Every group observes the same start of the round. Publish only after all validate.
            results = {}
            for name in environments:
                history = [event for agent in agents if agent.environment == name for event in agent.memory]
                history.extend(event for event in events if event.environment == name)
                results[name] = combine_events(history, by_segment)
            final = start + days == decision.simulation_days
            record_round(conn, run_id, events, results if final else None)
            for name, world in environments.items():
                world.customer_projection = results[name]
                world.simulation_day = start + days
            for agent, event in zip(agents, events, strict=True):
                agent.memory.append(event)
                action = event.action
                print(f"  {event.environment:<11} {event.segment:<20} {action.action:<22} "
                      f"{action.estimated_demand_change:>+6.1%} | {', '.join(event.tools)}")
        expected = len(agents) * ((decision.simulation_days + 6) // 7)
        saved = conn.execute("""
            SELECT count(*) AS events FROM public.customer_events WHERE run_id = %s
        """, (run_id,)).fetchone()["events"]
        if saved != expected:
            raise ValueError("Customer history is incomplete.")
        print(f"Verified {saved} customer events in PostgreSQL.")
    print_comparison(results["baseline"], results["simulation"])
    return run_id
