import json
from collections.abc import Sequence

from pydantic import ValidationError

from health_safety.conversation_schemas import HealthContextExtraction


class HealthContextExtractionError(RuntimeError):
    pass


CONVERSATION_EXTRACTION_PROMPT = """
You are HealthEcho's multilingual health information extractor.

Your task is to extract health-related facts explicitly reported by the
user. The conversation may contain English, Bengali, Hindi, Romanized
languages, or code-mixed language.

Extract only these categories:
- symptom
- duration
- onset
- severity
- pattern
- trigger
- relevant_context

RULES:
1. Extract only information explicitly stated by the user.
2. Never invent symptoms, duration, severity, or medical history.
3. Assistant messages provide context only. They are never evidence.
4. Every fact must include an exact substring from the user's original
   message as its evidence.
5. Set source_message_index to the original index of the user message
   containing the evidence.
6. Preserve the user's original words in evidence. Do not translate or
   paraphrase evidence.
7. If a short user response is clear only from the assistant's question,
   extract the fact only when that question clearly establishes the fact.
   The evidence must still come from the user's response.
8. If no health-related facts are explicitly reported, return an empty
   facts array.
9. If the user's meaning cannot be understood reliably, set understood
   to false and clarification_needed to true.
10. Do not provide medical advice, explanations, or extra fields.

Return ONLY one valid JSON object with exactly these top-level fields:
{
    "understood": true,
    "facts": [
        {
            "category": "symptom",
            "value": "chest pain",
            "evidence": "My chest hurts",
            "source_message_index": 0
        }
    ],
    "clarification_needed": false
}

The example demonstrates the structure only. Do not copy its fact unless
the user actually reports it. Return valid JSON only, without Markdown.
"""


def _get_message_field(message, field: str):
    if isinstance(message, dict):
        return message.get(field)
    return getattr(message, field, None)


def _prepare_conversation(user_input):
    if isinstance(user_input, str):
        if not user_input.strip():
            raise ValueError(
                "Health context extraction requires non-empty text."
            )
        return (
            [{
                "role": "user",
                "source_message_index": 0,
                "content": user_input,
            }],
            {0: user_input},
            False,
        )

    if not isinstance(user_input, Sequence):
        raise ValueError(
            "Health context extraction requires text or a message sequence."
        )

    conversation_messages = []
    user_text_by_index = {}

    for source_message_index, message in enumerate(user_input):
        role = _get_message_field(message, "role")
        content = _get_message_field(message, "content")

        if role not in ("user", "assistant"):
            raise ValueError(
                "Conversation messages must have a valid role."
            )
        if not isinstance(content, str):
            raise ValueError("Conversation message content must be text.")

        conversation_messages.append({
            "role": role,
            "source_message_index": source_message_index,
            "content": content,
        })

        if role == "user" and content.strip():
            user_text_by_index[source_message_index] = content

    if not user_text_by_index:
        raise ValueError(
            "Health context extraction requires at least one user message."
        )

    return conversation_messages, user_text_by_index, True


def extract_health_context(client, user_input) -> HealthContextExtraction:
    conversation_messages, user_text_by_index, is_conversation = (
        _prepare_conversation(user_input)
    )
    serialized_messages = json.dumps(
        conversation_messages,
        ensure_ascii=False,
    )

    try:
        response = client.chat.completions(
            model="sarvam-105b-conversations",
            messages=[
                {
                    "role": "system",
                    "content": CONVERSATION_EXTRACTION_PROMPT,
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
        raise HealthContextExtractionError(
            "The health context extraction provider request failed."
        ) from error

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as error:
        raise ValueError(
            "Health context extraction returned an invalid response structure."
        ) from error

    if not isinstance(content, str) or not content.strip():
        raise ValueError(
            "Health context extraction returned no JSON content."
        )

    try:
        extraction_data = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError(
            "Health context extraction returned invalid JSON."
        ) from error

    if not isinstance(extraction_data, dict):
        raise ValueError(
            "Health context extraction must return a JSON object."
        )

    try:
        extraction = HealthContextExtraction.model_validate(extraction_data)
    except ValidationError as error:
        raise ValueError(
            "Health context extraction returned invalid facts."
        ) from error

    raw_facts = extraction_data.get("facts", [])
    for raw_fact in raw_facts:
        if (
            is_conversation
            and isinstance(raw_fact, dict)
            and "source_message_index" not in raw_fact
        ):
            raise ValueError(
                "Conversation facts must include a source message index."
            )

    for fact in extraction.facts:
        source_text = user_text_by_index.get(fact.source_message_index)
        if source_text is None:
            raise ValueError(
                "Health context evidence must reference a user message."
            )
        if fact.evidence not in source_text:
            raise ValueError(
                "Health context evidence must exactly match "
                "the indexed user message."
            )

    return extraction
