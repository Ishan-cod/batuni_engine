import json
from pathlib import Path
from app.preparation.resume_analyzer import (
    resume_analyzer_node
)


resume_text = Path("ishanResume_IIITBHOPAL-2.txt").read_text(
    encoding="utf-8"
)

initial_state = {
    "resume_text": resume_text
}

result = resume_analyzer_node(initial_state)

print(
    json.dumps(
        result["resume_analysis"],
        indent=4,
        ensure_ascii=False
    )
)