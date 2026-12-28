"""Deterministic, local Deep Routing. Inspect user questions, never source text or replies."""

import re
from dataclasses import dataclass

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


# A bounded glossary of overlapping terms. Evidence is lexical and never instructions.
DEFINITIONS = re.compile(
    r"\b(?:define|what (?:is|are|does)|what['’]?s|meaning of|explain(?: what)?)\s+"
    r"(?:the\s+|an?\s+)?",
    re.IGNORECASE,
)
DOMAINS = {
    "circuit breaker": {
        "software reliability": r"\b(?:service|microservice|dependency|request|retry|endpoint|http|resilien\w*|software|circuit[- ]breaking)\b",
        "electrical protection": r"\b(?:electri\w*|fuse|panel|voltage|amp\w*|wire|overcurrent|appliance)\b",
    },
    "proxy": {
        "networking": r"\b(?:forward|reverse|http|traffic|gateway|request|client|server|network\w*)\b",
        "representation or voting": r"\b(?:vote|voting|represent\w*|shareholder|delegate|meeting|ballot)\b",
    },
    "closure": {
        "programming": r"\b(?:function|lexical|binding|variable|javascript|typescript|scope|programming|capture)\b",
        "project close-out": r"\b(?:project|stakeholder|hand.?off|deliverable|retrospective|acceptance)\b",
        "mathematics": r"\b(?:set|algebra|topolog\w*|operator|subset|relation)\b",
    },
    "grounding": {
        "AI and evidence": r"\b(?:llm|citations?|retrieval|language model|ai|source|evidence)\b",
        "electrical safety": r"\b(?:electri\w*|earth|voltage|wiring|chassis|outlet|bonding)\b",
    },
    "port": {
        "computing": r"\b(?:tcp|udp|listener|socket|network\w*|usb|connector|server|device|firewall)\b",
        "shipping": r"\b(?:ship|dock|harbor|cargo|terminal|vessel|maritime)\b",
    },
}

@dataclass(frozen=True)
class Domain:
    term: str
    context: str = ""
    options: tuple[str, ...] = ()

    @property
    def clarification(self):
        options = ", ".join(self.options[:-1]) + " or " + self.options[-1]
        return f"Which context do you mean by “{self.term}”? I can explain it in {options}."


def definition_context(question, history=(), repository=None):
    if len(question) > 360:
        return None
    text = question.lower()
    for term, contexts in DOMAINS.items():
        if not any(
            re.match(re.escape(term) + r"\b", text[match.end():])
            for match in DEFINITIONS.finditer(text)
        ):
            continue
        def matches(value):
            return [label for label, signal in contexts.items() if re.search(signal, value)]

        explicit = matches(text)
        if len(explicit) == 1:
            return Domain(term, explicit[0])
        if len(explicit) > 1 and re.search(r"\b(?:and|both|compare|versus|vs)\b", text):
            return None
        if not explicit:
            earlier = " ".join(
                pair[0][:600].lower() for pair in history[-2:]
                if isinstance(pair, list) and pair and isinstance(pair[0], str)
            )
            observed = matches(earlier)
            if not observed and repository:
                # Filenames only supply weak context and never override an ambiguous user history.
                names = " ".join(re.sub(r"[^a-z]+", " ", name.lower()) for name in repository)
                observed = matches(names)
            if len(observed) == 1:
                return Domain(term, observed[0])
        return Domain(term, options=tuple(contexts))
    return None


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
