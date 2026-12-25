"""Local stdio MCP server for the Fish Audio text-to-speech API."""

import base64
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, BinaryIO, Literal

import httpx2 as httpx
from mcp import types
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field

from credentials import get_api_key

API_URL = "https://api.fish.audio/v1/tts"
PROJECT_DIR = Path(__file__).resolve().parent
INLINE_LIMIT = 2 * 1024 * 1024
AudioFormat = Literal["mp3", "wav", "opus", "pcm"]
Model = Literal["s3-pro-free", "s3-pro", "s2.1-pro", "s2-pro", "drama-3"]
MIME_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "opus": "audio/opus",
    "pcm": "audio/pcm",
}
ERROR_HINTS = {
    400: "请检查文本和音色 ID (reference_id)。",
    401: "密钥无效，请更新 Fish Audio 凭据或 FISH_API_KEY。",
    402: "请检查 API 余额和密钥消费上限。",
    403: "请检查密钥、模型和音色的访问权限。",
    413: "文本过长，请分段合成。",
    422: "请检查合成参数。",
    429: "已达到使用或并发限制，请稍后再试。",
}

mcp = MCPServer("fish-audio", log_level="WARNING")


class SpeechResult(BaseModel):
    file_path: str
    size_bytes: int
    format: AudioFormat
    mime_type: str
    model: Model
    audio_included: bool


def check_response(response: httpx.Response, audio_format: AudioFormat) -> None:
    if response.status_code != 200:
        status = response.status_code
        hint = ERROR_HINTS.get(status, "请检查 Fish Audio 服务状态。")
        raise ToolError(f"Fish Audio HTTP {status}，{hint}")
    mime = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    aliases = {
        "audio/mp3": "audio/mpeg",
        "audio/x-wav": "audio/wav",
        "audio/ogg": "audio/opus",
    }
    if aliases.get(mime, mime) not in (
        MIME_TYPES[audio_format],
        "application/octet-stream",
    ):
        raise ToolError("Fish Audio 返回的音频格式与请求不符。")


def finalize_wav(file: BinaryIO, size: int) -> None:
    # Fish streams a standard 44-byte PCM header with 0xffffff00 as the
    # placeholder data length. Players otherwise report many hours of audio.
    file.seek(0)
    header = file.read(44)
    if size <= 44 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
        raise ToolError("Fish Audio 返回了无效的 WAV 音频。")
    if header[36:44] == b"data\x00\xff\xff\xff":
        file.seek(4)
        file.write((size - 8).to_bytes(4, "little"))
        file.seek(40)
        file.write((size - 44).to_bytes(4, "little"))


async def download(file: BinaryIO, headers: dict[str, str], payload: dict) -> None:
    async with (
        httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15)) as client,
        client.stream("POST", API_URL, headers=headers, json=payload) as response,
    ):
        check_response(response, payload["format"])
        async for chunk in response.aiter_bytes():
            file.write(chunk)


async def synthesize(payload: dict, model: Model) -> tuple[Path, int]:
    try:
        key = get_api_key()
    except (ValueError, RuntimeError) as error:
        raise ToolError(str(error)) from None

    headers = {"Authorization": f"Bearer {key}", "model": model}
    output = Path(os.environ.get("FISH_AUDIO_OUTPUT_DIR") or "output").expanduser()
    directory = (PROJECT_DIR / output).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    # Open before submitting the request. Only publish completely received files.
    part = None
    try:
        with NamedTemporaryFile(
            dir=directory, prefix="speech_", suffix=".part", delete=False
        ) as temp:
            part = Path(temp.name)
            try:
                await download(temp, headers, payload)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                # Only retry a failed connection, never an already submitted POST.
                await download(temp, headers, payload)
            size = temp.tell()
            if not size:
                raise ToolError("Fish Audio 返回了空音频。")
            if payload["format"] == "wav":
                finalize_wav(temp, size)
        path = part.with_suffix(f".{payload['format']}")
        part.rename(path)
        return path, size
    finally:
        if part is not None:
            part.unlink(missing_ok=True)


@mcp.tool(
    title="Fish Audio 文本转语音",
    annotations=types.ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def text_to_speech(
    text: Annotated[str, Field(min_length=1, description="要朗读的原文，可包含中文。")],
    reference_id: Annotated[
        str | None, Field(description="Fish Audio 音色 ID，省略则自动选声。")
    ] = None,
    format: AudioFormat = "mp3",
    speed: Annotated[
        float, Field(ge=0.5, le=2.0, description="语速倍率，1 为正常。")
    ] = 1.0,
    model: Annotated[
        Model, Field(description="默认使用免费开发模型，其他模型会计费。")
    ] = "s3-pro-free",
    include_audio: Annotated[
        bool, Field(description="同时返回不超过 2 MiB 的 MCP 音频块。")
    ] = False,
) -> Annotated[types.CallToolResult, SpeechResult]:
    """将文本发送给 Fish Audio 合成语音，保存到本机，返回文件绝对路径及音频信息。"""
    if not text.strip():
        raise ToolError("text 不能全是空白字符。")
    payload = {"text": text, "format": format, "prosody": {"speed": speed}}
    if reference_id is not None:
        if not reference_id.strip():
            raise ToolError("请提供有效的 reference_id 或省略该参数。")
        payload["reference_id"] = reference_id.strip()

    try:
        path, size = await synthesize(payload, model)
        attach = include_audio and size <= INLINE_LIMIT
        result = SpeechResult(
            file_path=str(path),
            size_bytes=size,
            format=format,
            mime_type=MIME_TYPES[format],
            model=model,
            audio_included=attach,
        )
        content: list[types.ContentBlock] = [
            types.TextContent(text=result.model_dump_json())
        ]
        if attach:
            content.append(
                types.AudioContent(
                    data=base64.b64encode(path.read_bytes()).decode("ascii"),
                    mime_type=result.mime_type,
                )
            )
        return types.CallToolResult(
            content=content, structured_content=result.model_dump()
        )
    except httpx.TimeoutException:
        raise ToolError("Fish Audio 请求超时，请检查网络或缩短文本。") from None
    except httpx.HTTPError:
        raise ToolError("无法完成 Fish Audio 请求，请检查网络连接。") from None
    except OSError:
        raise ToolError("音频文件读写失败，请检查输出目录权限和可用空间。") from None


if __name__ == "__main__":
    mcp.run(transport="stdio")
