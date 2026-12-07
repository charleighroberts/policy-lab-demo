"""The stand-in grader. It is a set of rules, not an AI.

It looks for the things the main page asks for: who you brief, what you
authorize, what you hold back, and when. Each criterion counts how many
different signs of that it finds in the move. It cannot tell a wise move from
a foolish one that uses the right words, and the pages say so.
"""
import re
from dataclasses import dataclass

MAX_MOVE_CHARS = 4000
SHORT_MOVE_WORDS = 15

CRITERIA = [
    (
        "Specific actions",
        "Name the concrete steps you are taking, such as what you authorize, deploy, suspend or request.",
        r"authoriz\w*|deploy\w*|order\w*|direct\w*|activat\w*|isolat\w*|restor\w*|suspend\w*|sanction\w*|"
        r"request\w*|convene\w*|patch\w*|disconnect\w*|reinforc\w*|expel\w*|freez\w*|publish\w*|release\w*|"
        r"brief\w*|notif\w*|recall\w*|invok\w*|shut\w*|rotat\w*|mobili[sz]\w*|propos\w*|offer\w*",
    ),
    (
        "Timing and sequencing",
        "Say when each step happens: what comes first, and by which hour or day.",
        r"immediate\w*|within|first|then|next|before|after|by (?:noon|midnight|morning|tonight|tomorrow)|"
        r"\d+\s*(?:hours?|hrs?|days?|minutes?|weeks?)|tonight|tomorrow|deadline|until|once|meanwhile|"
        r"hour|day one|phase",
    ),
    (
        "Coordination and communication",
        "Say who you brief and who you work with: allies, agencies, leaders, the public.",
        r"all(?:y|ies)|nato|president|prime minister|minister\w*|council|cabinet|governor|congress|parliament|"
        r"press|public|media|ambassador\w*|partner\w*|agenc\w*|cisa|fbi|utilit\w*|operator\w*|"
        r"secretary|command\w*|embass\w*|hotline|channel\w*|statement|spokes\w*|counterpart\w*",
    ),
    (
        "Risk and restraint",
        "Say what you hold back and why, and what would change your mind.",
        r"hold\w*|withhold\w*|avoid\w*|unless|if\b|risk\w*|escalat\w*|proportion\w*|reserve\w*|off-ramp\w*|"
        r"not\b|contingen\w*|de-escalat\w*|restrain\w*|miscalculat\w*|refrain\w*|only\b|limit\w*|"
        r"red line\w*|fallback|in case|without",
    ),
]


@dataclass
class Grade:
    score: int
    criteria: list  # [{"name": ..., "score": ...}]
    feedback: str


def grade(move_text):
    """Score a move from 0 to 100 on each criterion; the overall score is the average."""
    text = move_text.lower()
    words = len(re.findall(r"[a-z0-9'-]+", text))
    results = []
    for name, advice, pattern in CRITERIA:
        distinct = {match.group(0) for match in re.finditer(pattern, text)}
        score = min(100, 30 + 12 * len(distinct))
        if words < SHORT_MOVE_WORDS:
            score = min(score, 40)  # a one-line move can't cover much
        results.append({"name": name, "score": score, "advice": advice})

    overall = round(sum(item["score"] for item in results) / len(results))
    strongest = max(results, key=lambda item: item["score"])
    weakest = min(results, key=lambda item: item["score"])
    if words < SHORT_MOVE_WORDS:
        feedback = (
            "This move is very short, so there is little to score. Describe who you brief, what you "
            "authorize, what you hold back, and when."
        )
    elif strongest["score"] == weakest["score"]:
        feedback = f"An even move across the rubric. To raise it: {weakest['advice'][0].lower()}{weakest['advice'][1:]}"
    else:
        feedback = (
            f"Strongest on {strongest['name'].lower()}. Weakest on {weakest['name'].lower()}. "
            f"{weakest['advice']}"
        )
    return Grade(
        score=overall,
        criteria=[{"name": item["name"], "score": item["score"]} for item in results],
        feedback=feedback,
    )
