"""Lightweight GitHub Releases update checker for BlendTweaks Studio Render."""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass

import bpy

CURRENT_VERSION: tuple[int, int, int] = (1, 0, 0)
CURRENT_VERSION_STR: str = "1.0.0"
GITHUB_REPO: str = "enesbagra39-del/BlendTweaks-Studio-Render"
RELEASES_API_URL: str = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL: str = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass
class UpdateState:
    status: str = "idle"  # idle, checking, up_to_date, update_available, error
    latest_version: str = ""
    release_url: str = RELEASES_PAGE_URL
    message: str = ""


STATE = UpdateState()


def parse_version(tag: str) -> tuple[int, int, int]:
    nums = [int(x) for x in re.findall(r"\d+", tag or "")]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def _tag_all_3d_views() -> None:
    wm = getattr(bpy.context, "window_manager", None)
    if wm is None:
        return
    for window in wm.windows:
        if window.screen:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()


def _worker() -> None:
    try:
        req = urllib.request.Request(
            RELEASES_API_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"BlendTweaks-Studio-Render/{CURRENT_VERSION_STR}",
            },
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        tag = str(data.get("tag_name") or "").strip()
        html_url = str(data.get("html_url") or RELEASES_PAGE_URL).strip()
        if not tag:
            STATE.status = "up_to_date"
            STATE.message = f"Up to date (v{CURRENT_VERSION_STR})"
        elif parse_version(tag) > CURRENT_VERSION:
            STATE.status = "update_available"
            STATE.latest_version = tag if tag.startswith("v") else f"v{tag}"
            STATE.release_url = html_url
            STATE.message = f"Update available: {STATE.latest_version}"
        else:
            STATE.status = "up_to_date"
            STATE.latest_version = tag
            STATE.release_url = html_url
            STATE.message = f"Up to date (v{CURRENT_VERSION_STR})"
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            STATE.status = "up_to_date"
            STATE.message = f"Up to date (v{CURRENT_VERSION_STR})"
        else:
            STATE.status = "error"
            STATE.message = f"Check failed (HTTP {exc.code})"
    except Exception:
        STATE.status = "error"
        STATE.message = "Could not reach GitHub"

    bpy.app.timers.register(_tag_all_3d_views, first_interval=0.05)


def check_for_updates_async() -> bool:
    """Start a background GitHub Releases check. Returns False if offline."""
    if hasattr(bpy.app, "online_access") and not bpy.app.online_access:
        STATE.status = "error"
        STATE.message = "Enable 'Allow Online Access' in Blender Preferences"
        return False

    if STATE.status == "checking":
        return True

    STATE.status = "checking"
    STATE.message = "Checking GitHub..."
    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True
