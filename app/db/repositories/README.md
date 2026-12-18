# Preparation repository

`PreparationRepository` stores and reconstructs the three structured preparation
outputs (`resume_analysis`, `role_analysis`, `interview_plan`) using the normalized
SQLAlchemy models.

It does not store the original resume or job description. It stores their SHA-256
fingerprints and cache-version metadata instead.

## Example

```python
from app.db.database import SessionLocal
from app.db.repositories import (
    PreparationRepository,
    PreparationVersionConfig,
    build_preparation_fingerprint,
)

versions = PreparationVersionConfig(
    llm_model="provider/actual-model-id",
    resume_prompt_version="v1",
    role_prompt_version="v1",
    planner_prompt_version="v1",
)

preparation_input = {
    "resume_text": "...",
    "target_role": "Backend Engineer",
    "company_name": "Example Corp",
    "job_description": "...",
}

fingerprint = build_preparation_fingerprint(preparation_input, versions)
store = PreparationRepository(SessionLocal)

cached = store.get_completed(fingerprint.input_fingerprint)
if cached is None:
    # Run the preparation graph, then:
    store.save_completed(fingerprint, graph_outputs)
```

Only call `save_completed` after all three graph outputs have been generated and
validated. A successful save is atomic.

Run the local SQLite verification (no Neon writes):

```bash
python scripts/verify_preparation_repository.py
```
