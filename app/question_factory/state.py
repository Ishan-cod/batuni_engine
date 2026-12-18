
from typing import TypedDict, Any


class QuestionFactoryState(TypedDict, total=False):

    # Input
    interview_plan: dict[str, Any]
    role_analysis: dict[str, Any]
    asked_question_ids: list[str]

    # Node 1: Question Retriever
    retrieved_questions: list[dict[str, Any]]
    retrieval_metadata: dict[str, Any]

    # Node 2: Question Selector
    selected_question: dict[str, Any]
    selection_metadata: dict[str, Any]

    # Node 3: Question Publisher
    public_question: dict[str, Any]
