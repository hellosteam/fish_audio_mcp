import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


def test_legacy_stdio_from_unrelated_directory(tmp_path: Path):
    server = Path(__file__).resolve().parents[1] / "server.py"
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(server)],
        cwd=tmp_path,
        env={"FISH_API_KEY": "offline-test-key"},
    )

    async def exercise_client():
        # Legacy mode performs initialize + notifications/initialized over stdio.
        async with Client(params, mode="legacy", read_timeout_seconds=15) as client:
            tools = (await client.list_tools()).tools
            tts = next(tool for tool in tools if tool.name == "text_to_speech")
            assert tts.input_schema["required"] == ["text"]
            assert tts.input_schema["properties"]["format"]["default"] == "mp3"

            result = await client.call_tool(tts.name, {"text": "测试", "format": "exe"})
            assert result.is_error
            assert "format" in result.content[0].text
            assert "offline-test-key" not in result.content[0].text

    asyncio.run(exercise_client())
