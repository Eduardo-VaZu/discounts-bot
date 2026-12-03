"""Reads what an administrator types for a topic: <min>-<max> <name>[: <word>, <word>]."""

import re
from dataclasses import dataclass

# A topic name holds 128 characters in Telegram; the title takes up to 9 of them for the range.
LABEL_MAX = 100
SPEC = re.compile(r"(\d{1,2})-(\d{1,2})\s+([^:]+?)\s*(?::(.*))?")


@dataclass(frozen=True)
class TopicSpec:
    min_percent: int
    max_percent: int
    label: str
    # Empty: every category.
    categories: tuple[str, ...]


def parse_topic_spec(text: str) -> TopicSpec | None:
    """None when the text is not a spec: the range must go up, from 1% to 99%."""
    found = SPEC.fullmatch(text.strip())
    if found is None:
        return None
    low, high, label = int(found[1]), int(found[2]), found[3].strip()
    if not 1 <= low <= high <= 99 or not label or len(label) > LABEL_MAX:
        return None
    words = tuple(w.strip() for w in (found[4] or "").split(",") if w.strip())
    return TopicSpec(min_percent=low, max_percent=high, label=label, categories=words)


def topic_title(spec: TopicSpec) -> str:
    """The name the topic has in the group, like "80 a 99% Tecno"."""
    return f"{spec.min_percent} a {spec.max_percent}% {spec.label}"
