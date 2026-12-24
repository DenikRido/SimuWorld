"""Each agent owns its tools, observations and previous events."""

import json

from ..prompts.customer_prompt import CUSTOMER_RESPONSE, SELECT_EVIDENCE
from ..schemas.customer import CustomerAction, CustomerEvent, CustomerProfile
from ..simulation.customer_segmentation import OBJECTIVES
from ..simulation.state import BusinessState
from ..tools.customer_tools import alternatives, customer_tools


class CustomerAgent:
    def __init__(self, model, environment: str, world: BusinessState, profile: CustomerProfile,
                 ids: tuple[str, ...], reference_prices: dict):
        self.environment = environment
        self.world = world
        self.profile = profile
        self.ids = ids
        self.reference_prices = reference_prices
        self.memory: list[CustomerEvent] = []
        tools = customer_tools(profile, world, ids, self.memory)
        self.tools = {tool.name: tool for tool in tools}
        self.selector = model.bind_tools(tools, tool_choice="required")
        self.responder = model.with_structured_output(CustomerAction, method="json_schema", strict=False)

    def observe(self, days: int) -> dict:
        observation = {
            "segment": self.profile.segment,
            "objective": OBJECTIVES[self.profile.segment],
            "days": [self.world.simulation_day + 1, self.world.simulation_day + days],
            "products_name_usual_INR_current_INR": {
                key: [self.world.products[key].product_name, str(self.reference_prices[key]),
                      str(self.world.products[key].selling_price)] for key in self.ids
            },
            "annual_units": sum(self.profile.annual_units.get(key, 0) for key in self.ids),
        }
        if self.memory:
            last = self.memory[-1]
            observation["previous_action"] = last.action.model_dump()
            observation["previous_units"] = round(float(last.outcome.demand), 3)
        return observation

    def retrieve(self, observation: dict) -> dict:
        for _ in range(2):
            choice = self.selector.invoke([("system", SELECT_EVIDENCE), ("human", json.dumps(observation))])
            names = [call["name"] for call in choice.tool_calls]
            if names and not choice.invalid_tool_calls and all(name in self.tools for name in names):
                return {name: self.tools[name].invoke({}) for name in dict.fromkeys(names)}
        raise ValueError(f"No valid tool selection from Qwen for {self.profile.segment}.")

    def decide(self, observation: dict, evidence: dict) -> CustomerAction:
        context = json.dumps({"observed": observation, "tool_results": evidence})
        prompt = CUSTOMER_RESPONSE
        for attempt in range(3):
            try:
                action = self.responder.invoke([("system", prompt), ("human", context)])
                if not isinstance(action, CustomerAction):
                    raise ValueError("A structured customer action is required.")
                if action.action == "switch_product":
                    allowed = alternatives(self.world, self.ids)
                    if "get_alternative_products" not in evidence or action.alternative_product_id not in allowed:
                        raise ValueError("No verified alternative. Choose another action.")
                return action
            except ValueError as exc:
                if attempt == 2:
                    raise
                prompt = CUSTOMER_RESPONSE + "\nCorrect this validation error: " + str(exc)[:300]
