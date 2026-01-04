from langchain_core.runnables import RunnableConfig
from chatbot.states.state import ExceptionState

def exception_first_node(state: ExceptionState, config = RunnableConfig):
    user_exception_query = state.exception_query

