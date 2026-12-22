"""Locate local media CLIs (ffmpeg, ffprobe, yt-dlp) reliably across shells."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def _search_windows_winget(exe_name: str) -> str | None:
    local_app = os.environ.get("LOCALAPPDATA")
    if not local_app:
        return None
    links_dir = Path(local_app) / "Microsoft" / "WinGet" / "Links"
    candidate = links_dir / exe_name
    if candidate.exists():
        return str(candidate)
    packages_dir = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if packages_dir.exists():
        for match in packages_dir.rglob(exe_name):
            if match.is_file():
                return str(match)
    return None


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    win = _search_windows_winget("ffmpeg.exe")
    if win:
        return win
    raise FileNotFoundError(
        "ffmpeg not found on PATH or in WinGet packages. Install via: winget install Gyan.FFmpeg"
    )


def find_ffprobe() -> str:
    found = shutil.which("ffprobe")
    if found:
        return found
    win = _search_windows_winget("ffprobe.exe")
    if win:
        return win
    raise FileNotFoundError(
        "ffprobe not found on PATH or in WinGet packages. Install via: winget install Gyan.FFmpeg"
    )


def find_yt_dlp_cmd() -> list[str]:
    found = shutil.which("yt-dlp")
    if found:
        return [found]
    return [sys.executable, "-m", "yt_dlp"]


def find_monospace_font() -> str | None:
    """Return an escaped ffmpeg drawtext font path if available on this OS."""
    candidates = [
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            # Escape drive colon and backslashes for ffmpeg filtergraph syntax
            return path.replace("\\", "/").replace(":", "\\:")
    return None
