# AI-VUE question bank prototype

This folder contains a production-shaped question document format with local seed data.

## Files

- `questions.seed.json`: three original DSA question documents for local prototyping.
- `question_document.schema.json`: JSON Schema for one question document.
- `question_repository.py`: a JSON-backed repository with a stable interface intended to be reused by a future MongoDB-backed repository.

## Seed format versus MongoDB documents

The seed file is a wrapper containing metadata and a `questions` array. Each object in `questions` is one document to insert into the MongoDB `question_bank` collection. Do not store the wrapper object itself as one question document.

Example seed operation:

```python
import json
from pymongo import MongoClient

with open("questions.seed.json", encoding="utf-8") as file:
    seed = json.load(file)

collection = MongoClient(MONGO_URI)["aivue"]["question_bank"]
collection.create_index("question_id", unique=True)
collection.create_index(
    [("status", 1), ("validation.status", 1), ("difficulty", 1), ("topics", 1)]
)

for question in seed["questions"]:
    collection.update_one(
        {"question_id": question["question_id"], "version": question["version"]},
        {"$setOnInsert": question},
        upsert=True,
    )
```

## Lifecycle and visibility

Seed documents intentionally have:

- `status: "draft"`
- `validation.status: "not_run"`

They are fixtures, not verified production questions. Run their reference solutions against all test cases using your configured Judge0 deployment, then update validation metadata. Only publish after validation succeeds.

For local prototype retrieval, call `find_candidates(..., allow_unvalidated=True)`. Production retrieval must use the default `allow_unvalidated=False`, which returns only `status == "published"` and `validation.status == "passed"` documents.

## Frontend security

Never return the raw MongoDB document to the browser. Build a candidate-facing projection containing only the statement, constraints, input/output format, public examples, supported languages, and time/memory limits. Do not expose hidden tests, expected hidden outputs, reference solutions, editorials, private rubrics, or validation internals.

## Judge0 language IDs

The seed stores stable language keys (`cpp17`, `python3`, `java17`), not numeric Judge0 language IDs. Resolve these keys through server-side configuration because Judge0 language IDs can differ between deployments/versions.

## Repository abstraction

The question retriever should depend on the `QuestionRepository` interface in `question_repository.py`, not on JSON file access. In production, implement the same methods with MongoDB and inject that implementation. The LangGraph node can retain the same input/output contract.
