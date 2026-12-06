"""Build clean installable Blender addon zip for GitHub Releases & Gumroad."""

from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ADDON_DIR = ROOT / "blendtweaks_studio_render"
DIST_DIR = ROOT / "dist"
VERSION = "1.0.0"
ZIP_NAME = f"blendtweaks_studio_render-{VERSION}.zip"


def build_zip() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_DIR / ZIP_NAME
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(ADDON_DIR.rglob("*")):
            if file_path.is_file() and "__pycache__" not in file_path.parts and file_path.suffix != ".pyc":
                arcname = file_path.relative_to(ADDON_DIR)
                zf.write(file_path, arcname=str(arcname))
    return zip_path


if __name__ == "__main__":
    out = build_zip()
    print(f"Built release zip: {out}")
