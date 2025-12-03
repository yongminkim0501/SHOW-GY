from langchain.agents import AgentExecutor, create_tool_calling_agent

from service.llm.prompt_structure import agent_prompt
from llm_tools import tools

class AgentConfig:
    def __init__(self, main_model):
        agent = create_tool_calling_agent(
            llm=main_model, # Agent의 두뇌는 성능이 더 좋은 main_model을 쓰는 것을 추천합니다. (fast_model도 가능)
            tools=tools,
            prompt=agent_prompt
        )
        self.agent_executor = AgentExecutor(
            agent=agent,
            tools=tools,
            verbose=True,
            handle_parsing_errors=True
        )
    def get_agent(self):
        return self.agent_executor