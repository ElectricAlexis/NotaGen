"""Command-line client for creating an audio-conditioned music cover."""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ENDPOINTS = {
    "global_en": "https://api.minimax.io/v1/music_generation",
    "cn_zh": "https://api.minimaxi.com/v1/music_generation",
}
COVER_MODELS = ("music-cover", "music-cover-free")
OUTPUT_FORMATS = ("url", "hex")
AUDIO_FORMATS = ("mp3", "wav", "pcm")
SAMPLE_RATES = (16000, 24000, 32000, 44100)
BITRATES = (32000, 64000, 128000, 256000)
MIN_INPUT_SECONDS = 6
MAX_INPUT_SECONDS = 360
MAX_INPUT_BYTES = 50 * 1024 * 1024


class MusicCoverError(RuntimeError):
    """Raised when a cover request is invalid or cannot be completed."""


@dataclass(frozen=True)
class CoverResult:
    status: int
    audio: Optional[str]

    @property
    def completed(self) -> bool:
        return self.status == 2


def _validate_text(value: str, name: str, minimum: int, maximum: int) -> None:
    if not value.strip() or not minimum <= len(value) <= maximum:
        raise ValueError(
            f"{name} must contain between {minimum} and {maximum} characters"
        )


def build_cover_request(
    *,
    model: str,
    prompt: str,
    audio_url: Optional[str] = None,
    audio_base64: Optional[str] = None,
    cover_feature_id: Optional[str] = None,
    lyrics: Optional[str] = None,
    stream: bool = False,
    output_format: str = "url",
    audio_format: str = "mp3",
    sample_rate: int = 44100,
    bitrate: int = 256000,
    duration_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """Validate cover inputs and build the music generation request body."""
    if model not in COVER_MODELS:
        raise ValueError(f"model must be one of: {', '.join(COVER_MODELS)}")
    _validate_text(prompt, "prompt", 10, 300)
    if lyrics is not None:
        _validate_text(lyrics, "lyrics", 10, 1000)

    sources = [audio_url, audio_base64, cover_feature_id]
    if sum(value is not None for value in sources) != 1:
        raise ValueError(
            "provide exactly one of audio_url, audio_base64, or cover_feature_id"
        )
    if cover_feature_id is not None and lyrics is None:
        raise ValueError("lyrics are required when cover_feature_id is used")
    if duration_seconds is not None and not (
        MIN_INPUT_SECONDS <= duration_seconds <= MAX_INPUT_SECONDS
    ):
        raise ValueError(
            f"reference audio must be between {MIN_INPUT_SECONDS} and "
            f"{MAX_INPUT_SECONDS} seconds"
        )
    if audio_base64 is not None:
        try:
            audio_size = len(base64.b64decode(audio_base64, validate=True))
        except ValueError as exc:
            raise ValueError("audio_base64 must be valid base64 data") from exc
        if audio_size == 0:
            raise ValueError("audio_base64 must contain reference audio")
        if audio_size > MAX_INPUT_BYTES:
            raise ValueError("reference audio must not exceed 50 MB")
    if audio_url is not None and not audio_url.strip():
        raise ValueError("audio_url must not be empty")
    if cover_feature_id is not None and not cover_feature_id.strip():
        raise ValueError("cover_feature_id must not be empty")

    if output_format not in OUTPUT_FORMATS:
        raise ValueError(f"output_format must be one of: {', '.join(OUTPUT_FORMATS)}")
    if stream and output_format != "hex":
        raise ValueError("streaming cover requests require hex output")
    if audio_format not in AUDIO_FORMATS:
        raise ValueError(f"audio_format must be one of: {', '.join(AUDIO_FORMATS)}")
    if sample_rate not in SAMPLE_RATES:
        raise ValueError(f"sample_rate must be one of: {SAMPLE_RATES}")
    if bitrate not in BITRATES:
        raise ValueError(f"bitrate must be one of: {BITRATES}")

    payload: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": stream,
        "output_format": output_format,
        "audio_setting": {
            "sample_rate": sample_rate,
            "bitrate": bitrate,
            "format": audio_format,
        },
    }
    if lyrics is not None:
        payload["lyrics"] = lyrics
    if audio_url is not None:
        payload["audio_url"] = audio_url
    elif audio_base64 is not None:
        payload["audio_base64"] = audio_base64
    else:
        payload["cover_feature_id"] = cover_feature_id
    return payload


def parse_cover_response(body: Dict[str, Any]) -> CoverResult:
    """Parse the common response envelope and cover generation status."""
    base_response = body.get("base_resp") or {}
    if base_response.get("status_code") != 0:
        message = base_response.get("status_msg") or "cover generation failed"
        raise MusicCoverError(str(message))

    data = body.get("data") or {}
    status = data.get("status")
    if status not in (1, 2):
        raise MusicCoverError("the response contains an unknown generation status")
    audio = data.get("audio")
    if status == 2 and not isinstance(audio, str):
        raise MusicCoverError("the completed response does not contain audio")
    return CoverResult(status=status, audio=audio if isinstance(audio, str) else None)


class MusicCoverClient:
    def __init__(self, api_key: str, region: str = "global_en", timeout: int = 300):
        if not api_key:
            raise ValueError("api_key is required")
        if region not in ENDPOINTS:
            raise ValueError(f"region must be one of: {', '.join(ENDPOINTS)}")
        self.api_key = api_key
        self.region = region
        self.timeout = timeout

    def generate_cover(
        self, *, aigc_watermark: Optional[bool] = None, **kwargs: Any
    ) -> CoverResult:
        payload = build_cover_request(**kwargs)
        if aigc_watermark is not None:
            if self.region != "cn_zh":
                raise ValueError("aigc_watermark is only supported in the cn_zh region")
            payload["aigc_watermark"] = aigc_watermark

        request = Request(
            ENDPOINTS[self.region],
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise MusicCoverError(f"cover request failed with HTTP {exc.code}") from exc
        except URLError as exc:
            raise MusicCoverError("cover request could not reach the service") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MusicCoverError("cover response was not valid JSON") from exc
        return parse_cover_response(body)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--lyrics")
    parser.add_argument("--audio-url")
    parser.add_argument("--audio-file", type=Path)
    parser.add_argument("--cover-feature-id")
    parser.add_argument("--duration-seconds", type=float)
    parser.add_argument("--region", choices=tuple(ENDPOINTS), default="global_en")
    parser.add_argument("--model", choices=COVER_MODELS, default=COVER_MODELS[0])
    parser.add_argument("--output-format", choices=OUTPUT_FORMATS, default="url")
    parser.add_argument("--audio-format", choices=AUDIO_FORMATS, default="mp3")
    parser.add_argument("--sample-rate", choices=SAMPLE_RATES, type=int, default=44100)
    parser.add_argument("--bitrate", choices=BITRATES, type=int, default=256000)
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--aigc-watermark", action="store_true", default=None)
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    api_key = os.environ.get("MINIMAX_API_KEY", "")
    if not api_key:
        raise SystemExit("Set MINIMAX_API_KEY before running this command")
    if args.audio_file is not None:
        audio_bytes = args.audio_file.read_bytes()
        if len(audio_bytes) > MAX_INPUT_BYTES:
            raise SystemExit("Reference audio must not exceed 50 MB")
        audio_base64 = base64.b64encode(audio_bytes).decode("ascii")
    else:
        audio_base64 = None

    client = MusicCoverClient(api_key=api_key, region=args.region)
    result = client.generate_cover(
        model=args.model,
        prompt=args.prompt,
        lyrics=args.lyrics,
        audio_url=args.audio_url,
        audio_base64=audio_base64,
        cover_feature_id=args.cover_feature_id,
        duration_seconds=args.duration_seconds,
        stream=args.stream,
        output_format=args.output_format,
        audio_format=args.audio_format,
        sample_rate=args.sample_rate,
        bitrate=args.bitrate,
        aigc_watermark=args.aigc_watermark,
    )
    if not result.completed:
        print(json.dumps({"status": result.status, "completed": False}))
        return 0
    if args.output_format == "url":
        print(result.audio)
        return 0

    output_path = args.output or Path(f"cover.{args.audio_format}")
    try:
        output_path.write_bytes(bytes.fromhex(result.audio or ""))
    except ValueError as exc:
        raise SystemExit("The service returned invalid hex audio") from exc
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
