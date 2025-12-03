class LLMService:
    def __init__(self, agent_executor):
        self.agent_executor = agent_executor

    def llm_call(self, query: str):
        result = self.agent_executor.invoke({"input": f"다음 문서의 주제문을 추출해 주세요:\n\n{query}"})
        return result