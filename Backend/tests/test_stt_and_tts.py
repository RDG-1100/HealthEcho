"""Tests for /api/stt and /api/tts endpoints."""

import base64
import io
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile

import main
from api import stt as stt_api
from api import tts as tts_api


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
            patch("api.stt.httpx.AsyncClient", return_value=http_client),
        ):
            result = await main.speech_to_text(
                self.make_upload(b"recorded-audio", "audio/webm;codecs=opus")
            )

        self.assertEqual(result, {"transcript": "Hello there", "language_code": "en-IN"})
        self.assertEqual(
            http_client.post.call_args.kwargs["data"]["language_code"],
            "unknown",
        )
        uploaded_file = http_client.post.call_args.kwargs["files"]["file"]
        self.assertEqual(uploaded_file, ("recording.webm", b"recorded-audio", "audio/webm"))

    async def test_transcription_language_outside_supported_set_falls_back(self):
        response = Mock(status_code=200)
        response.json.return_value = {"transcript": "Hello", "language_code": "ta-IN"}
        http_client = self.make_http_client(response)

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("api.stt.httpx.AsyncClient", return_value=http_client),
        ):
            result = await main.speech_to_text(self.make_upload(b"audio", "audio/webm"))

        self.assertEqual(result["language_code"], "en-IN")

    async def test_rejects_unsupported_audio_format_and_empty_and_oversized(self):
        with patch.object(main, "API_KEY", "test-key"):
            with self.assertRaises(HTTPException) as err1:
                await main.speech_to_text(self.make_upload(b"audio", "application/octet-stream"))
            self.assertEqual(err1.exception.status_code, 400)

            with self.assertRaises(HTTPException) as err2:
                await main.speech_to_text(self.make_upload(b"", "audio/webm"))
            self.assertEqual(err2.exception.status_code, 400)

            oversized = b"a" * (10 * 1024 * 1024 + 1)
            with self.assertRaises(HTTPException) as err3:
                await main.speech_to_text(self.make_upload(oversized, "audio/webm"))
            self.assertEqual(err3.exception.status_code, 413)

    async def test_requires_api_key(self):
        with patch.object(main, "API_KEY", None):
            with self.assertRaises(HTTPException) as err:
                await main.speech_to_text(self.make_upload(b"audio", "audio/webm"))
            self.assertEqual(err.exception.status_code, 500)


class TtsEndpointTests(unittest.TestCase):
    def test_returns_decoded_wav_and_uses_english_by_default(self):
        audio_bytes = b"RIFF-test-audio"
        encoded = base64.b64encode(audio_bytes).decode("ascii")
        response = Mock(status_code=200)
        response.json.return_value = {"audios": [encoded]}

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("api.tts.httpx.post", return_value=response) as post,
        ):
            result = main.text_to_speech(main.TTSRequest(text="Hello"))

        self.assertEqual(result.body, audio_bytes)
        self.assertEqual(result.media_type, "audio/wav")
        self.assertEqual(post.call_args.kwargs["json"]["language_code"], "en-IN")
        self.assertEqual(post.call_args.kwargs["headers"]["api-subscription-key"], "test-key")

    def test_selects_documented_speaker_for_each_supported_language(self):
        response = Mock(status_code=200)
        response.json.return_value = {"audios": [base64.b64encode(b"audio").decode("ascii")]}

        for language_code, speaker in main.TTS_SPEAKERS.items():
            with (
                patch.object(main, "API_KEY", "test-key"),
                patch("api.tts.httpx.post", return_value=response) as post,
            ):
                main.text_to_speech(
                    main.TTSRequest(text="Dynamic test utterance", language_code=language_code)
                )
            self.assertEqual(post.call_args.kwargs["json"]["speaker"], speaker)

    def test_caches_static_fallback_audio(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "audios": [base64.b64encode(b"cached-audio").decode("ascii")]
        }
        static_text = next(iter(tts_api._static_tts_texts("hi-IN")))
        req = main.TTSRequest(text=static_text, language_code="hi-IN")

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("api.tts.httpx.post", return_value=response) as post,
        ):
            first = main.text_to_speech(req)
            second = main.text_to_speech(req)

        self.assertEqual(first.body, b"cached-audio")
        self.assertEqual(second.body, b"cached-audio")
        self.assertEqual(post.call_count, 1)

    def test_rejects_missing_key_and_provider_failures(self):
        with patch.object(main, "API_KEY", None):
            with self.assertRaises(HTTPException) as err:
                main.text_to_speech(main.TTSRequest(text="Hello"))
            self.assertEqual(err.exception.status_code, 500)

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("api.tts.httpx.post", return_value=Mock(status_code=503)),
        ):
            with self.assertRaises(HTTPException) as err2:
                main.text_to_speech(main.TTSRequest(text="Hello"))
            self.assertEqual(err2.exception.status_code, 502)

        bad_resp = Mock(status_code=200)
        bad_resp.json.return_value = {"audios": []}
        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("api.tts.httpx.post", return_value=bad_resp),
        ):
            with self.assertRaises(HTTPException) as err3:
                main.text_to_speech(main.TTSRequest(text="Hello"))
            self.assertEqual(err3.exception.status_code, 502)
