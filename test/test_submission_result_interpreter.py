
from app.interaction.submission_result_interpreter import (
    submission_result_interpreter_node
)


def test_accepted_submission():

    state = {
        "latest_submission": {
            "submission_id": "test-001",
            "question_id": "question-001",
            "language": "cpp17",
            "test_results": [
                {
                    "test_case_id": "public-1",
                    "visibility": "public",
                    "status": "Accepted",
                    "status_id": 3,
                    "passed": True,
                    "time": 0.01,
                    "memory": 1000,
                    "stdout": "5",
                },
                {
                    "test_case_id": "hidden-1",
                    "visibility": "hidden",
                    "status": "Accepted",
                    "status_id": 3,
                    "passed": True,
                    "time": 0.02,
                    "memory": 1200,
                }
            ]
        },
        "submission_history": [
            {
                "submission_id": "test-001",
                "question_id": "question-001",
                "language": "cpp17",
                "source_code": "int main() {}",
                "tests_total": 2,
                "tests_passed": 2,
                "all_passed": True,
            }
        ],
    }

    result = submission_result_interpreter_node(state)
    history = result["submission_history"]

    assert history[0]["outcome"] == "accepted"

    assert history[0]["question_id"] == "question-001"

    assert history[0]["tests_passed"] == 2

    assert history[0]["hidden_tests"]["passed"] == 1
    
    assert result["execution_analysis"]["outcome"] == "accepted"

    assert result["execution_analysis"]["tests_passed"] == 2

    assert result["candidate_visible_result"]["tests_total"] == 2

    assert result["interaction_status"] == "submission_analyzed"


def test_hidden_test_details_not_exposed():

    state = {
        "latest_submission": {
            "submission_id": "test-002",
            "question_id": "question-001",
            "language": "cpp17",
            "test_results": [
                {
                    "test_case_id": "hidden-secret-123",
                    "visibility": "hidden",
                    "status": "Wrong Answer",
                    "status_id": 4,
                    "passed": False,
                    "time": 0.01,
                    "memory": 1000,
                }
            ]
        },

        "submission_history": [
            {
                "submission_id": "test-002",
                "question_id": "question-001",
                "language": "cpp17",
                "source_code": "int main() {}",
                "tests_total": 1,
                "tests_passed": 0,
                "all_passed": False,
            }
        ],
    }

    result = submission_result_interpreter_node(state)

    visible = result["candidate_visible_result"]

    assert visible["outcome"] == "wrong_answer"

    assert "hidden-secret-123" not in str(visible)

    assert visible["public_diagnostics"] == []


if __name__ == "__main__":

    test_accepted_submission()
    test_hidden_test_details_not_exposed()

    print("Submission Result Interpreter tests passed!")
