from typing import List

from langchain.agents import create_agent

class CreateAgent:
    def __init__(self, model):
        self.model = model

    def get_llm_agent(self, tools: List | None = None):
        agent = create_agent(
            model = self.model,
            tools = tools,
            system_prompt = "You are a helpful assistant"
        )
        return agent