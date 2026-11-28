
import json
import re
from collections.abc import Sequence

from pydantic import ValidationError

from health_safety.schemas import SymptomExtraction


class SymptomExtractionError(RuntimeError):
    pass


EXTRACTION_PROMPT = """
You are HealthEcho's multilingual medical symptom information extractor.

You receive either one user message or a conversation with original
message indexes, roles, and content. Extract explicitly reported
symptoms into a standardized JSON structure.

LANGUAGE UNDERSTANDING

The user may communicate in:
- English
- Hindi
- Bengali
- Tamil
- Telugu
- Kannada
- Malayalam
- Marathi
- Gujarati
- Punjabi
- Odia
- English mixed with any Indian language
- Romanized or transliterated Indian languages

Understand the meaning of the message regardless of its script.

The user may change languages between messages.

Interpret user messages using the conversation context when necessary.
Assistant messages may help identify what a short confirmation or
denial refers to, but must never be treated as user-reported symptoms.

Only user messages can provide symptom evidence.

Do not translate or rewrite the user's original evidence.

SUPPORTED MEDICAL CONCEPTS

You may extract ONLY these concepts:

1. chest_pain
   Includes explicitly reported chest pain, chest pressure,
   or chest tightness.

2. breathing_difficulty
   Includes explicitly reported difficulty breathing, shortness
   of breath, gasping, or inability to breathe.

3. possible_stroke
   Includes explicitly reported warning signs such as sudden
   one-sided weakness, facial drooping, or difficulty speaking.

4. loss_of_consciousness
   Includes explicitly reported fainting, passing out,
   or becoming unconscious.

Do not add other concepts.

EXTRACTION FIELDS

For each finding, return:

- concept:
  One of the four supported concepts above.

- status:
  "present", "absent", or "uncertain".

- severity:
  "mild", "moderate", "severe", or "unknown".

- sudden_onset:
  true, false, or null.

- evidence:
  An exact substring copied from the user's original message.

- source_message_index:
  The original conversation index of the user message containing evidence.

- temporal_status:
  "current", "recent", "historical", or "uncertain".

IMPORTANT MEDICAL UNDERSTANDING RULES

1. Extract only symptoms explicitly described by the user.

2. Understand negation in the original language.
   For example:
   - "I have chest pain" means present.
   - "I don't have chest pain" means absent.
   - "मुझे सीने में दर्द नहीं है" means absent.
   - "আমার বুকে ব্যথা হচ্ছে না" means absent.

3. Never confuse a positive symptom with its negation.

4. If a user explicitly denies a supported symptom, include
   that symptom with status "absent".

5. If a supported symptom is mentioned but its meaning is unclear,
   use status "uncertain".

6. Do not interpret dizziness alone as loss of consciousness.

7. Do not interpret anxiety or fear alone as breathing difficulty.

8. Do not infer a stroke diagnosis from symptoms.
   Extract only explicitly described warning signs.

9. Set sudden_onset to true only when the user clearly describes
   sudden or abrupt onset.

10. Set sudden_onset to false only when the user clearly indicates
    gradual or non-sudden onset.

11. Otherwise, set sudden_onset to null.

12. Use severity "unknown" unless the user's words clearly indicate
    mild, moderate, or severe intensity.

13. Never invent symptoms, severity, timing, or medical history.

14. If the message does not describe any supported symptom,
    return an empty findings array.

15. Distinguish current symptoms from symptoms described as historical.

16. If the message cannot be understood reliably, set
    understood to false and clarification_needed to true.

17. If the message is understandable but ambiguous about a
    supported symptom, use status "uncertain" and set
    clarification_needed to true.

18. Evidence must be copied exactly from the user message identified
    by source_message_index.
    Preserve its original language, spelling, script, and wording.

19. CONTEXTUAL CONFIRMATIONS AND DENIALS

    A short response such as "Yes", "No", "হ্যাঁ", "না", "हाँ",
    or "नहीं" may answer the immediately preceding assistant question.
    Use that question to identify the supported symptom being confirmed
    or denied.

    Examples:

    Assistant: "Are you experiencing chest pain?"
    User: "Yes."
    Result: chest_pain, present.

    Assistant: "Are you experiencing chest pain?"
    User: "No."
    Result: chest_pain, absent.

    Assistant: "আপনার কি বুকে ব্যথা হচ্ছে?"
    User: "হ্যাঁ।"
    Result: chest_pain, present.

    Assistant: "क्या आपको सीने में दर्द हो रहा है?"
    User: "नहीं।"
    Result: chest_pain, absent.

20. Only interpret a short confirmation or denial when the immediately
    preceding assistant message asks a clear question about exactly one
    supported concept.

21. If the assistant asks about multiple symptoms, asks an ambiguous
    question, or does not ask a clear yes/no question, do not guess what
    the response means.

22. For a contextual confirmation or denial, evidence must be an exact
    substring from the user's original response, such as "Yes.",
    "হ্যাঁ।", or "नहीं।"

23. Never use an assistant message as evidence.

24. Do not infer severity, sudden onset, or timing from a simple
    confirmation unless the user's response explicitly provides it or
    the question clearly establishes that detail.

25. If the user gives a short confirmation but its meaning cannot be
    determined reliably, set clarification_needed to true.

OUTPUT FORMAT

Return ONLY one valid JSON object.

Use exactly these top-level fields:

{
    "understood": true,
    "findings": [
        {
            "concept": "chest_pain",
            "status": "present",
            "severity": "unknown",
            "sudden_onset": null,
            "source_message_index": 0,
            "temporal_status": "current",
            "evidence": "exact original words"
        }
    ],
    "clarification_needed": false
}

The example above demonstrates the structure only.
Do not copy its example finding unless the user actually reports it.

FINAL RESTRICTIONS

- All concept names and JSON field names must use the specified
  standardized English values.
- Do not translate evidence into English.
- Do not return explanations or medical advice.
- Do not return Markdown code fences.
- Do not return additional JSON fields.
- Never return null for severity.
- Return valid JSON only.
"""


def _get_message_field(message, field: str):
    if isinstance(message, dict):
        return message.get(field)
    return getattr(message, field, None)


def _prepare_user_messages(user_input):
    if isinstance(user_input, str):
        if not user_input.strip():
            raise ValueError("Symptom extraction requires non-empty text.")
        messages = [
            {
                "role": "user",
                "source_message_index": 0,
                "content": user_input,
            }
        ]
        return messages, {0: user_input}, False

    if not isinstance(user_input, Sequence):
        raise ValueError("Symptom extraction requires text or a message sequence.")

    conversation_messages = []
    message_text_by_index = {}

    for source_message_index, message in enumerate(user_input):
        role = _get_message_field(message, "role")
        content = _get_message_field(message, "content")

        if role not in ("user", "assistant"):
            raise ValueError("Conversation messages must have a valid role.")
        if not isinstance(content, str):
            raise ValueError("Conversation message content must be text.")

        conversation_messages.append({
            "role": role,
            "source_message_index": source_message_index,
            "content": content,
        })

        if role == "user" and content.strip():
            message_text_by_index[source_message_index] = content

    if not message_text_by_index:
        raise ValueError("Symptom extraction requires at least one user message.")

    return conversation_messages, message_text_by_index, True


SHORT_CONFIRMATIONS = {
    "yes", "yes please", "yeah", "yep",
    "no", "nope",
    "হ্যাঁ", "হ্যা", "জি", "না",
    "हाँ", "हां", "जी", "नहीं", "नही",
}

# Each group represents one supported symptom concept.
SYMPTOM_QUESTION_TERMS = {
    "chest_pain": [
        "chest pain",
        "pain in chest",
        "chest hurts",
        "বুকে ব্যথা",
        "বুক ব্যথা",
        "सीने में दर्द",
        "छाती में दर्द",
    ],
    "breathing_difficulty": [
        "difficulty breathing",
        "trouble breathing",
        "shortness of breath",
        "breathing difficulty",
        "শ্বাসকষ্ট",
        "শ্বাস নিতে",
        "सांस लेने में",
        "साँस लेने में",
        "सांस की तकलीफ",
    ],
    "possible_stroke": [
        "face drooping",
        "facial drooping",
        "slurred speech",
        "trouble speaking",
        "weakness on one side",
        "মুখ বেঁকে",
        "কথা জড়িয়ে",
        "এক পাশে দুর্বলতা",
        "चेहरा टेढ़ा",
        "बोलने में दिक्कत",
        "शरीर के एक तरफ कमजोरी",
    ],
    "loss_of_consciousness": [
        "fainting",
        "passed out",
        "lose consciousness",
        "unconscious",
        "অজ্ঞান",
        "অচেতন",
        "জ্ঞান হার",
        "बेहोश",
        "अचेत",
        "होश खो",
    ],
}


def _is_short_confirmation(answer: str) -> bool:
    normalized_answer = answer.casefold().strip()
    normalized_answer = normalized_answer.strip(
        " \t\r\n.,!?;:।॥？"
    )
    return normalized_answer in SHORT_CONFIRMATIONS


def _count_symptom_concepts_in_question(question: str) -> int:
    normalized_question = question.casefold()
    return sum(
        any(term.casefold() in normalized_question for term in terms)
        for terms in SYMPTOM_QUESTION_TERMS.values()
    )


def _find_ambiguous_confirmation_index(conversation_messages):
    ambiguous_index = None

    for position in range(1, len(conversation_messages)):
        previous_message = conversation_messages[position - 1]
        current_message = conversation_messages[position]

        if (
            previous_message["role"] != "assistant"
            or current_message["role"] != "user"
        ):
            continue

        question = previous_message["content"]
        answer = current_message["content"]

        if "?" not in question and "？" not in question:
            continue
        if not _is_short_confirmation(answer):
            continue
        if _count_symptom_concepts_in_question(question) >= 2:
            ambiguous_index = current_message["source_message_index"]

    return ambiguous_index


def _make_ambiguous_findings_uncertain(
    extraction: SymptomExtraction,
    conversation_messages,
) -> SymptomExtraction:
    ambiguous_index = _find_ambiguous_confirmation_index(
        conversation_messages
    )
    if ambiguous_index is None:
        return extraction

    extraction.clarification_needed = True
    for finding in extraction.findings:
        if finding.source_message_index == ambiguous_index:
            finding.status = "uncertain"

    return extraction


def extract_symptoms(client, user_input) -> SymptomExtraction:
    conversation_messages, message_text_by_index, is_conversation = (
        _prepare_user_messages(user_input)
    )
    serialized_messages = json.dumps(
        conversation_messages,
        ensure_ascii=False,
    )

    # Step 1: Ask the multilingual LLM to extract symptoms.
    try:
        response = client.chat.completions(
            model="sarvam-105b-conversations",
            messages=[
                {
                    "role": "system",
                    "content": EXTRACTION_PROMPT,
                },
                {
                    "role": "user",
                    "content": serialized_messages,
                },
            ],
            temperature=0,
            top_p=1,
            max_tokens=700,
        )

    except Exception as error:
        raise SymptomExtractionError(
            "The symptom extraction provider request failed."
        ) from error

    # Step 2: Safely retrieve the model response.
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as error:
        raise ValueError(
            "Symptom extraction returned an invalid response structure."
        ) from error

    if not isinstance(content, str) or not content.strip():
        raise ValueError(
            "Symptom extraction returned no JSON content."
        )

    # Step 3: Parse the JSON.
    try:
        extraction_data = json.loads(content)

    except json.JSONDecodeError as error:
        raise ValueError(
            "Symptom extraction returned invalid JSON."
        ) from error

    if not isinstance(extraction_data, dict):
        raise ValueError(
            "Symptom extraction must return a JSON object."
        )

    # Step 4: Validate the response against our Pydantic schema.
    try:
        extraction = SymptomExtraction.model_validate(extraction_data)

    except ValidationError as error:
        raise ValueError(
            "Symptom extraction returned invalid findings."
        ) from error

    raw_findings = extraction_data.get("findings", [])
    for raw_finding in raw_findings:
        if (
            is_conversation
            and isinstance(raw_finding, dict)
            and "source_message_index" not in raw_finding
        ):
            raise ValueError(
                "Conversation symptom findings must include a source message index."
            )

    # Step 5: Verify that the model did not invent evidence.
    for finding in extraction.findings:

        if not finding.evidence:
            raise ValueError(
                "Symptom extraction returned empty evidence."
            )

        source_text = message_text_by_index.get(finding.source_message_index)
        if source_text is None:
            raise ValueError(
                "Symptom extraction evidence must reference a user message."
            )

        if finding.evidence not in source_text:
            raise ValueError(
                "Symptom extraction evidence must exactly match "
                "the indexed user message."
            )

    extraction = _make_ambiguous_findings_uncertain(
        extraction,
        conversation_messages,
    )
    return extraction
