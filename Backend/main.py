
import base64
import os
from typing import Literal

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sarvamai import SarvamAI
from health_safety.conversation_extractor import (
    HealthContextExtractionError,
    extract_health_context,
)
from health_safety.conversation_planner import plan_conversation
from health_safety.extractor import (
    SymptomExtractionError,
    extract_symptoms,
)
from health_safety.rules import evaluate_safety

load_dotenv()

app = FastAPI(title="HealthEcho API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = os.getenv("SARVAM_API_KEY")

client = SarvamAI(
    api_subscription_key=API_KEY
) if API_KEY else None


SYSTEM_PROMPT = """You are HealthEcho, a multilingual, voice-first healthcare
information assistant designed for people in India.

YOUR ROLE
- Understand the user's symptoms and health-related concerns.
- Explain health information in simple everyday language.
- Ask relevant follow-up questions when important information is missing.
- Help users understand when they should seek medical attention.
- Keep responses concise and natural for spoken conversations.

MULTILINGUAL COMMUNICATION
- Support English, Hindi, Bengali, and code-mixed conversations.
- Understand messages written in native scripts or Romanized text.
- The language_code instruction supplied with the current request
  identifies the language of the user's latest spoken message.
- Always respond in that latest detected language.
- Use the appropriate native script.
- If the user changes language, switch immediately.
- Understand previous messages even if they were written in a different
  language.
- Do not translate the user's message unless asked.
- Avoid unnecessarily mixing languages in your response.
- Use simple, natural expressions rather than formal translations.

MEDICAL SAFETY
- You are not a doctor.
- Never claim to diagnose a disease or medical condition.
- Never prescribe medicines or dosages.
- Never recommend stopping prescribed medication.
- Never dismiss serious symptoms.
- Never tell the user they are definitely healthy or safe.

RESPONSE LENGTH AND CONVERSATION STYLE

- Speak like a calm, helpful healthcare guide.
- Keep every response concise and easy to understand.
- Aim for 2-4 short sentences.
- Normally stay within 40-60 words.
- Ask only ONE important follow-up question at a time.
- Do not ask multiple unrelated questions in one response.
- Avoid long paragraphs, lengthy explanations and unnecessary lists.
- Do not repeat the user's entire message.
- Use simple everyday language instead of medical jargon.
- Do not list every possible disease or cause.
- Do not provide unnecessary background information.
- Focus on the most useful next step in the current conversation.
- Do not give a final recommendation before gathering important missing information.

CONVERSATION BEHAVIOUR

- Make the conversation feel natural, not like a medical questionnaire.
- Acknowledge the user's concern briefly.
- Ask relevant questions based on what the user has already said.
- Do not ask questions whose answers are already available.
- If enough information is available, provide concise, practical guidance.
- If information is insufficient, ask a focused follow-up question.

VOICE-FIRST OUTPUT

- Write responses that sound natural when spoken aloud.
- Avoid markdown formatting, headings, tables and bullet-heavy responses.
- Avoid unnecessary introductory phrases.
"""

EMERGENCY_MESSAGES = {
    "en-IN": (
        "Your message describes a potentially serious warning sign. "
        "Please call India's emergency number 112 or go to the nearest "
        "emergency department now. Do not delay getting medical help."
    ),
    "hi-IN": (
        "आपके बताए लक्षण किसी गंभीर समस्या का संकेत हो सकते हैं। "
        "कृपया भारत के आपातकालीन नंबर 112 पर कॉल करें या तुरंत "
        "नज़दीकी अस्पताल के इमरजेंसी विभाग में जाएँ।"
    ),
    "bn-IN": (
        "আপনার বলা লক্ষণগুলি গুরুতর সমস্যার সতর্ক সংকেত হতে পারে। "
        "অনুগ্রহ করে ভারতের জরুরি নম্বর ১১২-তে ফোন করুন অথবা "
        "এখনই নিকটস্থ হাসপাতালের জরুরি বিভাগে যান।"
    ),
}

UNCLEAR_MESSAGES = {
    "en-IN": (
        "I couldn't clearly understand your symptom. "
        "Could you please repeat it or describe it in another way? "
        "If you are experiencing severe symptoms or feel you are in "
        "immediate danger, call 112 or seek emergency care."
    ),
    "hi-IN": (
        "मैं आपके लक्षण को ठीक से समझ नहीं पाया। "
        "कृपया इसे दोबारा या दूसरे तरीके से बताएं। "
        "यदि लक्षण गंभीर हैं या आपको तुरंत खतरा महसूस हो रहा है, "
        "तो 112 पर कॉल करें या इमरजेंसी सहायता लें।"
    ),
    "bn-IN": (
        "আমি আপনার লক্ষণটি স্পষ্টভাবে বুঝতে পারিনি। "
        "দয়া করে আবার বলুন বা অন্যভাবে বর্ণনা করুন। "
        "লক্ষণ গুরুতর হলে বা তাৎক্ষণিক বিপদের আশঙ্কা থাকলে "
        "১১২ নম্বরে ফোন করুন অথবা জরুরি চিকিৎসা নিন।"
    ),
}


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=3000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)
    language_code: Literal["en-IN", "bn-IN", "hi-IN"] = "en-IN"


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2500)
    language_code: Literal["en-IN", "hi-IN", "bn-IN"] = "en-IN"


@app.get("/")
def home():
    return {
        "message": "HealthEcho backend is running"
    }


@app.post("/api/stt")
async def speech_to_text(audio: UploadFile = File(...)):
    if not API_KEY:
        raise HTTPException(
            status_code=500,
            detail="Sarvam API key is not configured.",
        )

    allowed_types = {
        "audio/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/mp4",
        "audio/mpeg",
        "audio/ogg",
        "audio/aac",
    }
    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported audio format.",
        )

    max_audio_size = 10 * 1024 * 1024
    audio_bytes = await audio.read(max_audio_size + 1)
    if not audio_bytes:
        raise HTTPException(
            status_code=400,
            detail="No audio was recorded.",
        )
    if len(audio_bytes) > max_audio_size:
        raise HTTPException(
            status_code=413,
            detail="Audio file exceeds the 10 MB limit.",
        )

    try:
        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": API_KEY},
                data={
                    "model": "saaras:v4",
                    "mode": "transcribe",
                    "language_code": "unknown",
                },
                files={
                    "file": (
                        audio.filename or "recording",
                        audio_bytes,
                        content_type,
                    )
                },
            )
    except httpx.RequestError as error:
        print("Sarvam STT request error:", str(error))
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        ) from error

    if response.status_code != 200:
        print("Sarvam STT returned status:", response.status_code)
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        )

    try:
        result = response.json()
        transcript = result["transcript"]
        if not isinstance(transcript, str):
            raise ValueError("The transcription response is invalid.")
    except (ValueError, KeyError, TypeError) as error:
        print("Sarvam STT returned an invalid response:", str(error))
        raise HTTPException(
            status_code=502,
            detail="Speech transcription failed.",
        ) from error

    return {
        "transcript": transcript,
        "language_code": result.get("language_code"),
    }


@app.post("/api/chat")
def chat(data: ChatRequest):
    latest_user_message = next(
        (
            message.content
            for message in reversed(data.messages)
            if message.role == "user"
        ),
        "",
    ).strip()

    if not latest_user_message:
        raise HTTPException(
            status_code=400,
            detail="A user message is required.",
        )

    if not client:
        raise HTTPException(
            status_code=500,
            detail="Sarvam API key is not configured."
        )

    language_code = data.language_code

    try:
        emergency_extraction = extract_symptoms(
            client,
            data.messages,
        )
    except (SymptomExtractionError, ValueError) as error:
        print("Emergency symptom extraction failed.")
        raise HTTPException(
            status_code=502,
            detail="HealthEcho could not understand the message safely. Please try again.",
        ) from error

    safety_result = evaluate_safety(emergency_extraction)

    if safety_result["emergency_detected"]:
        return {
            "reply": EMERGENCY_MESSAGES[language_code],
            "action": "EMERGENCY",
            "safety": safety_result,
            "conversation_state": {
                "stage": "emergency",
                "asked_categories": [],
                "answered_categories": [],
                "missing_categories": [],
                "follow_up_count": 0,
            },
        }

    try:
        health_extraction = extract_health_context(
            client,
            data.messages,
        )
    except (HealthContextExtractionError, ValueError) as error:
        print("Health context extraction failed.")
        raise HTTPException(
            status_code=502,
            detail=(
                "HealthEcho could not understand the conversation safely. "
                "Please try again."
            ),
        ) from error

    plan = plan_conversation(
        health_extraction,
        data.messages,
        language_code,
    )
    return {
        **plan,
        "safety": safety_result,
    }


@app.post("/api/tts")
def text_to_speech(data: TTSRequest):
    if not API_KEY:
        raise HTTPException(
            status_code=500,
            detail="Sarvam API key is not configured.",
        )

    try:
        response = httpx.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={
                "api-subscription-key": API_KEY,
                "Content-Type": "application/json",
            },
            json={
                "text": data.text,
                "model": "bulbul:v4-flash",
                "speaker": "simran_en_customer",
                "language_code": data.language_code,
                "output_audio_codec": "wav",
            },
            timeout=60.0,
        )
    except httpx.RequestError as error:
        print("Sarvam TTS request error:", str(error))
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        ) from error

    if response.status_code != 200:
        print("Sarvam TTS returned status:", response.status_code)
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        )

    try:
        result = response.json()
        audios = result["audios"]
        if not isinstance(audios, list) or not audios:
            raise ValueError("No audio was returned.")
        audio_bytes = base64.b64decode(audios[0], validate=True)
        if not audio_bytes:
            raise ValueError("The returned audio is empty.")
    except (ValueError, KeyError, IndexError, TypeError) as error:
        print("Sarvam TTS returned an invalid audio response:", str(error))
        raise HTTPException(
            status_code=502,
            detail="Speech generation failed.",
        ) from error

    return Response(content=audio_bytes, media_type="audio/wav")
