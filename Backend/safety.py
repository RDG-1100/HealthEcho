import re


# Prototype warning-sign patterns. This is not a clinically validated triage system.
EMERGENCY_PATTERNS = {
    "possible_stroke": {
        "en-IN": [
            r"\bone[- ]sided weakness\b",
            r"\bweakness on (?:my )?(?:left|right) side\b",
            r"\bone[- ]sided numbness\b",
            r"\bnumbness on (?:my )?(?:left|right) side\b",
            r"\bface is drooping\b",
            r"\bfacial drooping\b",
            r"\btrouble speaking\b",
            r"\bslurred speech\b",
            r"\bcan't speak\b",
            r"\bcannot speak\b",
            r"\bsudden loss of vision\b",
            r"\bsuddenly cannot see\b",
            r"\bsudden weakness on (?:the )?one side\b",
        ],
        "hi-IN": [
            r"एक तरफ (?:कमजोरी|सुन्नपन)",
            r"शरीर के एक तरफ (?:कमजोरी|सुन्नपन)",
            r"चेहरा (?:टेढ़ा|लटक|लटक गया)",
            r"चेहरा टेढ़ा हो गया",
            r"बोलने में (?:दिक्कत|परेशानी)",
            r"बोली (?:लड़खड़ा|लड़खड़ा रही)",
            r"अचानक (?:दिखाई देना बंद|दिखना बंद)",
            r"अचानक दिखाई नहीं दे",
        ],
        "bn-IN": [
            r"শরীরের এক পাশে (?:দুর্বলতা|অবশ)",
            r"এক পাশে (?:দুর্বলতা|অবশ)",
            r"মুখ (?:বেঁকে গেছে|ঝুলে পড়েছে)",
            r"কথা বলতে (?:সমস্যা|কষ্ট)",
            r"জড়ানো কথা",
            r"হঠাৎ (?:দেখতে পাচ্ছি না|দৃষ্টিশক্তি হারিয়েছি)",
        ],
    },
    "chest_pain": {
        "en-IN": [
            r"\bchest pain\b",
            r"\bchest pressure\b",
            r"\bpressure in my chest\b",
            r"\btightness in my chest\b",
        ],
        "hi-IN": [
            r"(?:सीने|छाती) में (?:दर्द|दबाव|जकड़न)",
            r"(?:सीने|छाती) में दर्द हो रहा",
        ],
        "bn-IN": [
            r"(?:বুকে|বুকের) (?:ব্যথা|চাপ|যন্ত্রণা)",
            r"বুকে ব্যথা হচ্ছে",
        ],
    },
    "breathing_difficulty": {
        "en-IN": [
            r"\bdifficulty breathing\b",
            r"\btrouble breathing\b",
            r"\bstruggling to breathe\b",
            r"\bcannot breathe\b",
            r"\bcan't breathe\b",
            r"\bunable to breathe\b",
            r"\bshortness of breath\b",
            r"\bsevere difficulty breathing\b",
        ],
        "hi-IN": [
            r"(?:सांस|श्वास) लेने में (?:कष्ट|कठिनाई|दिक्कत|परेशानी)",
            r"(?:सांस|श्वास) नहीं ले पा (?:रहा|रही|रहे)(?: हूं| हूँ| है| हैं)?",
            r"(?:सांस|श्वास) फूल",
        ],
        "bn-IN": [
            r"শ্বাস নিতে (?:কষ্ট|সমস্যা|অসুবিধা)",
            r"শ্বাস নিতে পার(?:ছি|ছে|ছেন|ছিলাম) না",
            r"দম নিতে পার(?:ছি|ছে|ছেন) না",
            r"শ্বাসকষ্ট",
        ],
    },
    "loss_of_consciousness": {
        "en-IN": [
            r"\bpassed out\b",
            r"\bi fainted\b",
            r"\blost consciousness\b",
            r"\bunconscious\b",
        ],
        "hi-IN": [
            r"बेहोश",
            r"अचेत",
            r"होश खो",
        ],
        "bn-IN": [
            r"অজ্ঞান",
            r"অচেতন",
            r"জ্ঞান হার",
        ],
    },
}

EMERGENCY_MESSAGE = (
    "Your symptoms may indicate a medical emergency. "
    "Please call India's emergency number 112 or seek emergency "
    "medical care immediately. Do not drive yourself. "
    "If someone is with you, ask them to help."
)

NEGATION_PATTERN = re.compile(
    r"\b(?:no|not|never|without|don't|do not|"
    r"doesn't|does not|didn't|did not|"
    r"haven't|have not|hasn't|has not|"
    r"isn't|is not|aren't|are not|am not|wasn't|was not)\b"
    r"|"
    r"(?:नहीं\s*(?:है|था|थी|हो रहा|हो रही)|"
    r"नही\s*(?:है|था|थी))"
    r"|"
    r"(?:নেই|নয়|নয়|হয়নি|হয়নি)",
    re.IGNORECASE,
)

CLAUSE_BOUNDARY = re.compile(
    r"[,;.!?:।]|\b(?:and|but|however|although|except|और|लेकिन|मगर|परंतु|"
    r"तथा|এবং|কিন্তু|তবে)\b",
    re.IGNORECASE,
)
UNCERTAINTY_AFTER_NOT = re.compile(
    r"^\s+(?:sure|certain|aware|necessarily)\b",
    re.IGNORECASE,
)


def _is_explicitly_negated(
    text: str,
    symptom_start: int,
    symptom_end: int,
) -> bool:
    preceding_text = text[max(0, symptom_start - 60):symptom_start]
    preceding_clause = CLAUSE_BOUNDARY.split(preceding_text)[-1]
    preceding_cues = list(NEGATION_PATTERN.finditer(preceding_clause))

    if preceding_cues:
        cue = preceding_cues[-1]
        after_cue = preceding_clause[cue.end():]
        cue_text = cue.group().lower()
        if not (
            cue_text == "not"
            and UNCERTAINTY_AFTER_NOT.match(after_cue)
        ):
            words_after_cue = re.findall(r"\b[\w'-]+\b", after_cue)
            if len(words_after_cue) <= 4:
                return True

    following_text = text[symptom_end:symptom_end + 60]
    following_clause = CLAUSE_BOUNDARY.split(following_text)[0]
    following_cues = list(NEGATION_PATTERN.finditer(following_clause))

    if not following_cues:
        return False

    cue = following_cues[0]
    before_cue = following_clause[:cue.start()]
    cue_text = cue.group().lower()
    if (
        cue_text == "not"
        and UNCERTAINTY_AFTER_NOT.match(following_clause[cue.end():])
    ):
        return False

    words_before_cue = re.findall(r"\b[\w'-]+\b", before_cue)
    return len(words_before_cue) <= 2


def screen_emergency(message: str, language_code: str = "en-IN") -> dict:
    text = message.lower()
    detected_signs = []

    for category, language_patterns in EMERGENCY_PATTERNS.items():
        patterns = list(language_patterns.get("en-IN", []))
        if language_code != "en-IN":
            patterns.extend(language_patterns.get(language_code, []))

        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                if not _is_explicitly_negated(
                    text,
                    match.start(),
                    match.end(),
                ):
                    detected_signs.append(category)
                    break
            else:
                continue
            break

    emergency_detected = bool(detected_signs)
    return {
        "emergency_detected": emergency_detected,
        "level": "RED" if emergency_detected else "UNSCREENED",
        "detected_signs": detected_signs,
        "message": EMERGENCY_MESSAGE if emergency_detected else None,
    }
