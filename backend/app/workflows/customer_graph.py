"""A single customer observation, autonomous lookup, decision and projected outcome."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..agents.customer_agent import CustomerAgent
from ..schemas.customer import CustomerAction, CustomerEvent
from ..simulation.customer_outcomes import project_action


class CustomerState(TypedDict, total=False):
    agent: CustomerAgent
    days: int
    observation: dict
    evidence: dict
    action: CustomerAction
    event: CustomerEvent


def observe(state: CustomerState):
    return {"observation": state["agent"].observe(state["days"])}


def retrieve(state: CustomerState):
    return {"evidence": state["agent"].retrieve(state["observation"])}


def decide(state: CustomerState):
    return {"action": state["agent"].decide(state["observation"], state["evidence"])}


def evaluate(state: CustomerState):
    agent, days = state["agent"], state["days"]
    return {"event": CustomerEvent(
        environment=agent.environment, segment=agent.profile.segment,
        start_day=agent.world.simulation_day + 1, end_day=agent.world.simulation_day + days,
        tools=list(state["evidence"]), action=state["action"],
        outcome=project_action(agent.world, agent.profile, agent.ids, state["action"], days),
    )}


def build_customer_graph():
    graph = StateGraph(CustomerState)
    graph.add_sequence([observe, retrieve, decide, evaluate])
    graph.add_edge(START, "observe")
    graph.add_edge("evaluate", END)
    return graph.compile()
