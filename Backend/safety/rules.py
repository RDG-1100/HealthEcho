"""Deterministic clinical warning-sign rules and latest-message fallback screen."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from conversation.fact_resolver import canonicalize_symptom, normalize_text
from conversation.schemas import HealthFact
from safety.schemas import UrgencyAssessment

NON_CURRENT_TEMPORAL_STATUSES = frozenset({
    "historical",
    "resolved",
    "hypothetical",
    "quoted",
})

IMMEDIATE_RED_CONCEPTS = frozenset({
    "chest_pain",
    "breathing_difficulty",
    "possible_stroke",
    "loss_of_consciousness",
    "confusion",
    "weakness_or_numbness",
})

AMBER_CONCEPTS = frozenset({
    "vision_change",
    "stiff_neck",
})

RED_FLAG_SLUGS = frozenset({
    "fever",
    "stiff_neck",
    "vomiting",
    "vision_change",
    "weakness_or_numbness",
    "confusion",
})

RAPID_PEAK_VALUES = frozenset({
    "within_seconds_or_minutes",
    "seconds",
    "minutes",
    "within_seconds",
    "within_minutes",
    "instantaneous",
    "rapid",
})


def _is_active_window(fact: HealthFact) -> bool:
    return (
        fact.state != "superseded"
        and fact.temporal_status not in NON_CURRENT_TEMPORAL_STATUSES
    )


def _fact_concept(fact: HealthFact) -> str | None:
    if fact.concept:
        return canonicalize_symptom(fact.concept)
    if fact.category in ("symptom", "associated_symptom") and fact.value != "unknown":
        return canonicalize_symptom(fact.value)
    if fact.symptom:
        return canonicalize_symptom(fact.symptom)
    return None


def _is_present_like(fact: HealthFact) -> bool:
    if fact.presence_status == "present":
        return True
    if fact.presence_status in ("absent", "uncertain", "unknown"):
        return False
    # When presence_status is None on a symptom fact, treat non-unknown reported as present
    return fact.category in ("symptom", "associated_symptom") and fact.answer_status != "unknown"


def _has_rapid_headache_peak(active_facts: list[HealthFact]) -> bool:
    for fact in active_facts:
        if _fact_concept(fact) == "sudden_severe_headache" and _is_present_like(fact):
            if fact.peak_intensity_within_minutes is True:
                return True
        if fact.symptom == "headache" or _fact_concept(fact) == "headache":
            if fact.peak_intensity_within_minutes is True:
                return True
            if fact.slot == "peak_speed" and fact.answer_status == "reported":
                norm = normalize_text(fact.value).replace(" ", "_")
                if norm in RAPID_PEAK_VALUES or any(
                    token in norm for token in ("second", "minute", "instant", "immediately")
                ):
                    if "longer" not in norm and "hour" not in norm and "not" not in norm:
                        return True
    return False


def _has_headache_severe_and_sudden(active_facts: list[HealthFact]) -> tuple[bool, bool]:
    severe = False
    sudden = False
    for fact in active_facts:
        concept = _fact_concept(fact)
        is_headache = fact.symptom == "headache" or concept in ("headache", "sudden_severe_headache")
        if not is_headache:
            continue
        if fact.severity == "severe" or (
            fact.slot == "severity" and normalize_text(fact.value) in ("severe", "very severe", "extremely severe")
        ):
            severe = True
        if fact.sudden_onset is True or (
            fact.slot == "onset_pattern" and normalize_text(fact.value) in ("sudden", "suddenly", "abrupt")
        ):
            sudden = True
        if concept == "sudden_severe_headache" and _is_present_like(fact):
            severe = True
            if fact.sudden_onset is not False:
                sudden = True
    return severe, sudden


def evaluate_rule_triggers(
    facts: Iterable[HealthFact],
) -> tuple[list[str], list[str]]:
    """Return (red_signs, amber_reasons) from canonical HealthFact records."""
    relevant = [fact for fact in facts if _is_active_window(fact)]

    red_signs: list[str] = []
    amber_reasons: list[str] = []
    present_concepts: set[str] = set()

    for fact in relevant:
        concept = _fact_concept(fact)
        if not concept:
            continue
        if fact.category not in ("symptom", "associated_symptom") and concept != "sudden_severe_headache":
            continue

        if _is_present_like(fact):
            present_concepts.add(concept)
            if concept in IMMEDIATE_RED_CONCEPTS and concept not in red_signs:
                red_signs.append(concept)
            elif concept in AMBER_CONCEPTS and concept not in amber_reasons:
                amber_reasons.append(concept)
        elif fact.presence_status == "uncertain":
            if concept in IMMEDIATE_RED_CONCEPTS or concept in AMBER_CONCEPTS or concept == "sudden_severe_headache":
                tag = f"uncertain_{concept}"
                if tag not in amber_reasons:
                    amber_reasons.append(tag)

    # Combination rule: fever + stiff_neck
    if {"fever", "stiff_neck"} <= present_concepts:
        if "fever_and_stiff_neck" not in red_signs:
            red_signs.append("fever_and_stiff_neck")
        if "stiff_neck" in amber_reasons:
            amber_reasons.remove("stiff_neck")

    # Thunderclap / sudden severe headache rule:
    # Requires rapid peak intensity within seconds or minutes (not just sudden onset).
    severe_headache, sudden_headache = _has_headache_severe_and_sudden(relevant)
    rapid_peak = _has_rapid_headache_peak(relevant)
    headache_present = (
        "headache" in present_concepts or "sudden_severe_headache" in present_concepts
    )

    if rapid_peak and (headache_present or severe_headache or sudden_headache):
        if "sudden_severe_headache" not in red_signs:
            red_signs.append("sudden_severe_headache")
    elif severe_headache and sudden_headache:
        if "severe_sudden_headache" not in amber_reasons:
            amber_reasons.append("severe_sudden_headache")

    # Any active severe non-historical symptom elevates to AMBER if not already RED.
    for fact in relevant:
        if (
            (fact.slot == "severity" and normalize_text(fact.value) in ("severe", "very severe", "extremely severe"))
            or fact.severity == "severe"
        ):
            if "severe_symptom" not in amber_reasons:
                amber_reasons.append("severe_symptom")

    return red_signs, amber_reasons


def assess_urgency(facts: Iterable[HealthFact]) -> UrgencyAssessment:
    """Compute experimental urgency metadata from active non-historical facts."""
    active = [
        fact for fact in facts
        if fact.state == "active"
        and fact.temporal_status not in NON_CURRENT_TEMPORAL_STATUSES
    ]

    red_signs, amber_reasons = evaluate_rule_triggers(active)
    if red_signs:
        return UrgencyAssessment(tier="EMERGENCY", reasons=red_signs)

    present_red_flags = sorted({
        _fact_concept(fact)
        for fact in active
        if fact.category in ("symptom", "associated_symptom")
        and _is_present_like(fact)
        and (_fact_concept(fact) in RED_FLAG_SLUGS)
    } - {None})

    if amber_reasons or present_red_flags:
        combined = list(dict.fromkeys([*amber_reasons, *present_red_flags]))
        return UrgencyAssessment(tier="SEE_DOCTOR_TODAY", reasons=combined)

    return UrgencyAssessment(tier="SEE_DOCTOR_IF_NOT_BETTER", reasons=[])


# ---------------------------------------------------------------------------
# Lightweight text fallback ONLY for the latest user message when Sarvam fails
# ---------------------------------------------------------------------------

_FALLBACK_PATTERNS: dict[str, list[str]] = {
    "possible_stroke": [
        r"\bone[- ]sided weakness\b",
        r"\bweakness on (?:my )?(?:left|right) side\b",
        r"\bface is drooping\b|\bfacial drooping\b",
        r"\bslurred speech\b|\bspeech is slurred\b",
        r"\b(?:trouble|difficulty) speaking\b(?!\s+(?:Bengali|Hindi|English)\b)",
        r"\bsudden loss of vision\b",
        r"एक तरफ (?:कमजोरी|सुन्नपन)|चेहरा (?:टेढ़ा|लटक)",
        r"এক পাশে (?:দুর্বলতা|অবশ)|মুখ (?:বেঁকে গেছে|ঝুলে পড়েছে)",
    ],
    "chest_pain": [
        r"\bchest pain\b|\bchest pressure\b|\btightness in my chest\b",
        r"\bchest (?:hurts|is hurting|is painful)\b",
        r"(?:सीने|छाती) में (?:दर्द|दबाव|जकड़न)",
        r"\b(?:seene|chhati) mein dard\b",
        r"(?:বুকে|বুকের) (?:ব্যথা|চাপ|যন্ত্রণা)",
        r"\bbuke betha\b",
    ],
    "breathing_difficulty": [
        r"\b(?:difficulty|trouble) breathing\b|\bstruggling to breathe\b",
        r"\b(?:can't|cannot|unable to) breathe\b|\bshortness of breath\b",
        r"(?:सांस|श्वास) लेने में (?:कष्ट|कठिनाई|दिक्कत|परेशानी)|(?:सांस|श्वास) नहीं ले पा",
        r"\bsaans lene mein (?:dikkat|pareshani|takleef)\b",
        r"শ্বাস নিতে (?:কষ্ট|সমস্যা|অসুবিধা)|শ্বাসকষ্ট",
        r"\bshash nite (?:koshto|oshubidha)\b",
    ],
    "loss_of_consciousness": [
        r"\bpassed out\b|\bi fainted\b|\blost consciousness\b|\bunconscious\b",
        r"बेहोश|अचेत|होश खो|অজ্ঞান|অচেতন|জ্ঞান হার",
    ],
    "sudden_severe_headache": [
        r"\bworst headache(?: of my life)?\b|\bthunderclap headache\b",
        r"\bheadache\b.{0,50}\b(?:reached|hit|became)\b.{0,30}\b(?:worst|maximum|peak|extremely severe)\b.{0,20}\b(?:seconds?|minutes?)\b",
    ],
}

_NEGATION_RE = re.compile(
    r"\b(?:no|not|never|without|don't|do not|didn't|did not|haven't|have not|isn't|is not|am not)\b"
    r"|(?:नहीं|नही|मत|না|নেই|নয়|হয়নি)"
    r"|\b(?:nahi|nahin|na|nei|hoyni)\b",
    re.IGNORECASE,
)
_CLAUSE_BOUNDARY_RE = re.compile(
    r"[,;.!?:।]|(?<!\S)(?:and|but|however|although|और|लेकिन|मगर|এবং|কিন্তু|তবে)(?!\S)",
    re.IGNORECASE,
)
_HISTORICAL_RE = re.compile(
    r"\b(?:used to|history of|previously|in the past|last year|months? ago|years? ago|resolved)\b"
    r"|पहले|पिछले साल|आगे|आগে|গত বছর",
    re.IGNORECASE,
)
_UNCERTAIN_RE = re.compile(
    r"\b(?:maybe|possibly|might|not sure|not certain)\b|शायद|হয়তো|\b(?:shayad|hoyto)\b",
    re.IGNORECASE,
)


def screen_latest_message_fallback(message: str) -> list[str]:
    """Last-resort pattern check on ONLY the latest user message if Sarvam fails."""
    text = unicodedata.normalize("NFC", message).replace("’", "'").replace("‘", "'").lower()
    detected: list[str] = []
    for category, patterns in _FALLBACK_PATTERNS.items():
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                before = _CLAUSE_BOUNDARY_RE.split(text[max(0, match.start() - 60):match.start()])[-1]
                after = _CLAUSE_BOUNDARY_RE.split(text[match.end():match.end() + 50])[0]
                if _NEGATION_RE.search(before) and len(before.split()) <= 5:
                    continue
                if _NEGATION_RE.search(after) and len(after.split()) <= 3:
                    continue
                if _HISTORICAL_RE.search(before) or _HISTORICAL_RE.search(after):
                    continue
                if _UNCERTAIN_RE.search(before) and len(before.split()) <= 5:
                    continue
                detected.append(category)
                break
            else:
                continue
            break
    return sorted(set(detected))
