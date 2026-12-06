"""Reference-inspired short-form renderer.

Builds a 12-second vertical news edit with ten fast story shots, animated
motion graphics, kinetic captions, and a concise close. Uses FFmpeg and Pillow.
"""
from __future__ import annotations

import hashlib
import logging
import math
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import ASSETS_DIR, LOGS_DIR, RENDERS_DIR

WIDTH, HEIGHT, FPS = 720, 1280, 30
OUTPUT_WIDTH, OUTPUT_HEIGHT = 1080, 1920
DURATION = 12.0
BG_TOP = (25, 25, 29)
BG_BOTTOM = (10, 11, 13)
PANEL = (27, 28, 32)
PANEL_SOFT = (38, 39, 44)
TEXT = (246, 245, 242)
MUTED = (161, 161, 168)
ACCENT = (238, 124, 112)
GREEN = (132, 222, 157)

THEMES = [
    {"name": "Midnight", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (112,210,255), "top": (14,24,38), "bottom": (5,10,18), "panel": (18,29,43), "soft": (29,46,63), "text": (245,248,251), "muted": (168,185,198), "green": (123,231,194)},
    {"name": "Saffron", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (255,190,91), "top": (32,23,18), "bottom": (11,9,9), "panel": (39,29,23), "soft": (59,44,32), "text": (255,247,235), "muted": (194,177,154), "green": (181,226,149)},
    {"name": "Cobalt", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (135,161,255), "top": (19,23,45), "bottom": (7,9,19), "panel": (24,30,54), "soft": (38,47,77), "text": (245,247,255), "muted": (173,181,207), "green": (115,224,206)},
    {"name": "Vermilion", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (255,126,104), "top": (35,20,21), "bottom": (12,8,11), "panel": (43,27,29), "soft": (65,39,40), "text": (255,245,240), "muted": (197,166,161), "green": (149,225,177)},
    {"name": "Jade", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (117,226,184), "top": (13,30,29), "bottom": (5,12,13), "panel": (17,37,36), "soft": (27,56,52), "text": (240,251,247), "muted": (157,190,180), "green": (139,232,184)},
    {"name": "Rose", "app": "FIELD NOTES  /  AI", "layout": "editorial", "accent": (255,139,176), "top": (36,20,34), "bottom": (12,8,15), "panel": (43,27,42), "soft": (65,39,60), "text": (255,244,250), "muted": (194,164,184), "green": (149,229,186)},
]
ACTIVE_THEME = THEMES[0]


def _select_theme(seed: str):
    digest = hashlib.sha256(str(seed).encode("utf-8")).digest()
    state_path = RENDERS_DIR / ".last_interface_theme"
    last = ""
    try:
        last = state_path.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    choices = [theme for theme in THEMES if theme["name"] != last] or THEMES
    chosen = choices[int.from_bytes(digest[:4], "big") % len(choices)]
    try:
        state_path.write_text(chosen["name"], encoding="utf-8")
    except OSError:
        pass
    return chosen


def _layout_geometry():
    return {
        "editorial": {"outer":(0,0,720,1280),"media":(0,78,720,820),"kicker":920,"title":958,"summary":1065,"text_x":34,"text_w":652},
        "phone": {"outer":(136,235,448,690),"media":(156,317,408,360),"kicker":700,"title":725,"summary":817,"text_x":162,"text_w":384},
        "wide": {"outer":(30,205,660,730),"media":(365,283,300,520),"kicker":342,"title":378,"summary":610,"text_x":56,"text_w":282},
        "magazine": {"outer":(30,185,660,740),"media":(48,252,624,380),"kicker":650,"title":675,"summary":780,"text_x":58,"text_w":604},
        "terminal": {"outer":(30,225,660,700),"media":(50,295,620,350),"kicker":660,"title":685,"summary":790,"text_x":60,"text_w":600},
        "broadcast": {"outer":(0,180,720,750),"media":(0,240,720,395),"kicker":646,"title":672,"summary":775,"text_x":32,"text_w":656},
        "poster": {"outer":(60,220,600,720),"media":(80,292,560,380),"kicker":675,"title":700,"summary":785,"text_x":88,"text_w":544},
    }[ACTIVE_THEME["layout"]]


logging.basicConfig(
    filename=str(LOGS_DIR / "reference_renderer.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def _font(size: int, bold: bool = False):
    if ACTIVE_THEME["layout"] == "terminal":
        candidates = [
            "C:/Windows/Fonts/consolab.ttf",
            "C:/Windows/Fonts/consola.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        ]
    else:
        candidates = (
            [
                "C:/Windows/Fonts/arialbd.ttf",
                "C:/Windows/Fonts/segoeuib.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
            ]
            if bold
            else [
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/segoeui.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
            ]
        )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def _rounded(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _wrap(draw, text: str, font, max_width: int, max_lines: int | None = None):
    words = str(text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last[:-1].rstrip()
        lines[-1] = (last + "…") if last else "…"
    return lines


def _draw_wrapped(draw, text: str, xy, font, fill, max_width: int, line_gap: int = 8, max_lines=None):
    x, y = xy
    lines = _wrap(draw, text, font, max_width, max_lines)
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + line_gap
    return y


def _background():
    image = Image.new("RGB", (WIDTH, HEIGHT), BG_BOTTOM)
    d = ImageDraw.Draw(image)
    for y in range(HEIGHT):
        t = y / max(HEIGHT - 1, 1)
        top, bottom = ACTIVE_THEME["top"], ACTIVE_THEME["bottom"]
        color = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        d.line((0, y, WIDTH, y), fill=color)
    # restrained ambient light, like the dim social app screen in the reference
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    accent = ACTIVE_THEME["accent"]
    gd.ellipse((-260, -420, 820, 460), fill=(*accent, 24))
    if ACTIVE_THEME["layout"] in {"terminal", "wide"}:
        for x in range(24, WIDTH, 48):
            gd.line((x, 140, x, HEIGHT - 100), fill=(*accent, 7), width=1)
        for y in range(160, HEIGHT - 100, 48):
            gd.line((24, y, WIDTH - 24, y), fill=(*accent, 7), width=1)
    return Image.alpha_composite(image.convert("RGBA"), glow).convert("RGB")


def _header(draw, progress: str, total_parts: int = 3):
    layout = ACTIVE_THEME["layout"]
    accent, text, muted = ACTIVE_THEME["accent"], ACTIVE_THEME["text"], ACTIVE_THEME["muted"]
    if layout == "editorial":
        draw.text((32, 24), ACTIVE_THEME["app"], font=_font(16, True), fill=muted)
        draw.text((WIDTH - 32, 24), progress, font=_font(16, True), fill=accent, anchor="ra")
        draw.line((32, 62, WIDTH - 32, 62), fill=ACTIVE_THEME["soft"], width=2)
        draw.line((32, 62, 32 + round((WIDTH - 64) * int(progress.split("/")[0]) / max(total_parts, 1)), 62), fill=accent, width=3)
    elif layout == "phone":
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        draw.text((WIDTH - 116, 26), "●  ▮▮  ▰", font=_font(16, True), fill=text)
        draw.line((28, 70, WIDTH - 28, 70), fill=ACTIVE_THEME["soft"], width=1)
        _rounded(draw, (148, 88, 420, 134), 22, ACTIVE_THEME["panel"])
        draw.ellipse((165, 102, 183, 120), fill=accent)
        draw.text((194, 97), ACTIVE_THEME["app"], font=_font(17, True), fill=text)
        draw.text((WIDTH - 82, 100), progress, font=_font(18, True), fill=muted)
    elif layout == "wide":
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        draw.line((28, 70, WIDTH - 28, 70), fill=accent, width=3)
        draw.text((34, 92), ACTIVE_THEME["app"], font=_font(22, True), fill=text)
        _rounded(draw, (WIDTH-124, 88, WIDTH-30, 130), 12, ACTIVE_THEME["soft"])
        draw.text((WIDTH-108, 98), progress, font=_font(18, True), fill=accent)
    elif layout == "magazine":
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        draw.text((34, 82), ACTIVE_THEME["app"], font=_font(19, True), fill=accent)
        draw.line((34, 118, WIDTH-34, 118), fill=muted, width=1)
        draw.text((WIDTH-78, 80), progress, font=_font(18, True), fill=text)
    elif layout == "terminal":
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        _rounded(draw, (24, 68, WIDTH-24, 132), 9, ACTIVE_THEME["panel"])
        for i, color in enumerate(((255,95,86),(255,189,46),(39,201,63))):
            draw.ellipse((42+i*22, 88, 54+i*22, 100), fill=color)
        draw.text((126, 84), ACTIVE_THEME["app"], font=_font(18, True), fill=accent)
        draw.text((WIDTH-92, 85), progress, font=_font(18, True), fill=muted)
    elif layout == "broadcast":
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        draw.rectangle((0, 68, WIDTH, 142), fill=ACTIVE_THEME["panel"])
        draw.rectangle((30, 88, 96, 122), fill=accent)
        draw.text((42, 93), "LIVE", font=_font(15, True), fill=ACTIVE_THEME["bottom"])
        draw.text((116, 87), ACTIVE_THEME["app"], font=_font(20, True), fill=text)
        draw.text((WIDTH-80, 90), progress, font=_font(18, True), fill=accent)
    else:
        draw.text((34, 26), "9:41", font=_font(17, True), fill=muted)
        draw.line((30, 67, WIDTH-30, 67), fill=accent, width=4)
        draw.text((34, 86), ACTIVE_THEME["app"], font=_font(22, True), fill=text)
        draw.text((WIDTH-84, 90), progress, font=_font(18, True), fill=accent)


def _draw_keyboard(draw, prompt: str):
    _rounded(draw, (24, 790, WIDTH - 24, 868), 22, (36, 37, 42))
    draw.text((44, 808), "Message…", font=_font(16), fill=(126, 127, 133))
    _draw_wrapped(draw, prompt, (44, 829), _font(16, True), TEXT, WIDTH - 145, line_gap=0, max_lines=1)
    _rounded(draw, (WIDTH - 72, 810, WIDTH - 42, 840), 15, ACCENT)
    draw.text((WIDTH - 64, 810), "^", font=_font(22, True), fill=TEXT)
    _rounded(draw, (0, 884, WIDTH, HEIGHT), 28, (25, 26, 30))
    rows = [list("qwertyuiop"), list("asdfghjkl"), ["^", *list("zxcvbnm"), "DEL"]]
    y = 926
    key_h = 54
    for row in rows:
        gap = 6
        widths = [57 if key in {"^", "DEL"} else 47 for key in row]
        total = sum(widths) + gap * (len(row) - 1)
        x = (WIDTH - total) // 2
        for label, width in zip(row, widths):
            special = label in {"^", "DEL"}
            _rounded(draw, (x, y, x + width, y + key_h), 8,
                     (78, 79, 84) if special else (54, 55, 60))
            font = _font(15 if label == "DEL" else 20, True)
            tw = draw.textlength(label.upper(), font=font)
            draw.text((x + (width - tw) / 2, y + (key_h - font.size) / 2 - 2),
                      label.upper(), font=font, fill=TEXT)
            x += width + gap
        y += key_h + 10
    _rounded(draw, (42, 1127, 130, 1182), 9, (54, 55, 60))
    _rounded(draw, (143, 1127, 506, 1182), 9, (54, 55, 60))
    _rounded(draw, (519, 1127, 678, 1182), 9, (54, 55, 60))
    draw.text((62, 1142), "ENG", font=_font(16, True), fill=TEXT)
    draw.text((295, 1142), "space", font=_font(17, True), fill=TEXT)
    draw.text((551, 1142), "return", font=_font(17, True), fill=TEXT)
    draw.text((42, 1205), "ABC", font=_font(14, True), fill=MUTED)
    draw.text((WIDTH - 70, 1205), "MIC", font=_font(14, True), fill=MUTED)

def _bubble(draw, text: str, *, y: int = 165, right: bool = False, label: str | None = None):
    font = _font(23, True)
    lines = _wrap(draw, text, font, 510, max_lines=4)
    line_h = 31
    box_h = max(72, 28 + len(lines) * line_h + (24 if label else 0))
    x0, x1 = (170, WIDTH - 28) if right else (28, WIDTH - 86)
    fill = (54, 52, 54) if right else (34, 35, 39)
    _rounded(draw, (x0, y, x1, y + box_h), 22, fill)
    ty = y + 16
    if label:
        draw.text((x0 + 18, ty), label, font=_font(15, True), fill=ACCENT if right else MUTED)
        ty += 23
    for line in lines:
        draw.text((x0 + 18, ty), line, font=font, fill=TEXT)
        ty += line_h
    return y + box_h


def _open_image(path: Path | None):
    if not path or not path.exists():
        return None
    try:
        with Image.open(path) as src:
            return src.convert("RGB")
    except Exception:
        return None


def _cover(path: Path | None, size: tuple[int, int], fallback=(45, 46, 51)):
    w, h = size
    source = _open_image(path)
    if source is None:
        return Image.new("RGB", size, fallback)
    scale = max(w / source.width, h / source.height)
    resized = source.resize((round(source.width * scale), round(source.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - w) // 2
    top = (resized.height - h) // 2
    return resized.crop((left, top, left + w, top + h))


def _paste_rounded(canvas: Image.Image, image: Image.Image, xy, radius=20):
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius=radius, fill=255)
    canvas.paste(image, xy, mask)


def _contain(path: Path | None, size: tuple[int, int], fallback=(25, 26, 30)):
    w, h = size
    base = Image.new("RGB", size, fallback)
    source = _open_image(path)
    if source is None:
        return base
    scale = min(w / source.width, h / source.height)
    rw, rh = max(1, round(source.width * scale)), max(1, round(source.height * scale))
    resized = source.resize((rw, rh), Image.Resampling.LANCZOS)
    base.paste(resized, ((w - rw) // 2, (h - rh) // 2))
    return base


def _make_card(script, image_path, part: int, title: str, summary: str, progress: float = 1.0,
               source_label: str | None = None, shot_index: int | None = None, shot_total: int = 3):
    # The card art is retained as an underlay only; moving footage or motion art fills every pixel.
    return Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

def draw_status(draw, x, y, w, h, progress=1.0):
    _rounded(draw, (x + 25, y + h - 62, x + w - 25, y + h - 22), 8 if ACTIVE_THEME["layout"] == "terminal" else 18, ACTIVE_THEME["bottom"])
    pulse = 2 + round(2 * (0.5 + 0.5 * __import__("math").sin(progress * 18)))
    draw.ellipse((x + 42 - pulse, y + h - 49 - pulse, x + 54 + pulse, y + h - 37 + pulse), fill=ACTIVE_THEME["green"])
    status = "READY TO WATCH" if progress > 0.84 else "BUILDING YOUR STORY"
    shown = _progressive(status, max(0.0, min(1.0, (progress - 0.62) / 0.28)), False)
    draw.text((x + 64, y + h - 55), shown, font=_font(15, True), fill=ACTIVE_THEME["text"])


def _progressive(text: str, amount: float, cursor: bool = True) -> str:
    text = str(text or "")
    amount = max(0.0, min(1.0, amount))
    visible = round(len(text) * amount)
    return text[:visible] + ("|" if cursor and visible < len(text) else "")


def _make_intro(progress: float = 1.0, hook: str = "One AI update."):
    canvas = _background()
    d = ImageDraw.Draw(canvas)
    _header(d, "0/3")
    p1 = max(0.0, min(1.0, progress / 0.46))
    p2 = max(0.0, min(1.0, (progress - 0.18) / 0.48))
    d.text((44, 228 + round((1-p1)*22)), _progressive(hook, p1), font=_font(37, True), fill=TEXT)
    d.text((44, 282 + round((1-p2)*24)), _progressive("Here comes the twist…", p2), font=_font(43, True), fill=ACCENT)
    if progress > 0.48:
        tagline = _progressive("Watch the story unfold.", (progress - 0.48) / 0.34, cursor=False)
        d.text((46, 354 + round((1-progress)*10)), tagline, font=_font(25, True), fill=MUTED)
    if progress > 0.68:
        _rounded(d, (38, 478, WIDTH - 38, 690), 28, (29, 30, 34), outline=(59, 59, 64), width=1)
        d.text((62, 509), _progressive("A clean, visual breakdown", (progress - 0.68) / 0.32, cursor=False), font=_font(23, True), fill=TEXT)
        if progress > 0.82:
            supporting = _progressive("One prompt turns an AI story into three quick, connected parts.", (progress - 0.82) / 0.18, cursor=False)
            _draw_wrapped(d, supporting, (62, 558), _font(21), (204, 203, 205), WIDTH - 124, line_gap=8, max_lines=4)
    _draw_keyboard(d, "Start with the headline…")
    return canvas


def _make_prompt(text, progress, reply_text="", animation_progress: float = 1.0):
    canvas = _background()
    d = ImageDraw.Draw(canvas)
    _header(d, progress)
    d.text((34, 155), _progressive("Build the story", animation_progress, cursor=False), font=_font(20, True), fill=ACCENT)
    if text:
        _bubble(d, text, y=212, right=True, label="YOU")
    if reply_text:
        _bubble(d, reply_text, y=430, right=False, label="AI NEWS")
    _draw_keyboard(d, "Add a detail or send the prompt…")
    return canvas


def _make_endcard(images, title, progress: float = 1.0, cta_keyword: str = "FOLLOW", shot_total: int = 10):
    progress = max(0.0, min(1.0, progress))
    canvas = _background().convert("RGBA")
    d = ImageDraw.Draw(canvas)
    _header(d, f"{shot_total}/{shot_total}", shot_total)
    accent = ACTIVE_THEME["accent"]
    cx, cy = WIDTH // 2, 420
    orbit = 160
    angle = progress * math.tau
    for radius, alpha_width in ((150, 4), (112, 2)):
        d.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), outline=(*accent, 110), width=alpha_width)
    node_x = cx + round(math.cos(angle) * orbit)
    node_y = cy + round(math.sin(angle) * orbit * 0.58)
    d.line((cx-110, cy+80, cx, cy-90, cx+105, cy+75, cx-110, cy+80), fill=(*accent, 150), width=3, joint="curve")
    d.ellipse((cx-46, cy-46, cx+46, cy+46), fill=(*accent, 35), outline=(*accent, 220), width=3)
    d.ellipse((node_x-13, node_y-13, node_x+13, node_y+13), fill=(*accent, 255))
    d.text((cx, cy+184), "THE NEXT VIEW", font=_font(18, True), fill=ACTIVE_THEME["muted"], anchor="mm")
    # Only repeat the actual spoken CTA in the silent closing beat.
    comment_p = max(0.0, min(1.0, progress / 0.26))
    build_p = max(0.0, min(1.0, (progress - 0.16) / 0.28))
    cta_p = max(0.0, min(1.0, (progress - 0.38) / 0.22))
    if comment_p > 0:
        d.text((WIDTH // 2, 730 + round((1-comment_p)*22)), _progressive("COMMENT", comment_p, cursor=False), font=_font(24, True), fill=ACTIVE_THEME["text"], anchor="mm")
    if build_p > 0:
        d.text((WIDTH // 2, 805 + round((1-build_p)*26)), _progressive(f"{cta_keyword}", build_p), font=_font(54, True), fill=ACTIVE_THEME["accent"], anchor="mm")
    if cta_p > 0:
        d.text((WIDTH // 2, 872 + round((1-cta_p)*12)), _progressive("NEXT STORY, SOON", cta_p, cursor=False), font=_font(17, True), fill=ACTIVE_THEME["text"], anchor="mm")
    return canvas


def _run_clip(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"FFmpeg scene render failed: {result.stderr[-2500:]}")


def _render_animated_art(frame_fn, output_mp4: Path, duration: float, global_motion: bool = False):
    """Render an animated PIL scene so its text and art never sit frozen."""
    frame_dir = output_mp4.parent / (output_mp4.stem + "_frames")
    frame_dir.mkdir(parents=True, exist_ok=True)
    total = max(1, round(duration * FPS))
    for idx in range(total):
        progress = idx / max(total - 1, 1)
        frame_fn(progress).convert("RGB").save(frame_dir / f"frame_{idx:04d}.png", format="PNG", optimize=True)
    pattern = frame_dir / "frame_%04d.png"
    if global_motion:
        vf = (f"scale=744:1324:force_original_aspect_ratio=increase,crop=720:1280,"
              f"zoompan=z='min(zoom+0.0008,1.08)':d=1:x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)':s=720x1280:fps={FPS},trim=duration={duration:.6f},"
              f"setpts=PTS-STARTPTS,format=yuv420p")
    else:
        vf = f"fps={FPS},trim=duration={duration:.6f},setpts=PTS-STARTPTS,format=yuv420p"
    _run_clip(["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(pattern), "-t", f"{duration:.6f}",
               "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
               "-pix_fmt", "yuv420p", str(output_mp4)])


def _render_fallback_visual(query: str, part: int, output_mp4: Path, duration: float, shot_index: int = 0):
    """Create a moving editorial illustration when asset search returns nothing."""
    media_w, media_h = WIDTH, HEIGHT
    frame_dir = output_mp4.parent / f"fallback_{shot_index:02d}_frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    total = max(1, round(duration * FPS))
    accent = ACTIVE_THEME["accent"]
    query_lower = query.lower()
    visual_kind = "3d" if any(k in query_lower for k in ("3d", "view", "scene", "diffusion", "render")) else (
        "chip" if any(k in query_lower for k in ("chip", "compute", "server", "data center")) else (
            "security" if any(k in query_lower for k in ("security", "password", "cyber", "attack")) else "network"))

    for idx in range(total):
        p = idx / max(total - 1, 1)
        image = Image.new("RGB", (media_w, media_h), ACTIVE_THEME["bottom"])
        draw = ImageDraw.Draw(image, "RGBA")
        for y in range(media_h):
            fade = y / max(media_h - 1, 1)
            color = tuple(round(ACTIVE_THEME["top"][c] * (1-fade) + ACTIVE_THEME["bottom"][c] * fade) for c in range(3))
            draw.line((0, y, media_w, y), fill=(*color, 255))
        for x in range(16, media_w, 48):
            draw.line((x, 70, x, media_h-70), fill=(*accent, 24), width=1)
        for y in range(80, media_h-55, 48):
            draw.line((12, y, media_w-12, y), fill=(*accent, 24), width=1)

        phase = p * math.tau
        cx = media_w // 2 + round(11 * math.sin(phase))
        cy = media_h // 2 + 8 + round(7 * math.cos(phase))
        if visual_kind == "3d" and part == 1:
            size = min(media_w, media_h) * 0.28
            points = []
            for z in (-1, 1):
                for y in (-1, 1):
                    for x in (-1, 1):
                        rx = x*math.cos(phase)*size - z*math.sin(phase)*size
                        rz = x*math.sin(phase)*size + z*math.cos(phase)*size
                        perspective = 1.0 / (1.4 + rz / (size*3))
                        points.append((cx+round(rx*perspective), cy+round(y*size*perspective), x,y,z))
            for a, b in ((0,1),(0,2),(0,4),(1,3),(1,5),(2,3),(2,6),(3,7),(4,5),(4,6),(5,7),(6,7)):
                draw.line(points[a][:2] + points[b][:2], fill=(*accent, 190), width=3)
            for x,y,*_ in points:
                draw.ellipse((x-5,y-5,x+5,y+5), fill=(*ACTIVE_THEME["text"],235))
            draw.ellipse((cx-155,cy-95,cx+155,cy+95), outline=(*accent,95), width=2)
        elif visual_kind == "3d" and part == 2:
            vanishing = (cx + round(math.sin(phase)*38), cy - 32)
            for depth in range(5):
                w = 28 + depth*44
                h = 22 + depth*32
                y = cy - 110 + depth*48
                draw.polygon([(cx-w,y-h),(cx+w,y-h),(cx+w,y+h),(cx-w,y+h)], outline=(*accent,210-depth*22), width=2)
            for x in range(0, media_w+1, 90):
                draw.line((x,media_h-72,vanishing[0],vanishing[1]),fill=(*accent,95),width=2)
            for y in range(cy+35,media_h-72,42):
                draw.line((28,y,media_w-28,y),fill=(*accent,50),width=1)
            draw.ellipse((vanishing[0]-9,vanishing[1]-9,vanishing[0]+9,vanishing[1]+9), fill=(*ACTIVE_THEME["text"],245))
        elif visual_kind == "3d":
            points=[]
            for n in range(72):
                z=1-2*(n+0.5)/72
                radius=math.sqrt(max(0,1-z*z))
                angle=n*2.399963+phase
                x=cx+round(math.cos(angle)*radius*142)
                y=cy+round(math.sin(angle)*radius*105)
                points.append((x,y))
            for n,point in enumerate(points):
                other=points[(n+7)%len(points)]
                if n%2==0:
                    draw.line(point+other,fill=(*accent,65),width=1)
                draw.ellipse((point[0]-3,point[1]-3,point[0]+3,point[1]+3),fill=(*ACTIVE_THEME["text"],220))
            draw.arc((cx-150,cy-115,cx+150,cy+115),round(p*260),round(p*260+225),fill=(*accent,230),width=4)
        elif visual_kind == "chip":
            if part == 2:
                centers = [(cx-120,cy),(cx,cy-60),(cx+120,cy)]
                for n,(px,py) in enumerate(centers):
                    draw.rounded_rectangle((px-42,py-42,px+42,py+42), radius=12, outline=(*accent,230), width=3, fill=(*accent,30))
                    draw.text((px,py), ("IN","AI","OUT")[n], font=_font(15,True), fill=(*ACTIVE_THEME["text"],245), anchor="mm")
                draw.line(centers[0]+centers[1]+centers[2], fill=(*accent,190), width=3)
                pulse_x = cx-120 + round((240*p) % 240)
                draw.ellipse((pulse_x-8,cy-8,pulse_x+8,cy+8),fill=(*ACTIVE_THEME["text"],255))
            elif part == 3:
                for ring in range(4):
                    inset = ring * 27
                    draw.rounded_rectangle((cx-112+inset,cy-112+inset,cx+112-inset,cy+112-inset), radius=14, outline=(*accent,205-ring*35), width=3)
                beam_y = cy-90 + round((180*p) % 180)
                draw.line((cx-85,beam_y,cx+85,beam_y),fill=(*ACTIVE_THEME["text"],230),width=4)
                draw.text((cx,cy), "RESULT", font=_font(17,True), fill=(*ACTIVE_THEME["text"],245), anchor="mm")
            else:
                box=(cx-105,cy-105,cx+105,cy+105)
                draw.rounded_rectangle(box, radius=20, outline=(*accent,230), width=4, fill=(*accent,24))
                for offset in range(-75, 100, 30):
                    draw.line((cx+offset,cy-125,cx+offset,cy-105),fill=(*accent,190),width=3)
                    draw.line((cx+offset,cy+105,cx+offset,cy+125),fill=(*accent,190),width=3)
                    draw.line((cx-125,cy+offset,cx-105,cy+offset),fill=(*accent,190),width=3)
                    draw.line((cx+105,cy+offset,cx+125,cy+offset),fill=(*accent,190),width=3)
                draw.text((cx,cy), "AI", font=_font(58,True), fill=(*ACTIVE_THEME["text"],245), anchor="mm")
        elif visual_kind == "security":
            if part == 2:
                for radius in (52,104,156):
                    draw.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),outline=(*accent,150),width=2)
                angle=phase*1.4
                sx=cx+round(math.cos(angle)*156); sy=cy+round(math.sin(angle)*156)
                draw.line((cx,cy,sx,sy),fill=(*ACTIVE_THEME["text"],220),width=3)
                draw.ellipse((sx-8,sy-8,sx+8,sy+8),fill=(*accent,255))
            else:
                r=100+round(12*math.sin(phase))
                draw.polygon([(cx,cy-r),(cx+r,cy-45),(cx+75,cy+r//2),(cx,cy+r),(cx-75,cy+r//2),(cx-r,cy-45)], outline=(*accent,230), fill=(*accent,30))
                draw.arc((cx-48,cy-48,cx+48,cy+46),180,360,fill=(*ACTIVE_THEME["text"],235),width=9)
                draw.rounded_rectangle((cx-60,cy-6,cx+60,cy+75),radius=14,outline=(*ACTIVE_THEME["text"],235),width=4,fill=(*accent,100))
                draw.ellipse((cx-8,cy+17,cx+8,cy+33),fill=(*ACTIVE_THEME["text"],255))
        else:
            nodes=[]
            for n in range(12):
                a=math.tau*n/12+phase
                radius=85+30*(n%3)
                nodes.append((cx+round(math.cos(a)*radius),cy+round(math.sin(a)*radius*0.7)))
            for n, point in enumerate(nodes):
                draw.line(point+nodes[(n+3)%len(nodes)],fill=(*accent,105),width=2)
                draw.ellipse((point[0]-9,point[1]-9,point[0]+9,point[1]+9),fill=(*ACTIVE_THEME["text"],235))
        image.save(frame_dir / f"frame_{idx:04d}.png", format="PNG", optimize=True)

    pattern = frame_dir / "frame_%04d.png"
    _run_clip(["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(pattern), "-t", f"{duration:.6f}",
               "-vf", "format=yuv420p", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
               "-pix_fmt", "yuv420p", str(output_mp4)])


def _render_moving_segment(base_clip: Path, media_path: Path | None, media_kind: str,
                           output_mp4: Path, duration: float, motion_index: int = 0):
    """Composite moving footage or a strongly animated still over kinetic card text."""
    cmd = ["ffmpeg", "-y", "-i", str(base_clip)]
    frames = max(1, round(duration * FPS))
    # Stock footage and generated art both cover the complete 9:16 canvas.
    media_x, media_y, media_w, media_h = 0, 0, WIDTH, HEIGHT
    beat_motion = ((max(1, motion_index) - 1) // 3) % 2
    x_expr = (f"(iw-iw/zoom)*(1-min(on/{frames},1))" if beat_motion else f"(iw-iw/zoom)*min(on/{frames},1)")
    if media_path and media_path.exists() and media_kind == "video":
        cmd += ["-stream_loop", "-1", "-ss", f"{(motion_index % 5) * 0.7:.2f}", "-i", str(media_path)]
        media_filter = (
            f"[1:v]scale={media_w}:{media_h}:force_original_aspect_ratio=increase,crop={media_w}:{media_h},"
            f"zoompan=z='min(zoom+0.0007,1.06)':d=1:x='{x_expr}':"
            f"y='ih/2-(ih/zoom/2)':s={media_w}x{media_h}:fps={FPS},trim=duration={duration:.6f},"
            f"setpts=PTS-STARTPTS,format=rgba[m]"
        )
    elif media_path and media_path.exists() and media_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.6f}", "-i", str(media_path)]
        media_filter = (
            f"[1:v]scale={media_w}:{media_h}:force_original_aspect_ratio=increase,crop={media_w}:{media_h},"
            f"zoompan=z='min(zoom+0.0014,1.13)':d=1:x='{x_expr}':"
            f"y='ih/2-(ih/zoom/2)':s={media_w}x{media_h}:fps={FPS},trim=duration={duration:.6f},"
            f"setpts=PTS-STARTPTS,format=rgba[m]"
        )
    else:
        cmd += ["-t", f"{duration:.6f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                "-pix_fmt", "yuv420p", str(output_mp4)]
        _run_clip(cmd)
        return
    filt = (media_filter +
            f";[0:v]fps={FPS},trim=duration={duration:.6f},setpts=PTS-STARTPTS[base];"
            f"[base][m]overlay=x={media_x}:y={media_y}:shortest=1,format=yuv420p[v]")
    cmd += ["-filter_complex", filt, "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-pix_fmt", "yuv420p", "-t", f"{duration:.6f}", str(output_mp4)]
    _run_clip(cmd)


def _fallback_word_timestamps(text: str, audio_path) -> list[dict]:
    """Estimate speech word timing only if transcription timing is unavailable."""
    tokens = re.findall(r"\S+", str(text or ""))
    if not tokens:
        return []
    duration = DURATION
    if audio_path and Path(audio_path).exists():
        try:
            result = subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)
            ], text=True).strip()
            duration = float(result)
        except Exception:
            pass
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", token))) for token in tokens]
    total = sum(weights) or len(tokens)
    cursor = 0.0
    result = []
    for token, weight in zip(tokens, weights):
        end = cursor + duration * weight / total
        result.append({"word": token, "start": cursor, "end": end})
        cursor = end
    return result


def _write_karaoke_ass(words: list[dict], path: Path) -> None:
    """Burn three-word karaoke captions whose timings come from the generated voice."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kinetic,Arial,46,&H00FFFFFF,&H007C7CEE,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,4,1,2,40,40,250,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def stamp(value):
        value = max(0.0, float(value))
        h = int(value // 3600); m = int((value % 3600) // 60); sec = value % 60
        return f"{h}:{m:02d}:{sec:05.2f}"
    accent = ACTIVE_THEME["accent"]
    ass_accent = f"&H00{accent[2]:02X}{accent[1]:02X}{accent[0]:02X}"
    header = header.replace("&H007C7CEE", ass_accent)
    clean = [w for w in words if str(w.get("word", "")).strip() and float(w.get("end", 0)) > float(w.get("start", 0))]
    events = []
    for base in range(0, len(clean), 3):
        chunk = clean[base:base+3]
        start, end = float(chunk[0]["start"]), float(chunk[-1]["end"])
        if end <= start:
            end = start + 0.3
        # Keep one readable caption track in the lower safe area; no second card headline.
        text = "{\\an2\\pos(360,1030)\\fs(46)\\bord(4)\\shad(1)}"
        for i, word in enumerate(chunk):
            ws = float(word["start"])
            next_start = float(chunk[i+1]["start"]) if i+1 < len(chunk) else float(word["end"])
            centiseconds = max(1, round((max(float(word["end"]), next_start) - ws) * 100))
            label = re.sub(r"[{}]", "", str(word["word"]).replace("\\", ""))
            text += f"{{\\kf{centiseconds}}}{label} "
        events.append(f"Dialogue: 0,{stamp(start)},{stamp(end)},Kinetic,,0,0,0,,{text.strip()}")
    path.write_text(header + "\n".join(events), encoding="utf-8")


def _render_typing_segment(text: str, reply: str, progress: str, output_mp4: Path, duration: float):
    """Type the story-specific prompt and its matching answer."""
    frame_dir = output_mp4.parent / (output_mp4.stem + "_typing")
    frame_dir.mkdir(parents=True, exist_ok=True)
    total = max(1, round(duration * FPS))
    prompt_frames = max(1, round(total * 0.46))
    reply_frames = max(1, round(total * 0.34))
    for idx in range(total):
        if idx < prompt_frames:
            p = idx / max(prompt_frames - 1, 1)
            shown = _progressive(text, p)
            reply_text = ""
            animation_progress = p * 0.55
        else:
            p = min(1.0, (idx - prompt_frames) / max(reply_frames - 1, 1))
            shown = text
            reply_text = _progressive(reply, p)
            animation_progress = 0.55 + p * 0.45
        frame = _make_prompt(shown, progress, reply_text, animation_progress)
        frame.save(frame_dir / f"frame_{idx:04d}.png", format="PNG", optimize=True)
    pattern = frame_dir / "frame_%04d.png"
    _run_clip(["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(pattern), "-t", f"{duration:.6f}",
               "-vf", f"scale={WIDTH}:{HEIGHT},fps={FPS},format=yuv420p", "-an",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(output_mp4)])


def render_reference_style_video(
    script: dict,
    audio_path,
    words,
    output_filename,
    scene_assets=None,
) -> Path:
    """Render a full-bleed 12-second, 1080x1920 vertical video with one caption track."""
    global ACTIVE_THEME
    ACTIVE_THEME = _select_theme(output_filename)
    logger.info("Selected interface theme %s for %s", ACTIVE_THEME["name"], output_filename)
    output = RENDERS_DIR / f"{output_filename}.mp4"
    title = str(script.get("yt_title") or script.get("title") or "AI news update").strip()
    hook = str(script.get("hook") or "").strip()
    body = str(script.get("body") or "").strip()
    payoff = str(script.get("payoff") or script.get("loop_line") or "").strip()
    short_body = body.split(".")[0].strip()
    if not short_body:
        short_body = hook or title

    copy = script.get("_reference_copy") or {}
    # Preserve all unique clips and stills; stills receive different Ken Burns moves.
    scene_media = {}
    scene_queries = {}
    for item in scene_assets or []:
        if not isinstance(item, dict):
            continue
        sid = int(item.get("scene_id", 0))
        scene_queries[sid] = str(item.get("query", ""))
        candidates = item.get("assets") or ([item] if item.get("asset_path") else [])
        parsed = []
        for candidate in candidates:
            value = candidate.get("asset_path")
            if not value:
                continue
            path = Path(value)
            kind = str(candidate.get("asset_type", "")).lower()
            if path.exists() and (kind == "video" or path.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"}):
                parsed.append((path, "video", str(candidate.get("source", ""))))
            elif path.exists() and (kind == "image" or path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}):
                parsed.append((path, "image", str(candidate.get("source", ""))))
        scene_media[sid] = parsed

    hook = copy.get("hook", hook)
    detail = copy.get("detail", short_body)
    payoff = copy.get("payoff", payoff)
    segments = copy.get("narration_segments", [hook, detail, f"{payoff} {copy.get('cta_line', '')}"])
    narration_words = words or _fallback_word_timestamps(copy.get("narration", ""), audio_path)
    segment_counts = [max(1, len(re.findall(r"\b[\w]+(?:['’][\w]+)?\b", text))) for text in segments]
    expected_total = max(1, sum(segment_counts))
    # Speech recognition provides actual word times; proportional token boundaries
    # split the voice into the three exact text beats used by the script.
    ends = []
    cumulative = 0
    for count in segment_counts[:-1]:
        cumulative += count
        index = min(len(narration_words)-1, max(0, round(cumulative * len(narration_words) / expected_total)-1))
        ends.append(float(narration_words[index]["end"]))
    speech_end = float(narration_words[-1]["end"]) if narration_words else 0.0
    ends.append(max(speech_end, 0.1))
    first_end = max(0.5, min(DURATION * 0.42, ends[0]))
    second_end = max(first_end + 0.5, min(DURATION * 0.70, ends[1]))
    # Keep the close concise and use the remaining screen time for the actual story visuals.
    third_end = DURATION - 1.0
    scene_ends = [first_end, min(second_end, third_end - 0.5), third_end]
    durations = [scene_ends[0], scene_ends[1]-scene_ends[0], scene_ends[2]-scene_ends[1], 1.0]
    # Guard against sparse/failed recognition returning unusably short sections.
    if any(value < 0.35 for value in durations):
        durations = [DURATION * 0.22, DURATION * 0.25, DURATION * 0.53 - 1.0, 1.0]
    # Reserve transition overlap from the three beat joins, then give that time to the close.
    transition_specs = [("smoothleft", 0.14), ("smoothright", 0.14), ("fade", 0.22)]
    transition_overlap = sum(duration for _, duration in transition_specs)
    durations[3] = 1.0 + transition_overlap
    close_start = DURATION - durations[3]
    cta_start = float(narration_words[-2]["start"]) if len(narration_words) >= 2 else close_start
    logo_start = max(close_start, min(cta_start, DURATION - 0.9))
    part_specs = [(1, hook), (2, detail), (3, payoff or "Why it matters")]
    cta_keyword = copy.get("cta_keyword", "FOLLOW")
    with tempfile.TemporaryDirectory(prefix=f"{output_filename}_frames_", dir=str(RENDERS_DIR)) as tmp:
        tmpdir = Path(tmp)
        scene_paths = []
        cut_number = 0
        for beat_index, (part, beat_text) in enumerate(part_specs):
            tokens = re.findall(r"\S+", beat_text)
            phrases = [" ".join(tokens[round(i*len(tokens)/3):round((i+1)*len(tokens)/3)]) for i in range(3)]
            beat_duration = durations[beat_index]
            shot_duration = beat_duration / 3
            candidates = scene_media.get(part, [])
            query = scene_queries.get(part) or beat_text
            for local_index, phrase in enumerate(phrases):
                cut_number += 1
                clip_path = tmpdir / f"scene_{cut_number:02d}.mp4"
                # Never loop one stock asset to fake variety: fill missing beat slots with a fresh local graphic.
                media_match = candidates[local_index] if local_index < len(candidates) else (None, "graphic", "MOTION GRAPHIC")
                media_path, media_kind, media_source = media_match
                if media_path is None:
                    media_path = tmpdir / f"fallback_visual_{cut_number:02d}.mp4"
                    _render_fallback_visual(query or phrase, (local_index % 3) + 1, media_path,
                                            shot_duration, shot_index=cut_number)
                    media_kind = "video"
                base_clip = tmpdir / f"card_text_{cut_number:02d}.mp4"
                source_label = media_source.replace("_", " ").upper() if media_source else "MOTION GRAPHIC"
                summary = beat_text if phrase.strip().lower() == beat_text.strip().lower() else ""
                _render_animated_art(
                    lambda p, part=part, phrase=phrase, summary=summary, source_label=source_label,
                           shot=cut_number: _make_card(script, None, part, phrase or beat_text, summary, p,
                                                       source_label, shot_index=shot, shot_total=10),
                    base_clip, shot_duration)
                _render_moving_segment(base_clip, media_path, media_kind, clip_path, shot_duration, cut_number)
                scene_paths.append(clip_path)

        end_clip = tmpdir / "scene_end.mp4"
        outro_query = scene_queries.get(3) or payoff or hook or "AI research motion graphics"
        _render_fallback_visual(outro_query, 3, end_clip, durations[3], shot_index=10)
        scene_paths.append(end_clip)

        captions_path = tmpdir / "voice_captions.ass"
        _write_karaoke_ass(narration_words, captions_path)

        music_track = ASSETS_DIR / "music" / "ambient_tech_drone.mp3"
        if not music_track.exists():
            from music_generator import ensure_commercial_safe_music
            music_track = ensure_commercial_safe_music()

        # Keep three fast cuts inside each spoken beat, then blend only the larger story turns.
        cmd = ["ffmpeg", "-y"]
        for scene_path in scene_paths:
            cmd.extend(["-i", str(scene_path)])
        logo_path = ASSETS_DIR / "brand" / "logo_4k.png"
        if not logo_path.exists():
            raise FileNotFoundError(f"Required brand logo is missing: {logo_path}")
        logo_index = len(scene_paths)
        cmd.extend(["-loop", "1", "-framerate", str(FPS), "-t", f"{DURATION:.3f}", "-i", str(logo_path)])
        music_index = logo_index + 1
        cmd.extend(["-stream_loop", "-1", "-i", str(music_track)])
        voice_path = Path(audio_path) if audio_path else None
        has_voice = bool(voice_path and voice_path.exists())
        voice_index = None
        if has_voice:
            voice_index = music_index + 1
            cmd.extend(["-i", str(voice_path)])
        # Quiet transition cues accent the three narrative moves, not every fast cut.
        sfx_dir = ASSETS_DIR / "sfx"
        starts = []
        cursor = 0.0
        for beat in durations:
            starts.append(cursor)
            cursor += beat
        sound_events = [("ui_open.wav", 0.06, 0.12)]
        prior_overlap = 0.0
        for transition_index, (_, overlap) in enumerate(transition_specs, start=1):
            seam_time = starts[transition_index] - prior_overlap - overlap / 2
            sound_events.append(("whoosh.wav" if transition_index != 2 else "reveal.wav",
                                 max(0.0, seam_time + 0.02), 0.09))
            prior_overlap += overlap
        active_events = [(sfx_dir / name, at, gain) for name, at, gain in sound_events if (sfx_dir / name).exists()]
        for path, _, _ in active_events:
            cmd.extend(["-i", str(path)])
        music_gain = 0.22 if has_voice else 0.12
        ass_filter = captions_path.as_posix().replace(":", r"\:")
        video_filters = []
        for index in range(len(scene_paths)):
            video_filters.append(f"[{index}:v]fps={FPS},settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[v{index}]")
        beat_labels = []
        for beat_index in range(3):
            first = beat_index * 3
            label = f"beat{beat_index}"
            video_filters.append(f"[v{first}][v{first+1}][v{first+2}]concat=n=3:v=1:a=0,settb=AVTB,setpts=PTS-STARTPTS[{label}]")
            beat_labels.append(label)
        video_filters.append(f"[v9]settb=AVTB,setpts=PTS-STARTPTS[close]")
        current_label = beat_labels[0]
        elapsed = durations[0]
        for transition_index, (transition_name, overlap) in enumerate(transition_specs, start=1):
            incoming = beat_labels[transition_index] if transition_index < 3 else "close"
            output_label = f"mix{transition_index}"
            offset = max(0.0, elapsed - overlap)
            video_filters.append(
                f"[{current_label}][{incoming}]xfade=transition={transition_name}:duration={overlap:.3f}:offset={offset:.6f}[{output_label}]"
            )
            current_label = output_label
            elapsed += durations[transition_index] - overlap
        video_filters.append(
            f"[{current_label}]fps={FPS},scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}:flags=lanczos,"
            f"subtitles=filename='{ass_filter}',format=yuv420p[captioned]"
        )
        video_filters.append(
            f"[{logo_index}:v]scale=240:240:flags=lanczos,format=rgba,"
            f"fade=t=in:st={logo_start:.3f}:d=0.24:alpha=1[brandlogo]"
        )
        video_filters.append(
            f"[captioned][brandlogo]overlay=x='(W-w)/2':"
            f"y='if(lt(t,{logo_start+0.24:.3f}),380-12*(t-{logo_start:.3f})/0.24,368)':"
            f"enable='gte(t,{logo_start:.3f})':shortest=1,format=yuv420p[vout]"
        )
        filters = video_filters + [
            f"[{music_index}:a]atrim=duration={DURATION:.3f},asetpts=PTS-STARTPTS,volume={music_gain:.2f}[musicraw]"
        ]
        if has_voice:
            filters.append(f"[{voice_index}:a]aresample=44100,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,apad,atrim=duration={DURATION:.3f},volume=1.0,afade=t=out:st={DURATION-0.8:.3f}:d=0.8[voiceraw]")
            filters.append("[voiceraw]asplit=2[voiceduck][voicemix]")
            filters.append("[musicraw][voiceduck]sidechaincompress=threshold=0.025:ratio=5:attack=20:release=450[duckedmusic]")
            mix_inputs = ["[voicemix]", "[duckedmusic]"]
        else:
            mix_inputs = ["[musicraw]"]
        sfx_start = (voice_index + 1) if has_voice else (music_index + 1)
        for idx, (_, at, gain) in enumerate(active_events, start=sfx_start):
            delay_ms = round(at * 1000)
            filters.append(f"[{idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={gain:.2f},adelay={delay_ms}|{delay_ms},apad,atrim=duration={DURATION:.3f}[sfx{idx}]")
            mix_inputs.append(f"[sfx{idx}]")
        filters.append("".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95,afade=t=out:st={DURATION-1.5:.3f}:d=1.5[aout]")
        cmd.extend(["-filter_complex", ";".join(filters),
            "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-t", f"{DURATION:.3f}", "-movflags", "+faststart", str(output)])
        _run_clip(cmd)
    logger.info("Rendered reference-style video: %s", output)
    return output
