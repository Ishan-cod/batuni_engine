
from langgraph.graph import StateGraph, START, END

from app.question_factory.state import QuestionFactoryState

from app.question_factory.question_retriever import (
    build_question_retriever
)

from app.question_factory.question_selector import (
    build_question_selector
)

from app.question_factory.question_publisher import (
    build_question_publisher
)


def build_question_factory_graph(
    repository,
    include_drafts: bool = False,
    checkpointer=None,
):

    # Initialize nodes with the same repository.
    retriever = build_question_retriever(
        repository=repository,
        include_drafts=include_drafts,
    )

    selector = build_question_selector(
        repository=repository
    )

    publisher = build_question_publisher(
        allow_drafts=include_drafts
    )

    # Create graph
    builder = StateGraph(QuestionFactoryState)

    # Register nodes
    builder.add_node(
        "question_retriever",
        retriever
    )

    builder.add_node(
        "question_selector",
        selector
    )

    builder.add_node(
        "question_publisher",
        publisher
    )

    # Connect nodes
    builder.add_edge(
        START,
        "question_retriever"
    )

    builder.add_edge(
        "question_retriever",
        "question_selector"
    )

    builder.add_edge(
        "question_selector",
        "question_publisher"
    )

    builder.add_edge(
        "question_publisher",
        END
    )

    return builder.compile(
        checkpointer=checkpointer
    )
