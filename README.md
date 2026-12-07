# BlendTweaks Studio Render

![BlendTweaks Studio Render Showcase](docs/images/featured_1920x1080.png)

<p align="center">
  <a href="https://www.youtube.com/watch?v=BToSUSqw810" target="_blank"><img src="https://img.shields.io/badge/YouTube-Watch%202--Min%20Demo-FF0000?style=for-the-badge&logo=youtube&logoColor=white" /></a>
  <a href="https://github.com/enesbagra39-del/BlendTweaks-Studio-Render/releases/latest"><img src="https://img.shields.io/badge/Download-Latest%20Release-00F5D4?style=for-the-badge&logo=github&logoColor=0f172a" /></a>
  <a href="https://gaydor05.gumroad.com/l/bhzqpd" target="_blank"><img src="https://img.shields.io/badge/Gumroad-Free%20%2F%20Support-FF90E8?style=for-the-badge&logo=gumroad&logoColor=0f172a" /></a>
</p>

**One-click 3D asset studio render pack for Blender (3.6 / 4.x / 5.x).**

Turn any 3D model into a marketplace-ready showcase (TurboSquid, CGTrader, Sketchfab, ArtStation, Fab, or portfolio) with a single click — complete with smart bounding-box framing, inverse-square 3-point studio lighting, and non-destructive scene restoration.

> **100% Free & Open-Source (GPL-3.0-or-later)** — Official Blender Extension format, ready for Blender Extensions, GitHub, and Gumroad (Pay What You Want)!
>
> **Watch the Showcase Video:** [BlendTweaks Studio Render on YouTube](https://www.youtube.com/watch?v=BToSUSqw810&list=PLK4uBd7wnqu8)

---

## Gallery & In-App UI

| All-in-One Studio Passes | Clean Blender N-Panel UI & Studio Rig |
|---|---|
| ![Render Passes](docs/images/preview_passes_1920x1080.png) | ![In-App UI](docs/images/preview_ui_1920x1080.png) |

![Multi-Angle Auto-Framing](docs/images/preview_angles_1920x1080.png)

---

## Features

- **Smart Auto-Framing:** Automatically computes world-space bounding boxes so tiny props (like a mouse) and huge assets both fill ~82–85% of the frame with zero manual camera tweaking.
- **Inverse-Square 3-Point Studio Rig:** Key, Fill, and Rim `AREA` lights automatically scaled by `distance²` so lighting never blows out on small models or looks dim on large ones.
- **Complete 5-Pass Studio Pack (All Toggleable):**
  1. **Search Main (`01_search_main.png`):** 1:1 square (`1200×1200`) hero shot on exact `RGB(247, 247, 247)` background (`Standard` view transform + `LightPath` camera-ray separation so the background is pure while the asset gets balanced ambient light).
  2. **5 Studio Beauty Angles (`02_angle_1.png` – `06_angle_5.png`):** `1920×1080` curated angles on a dark studio backdrop.
  3. **Clay + Wireframe (`07_wireframe.png` & `08_wireframe_back.png`):** Front and back topology renders using auto-scaled wireframe thickness.
  4. **UV Checker (`09_uv_checker.png`):** `1024×1024` color grid UV layout verification shot.
  5. **360° Turntable (`turntable/frame_001.png` – `frame_036.png`):** Full 360° PNG sequence (customizable frame count).
- **Non-Destructive:** Snapshots and restores your original camera, lights, world, materials, modifiers, and render settings — even if you press `ESC` mid-render.
- **Viewport Rig Preview:** Preview the studio camera and lights before rendering, and clear them with one click.

---

## Installation

1. Download the latest `blendtweaks_studio_render-1.0.1.zip` from **Releases** (or **Gumroad**).
2. Open Blender → **Edit → Preferences → Add-ons** (or **Get Extensions** in Blender 4.2+).
3. Click the dropdown menu (top right) → **Install from Disk...**
4. Select `blendtweaks_studio_render-1.0.1.zip` and enable **Render: BlendTweaks Studio Render**.
5. Press `N` in the 3D Viewport and open the **BlendTweaks** tab.

---

## Usage

1. Load your 3D model (or select specific meshes and choose **Selected Meshes**).
2. Pick your **Output Folder** (defaults to `//studio_renders` next to your `.blend` file, or `Desktop/BlendTweaks_Renders` if unsaved).
3. Choose which passes to render and click **Render Studio Pack**.
4. Press **`ESC`** at any time to cancel safely without leaving temporary lights, materials, or modifiers behind.

---

## Support BlendTweaks

- **YouTube:** [BlendTweaks](https://www.youtube.com/@BlendTweaks)
- **GitHub:** [github.com/enesbagra39-del](https://github.com/enesbagra39-del)
- **Gumroad (Pay What You Want):** [gaydor05.gumroad.com](https://gaydor05.gumroad.com)
- **License:** GPL-3.0-or-later — free for personal and commercial use.
