
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver

from app.preparation.state import PreparationState

from app.preparation.resume_analyzer import (
    resume_analyzer_node
)

from app.preparation.role_analyzer import (
    role_analyzer_node
)

from app.preparation.interview_planner import (
    interview_planner_node
)


builder = StateGraph(PreparationState)

builder.add_node(
    "resume_analyzer",
    resume_analyzer_node
)
builder.add_node(
    "role_analyzer",
    role_analyzer_node
)
builder.add_node(
    "interview_planner",
    interview_planner_node
)

builder.add_edge(START, "resume_analyzer")
builder.add_edge(START, "role_analyzer")

builder.add_edge(
    ["resume_analyzer", "role_analyzer"],
    "interview_planner"
)

builder.add_edge("interview_planner", END)


# checkpointer = InMemorySaver()
# preparation_graph = builder.compile(
#     checkpointer=checkpointer
# )

preparation_graph = builder.compile()
