
import re


TOPIC_ALIASES = {

    "arrays and hash maps": [
        "arrays",
        "hash-map"
    ],

    "arrays and hash map": [
        "arrays",
        "hash-map"
    ],

    "hash maps": ["hash-map"],
    "hash map": ["hash-map"],

    "prefix sum": ["prefix-sum"],
    "prefix sums": ["prefix-sum"],

    "two pointers": ["two-pointers"],

    "sliding window": ["sliding-window"],

    "stacks and queues": [
        "stack",
        "queue"
    ],

    "linked lists": ["linked-list"],

    "binary search": ["binary-search"],

    "dynamic programming": ["dynamic-programming"],

    "trees": ["tree"],
    "graphs": ["graph"],

}


def normalize_topic(topic: str) -> list[str]:

    key = re.sub(
        r"[^a-z0-9]+",
        " ",
        topic.lower()
    ).strip()

    if key in TOPIC_ALIASES:
        return TOPIC_ALIASES[key]

    # Fallback: convert unknown topics to database-style tags.
    slug = re.sub(
        r"-+",
        "-",
        re.sub(r"[^a-z0-9]+", "-", key)
    ).strip("-")

    return [slug] if slug else []


def extract_topics(plan: dict) -> list[str]:

    topics = []

    primary = plan.get("primary_coding_topic", "")

    if primary:
        topics.extend(normalize_topic(primary))

    for secondary in plan.get(
        "secondary_coding_topics", []
    ):
        topics.extend(normalize_topic(secondary))

    return list(dict.fromkeys(topics))
