# Fish Audio MCP

[简体中文](#简体中文) | [English](#english)

## 简体中文

通过本机的 MCP 客户端把文本合成为语音。服务以 `stdio` 方式运行，客户端负责启动 Python 进程。配置好密钥后，只传 `text` 即可生成 MP3，文件保存在项目的 `output/` 目录下。

> **免费模型也需要 Fish Audio API Key。** 如果服务找不到密钥，工具会在发送合成请求前报错。
>
> 调用本项目的 `text_to_speech` 时，省略 `model` 会默认使用 `s3-pro-free`，不扣 API 余额。配置或更换密钥不会改变默认模型。

### 接入客户端

首次使用请先完成[安装与密钥管理](#安装与密钥管理)。以下两个示例都使用 Windows 路径，请将 `command` 和 `args` 中的 `C:/Code/MCP/fish_audio_mcp` 替换为项目的实际绝对路径。

#### Codex（config.toml）

在 Codex IDE 扩展中点击右上角齿轮，选择 **Codex Settings → Open config.toml**。Windows 上也可以直接打开 `%USERPROFILE%\.codex\config.toml`。Codex CLI 和 IDE 扩展共用这份[用户配置](https://developers.openai.com/codex/config-basic/)。

将下面的配置段追加到文件末尾。如果已有 `[mcp_servers.fish-audio]`，请更新原段，避免重复定义。

```toml
[mcp_servers.fish-audio]
command = "C:/Code/MCP/fish_audio_mcp/.venv/Scripts/python.exe"
args = ["C:/Code/MCP/fish_audio_mcp/server.py"]
tool_timeout_sec = 180
```

示例将单次工具调用的超时设为 180 秒，为长文本合成留出时间。若未设置环境变量 `FISH_API_KEY`，服务会读取当前用户保存在 Windows 凭据管理器中的密钥，无需在 `config.toml` 中填写。更多选项见 [Codex MCP 配置说明](https://developers.openai.com/codex/mcp/)。

#### 使用 mcpServers 的 JSON 客户端

在支持 `mcpServers` 的客户端中，将 [mcp-config.json](mcp-config.json) 里的 `fish-audio` 项合并到现有配置中。若客户端提供表单，传输方式选 `stdio`，程序和参数分别填写 `command` 和 `args` 中的路径。

```json
{
  "mcpServers": {
    "fish-audio": {
      "command": "C:/Code/MCP/fish_audio_mcp/.venv/Scripts/python.exe",
      "args": ["C:/Code/MCP/fish_audio_mcp/server.py"]
    }
  }
}
```

#### 验证接入

保存配置后重新加载客户端，确认 `fish-audio` 提供了 `text_to_speech` 工具。可以用这句话测试语音合成。

> 用 Fish Audio 把「欢迎来到今天的节目」读出来，语速设为 0.9，生成 MP3 并给我文件路径。

### 工具参数

| 参数 | 默认值 | 用法 |
| --- | --- | --- |
| `text` | 必填 | 要朗读的文本，不能全为空白。文本会发送到 Fish Audio。 |
| `reference_id` | 省略 | 可从 [Fish Audio 音色库](https://fish.audio/) 复制有权使用的音色 ID。省略时由服务选声。 |
| `format` | `mp3` | 可选 `mp3`、`wav`、`opus`、`pcm`。PCM 是原始采样数据。 |
| `speed` | `1.0` | 语速倍率，范围为 0.5 到 2.0。 |
| `model` | `s3-pro-free` | 其他可选模型为 `s3-pro`、`s2.1-pro`、`s2-pro`、`drama-3`，会消耗付费额度。 |
| `include_audio` | `false` | 设为 `true` 时，大小不超过 2 MiB 的文件还会以 MCP 音频块返回。 |

下面的示例省略了 `model`。调用成功后，可在返回结果中看到 `"model": "s3-pro-free"`。

```json
{
  "text": "欢迎来到今天的节目。",
  "speed": 0.9,
  "format": "mp3",
  "include_audio": true
}
```

每次成功调用都会生成一个独立文件。工具在文本和结构化结果中返回 `file_path`（服务所在机器的绝对路径）、`size_bytes`、`format`、`mime_type`、`model` 和 `audio_included`。大于 2 MiB 的音频仍会完整保存，`audio_included` 为 `false`。能否在对话中播放取决于客户端。

`s3-pro-free` 面向开发和测试，受[公平使用限制](https://docs.fish.audio/developer-guide/models-pricing/pricing-and-rate-limits)。本服务仅在建立连接失败时重试一次，不会因限流自动切换到付费模型。

直接调用 [Fish Audio HTTP 接口](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech) 时，省略 `model` 请求头会默认使用付费的 `s3-pro`。如需免费模型，请像本项目一样显式发送 `model: s3-pro-free`。

### 安装与密钥管理

首次安装或迁移到新目录时，请先安装 Python 3.11 或更高版本和 `uv`。在项目目录中运行以下命令，第二条仅适用于 Windows。

```powershell
uv sync --frozen
.\.venv\Scripts\python.exe credentials.py
```

在 Windows 上，按提示输入密钥，输入时不回显。脚本会创建或更新当前用户 Windows 凭据管理器中的通用凭据 `fish_audio_mcp/FISH_API_KEY`。从同一 Windows 账户启动客户端即可使用。更换密钥时，重新执行第二条命令即可。

所有平台均可通过服务进程的 `FISH_API_KEY` 环境变量提供密钥。该变量优先于 Windows 凭据，设置为空时会报告缺少密钥。不要将密钥写入项目文件、工具参数或对话。Linux 和 macOS 请将客户端的程序路径替换为项目下 `.venv/bin/python` 的绝对路径，并相应更新脚本路径。

可通过服务进程的 `FISH_AUDIO_OUTPUT_DIR` 指定保存目录。相对路径以 `server.py` 所在目录为基准。

### 验证与排错

运行离线测试和代码检查

```powershell
uv run --frozen pytest -q
uv run --frozen ruff check .
```

测试使用模拟 HTTP 响应和占位密钥，不消耗 API 额度。直接运行 `server.py` 时进程会等待客户端通过标准输入发送 MCP 消息。如果客户端没有发现工具，请检查两条绝对路径和所选的 Python 环境。

遇到 HTTP 401 时检查密钥和环境变量，402 时检查账户余额及消费上限，429 时稍后重试。若出现网络错误，请确认服务进程可以通过 HTTPS 访问 `api.fish.audio`。

---

## English

[返回简体中文](#简体中文)

Convert text to speech from your local MCP client. The client starts the Python server and communicates with it over `stdio`. Once you've configured your API key, pass just `text` to generate an MP3 in the project's `output/` directory.

> **Even the free model requires a Fish Audio API key.** If the server can't find a key, the tool returns an error before sending a synthesis request.
>
> When you omit `model` from a `text_to_speech` call, this MCP server defaults to `s3-pro-free`, which uses no paid API credits. Setting or changing your key leaves the default model unchanged.

### Connect your MCP client

If this is your first time using the server, start with [Installation and API keys](#installation-and-api-keys). Both examples below use Windows paths. Replace `C:/Code/MCP/fish_audio_mcp` in both `command` and `args` with the absolute path to your project directory.

#### Codex (config.toml)

In the Codex IDE extension, click the gear icon in the upper-right corner and select **Codex Settings → Open config.toml**. On Windows, you can also open `%USERPROFILE%\.codex\config.toml` directly. The Codex CLI and IDE extension share this [user configuration file](https://developers.openai.com/codex/config-basic/).

Add the following section at the end of the file. If `[mcp_servers.fish-audio]` already exists, update it in place to avoid a duplicate definition.

```toml
[mcp_servers.fish-audio]
command = "C:/Code/MCP/fish_audio_mcp/.venv/Scripts/python.exe"
args = ["C:/Code/MCP/fish_audio_mcp/server.py"]
tool_timeout_sec = 180
```

The 180-second timeout gives each tool call time to synthesize longer passages. If `FISH_API_KEY` is unset, the server reads the key saved in Windows Credential Manager for the current user. You can leave the key out of `config.toml`. For more options, see the [Codex MCP configuration guide](https://developers.openai.com/codex/mcp/).

#### JSON clients that use mcpServers

Merge the `fish-audio` entry from [mcp-config.json](mcp-config.json) into your client's existing `mcpServers` object. If the client provides a setup form, select `stdio` as the transport, use the `command` path as the executable, and enter the script path from `args` as its argument.

```json
{
  "mcpServers": {
    "fish-audio": {
      "command": "C:/Code/MCP/fish_audio_mcp/.venv/Scripts/python.exe",
      "args": ["C:/Code/MCP/fish_audio_mcp/server.py"]
    }
  }
}
```

#### Verify the connection

Save the configuration and reload the client. Check that `fish-audio` lists the `text_to_speech` tool, then try this prompt.

> Use Fish Audio to read “Welcome to today's show” at 0.9× speed. Save it as an MP3 and give me the file path.

### Tool parameters

| Parameter | Default | Description |
| --- | --- | --- |
| `text` | Required | Text to send to Fish Audio for synthesis. It must contain at least one non-whitespace character. |
| `reference_id` | Omitted | Copy the ID of a voice you have permission to use from the [Fish Audio voice library](https://fish.audio/). Omit it to let Fish Audio choose a voice. |
| `format` | `mp3` | Choose `mp3`, `wav`, `opus`, or `pcm`. PCM contains raw audio samples. |
| `speed` | `1.0` | Speech rate multiplier from 0.5 to 2.0. |
| `model` | `s3-pro-free` | The other models (`s3-pro`, `s2.1-pro`, `s2-pro`, and `drama-3`) use paid credits. |
| `include_audio` | `false` | Set to `true` to also return files up to 2 MiB as an MCP audio block. |

This example omits `model`. A successful call returns `"model": "s3-pro-free"` in the result.

```json
{
  "text": "Welcome to today's show.",
  "speed": 0.9,
  "format": "mp3",
  "include_audio": true
}
```

Each successful call saves a separate file. The tool returns `file_path` (the absolute path on the server machine), `size_bytes`, `format`, `mime_type`, `model`, and `audio_included` in both the text and structured results. Files larger than 2 MiB are saved in full with `audio_included` set to `false`. In-chat playback depends on your client.

`s3-pro-free` is intended for development and testing and is subject to [fair use limits](https://docs.fish.audio/developer-guide/models-pricing/pricing-and-rate-limits). The server retries once only if it fails to establish a connection. It never switches to a paid model when rate-limited.

If you call the [Fish Audio HTTP API](https://docs.fish.audio/api-reference/endpoint/openapi-v1/text-to-speech) directly and omit the `model` header, the API defaults to the paid `s3-pro` model. To use the free tier, send `model: s3-pro-free` explicitly, as this MCP server does.

### Installation and API keys

For a new installation or after moving the project, install Python 3.11 or later and `uv`. Run the following commands from the project directory. The second command is for Windows only.

```powershell
uv sync --frozen
.\.venv\Scripts\python.exe credentials.py
```

On Windows, enter your API key at the prompt. Your input stays hidden. The script creates or updates the generic credential `fish_audio_mcp/FISH_API_KEY` in Windows Credential Manager for the current user. Launch your MCP client under the same Windows account. To change the key, run the second command again.

On any platform, you can set the `FISH_API_KEY` environment variable for the server process. It takes precedence over Windows Credential Manager. An empty value triggers a missing-key error. Keep the key out of project files, tool arguments, and chat messages. On Linux and macOS, set `command` to the absolute path of the project's `.venv/bin/python` and update the path to `server.py` in `args`.

Set `FISH_AUDIO_OUTPUT_DIR` in the server environment to change where audio files are saved. Relative paths resolve from the directory containing `server.py`.

### Testing and troubleshooting

Run the offline tests and lint checks from the project directory.

```powershell
uv run --frozen pytest -q
uv run --frozen ruff check .
```

The tests use mock HTTP responses and placeholder keys, so they consume no API credits. When you run `server.py` directly, it waits for MCP messages on standard input. If your client cannot find the tool, check both absolute paths and the selected Python environment.

For HTTP 401, check your API key and environment variables. For 402, check your account balance and spending limit. For 429, wait and try again. For network errors, verify that the server process can reach `api.fish.audio` over HTTPS.
