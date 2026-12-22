"""Deterministic, no-LLM preparation profiles for Quick Practice."""

from __future__ import annotations

import hashlib
import json
from typing import Any

PRESET_VERSION = "quick-practice-v1"
PRESET_MODEL_ID = "ai-vue/predefined-practice"

# The current Question Factory retrieves DSA coding questions.
# These presets select DSA topics and add focus-specific discussion targets.
FOCUS_PRESETS: dict[str, dict[str, Any]] = {
    "general": {
        "primary": "Arrays and Hash Maps",
        "secondary": ["Two Pointers", "Sliding Window", "Sorting"],
        "skills": [
            ("Data structures", "Computer science",
             "Choose suitable data structures for a problem."),
            ("Complexity analysis", "Computer science",
             "Explain time and space complexity."),
            ("Technical communication", "Communication",
             "Explain assumptions, trade-offs and edge cases."),
        ],
        "domains": ["Data structures", "Algorithms", "Complexity analysis"],
        "dimensions": [
            "Problem decomposition", "Data structure selection",
            "Code correctness", "Complexity analysis",
            "Technical communication",
        ],
        "followups": [
            "Explain the chosen approach",
            "Analyze complexity",
            "Discuss edge cases",
        ],
    },
    "dsa": {
        "primary": "Sliding Window",
        "secondary": ["Arrays and Hash Maps", "Two Pointers", "Binary Search"],
        "skills": [
            ("Pattern recognition", "Problem solving",
             "Identify useful algorithmic patterns and invariants."),
            ("Complexity analysis", "Computer science",
             "Analyze time and space complexity."),
            ("Correctness reasoning", "Problem solving",
             "Justify correctness and handle edge cases."),
        ],
        "domains": [
            "Arrays", "Hash maps", "Sliding window",
            "Two pointers", "Binary search",
        ],
        "dimensions": [
            "Algorithm selection", "Data structure selection",
            "Code correctness", "Time and space complexity",
            "Edge-case handling",
        ],
        "followups": [
            "Derive the algorithm", "Prove correctness",
            "Optimize complexity",
        ],
    },
    "backend": {
        "primary": "Arrays and Hash Maps",
        "secondary": ["Sorting", "Graphs", "Binary Search"],
        "skills": [
            ("API design fundamentals", "Backend engineering",
             "Discuss interfaces, validation and error handling."),
            ("Data modeling", "Databases",
             "Reason about entities, relationships and data access."),
            ("Server-side fundamentals", "Backend engineering",
             "Discuss request processing and service boundaries."),
        ],
        "domains": [
            "HTTP and APIs", "Data modeling", "Backend services",
            "Data structures and algorithms",
        ],
        "dimensions": [
            "Problem solving and code correctness",
            "API design fundamentals", "Data modeling reasoning",
            "Error handling and edge cases", "Technical communication",
        ],
        "followups": [
            "API contracts", "Data modeling trade-offs",
            "Validation and error handling",
        ],
    },
    "frontend": {
        "primary": "Sliding Window",
        "secondary": ["Arrays and Hash Maps", "Sorting", "Two Pointers"],
        "skills": [
            ("JavaScript fundamentals", "Frontend engineering",
             "Reason about language behaviour and browser execution."),
            ("UI architecture", "Frontend engineering",
             "Discuss component boundaries and reusable UI structure."),
            ("State and data flow", "Frontend engineering",
             "Reason about state ownership and UI updates."),
        ],
        "domains": [
            "JavaScript", "Browser fundamentals",
            "Component architecture", "State management",
        ],
        "dimensions": [
            "Problem solving and code correctness",
            "JavaScript fundamentals", "UI architecture reasoning",
            "State and data flow reasoning", "Technical communication",
        ],
        "followups": [
            "Component boundaries", "State management trade-offs",
            "Browser behaviour",
        ],
    },
    "full_stack": {
        "primary": "Two Pointers",
        "secondary": ["Arrays and Hash Maps", "Sorting", "Binary Search"],
        "skills": [
            ("Frontend and backend integration", "Full-stack engineering",
             "Discuss how client and server responsibilities fit together."),
            ("API and data flow", "Full-stack engineering",
             "Reason about request/response contracts and data flow."),
            ("Data modeling", "Databases",
             "Discuss persistence and relationships."),
        ],
        "domains": [
            "Frontend architecture", "Backend services", "APIs", "Databases",
        ],
        "dimensions": [
            "Problem solving and code correctness",
            "Frontend/backend boundaries", "API and data flow reasoning",
            "Data modeling reasoning", "Technical communication",
        ],
        "followups": [
            "End-to-end data flow", "API contracts",
            "Frontend/backend trade-offs",
        ],
    },
}


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_quick_practice_fingerprint(
    target_role: str,
    interview_focus: str,
    difficulty: str,
    company_name: str | None = None,
) -> dict[str, Any]:
    """Return the fields needed by PreparationFingerprint."""

    role = (target_role or "").strip()
    company = (company_name or "").strip() or None

    if not role:
        raise ValueError("Target role is required for quick practice")

    if len(role) > 150 or (company and len(company) > 150):
        raise ValueError(
            "Target role and company name must be at most 150 characters"
        )

    if interview_focus not in FOCUS_PRESETS:
        raise ValueError("Unsupported interview focus")

    if difficulty not in {"easy", "medium", "hard"}:
        raise ValueError("Unsupported coding difficulty")

    material = {
        "preset_version": PRESET_VERSION,
        "target_role": role.casefold(),
        "company_name": company.casefold() if company else None,
        "interview_focus": interview_focus,
        "difficulty": difficulty,
    }

    return {
        "input_fingerprint": _sha256(
            json.dumps(material, sort_keys=True, separators=(",", ":"))
        ),
        # PreparationRun requires a resume hash. This is a fixed sentinel,
        # not a hash of user data.
        "resume_fingerprint": _sha256(f"{PRESET_VERSION}:no-resume"),
        "job_description_fingerprint": None,
        "target_role": role,
        "company_name": company,
        "llm_model": PRESET_MODEL_ID,
        "resume_prompt_version": PRESET_VERSION,
        "role_prompt_version": PRESET_VERSION,
        "planner_prompt_version": PRESET_VERSION,
    }


def build_quick_practice_outputs(
    target_role: str,
    interview_focus: str,
    difficulty: str,
) -> dict[str, dict[str, Any]]:
    """Build the three structured preparation outputs without an LLM."""

    role = (target_role or "").strip()

    if not role:
        raise ValueError("Target role is required for quick practice")

    if len(role) > 150:
        raise ValueError("Target role must be at most 150 characters")

    if interview_focus not in FOCUS_PRESETS:
        raise ValueError("Unsupported interview focus")

    if difficulty not in {"easy", "medium", "hard"}:
        raise ValueError("Unsupported coding difficulty")

    preset = FOCUS_PRESETS[interview_focus]
    time_budget = {"easy": 25, "medium": 30, "hard": 35}[difficulty]

    resume_analysis = {
        "candidate_name": None,
        "professional_summary": (
            "No resume was supplied. Candidate background, skills and work "
            "history are unknown; assess only evidence demonstrated during this interview."
        ),
        "skills": [],
        "projects": [],
        "experience": [],
        "education": [],
        "achievements": [],
        "claims_to_verify": [],
        "missing_or_unclear": [
            "No resume supplied; prior experience and candidate claims have not been assessed."
        ],
    }

    role_analysis = {
        "role_title": role,
        "seniority": None,
        "role_summary": (
            f"A predefined, role-based practice profile for {role}, focused on "
            f"{interview_focus.replace('_', ' ')}. It describes interview coverage only; "
            "it is not an analysis of the candidate or a specific job description."
        ),
        "required_skills": [
            {
                "name": name,
                "category": category,
                "evidence": evidence,
            }
            for name, category, evidence in preset["skills"]
        ],
        "preferred_skills": [],
        "responsibilities": [
            "Explain technical decisions and trade-offs clearly.",
            "Demonstrate problem-solving using concrete reasoning.",
            "Discuss design considerations relevant to the selected focus.",
        ],
        "technical_domains": list(preset["domains"]),
        "experience_requirements": [],
    }

    # The shared coding problem assesses problem-solving. The other skills
    # are discussion targets, not claims that the DSA question tests them.
    assessment_targets = [
        {
            "skill": "Problem solving and code correctness",
            "priority": "high",
            "assessment_method": "coding",
            "reason": (
                "Solve the selected coding problem and explain correctness, "
                "complexity and edge cases."
            ),
        }
    ]

    assessment_targets.extend(
        {
            "skill": name,
            "priority": "high" if index < 2 else "medium",
            "assessment_method": "technical_discussion",
            "reason": evidence,
        }
        for index, (name, _category, evidence) in enumerate(preset["skills"])
    )

    interview_plan = {
        "primary_coding_topic": preset["primary"],
        "secondary_coding_topics": list(preset["secondary"]),
        "coding_difficulty": difficulty,
        "coding_time_minutes": time_budget,
        "assessment_targets": assessment_targets,
        "resume_projects_to_discuss": [],
        "follow_up_areas": list(preset["followups"]),
        "evaluation_dimensions": list(preset["dimensions"]),
        "planning_rationale": (
            f"Deterministic {interview_focus.replace('_', ' ')} practice preset "
            f"for {role} at {difficulty} coding difficulty ({PRESET_VERSION}). "
            "No resume analysis, role-analysis LLM or planning LLM was run."
        ),
    }

    return {
        "resume_analysis": resume_analysis,
        "role_analysis": role_analysis,
        "interview_plan": interview_plan,
    }