import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).parents[1] / "gradio" / "music_cover.py"
SPEC = importlib.util.spec_from_file_location("notagen_music_cover", MODULE_PATH)
music_cover = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = music_cover
SPEC.loader.exec_module(music_cover)


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.body).encode("utf-8")


class MusicCoverRequestTests(unittest.TestCase):
    def test_builds_url_cover_request(self):
        payload = music_cover.build_cover_request(
            model="music-cover",
            prompt="Turn this recording into an orchestral arrangement",
            audio_url="https://example.com/reference.wav",
        )

        self.assertEqual(payload["audio_url"], "https://example.com/reference.wav")
        self.assertEqual(payload["output_format"], "url")
        self.assertEqual(payload["audio_setting"]["format"], "mp3")

    def test_builds_base64_cover_request(self):
        payload = music_cover.build_cover_request(
            model="music-cover-free",
            prompt="Create a quiet acoustic interpretation",
            audio_base64="YWJj",
            duration_seconds=30,
            output_format="hex",
            audio_format="wav",
        )

        self.assertEqual(payload["audio_base64"], "YWJj")
        self.assertEqual(payload["audio_setting"]["format"], "wav")

    def test_rejects_multiple_audio_sources(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            music_cover.build_cover_request(
                model="music-cover",
                prompt="Create a quiet acoustic interpretation",
                audio_url="https://example.com/reference.wav",
                audio_base64="YWJj",
            )

    def test_rejects_out_of_range_duration(self):
        with self.assertRaisesRegex(ValueError, "between 6 and 360"):
            music_cover.build_cover_request(
                model="music-cover",
                prompt="Create a quiet acoustic interpretation",
                audio_base64="YWJj",
                duration_seconds=5,
            )

    def test_rejects_empty_base64_audio(self):
        with self.assertRaisesRegex(ValueError, "contain reference audio"):
            music_cover.build_cover_request(
                model="music-cover",
                prompt="Create a quiet acoustic interpretation",
                audio_base64="",
            )

    def test_feature_id_requires_lyrics(self):
        with self.assertRaisesRegex(ValueError, "lyrics are required"):
            music_cover.build_cover_request(
                model="music-cover",
                prompt="Create a quiet acoustic interpretation",
                cover_feature_id="feature-123",
            )


class MusicCoverClientTests(unittest.TestCase):
    @patch.object(music_cover, "urlopen")
    def test_posts_to_regional_endpoint_and_parses_audio(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(
            {
                "data": {"status": 2, "audio": "https://example.com/cover.mp3"},
                "base_resp": {"status_code": 0, "status_msg": "success"},
            }
        )
        client = music_cover.MusicCoverClient("test-key", region="cn_zh")

        result = client.generate_cover(
            model="music-cover",
            prompt="Turn this recording into an orchestral arrangement",
            audio_url="https://example.com/reference.wav",
            aigc_watermark=True,
        )

        request = mock_urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, music_cover.ENDPOINTS["cn_zh"])
        self.assertTrue(payload["aigc_watermark"])
        self.assertTrue(result.completed)
        self.assertEqual(result.audio, "https://example.com/cover.mp3")

    def test_rejects_failed_response(self):
        with self.assertRaisesRegex(music_cover.MusicCoverError, "quota exceeded"):
            music_cover.parse_cover_response(
                {
                    "data": None,
                    "base_resp": {"status_code": 1001, "status_msg": "quota exceeded"},
                }
            )


if __name__ == "__main__":
    unittest.main()
