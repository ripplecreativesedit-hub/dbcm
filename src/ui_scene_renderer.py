"""
ui_scene_renderer.py - Playwright-based animated interface/HTML scene renderer.
Renders HTML/CSS compositions to PNG and (optionally) short MP4 clips for
interface demonstrations, diagrams, and kinetic typography scenes.
"""

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from config import RENDERS_DIR, LOGS_DIR, VIDEO_WIDTH, VIDEO_HEIGHT

logging.basicConfig(
    filename=str(LOGS_DIR / "ui_render.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

BASE_CSS = """
*{box-sizing:border-box}
body{margin:0;width:1080px;height:1920px;overflow:hidden;
  background:radial-gradient(120% 90% at 50% 0%,#2a255f 0%,#12102a 55%,#090814 100%);
  color:#fff8f0;font-family:Arial,Helvetica,sans-serif}
.card{position:absolute;left:70px;right:70px;top:220px;padding:42px 46px;
  background:rgba(255,255,255,0.06);border:2px solid rgba(255,107,107,0.55);
  border-radius:28px;box-shadow:0 30px 80px rgba(0,0,0,0.45);backdrop-filter:blur(2px)}
.badge{display:inline-block;padding:10px 18px;border-radius:999px;
  background:#ff6b6b;color:#fff;font-weight:700;font-size:30px;letter-spacing:.5px}
.h1{margin:26px 0 0;font-size:62px;line-height:1.08;font-weight:800}
.p{margin:22px 0 0;font-size:38px;line-height:1.28;color:#d8d4ff}
.metric{position:absolute;left:70px;right:70px;bottom:220px;display:flex;gap:18px}
.m{flex:1;padding:24px;border-radius:22px;background:rgba(30,27,75,0.9);
  border:1px solid rgba(255,255,255,0.12)}
.m .k{font-size:24px;color:#ff9f9f;text-transform:uppercase}
.m .v{margin-top:8px;font-size:46px;font-weight:800}
"""


def _scene_html(scene: dict, progress: float = 1.0) -> str:
    purpose = (scene.get("scene_purpose") or "update").upper()
    text = scene.get("narration") or scene.get("visual_description") or "AI update"
    overlay = (scene.get("text_overlay") or {}).get("text") or ""
    primary = scene.get("primary_element") or "Key insight"
    # simple reveal animation via opacity/transform driven by progress
    p = max(0.0, min(1.0, progress))
    y = int((1 - p) * 28)
    op = p
    body = f"""
<div class="badge">{purpose}</div>
<div class="card" style="opacity:{op};transform:translateY({y}px)">
  <div class="h1">{_esc(primary)}</div>
  <div class="p">{_esc(text[:220])}</div>
</div>
<div class="metric" style="opacity:{op};transform:translateY({int(y*0.6)}px)">
  <div class="m"><div class="k">Focus</div><div class="v">{_esc((overlay or 'NOW')[:18])}</div></div>
  <div class="m"><div class="k">Signal</div><div class="v">LIVE</div></div>
</div>
"""
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE_CSS}</style></head><body>{body}</body></html>"


def _esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_html_scene(
    html: str,
    output_path: Path,
    width: int = VIDEO_WIDTH,
    height: int = VIDEO_HEIGHT,
    duration: float = 3.0,
) -> Path | None:
    """Render an HTML composition to a static image via Playwright."""
    try:
        from playwright.sync_api import sync_playwright

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_content(html, wait_until="load")
            page.wait_for_timeout(150)
            page.screenshot(path=str(output_path), full_page=False)
            browser.close()
        logger.info(f"Rendered HTML scene to {output_path}")
        return output_path if output_path.exists() else None
    except Exception as e:
        logger.warning(f"UI scene render failed: {e}")
        return None


def render_animated_ui_scene(
    scene: dict,
    output_mp4: Path,
    duration: float = 3.0,
    fps: int = 30,
    width: int = VIDEO_WIDTH,
    height: int = VIDEO_HEIGHT,
) -> Path | None:
    """
    Render a scene to an animated MP4 by generating keyframe PNGs with Playwright
    and encoding with FFmpeg. Falls back to a static rendered frame video.
    """
    duration = max(0.5, float(duration))
    frame_count = max(6, min(int(duration * fps), 45))  # cap frames for low RAM
    tmpdir = Path(tempfile.mkdtemp(prefix="ui_scene_", dir=str(RENDERS_DIR)))
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            page = browser.new_page(viewport={"width": width, "height": height})
            for i in range(frame_count):
                prog = (i + 1) / frame_count
                page.set_content(_scene_html(scene, prog), wait_until="load")
                page.screenshot(path=str(tmpdir / f"f_{i:03d}.png"), full_page=False)
            browser.close()

        cmd = [
            "ffmpeg", "-y",
            "-framerate", str(fps),
            "-i", str(tmpdir / "f_%03d.png"),
            "-t", f"{duration:.2f}",
            "-vf", f"scale={width}:{height},format=yuv420p",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
            str(output_mp4),
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return output_mp4 if output_mp4.exists() else None
    except Exception as e:
        logger.warning(f"Animated UI scene failed, trying static fallback: {e}")
        # static fallback (loop image to video)
        try:
            png = tmpdir / "static.png"
            if render_html_scene(_scene_html(scene, 1.0), png, width, height):
                cmd = [
                    "ffmpeg", "-y", "-loop", "1", "-i", str(png),
                    "-t", f"{duration:.2f}",
                    "-vf", f"scale={width}:{height},format=yuv420p",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
                    "-an",
                    str(output_mp4),
                ]
                subprocess.run(cmd, capture_output=True, check=True)
                return output_mp4 if output_mp4.exists() else None
        except Exception:
            pass
        return None
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def render_scene_asset(scene: dict, output_path: Path, duration: float = 3.0) -> tuple[Path | None, str]:
    """
    Render a visual asset for a scene. Returns (path, kind) where kind is 'video' or 'image'.
    """
    vtype = str(scene.get("visual_type") or "").lower()
    if vtype in {"interface_demo", "diagram", "typography", "number_callout"}:
        mp4 = output_path.with_suffix(".mp4")
        res = render_animated_ui_scene(scene, mp4, duration=duration)
        if res:
            return res, "video"
        png = output_path.with_suffix(".png")
        res = render_html_scene(_scene_html(scene, 1.0), png)
        return (res, "image") if res else (None, "none")
    return None, "none"
