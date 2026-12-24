"""One bounded LM Studio tool-selection round, structured extraction and execution."""

import json
from typing import TypedDict

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from psycopg import Connection

from ..agents.decision_agent import validate_decision
from ..prompts.decision_prompt import EXTRACT_DECISION, SELECT_TOOLS
from ..schemas.decision import DecisionDraft, DecisionFeedback, PriceDecision
from ..simulation.environment import Environments
from ..tools.decision_tools import decision_tools


class DecisionState(TypedDict, total=False):
    request: str
    selection: AIMessage
    evidence: list[ToolMessage]
    draft: DecisionDraft
    result: PriceDecision | DecisionFeedback


def build_decision_graph(model, conn: Connection, worlds: Environments):
    tools = {tool.name: tool for tool in decision_tools(conn, worlds.baseline)}
    selector = model.bind_tools(list(tools.values()), tool_choice="required")
    extractor = model.with_structured_output(DecisionDraft, method="json_schema", strict=False)

    def select_tools(state: DecisionState):
        selection = selector.invoke([("system", SELECT_TOOLS), ("human", state["request"])])
        if not selection.tool_calls or selection.invalid_tool_calls:
            raise ValueError("LM Studio did not return valid tool calls. Check the loaded model.")
        return {"selection": selection}

    def read_tools(state: DecisionState):
        evidence = []
        for call in state["selection"].tool_calls:
            if call["name"] not in tools:
                raise ValueError("The model requested an unknown tool.")
            evidence.append(tools[call["name"]].invoke(call))
        return {"evidence": evidence}

    def extract(state: DecisionState):
        # LM Studio's schema-constrained request uses a fresh conversation.
        # Pass the completed tool results as data instead of an open tool-call turn.
        context = {
            "tool_results": [
                {"name": message.name, "result": message.content}
                for message in state["evidence"]
            ],
            "manager_request": state["request"],
        }
        draft = extractor.invoke([
            ("system", EXTRACT_DECISION), ("human", json.dumps(context)),
        ])
        if not isinstance(draft, DecisionDraft):
            raise ValueError("LM Studio did not return a structured decision.")
        return {"draft": draft}

    def validate(state: DecisionState):
        return {"result": validate_decision(conn, state["request"], state["draft"], worlds.baseline.products)}

    def apply_prices(state: DecisionState):
        decision = state["result"]
        worlds.change_prices(decision.signed_percent, product_ids=decision.affected_products)
        return {}

    graph = StateGraph(DecisionState)
    graph.add_node("select_tools", select_tools)
    graph.add_node("read_tools", read_tools)
    graph.add_node("extract", extract)
    graph.add_node("validate", validate)
    graph.add_node("apply_prices", apply_prices)
    graph.add_edge(START, "select_tools")
    graph.add_edge("select_tools", "read_tools")
    graph.add_edge("read_tools", "extract")
    graph.add_edge("extract", "validate")
    graph.add_conditional_edges(
        "validate", lambda state: "apply_prices" if isinstance(state["result"], PriceDecision) else END,
    )
    graph.add_edge("apply_prices", END)
    return graph.compile()
