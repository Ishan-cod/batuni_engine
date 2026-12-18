
import json
from time import perf_counter
from pathlib import Path
from app.preparation.interview_planner import (
    interview_planner_node
)


resume_analysis = json.loads(
    Path("resume_analysis.json").read_text()
)
role_analysis = json.loads(
    Path("role_analysis.json").read_text()
)

state = {
    "resume_analysis": resume_analysis,
    "role_analysis": role_analysis
}


start = perf_counter()
result = interview_planner_node(state)
elapsed = perf_counter() - start

print("\nINTERVIEW PLAN:\n")
print(
    json.dumps(
        result["interview_plan"],
        indent=4,
        ensure_ascii=False
    )
)

print(f"\nExecution time: {elapsed:.2f} seconds")


Path("interview_plan.json").write_text(
    json.dumps(
        result["interview_plan"],
        indent=4,
        ensure_ascii=False
    )
)
