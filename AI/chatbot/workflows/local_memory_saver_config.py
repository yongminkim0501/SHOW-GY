from langgraph.checkpoint.memory import MemorySaver

# RedisSaver 대신 MemorySaver 사용
checkpointer = MemorySaver()