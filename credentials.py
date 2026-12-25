"""Read Fish Audio credentials without putting keys in MCP client config."""

import os
import sys
from getpass import getpass

if sys.platform == "win32":
    import pywintypes
    import win32cred

TARGET = "fish_audio_mcp/FISH_API_KEY"


def _windows_key() -> str:
    if sys.platform != "win32":
        return ""
    try:
        entry = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror == 1168:  # ERROR_NOT_FOUND
            return ""
        raise RuntimeError("无法读取 Windows 凭据，请设置 FISH_API_KEY。") from None
    return entry["CredentialBlob"].decode("utf-16-le").strip()


def _validate_key(key: str) -> str:
    if not key:
        raise ValueError(
            "未配置 Fish Audio 密钥，请设置 FISH_API_KEY 或运行 credentials.py。"
        )
    if not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("Fish Audio 密钥格式无效，请检查配置。")
    return key


def get_api_key() -> str:
    key = os.getenv("FISH_API_KEY")
    return _validate_key(key.strip() if key is not None else _windows_key())


def save_windows_key() -> None:
    if sys.platform != "win32":
        raise SystemExit("请通过环境变量 FISH_API_KEY 配置密钥。")
    try:
        key = _validate_key(getpass("Fish Audio API key: ").strip())
    except ValueError as error:
        raise SystemExit(str(error)) from None
    try:
        win32cred.CredWrite(
            {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": TARGET,
                "UserName": "Fish Audio",
                "CredentialBlob": key,
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
            }
        )
    except pywintypes.error:
        raise SystemExit(
            "无法保存 Windows 凭据，请改用环境变量 FISH_API_KEY。"
        ) from None
    print(f"已保存到当前用户的 Windows 凭据管理器 ({TARGET})。")


if __name__ == "__main__":
    save_windows_key()
