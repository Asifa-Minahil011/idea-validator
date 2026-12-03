import re

PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(system|previous) prompt",
    r"you are now [a-z ]+",
    r"system prompt",
    r"</?(system|assistant|user)>",
    r"act as (an? )?[a-z ]+",
]
_rx = re.compile("|".join(PATTERNS), re.IGNORECASE)


def sanitise(text: str) -> tuple[str, int]:
    """Return (clean_text, number_of_blocked_spans)."""
    cleaned, n = _rx.subn("[removed]", text)
    return cleaned, n
