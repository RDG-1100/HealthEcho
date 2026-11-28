from typing import Literal

from health_safety.conversation_schemas import HealthContextExtraction

Action = Literal["CLARIFY", "ASK", "READY"]

MAX_FOLLOW_UP_QUESTIONS = 4

# These are the core intake fields for this first prototype.
# This is not a clinically validated questionnaire.
QUESTION_ORDER = (
    "symptom",
    "duration",
    "severity",
    "onset",
)

QUESTIONS = {
    "en-IN": {
        "symptom": "What symptom or health concern are you experiencing?",
        "duration": "How long have you been experiencing this?",
        "severity": (
            "How would you describe its severity: mild, moderate, or severe?"
        ),
        "onset": "Did it start suddenly, or did it develop gradually?",
    },
    "hi-IN": {
        "symptom": "आपको कौन-सा लक्षण या स्वास्थ्य संबंधी परेशानी हो रही है?",
        "duration": "आपको यह परेशानी कब से हो रही है?",
        "severity": "यह परेशानी कितनी गंभीर है: हल्की, मध्यम या बहुत गंभीर?",
        "onset": "यह परेशानी अचानक शुरू हुई या धीरे-धीरे बढ़ी?",
    },
    "bn-IN": {
        "symptom": "আপনার কী লক্ষণ বা শারীরিক সমস্যা হচ্ছে?",
        "duration": "কতক্ষণ ধরে আপনার এই সমস্যা হচ্ছে?",
        "severity": "সমস্যাটি কতটা গুরুতর: হালকা, মাঝারি, নাকি খুব গুরুতর?",
        "onset": "সমস্যাটি কি হঠাৎ শুরু হয়েছে, নাকি ধীরে ধীরে হয়েছে?",
    },
}

CLARIFY_MESSAGES = {
    "en-IN": (
        "I couldn't clearly understand that. Could you describe your "
        "symptom or concern in another way?"
    ),
    "hi-IN": (
        "मैं आपकी बात ठीक से समझ नहीं पाया। कृपया अपने लक्षण या परेशानी "
        "को दूसरे तरीके से बताएं।"
    ),
    "bn-IN": (
        "আমি আপনার কথাটি স্পষ্টভাবে বুঝতে পারিনি। অনুগ্রহ করে আপনার "
        "লক্ষণ বা সমস্যাটি অন্যভাবে বলুন।"
    ),
}

READY_MESSAGES = {
    "en-IN": (
        "Thanks. I have the initial information. The trusted health "
        "information step is not connected yet, so I can't provide "
        "verified guidance right now."
    ),
    "hi-IN": (
        "धन्यवाद। शुरुआती जानकारी मिल गई है। "
        "विश्वसनीय स्वास्थ्य जानकारी वाला चरण अभी जुड़ा नहीं है, "
        "इसलिए मैं अभी सत्यापित मार्गदर्शन नहीं दे सकता।"
    ),
    "bn-IN": (
        "ধন্যবাদ। প্রাথমিক তথ্য পাওয়া গেছে। "
        "বিশ্বস্ত স্বাস্থ্য-তথ্যের ধাপটি এখনও যুক্ত করা হয়নি, "
        "তাই এখনই যাচাইকৃত নির্দেশনা দিতে পারছি না।"
    ),
}


def _message_field(message, field: str):
    if isinstance(message, dict):
        return message.get(field)
    return getattr(message, field, None)


def _conversation_questions(conversation):
    questions_to_categories = {
        question: category
        for language_questions in QUESTIONS.values()
        for category, question in language_questions.items()
    }
    asked = []
    question_count = 0

    for message in conversation:
        if _message_field(message, "role") != "assistant":
            continue
        content = _message_field(message, "content")
        if not isinstance(content, str):
            continue
        category = questions_to_categories.get(content.strip())
        if category:
            question_count += 1
            if category not in asked:
                asked.append(category)

    return asked, question_count


def plan_conversation(
    extraction: HealthContextExtraction,
    conversation,
    language_code: str = "en-IN",
) -> dict:
    language_code = language_code if language_code in QUESTIONS else "en-IN"
    answered_categories = {
        fact.category for fact in extraction.facts
    }.intersection(QUESTION_ORDER)
    ordered_answered = [
        category
        for category in QUESTION_ORDER
        if category in answered_categories
    ]
    missing_categories = [
        category
        for category in QUESTION_ORDER
        if category not in answered_categories
    ]
    asked_categories, follow_up_count = _conversation_questions(conversation)

    if not extraction.understood or extraction.clarification_needed:
        return {
            "action": "CLARIFY",
            "reply": CLARIFY_MESSAGES[language_code],
            "conversation_state": {
                "stage": "clarification",
                "asked_categories": asked_categories,
                "answered_categories": ordered_answered,
                "missing_categories": missing_categories,
                "follow_up_count": follow_up_count,
            },
        }

    if not missing_categories or follow_up_count >= MAX_FOLLOW_UP_QUESTIONS:
        return {
            "action": "READY",
            "reply": READY_MESSAGES[language_code],
            "conversation_state": {
                "stage": "ready",
                "asked_categories": asked_categories,
                "answered_categories": ordered_answered,
                "missing_categories": missing_categories,
                "follow_up_count": follow_up_count,
            },
        }

    next_category = missing_categories[0]
    if next_category not in asked_categories:
        asked_categories.append(next_category)

    return {
        "action": "ASK",
        "reply": QUESTIONS[language_code][next_category],
        "conversation_state": {
            "stage": "intake",
            "asked_categories": asked_categories,
            "answered_categories": ordered_answered,
            "missing_categories": missing_categories,
            "follow_up_count": follow_up_count + 1,
        },
    }
