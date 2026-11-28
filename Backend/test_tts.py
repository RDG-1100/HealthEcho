import base64
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

import main


class TtsEndpointTests(unittest.TestCase):
    def test_returns_decoded_wav_and_uses_english_by_default(self):
        audio_bytes = b"RIFF-test-audio"
        encoded_audio = base64.b64encode(audio_bytes).decode("ascii")
        response = Mock(status_code=200)
        response.json.return_value = {"audios": [encoded_audio]}

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("main.httpx.post", return_value=response) as post,
        ):
            result = main.text_to_speech(main.TTSRequest(text="Hello"))

        self.assertEqual(result.body, audio_bytes)
        self.assertEqual(result.media_type, "audio/wav")
        self.assertEqual(
            post.call_args.kwargs["json"]["language_code"],
            "en-IN",
        )
        self.assertEqual(
            post.call_args.kwargs["headers"]["api-subscription-key"],
            "test-key",
        )

    def test_rejects_request_when_api_key_is_missing(self):
        with patch.object(main, "API_KEY", None):
            with self.assertRaises(HTTPException) as error:
                main.text_to_speech(main.TTSRequest(text="Hello"))

        self.assertEqual(error.exception.status_code, 500)

    def test_returns_gateway_error_for_provider_failure(self):
        response = Mock(status_code=503)

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("main.httpx.post", return_value=response),
        ):
            with self.assertRaises(HTTPException) as error:
                main.text_to_speech(main.TTSRequest(text="Hello"))

        self.assertEqual(error.exception.status_code, 502)

    def test_returns_gateway_error_when_provider_returns_no_audio(self):
        response = Mock(status_code=200)
        response.json.return_value = {"audios": []}

        with (
            patch.object(main, "API_KEY", "test-key"),
            patch("main.httpx.post", return_value=response),
        ):
            with self.assertRaises(HTTPException) as error:
                main.text_to_speech(main.TTSRequest(text="Hello"))

        self.assertEqual(error.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
