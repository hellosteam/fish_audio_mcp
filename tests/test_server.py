import asyncio
import base64
import json
import wave
from pathlib import Path

import httpx2 as httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

import server


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setenv("FISH_API_KEY", "offline-key")
    monkeypatch.setenv("FISH_AUDIO_OUTPUT_DIR", str(tmp_path))
    client = httpx.AsyncClient
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(
            200, headers={"content-type": "audio/mpeg"}, content=b"ID3-test"
        )

    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=transport, **kw)
    )
    return requests, transport


def call(**kwargs):
    return asyncio.run(server.mcp.call_tool("text_to_speech", kwargs))


def test_defaults_and_audio(offline, tmp_path):
    requests, _ = offline
    result = call(text="你好，世界！", include_audio=True)
    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == "https://api.fish.audio/v1/tts"
    assert request.headers["authorization"] == "Bearer offline-key"
    assert request.headers["model"] == "s3-pro-free"
    assert json.loads(request.content) == {
        "text": "你好，世界！",
        "format": "mp3",
        "prosody": {"speed": 1.0},
    }
    data = result.structured_content
    assert data == json.loads(result.content[0].text)
    path = Path(data["file_path"])
    assert path.parent == tmp_path and path.suffix == ".mp3"
    assert data["size_bytes"] == path.stat().st_size
    assert data["audio_included"]
    assert result.content[1].mime_type == "audio/mpeg"
    assert base64.b64decode(result.content[1].data) == path.read_bytes() == b"ID3-test"
    assert "offline-key" not in result.model_dump_json()


def test_custom_voice_and_format(offline):
    requests, transport = offline
    # Fish Audio's streaming PCM header followed by ten 16-bit samples.
    header = bytes.fromhex(
        "52494646 24ffffff 57415645 666d7420 10000000 01000100"
        "44ac0000 88580100 02001000 64617461 00ffffff"
    )

    def wav(request):
        requests.append(request)
        return httpx.Response(
            200, headers={"content-type": "audio/wav"}, content=header + bytes(20)
        )

    transport.handler = wav
    result = call(
        text="Test", reference_id="voice-1", speed=1.2, format="wav", model="s3-pro"
    )
    (request,) = requests
    assert request.headers["model"] == "s3-pro"
    assert json.loads(request.content) == {
        "text": "Test",
        "format": "wav",
        "prosody": {"speed": 1.2},
        "reference_id": "voice-1",
    }
    assert result.structured_content["file_path"].endswith(".wav")
    with wave.open(result.structured_content["file_path"], "rb") as audio:
        assert audio.getnframes() == 10
        assert audio.readframes(10) == bytes(20)
    assert not result.structured_content["audio_included"]
    assert len(result.content) == 1


def test_large_audio_is_file_only(monkeypatch):
    monkeypatch.setattr(server, "INLINE_LIMIT", 2)
    result = call(text="大文件", include_audio=True)
    assert not result.structured_content["audio_included"]
    assert len(result.content) == 1
    assert Path(result.structured_content["file_path"]).read_bytes() == b"ID3-test"


@pytest.mark.parametrize(
    "args",
    [
        {"text": " \n"},
        {"text": "ok", "speed": 2.1},
        {"text": "ok", "reference_id": " "},
        {"text": "ok", "format": "../mp3"},
        {"text": "ok", "model": "typo"},
    ],
)
def test_invalid_input_never_sent(offline, args):
    with pytest.raises(ToolError):
        call(**args)
    assert not offline[0]


def test_no_api_key(offline, monkeypatch):
    monkeypatch.setenv("FISH_API_KEY", "")
    with pytest.raises(ToolError, match="FISH_API_KEY"):
        call(text="Hello")
    assert not offline[0]


@pytest.mark.parametrize("status", [400, 401, 402, 403, 429, 500])
def test_http_error_is_sanitized(offline, tmp_path, status):
    _, transport = offline
    transport.handler = lambda request: httpx.Response(
        status, json={"message": "offline-key"}
    )
    with pytest.raises(ToolError, match=str(status)) as exc:
        call(text="Hello")
    assert "offline-key" not in str(exc.value)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("mime", "content"),
    [("application/json", b"{}"), ("audio/mpeg", b""), ("audio/wav", b"RIFF")],
)
def test_invalid_audio(offline, tmp_path, mime, content):
    _, transport = offline
    transport.handler = lambda request: httpx.Response(
        200, headers={"content-type": mime}, content=content
    )
    with pytest.raises(ToolError, match="音频"):
        call(text="Hello")
    assert not list(tmp_path.iterdir())


def test_connection_failure_retried_once(offline):
    requests, transport = offline
    respond = transport.handler

    def flaky(request):
        if not requests:
            requests.append(request)
            raise httpx.ConnectError("handshake failed")
        return respond(request)

    transport.handler = flaky
    result = call(text="Hello")
    assert result.structured_content["size_bytes"] > 0
    assert len(requests) == 2


def test_partial_file_removed_on_timeout(offline, tmp_path):
    requests, transport = offline

    async def broken_stream():
        yield b"partial"
        raise httpx.ReadTimeout("offline-key")

    def timeout(request):
        requests.append(request)
        return httpx.Response(
            200, headers={"content-type": "audio/mpeg"}, content=broken_stream()
        )

    transport.handler = timeout
    with pytest.raises(ToolError, match="超时") as exc:
        call(text="Hello")
    assert "offline-key" not in str(exc.value)
    assert len(requests) == 1
    assert not list(tmp_path.iterdir())
