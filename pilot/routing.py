"""Deterministic, local Deep Routing. Inspect user questions, never source text or replies."""

import re

DEEP = "inkling"
GPT = "oss-native"

UNCERTAIN = re.compile(
    r"\b(?:maybe|might|not sure|unclear|unknown|could be|not confirmed|don['’]t know|"
    r"still (?:be )?(?:active|pending)|may (?:be|include))\b"
)
RATE = re.compile(r"\b(?:rate|percent(?:age)?|pct|report|publish|terminal)\b|%")
COHORT = re.compile(r"\b(?:fail(?:ure|ed)?|retries|retry|cohort|denominator|count|red|active)\b")
CONFIRMED = re.compile(r"^\s*(?:confirmed|clarified|update)\s*:")
SIMPLE = re.compile(
    r"^(?:please\s+)?(?:define\b|what (?:is|are)\b|what does .* mean\b|"
    r"(?:give|provide) (?:a |one )?short definition\b|extract\b|list (?:the|only)\b|"
    r"summar(?:ize|ise) (?:the|this) (?:attached|document|note)\b)"
)
COMPLEX = re.compile(
    r"\b(?:trace (?:the|this)|root cause|debug|diagnos\w*|investigat\w*|"
    r"trade.?offs?|failure modes?|roll(?:back|out)|reconcil\w*|"
    r"stale|lost|races?|partial|concurrent|incident|saturat\w*|replay)\b"
)
RISK = re.compile(
    r"\b(?:deadlock|concurren\w*|idempoten\w*|lost acknowledg\w*|"
    r"migration|rollback|production|outage|race conditions?|"
    r"optimistic concurrency|distributed|backpressure|failover|"
    r"multi[- ](?:component|service)|data loss|network partition)\b"
)
DESIGN = re.compile(r"\b(?:design|architect\w*|migration|derive a protocol|safe protocol)\b")
FOLLOW = re.compile(r"^\s*(?:and\b|what about\b|why not\b|if\b|suppose\b|could (?:we|i)\b)")


def clarify(question):
    text = question.lower()
    if (
        not CONFIRMED.search(text)
        and UNCERTAIN.search(text)
        and RATE.search(text)
        and COHORT.search(text)
    ):
        return (
            "I need the final outcome counts before giving a rate. "
            "Do the failures count terminal outcomes from the same closed cohort as the denominator?"
        )
    return None


def reason_for_deep(question, role, has_repository=False, previous_question=""):
    text = question.lower().strip()
    if len(text) < 260 and SIMPLE.search(text) and not COMPLEX.search(text):
        return None
    if has_repository and (COMPLEX.search(text) or role in {"Review", "Design"}):
        return "Repository diagnosis needs cross-file evidence."
    if RISK.search(text) and (COMPLEX.search(text) or DESIGN.search(text) or role in {"Design", "Debug", "Review"}):
        return "The failure or rollout involves multiple states and a risk of loss."
    if DESIGN.search(text) and (RISK.search(text) or COMPLEX.search(text)):
        return "The design calls for trade-offs and failure analysis."
    if role == "Debug" and COMPLEX.search(text) and ("\n" in text or len(text) >= 180):
        return "The failure evidence needs a diagnosis and competing explanations."
    if previous_question and FOLLOW.search(text) and RISK.search(previous_question.lower()):
        return "This follows the earlier failure or design analysis."
    return None
