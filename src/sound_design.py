"""
sound_design.py - Procedural SFX generation and FFmpeg sync/mix helpers.
"""

import logging
import subprocess
from pathlib import Path
from config import ASSETS_DIR, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "sound.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

SFX_DIR = ASSETS_DIR / "sfx"
SFX_DIR.mkdir(parents=True, exist_ok=True)

# (name, ffmpeg -filter_complex audio graph producing [out])
SFX_RECIPES = {
    "whoosh": (
        "anoisesrc=d=0.35:c=pink:r=44100[a];"
        "[a]highpass=f=500,lowpass=f=5000,"
        "afade=t=in:st=0:d=0.08,afade=t=out:st=0.12:d=0.23,"
        "volume=0.22[out]"
    ),
    "pop": (
        "sine=frequency=880:duration=0.09[a1];"
        "sine=frequency=1320:duration=0.06[a2];"
        "[a1][a2]amix=inputs=2,"
        "afade=t=in:st=0:d=0.005,afade=t=out:st=0.02:d=0.07,"
        "volume=0.18[out]"
    ),
    "click": (
        "sine=frequency=1800:duration=0.03[a];"
        "anoisesrc=d=0.03:c=white:r=44100[n];"
        "[a][n]amix=inputs=2,afade=t=out:st=0:d=0.03,volume=0.12[out]"
    ),
    "transition": (
        "anoisesrc=d=0.28:c=brown:r=44100[a];"
        "[a]lowpass=f=1200,afade=t=in:st=0:d=0.06,afade=t=out:st=0.1:d=0.18,"
        "volume=0.16[out]"
    ),
    "impact": (
        "sine=frequency=90:duration=0.22[a];"
        "[a]afade=t=in:st=0:d=0.005,afade=t=out:st=0.02:d=0.2,volume=0.2[out]"
    ),
    "ui_open": (
        "sine=frequency=520:duration=0.12[a1];"
        "sine=frequency=780:duration=0.12[a2];"
        "[a2]adelay=40|40[d2];"
        "[a1][d2]amix=inputs=2,afade=t=out:st=0.04:d=0.08,volume=0.14[out]"
    ),
    "typing": (
        "anoisesrc=d=0.08:c=white:r=44100[a];"
        "[a]highpass=f=2500,lowpass=f=7000,afade=t=out:st=0:d=0.08,volume=0.06[out]"
    ),
    "reveal": (
        "sine=frequency=660:duration=0.18[a1];"
        "sine=frequency=990:duration=0.18[a2];"
        "[a2]adelay=60|60[d2];"
        "[a1][d2]amix=inputs=2,afade=t=in:st=0:d=0.02,afade=t=out:st=0.08:d=0.1,volume=0.15[out]"
    ),
}


def ensure_sfx(name: str) -> Path | None:
    key = str(name or "").lower().strip().replace("-", "_").replace(" ", "_")
    aliases = {
        "swoosh": "whoosh",
        "slide": "whoosh",
        "zoom": "whoosh",
        "tap": "click",
        "button": "click",
        "ding": "reveal",
        "chime": "reveal",
        "open": "ui_open",
        "window": "ui_open",
        "hit": "impact",
        "text": "typing",
        "cut": "transition",
    }
    key = aliases.get(key, key)
    recipe = SFX_RECIPES.get(key)
    if not recipe:
        return None
    out = SFX_DIR / f"{key}.wav"
    if out.exists() and out.stat().st_size > 1000:
        return out
    cmd = [
        "ffmpeg", "-y",
        "-filter_complex", recipe,
        "-map", "[out]",
        "-ar", "44100", "-ac", "2",
        str(out),
    ]
    try:
        subprocess.run(cmd, capture_output=True, check=True)
        logger.info(f"Generated SFX: {out}")
        return out if out.exists() else None
    except Exception as e:
        logger.warning(f"SFX generation failed for {key}: {e}")
        return None


def get_sfx(name: str) -> Path | None:
    return ensure_sfx(name)


def collect_scene_sfx(scenes: list[dict] | None, total_duration: float) -> list[tuple[Path, float]]:
    """Returns list of (sfx_path, start_time_seconds) for scene events."""
    events: list[tuple[Path, float]] = []
    if not scenes:
        return events
    for idx, scene in enumerate(scenes):
        start = float(scene.get("start_time", 0) or 0)
        # Transition-in SFX (skip first hard cut)
        if idx > 0:
            tin = scene.get("transition_in") or "fade"
            sfx_name = "whoosh" if "slide" in str(tin) or "wipe" in str(tin) or "zoom" in str(tin) else "transition"
            path = get_sfx(sfx_name)
            if path:
                events.append((path, max(0.0, start - 0.05)))
        # Scene-declared sound effects
        for name in scene.get("sound_effects") or []:
            path = get_sfx(str(name))
            if path:
                events.append((path, max(0.0, min(start, total_duration))))
        # Visual-type accents
        vtype = str(scene.get("visual_type") or "").lower()
        if vtype in ("interface_demo", "diagram"):
            path = get_sfx("ui_open")
            if path:
                events.append((path, max(0.0, start + 0.02)))
        elif vtype in ("typography", "number_callout"):
            path = get_sfx("reveal")
            if path:
                events.append((path, max(0.0, start + 0.02)))
    # De-duplicate near-identical events
    events.sort(key=lambda x: x[1])
    deduped: list[tuple[Path, float]] = []
    for p, t in events:
        if not deduped or abs(deduped[-1][1] - t) > 0.08 or deduped[-1][0] != p:
            deduped.append((p, t))
    return deduped


def build_sfx_mix(base_label: str, events: list[tuple[Path, float]], start_index: int = 3) -> tuple[list[str], list[str], str]:
    """
    Build FFmpeg inputs/filter parts for SFX events.
    Returns (input_args, filter_parts, output_label) to mix into existing audio label.
    `base_label` should be an existing audio stream label name without brackets (e.g. "aout").
    `start_index` is the ffmpeg input index where SFX files will begin.
    """
    if not events:
        return [], [], base_label
    inputs: list[str] = []
    filters: list[str] = []
    mix_inputs = [f"[{base_label}]"]
    for i, (path, start_t) in enumerate(events):
        idx = start_index + i
        inputs.extend(["-i", str(path)])
        delay_ms = max(0, int(start_t * 1000))
        lbl = f"sfx{i}"
        filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=0.35[{lbl}]")
        mix_inputs.append(f"[{lbl}]")
    out = "amix_sfx"
    filters.append(
        f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=0:normalize=0[{out}]"
    )
    return inputs, filters, out
