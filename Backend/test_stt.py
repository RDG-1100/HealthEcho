import io
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

from health_safety.conversation_planner import CLARIFY_MESSAGES
from health_safety.conversation_schemas import HealthContextExtraction
from health_safety.schemas import SymptomExtraction, SymptomFinding
import main


class SpeechToTextTests(unittest.IsolatedAsyncioTestCase):
    def make_upload(self, content: bytes, content_type: str) -> UploadFile:
        return UploadFile(
            filename="recording.webm",
            file=io.BytesIO(content),
            headers=Headers({"content-type": content_type}),
        )

    def make_http_client(self, response: Mock) -> AsyncMock:
        http_client = AsyncMock()
        http_client.__aenter__.return_value = http_client
        http_client.__aexit__.return_value = False
        http_client.post.return_value = response
        return http_client

    async def test_transcribes_audio_and_strips_codec_from_content_type(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "transcript": "Hello there",
            "language_code": "en-IN",
        }
        http_client = self.make_http_client(response)

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("main.httpx.AsyncClient", return_value=http_client),
        ):
            result = await main.speech_to_text(
                self.make_upload(b"recorded-audio", "audio/webm;codecs=opus")
            )

        self.assertEqual(result, {
            "transcript": "Hello there",
            "language_code": "en-IN",
        })
        self.assertEqual(
            http_client.post.call_args.kwargs["data"]["language_code"],
            "unknown",
        )
        uploaded_file = http_client.post.call_args.kwargs["files"]["file"]
        self.assertEqual(uploaded_file, (
            "recording.webm",
            b"recorded-audio",
            "audio/webm",
        ))

    async def test_rejects_unsupported_audio_format(self):
        with patch.object(main, "API_KEY", "test-key"):
            with self.assertRaises(HTTPException) as error:
                await main.speech_to_text(
                    self.make_upload(b"audio", "application/octet-stream")
                )

        self.assertEqual(error.exception.status_code, 400)

    async def test_rejects_empty_audio(self):
        with patch.object(main, "API_KEY", "test-key"):
            with self.assertRaises(HTTPException) as error:
                await main.speech_to_text(self.make_upload(b"", "audio/webm"))

        self.assertEqual(error.exception.status_code, 400)

    async def test_rejects_audio_larger_than_ten_megabytes(self):
        oversized_audio = b"a" * (10 * 1024 * 1024 + 1)

        with patch.object(main, "API_KEY", "test-key"):
            with self.assertRaises(HTTPException) as error:
                await main.speech_to_text(
                    self.make_upload(oversized_audio, "audio/webm")
                )

        self.assertEqual(error.exception.status_code, 413)

    async def test_requires_api_key(self):
        with patch.object(main, "API_KEY", None):
            with self.assertRaises(HTTPException) as error:
                await main.speech_to_text(
                    self.make_upload(b"audio", "audio/webm")
                )

        self.assertEqual(error.exception.status_code, 500)


class ChatLanguageTests(unittest.TestCase):
    def make_extraction(self, *, status=None, understood=True, clarify=False):
        findings = []
        if status:
            findings.append(SymptomFinding(
                concept="chest_pain",
                status=status,
                evidence="chest pain",
            ))
        return SymptomExtraction(
            understood=understood,
            findings=findings,
            clarification_needed=clarify,
        )

    def make_health_extraction(self, *, understood=True, clarify=False):
        return HealthContextExtraction(
            understood=understood,
            facts=[],
            clarification_needed=clarify,
        )

    def test_selects_language_for_planner_question(self):
        sarvam_client = Mock()
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="I feel dizzy")],
            language_code="bn-IN",
        )

        with (
            patch.object(main, "client", sarvam_client),
            patch.object(
                main,
                "extract_symptoms",
                return_value=self.make_extraction(),
            ) as extract,
            patch.object(
                main,
                "extract_health_context",
                return_value=self.make_health_extraction(),
            ),
        ):
            result = main.chat(request)

        extract.assert_called_once_with(sarvam_client, request.messages)
        self.assertEqual(result["reply"], "আপনার কী লক্ষণ বা শারীরিক সমস্যা হচ্ছে?")
        self.assertEqual(result["action"], "ASK")
        sarvam_client.chat.completions.assert_not_called()

    def test_defaults_chat_language_to_english(self):
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="I feel dizzy")]
        )

        self.assertEqual(request.language_code, "en-IN")

    def test_chat_uses_detected_language_for_emergency_screening(self):
        request = main.ChatRequest(
            messages=[
                main.ChatMessage(role="user", content="I have chest pain.")
            ],
            language_code="en-IN",
        )
        sarvam_client = Mock()

        with (
            patch.object(main, "client", sarvam_client),
            patch.object(
                main,
                "extract_symptoms",
                return_value=self.make_extraction(status="present"),
            ),
        ):
            result = main.chat(request)

        self.assertTrue(result["safety"]["emergency_detected"])
        self.assertIn("112", result["reply"])
        sarvam_client.chat.completions.assert_not_called()

    def test_returns_localized_clarification_without_ai_chat(self):
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="unclear phrase")],
            language_code="hi-IN",
        )
        sarvam_client = Mock()

        with (
            patch.object(main, "client", sarvam_client),
            patch.object(
                main,
                "extract_symptoms",
                return_value=self.make_extraction(),
            ),
            patch.object(
                main,
                "extract_health_context",
                return_value=self.make_health_extraction(
                    understood=False,
                    clarify=True,
                ),
            ),
        ):
            result = main.chat(request)

        self.assertEqual(result["reply"], CLARIFY_MESSAGES["hi-IN"])
        self.assertEqual(result["action"], "CLARIFY")
        self.assertFalse(result["safety"]["emergency_detected"])
        sarvam_client.chat.completions.assert_not_called()

    def test_requests_clarification_for_unclear_health_context(self):
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="Maybe chest pain")]
        )
        sarvam_client = Mock()

        with (
            patch.object(main, "client", sarvam_client),
            patch.object(
                main,
                "extract_symptoms",
                return_value=self.make_extraction(),
            ),
            patch.object(
                main,
                "extract_health_context",
                return_value=self.make_health_extraction(clarify=True),
            ),
        ):
            result = main.chat(request)

        self.assertEqual(result["reply"], CLARIFY_MESSAGES["en-IN"])
        self.assertEqual(result["action"], "CLARIFY")
        sarvam_client.chat.completions.assert_not_called()

    def test_fails_chat_when_symptom_extraction_fails(self):
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="I feel unwell")]
        )

        with (
            patch.object(main, "client", Mock()),
            patch.object(
                main,
                "extract_symptoms",
                side_effect=ValueError("Invalid extraction"),
            ),
        ):
            with self.assertRaises(HTTPException) as error:
                main.chat(request)

        self.assertEqual(error.exception.status_code, 502)

    def test_fails_when_health_context_extraction_returns_error(self):
        sarvam_client = Mock()
        request = main.ChatRequest(
            messages=[main.ChatMessage(role="user", content="I feel dizzy")]
        )

        with (
            patch.object(main, "client", sarvam_client),
            patch.object(
                main,
                "extract_symptoms",
                return_value=self.make_extraction(),
            ),
            patch.object(
                main,
                "extract_health_context",
                side_effect=ValueError("Invalid extraction"),
            ),
        ):
            with self.assertRaises(HTTPException) as error:
                main.chat(request)

        self.assertEqual(error.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
