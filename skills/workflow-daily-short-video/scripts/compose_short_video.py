#!/usr/bin/env python3
"""
Compose daily (<=30s) 9:16 short video and cover image from Google Flow raw assets.

Supports dynamic units (each <=10s) and 4 narrative-driven polymorphic layouts:
  - hook:       Top stage badge + high-impact hook headline card
  - metrics:    Top thesis + staggered 2-3 high-contrast data metric cards
  - contrast:   Top thesis + staggered two-column rumor-vs-truth contrast panel
  - conclusion: Top takeaway + staggered bottom-line insight & CTA card

Uses SVG -> rsvg-convert -> PNG -> FFmpeg staggered kinetic compositing.
Zero third-party Python dependencies. Preserves all intermediate artifacts under build/.
"""

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


TARGET_W = 1080
TARGET_H = 1920
TARGET_FPS = 30
MAX_TOTAL_DURATION_SEC = 30.5
MAX_UNIT_DURATION_SEC = 10.5
TRANSITION_DURATION_SEC = 0.35
HEAD_AUDIO_FADE_SEC = 0.15
TAIL_AUDIO_FADE_SEC = 0.35
TITLE_CENTER_Y = TARGET_H // 3  # 640px: 1/3 vertical focal anchor
TITLE_MAX_W = 920
SAFE_BOTTOM_Y = 1460
CENTER_CARD_Y = 1020
COVER_SAFE_TOP_Y = 400
COVER_SIDE_MARGIN = 80
COVER_MAX_TEXT_W = TARGET_W - 2 * COVER_SIDE_MARGIN

TYPOGRAPHY_STYLES = {
    "editorial_minimal": {
        "card_radius": 14,
        "inner_radius": 10,
        "box_for_text_card": False,
        "show_left_bar": False,
        "border_width": 1.2,
        "is_geek": False,
    },
    "breaking_punch": {
        "card_radius": 6,
        "inner_radius": 4,
        "box_for_text_card": True,
        "show_left_bar": True,
        "border_width": 2.5,
        "is_geek": False,
    },
    "data_dashboard": {
        "card_radius": 24,
        "inner_radius": 16,
        "box_for_text_card": True,
        "show_left_bar": True,
        "border_width": 1.8,
        "is_geek": False,
    },
    "geek_radar": {
        "card_radius": 10,
        "inner_radius": 8,
        "box_for_text_card": True,
        "show_left_bar": False,
        "border_width": 1.6,
        "is_geek": True,
    },
}

STYLE_DEFAULT_TYPOGRAPHY = {
    "cinematic_surreal": "editorial_minimal",
    "macro_tech": "data_dashboard",
    "cyber_kinetic": "geek_radar",
    "editorial_2d": "editorial_minimal",
}

PACE_CONFIGS = {
    "cinematic": {
        "trans_dur": 0.35,
        "xfade": "fade",
        "card_delay": 1.40,
        "slide_px": 44,
        "slide_dur": 0.35,
    },
    "punchy": {
        "trans_dur": 0.25,
        "xfade": "smoothleft",
        "card_delay": 0.65,
        "slide_px": 60,
        "slide_dur": 0.22,
    },
    "steady": {
        "trans_dur": 0.30,
        "xfade": "dissolve",
        "card_delay": 1.00,
        "slide_px": 32,
        "slide_dur": 0.30,
    },
}

STYLE_DEFAULT_PACE = {
    "cinematic_surreal": "cinematic",
    "macro_tech": "steady",
    "cyber_kinetic": "punchy",
    "editorial_2d": "steady",
}

THEMES = {
    "cinematic_surreal": {
        "is_dark": True,
        "title_primary": "#F8FAFC",
        "title_secondary": "#CBD5E1",
        "accent": "#FBBF24",
        "accent_soft": "rgba(251, 191, 36, 0.16)",
        "accent_border": "rgba(251, 191, 36, 0.55)",
        "danger": "#F87171",
        "danger_soft": "rgba(248, 113, 113, 0.14)",
        "danger_border": "rgba(248, 113, 113, 0.45)",
        "card_bg": "rgba(10, 14, 24, 0.78)",
        "card_inner": "rgba(255, 255, 255, 0.06)",
        "card_border": "rgba(255, 255, 255, 0.16)",
        "pill_bg": "rgba(12, 17, 29, 0.76)",
        "scrim_rgb": "6, 9, 16",
    },
    "macro_tech": {
        "is_dark": True,
        "title_primary": "#F8FAFC",
        "title_secondary": "#CBD5E1",
        "accent": "#38BDF8",
        "accent_soft": "rgba(56, 189, 248, 0.16)",
        "accent_border": "rgba(56, 189, 248, 0.55)",
        "danger": "#FB7185",
        "danger_soft": "rgba(251, 113, 133, 0.14)",
        "danger_border": "rgba(251, 113, 133, 0.45)",
        "card_bg": "rgba(8, 15, 28, 0.80)",
        "card_inner": "rgba(255, 255, 255, 0.06)",
        "card_border": "rgba(255, 255, 255, 0.16)",
        "pill_bg": "rgba(10, 18, 34, 0.78)",
        "scrim_rgb": "5, 10, 20",
    },
    "cyber_kinetic": {
        "is_dark": True,
        "title_primary": "#FFFFFF",
        "title_secondary": "#CBD5E1",
        "accent": "#22D3EE",
        "accent_soft": "rgba(34, 211, 238, 0.16)",
        "accent_border": "rgba(34, 211, 238, 0.55)",
        "danger": "#F43F5E",
        "danger_soft": "rgba(244, 63, 94, 0.14)",
        "danger_border": "rgba(244, 63, 94, 0.45)",
        "card_bg": "rgba(9, 11, 22, 0.82)",
        "card_inner": "rgba(255, 255, 255, 0.06)",
        "card_border": "rgba(255, 255, 255, 0.16)",
        "pill_bg": "rgba(9, 11, 22, 0.80)",
        "scrim_rgb": "6, 8, 18",
    },
    "editorial_2d": {
        "is_dark": False,
        "title_primary": "#18181B",
        "title_secondary": "#52525B",
        "accent": "#E11D48",
        "accent_soft": "rgba(225, 29, 72, 0.10)",
        "accent_border": "rgba(225, 29, 72, 0.45)",
        "danger": "#64748B",
        "danger_soft": "rgba(100, 116, 139, 0.10)",
        "danger_border": "rgba(100, 116, 139, 0.35)",
        "card_bg": "rgba(255, 252, 245, 0.92)",
        "card_inner": "rgba(24, 24, 27, 0.05)",
        "card_border": "rgba(24, 24, 27, 0.16)",
        "pill_bg": "rgba(255, 252, 245, 0.90)",
        "scrim_rgb": "248, 245, 238",
    },
}


def require_binary(name: str, install_hint: str) -> str:
    """Ensure required external binary exists on PATH."""
    path = shutil.which(name)
    if not path:
        raise RuntimeError(f"Missing required binary '{name}'. Install with: {install_hint}")
    return path


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
    """Run subprocess and raise descriptive error on failure."""
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDERR:\n{proc.stderr.strip()}"
        )
    return proc


def probe_media(ffprobe_bin: str, media_path: Path) -> dict:
    """Return duration (float) and has_audio (bool) for a media file."""
    proc = run_cmd([
        ffprobe_bin,
        "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "json",
        str(media_path),
    ])
    data = json.loads(proc.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    streams = data.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    return {"duration": duration, "has_audio": has_audio}


def strip_highlight_markers(text: str) -> str:
    """Remove [[...]] semantic highlight markers for width measurement and plain text."""
    return text.replace("[[", "").replace("]]", "")


def split_cover_title(title: str) -> tuple[str, str]:
    """Split cover title into two visually balanced lines (hook + punchline)."""
    title = strip_highlight_markers(title).strip()
    if not title:
        return ("", "")
    m = re.match(r"^(.{2,12}[？！，：?!,:])(.{2,12})$", title)
    if m:
        return (m.group(1).strip(), m.group(2).strip())
    total_w = visual_width(title)
    if total_w <= 6.5:
        return (title, "")

    target_w = total_w / 2.0
    best_idx = 1
    best_diff = float("inf")
    cur_w = 0.0
    for idx, ch in enumerate(title[:-1], start=1):
        cur_w += 0.58 if ord(ch) < 128 else 1.0
        # Penalize splitting inside an alphanumeric token so ASCII words/numbers stay intact.
        is_mid_ascii = ch.isascii() and ch.isalnum() and title[idx].isascii() and title[idx].isalnum()
        penalty = 2.5 if is_mid_ascii else 0.0
        diff = abs(cur_w - target_w) + penalty
        if diff < best_diff:
            best_diff = diff
            best_idx = idx
    return (title[:best_idx].strip(), title[best_idx:].strip())


def fit_font_size(
    text: str,
    base_size: int,
    min_size: int,
    max_width: float,
    letter_spacing: float = 0.0,
) -> int:
    """Scale font size down within [min_size, base_size] so text fits inside max_width."""
    plain = strip_highlight_markers(text).strip()
    if not plain or max_width <= 0:
        return base_size
    spacing_w = max(0, len(plain) - 1) * letter_spacing
    est_w = visual_width(plain) * base_size * 1.04 + spacing_w
    if est_w <= max_width:
        return base_size
    available = max(1.0, max_width - spacing_w)
    scaled = int(available / (max(visual_width(plain), 0.5) * 1.04))
    return max(min_size, min(base_size, scaled))


def visual_width(text: str) -> float:
    """Approximate visual width in CJK character units."""
    plain = strip_highlight_markers(text)
    return sum(0.58 if ord(ch) < 128 else 1.0 for ch in plain)


def wrap_lines(text: str, max_units_per_line: float = 13.0) -> list[str]:
    """Wrap CJK + ASCII text cleanly, preferring punctuation boundaries."""
    text = text.strip()
    if not text:
        return []
    if visual_width(text) <= max_units_per_line:
        return [text]

    # Try splitting cleanly at Chinese/English punctuation first
    clauses = re.split(r"(?<=[，。？！；：,!?;:])", text)
    clauses = [c for c in clauses if c]
    if len(clauses) > 1:
        lines: list[str] = []
        cur = ""
        for cl in clauses:
            if cur and visual_width(cur + cl) > max_units_per_line:
                lines.extend(wrap_lines_hard(cur, max_units_per_line))
                cur = cl
            else:
                cur += cl
        if cur:
            lines.extend(wrap_lines_hard(cur, max_units_per_line))
        return lines
    return wrap_lines_hard(text, max_units_per_line)


def wrap_lines_hard(text: str, max_units_per_line: float) -> list[str]:
    """Character-level fallback wrapping avoiding single-char orphans and keeping [[...]] intact."""
    if visual_width(text) <= max_units_per_line:
        return [text]
    tokens = re.findall(r"\[\[.*?\]\]|.", text)
    lines: list[str] = []
    cur = ""
    cur_w = 0.0
    for tok in tokens:
        w = visual_width(tok)
        if cur and cur_w + w > max_units_per_line:
            lines.append(cur)
            cur = tok
            cur_w = w
        else:
            cur += tok
            cur_w += w
    if cur:
        if len(strip_highlight_markers(cur)) == 1 and lines:
            lines[-1] += cur
        else:
            lines.append(cur)
    return lines


def highlight_tspans(line: str, base_color: str, accent_color: str) -> str:
    """Render SVG <tspan> elements, highlighting [[keywords]] and numbers/percentages in accent_color."""
    out: list[str] = []
    segments = re.split(r"(\[\[.*?\]\])", line)
    for seg in segments:
        if not seg:
            continue
        if seg.startswith("[[") and seg.endswith("]]"):
            kw = html.escape(seg[2:-2])
            if kw:
                out.append(f'<tspan fill="{accent_color}" font-weight="900">{kw}</tspan>')
            continue
        parts = re.split(r"([+-]?\d+(?:\.\d+)?[%倍亿万千美元+]?)", seg)
        for part in parts:
            if not part:
                continue
            esc = html.escape(part)
            if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[%倍亿万千美元+]+", part) or re.fullmatch(r"[+-]?\d+(?:\.\d+)?", part):
                out.append(f'<tspan fill="{accent_color}" font-weight="900">{esc}</tspan>')
            else:
                out.append(f'<tspan fill="{base_color}">{esc}</tspan>')
    return "".join(out)


def render_svg_to_png(rsvg_bin: str, svg_path: Path, png_path: Path) -> None:
    """Rasterize SVG to exact 1080x1920 transparent PNG using rsvg-convert."""
    run_cmd([
        rsvg_bin,
        "-w", str(TARGET_W),
        "-h", str(TARGET_H),
        "-o", str(png_path),
        str(svg_path),
    ])


def build_cover_svg(
    svg_path: Path,
    title: str,
    subtitle: str,
    eyebrow: str,
    theme: dict,
    font_name: str,
    cover_layout: str = "top_editorial",
) -> None:
    """Generate a 1080x1920 cover overlay SVG supporting top_editorial, center_poster, and bottom_magazine."""
    line1, line2 = split_cover_title(title)
    scrim = theme["scrim_rgb"]
    shadow_opacity = "0.75" if theme["is_dark"] else "0.18"
    shadow_color = "#000000" if theme["is_dark"] else "#18181B"
    eyebrow_clean = eyebrow.strip()
    eyebrow_text = html.escape(eyebrow_clean)
    sub_clean = subtitle.strip()

    if cover_layout == "center_poster":
        eyebrow_w = min(COVER_MAX_TEXT_W, max(320, int(visual_width(eyebrow_clean) * 28 + 100)))
        eyebrow_x = (TARGET_W - eyebrow_w) // 2
        eyebrow_y = 720
        eyebrow_font_size = fit_font_size(eyebrow_clean, 24, 18, eyebrow_w - 72, letter_spacing=2)

        line1_size = fit_font_size(line1, 102, 56, COVER_MAX_TEXT_W, letter_spacing=2)
        line1_y = 880
        line2_svg = ""
        sub_y = line1_y + 110
        if line2:
            line2_size = fit_font_size(line2, 118, 60, COVER_MAX_TEXT_W, letter_spacing=3)
            line2_y = line1_y + 138
            line2_svg = (
                f'<text x="540" y="{line2_y}" text-anchor="middle" '
                f'font-family="{html.escape(font_name)}, sans-serif" font-size="{line2_size}" '
                f'font-weight="900" letter-spacing="3" fill="{theme["accent"]}" '
                f'filter="url(#textShadow)">{html.escape(line2)}</text>'
            )
            sub_y = line2_y + 108

        sub_svg = ""
        if sub_clean:
            sub_escaped = highlight_tspans(sub_clean, theme["title_primary"], theme["accent"])
            pill_w = min(COVER_MAX_TEXT_W, max(440, int(visual_width(sub_clean) * 40 + 110)))
            pill_x = (TARGET_W - pill_w) // 2
            sub_font_size = fit_font_size(sub_clean, 36, 24, pill_w - 64, letter_spacing=1)
            sub_text_y = sub_y + 36 + int(sub_font_size * 0.34)
            sub_svg = f"""
  <rect x="{pill_x}" y="{sub_y}" width="{pill_w}" height="72" rx="36"
        fill="{theme['pill_bg']}" stroke="{theme['accent_border']}" stroke-width="2"/>
  <text x="540" y="{sub_text_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{sub_font_size}"
        font-weight="700" letter-spacing="1">{sub_escaped}</text>"""

        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}">
  <defs>
    <linearGradient id="centerScrim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="rgb({scrim})" stop-opacity="0"/>
      <stop offset="30%" stop-color="rgb({scrim})" stop-opacity="0.68"/>
      <stop offset="70%" stop-color="rgb({scrim})" stop-opacity="0.68"/>
      <stop offset="100%" stop-color="rgb({scrim})" stop-opacity="0"/>
    </linearGradient>
    <filter id="textShadow" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="8" stdDeviation="14" flood-color="{shadow_color}" flood-opacity="{shadow_opacity}"/>
    </filter>
  </defs>
  <rect x="0" y="540" width="{TARGET_W}" height="760" fill="url(#centerScrim)"/>
  <rect x="{eyebrow_x}" y="{eyebrow_y}" width="{eyebrow_w}" height="46" rx="23"
        fill="{theme['pill_bg']}" stroke="{theme['card_border']}" stroke-width="1.5"/>
  <text x="540" y="{eyebrow_y + 31}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{eyebrow_font_size}"
        font-weight="700" letter-spacing="2" fill="{theme['title_secondary']}">{eyebrow_text}</text>
  <text x="540" y="{line1_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{line1_size}"
        font-weight="900" letter-spacing="2" fill="{theme['title_primary']}"
        filter="url(#textShadow)">{html.escape(line1)}</text>
  {line2_svg}
  <rect x="492" y="{sub_y - 34}" width="96" height="5" rx="2.5" fill="{theme['accent']}"/>
  {sub_svg}
</svg>
"""
        svg_path.write_text(svg, encoding="utf-8")
        return

    if cover_layout == "bottom_magazine":
        base_y = 1120
        eyebrow_font_size = fit_font_size(eyebrow_clean, 24, 18, COVER_MAX_TEXT_W, letter_spacing=2)
        line1_size = fit_font_size(line1, 88, 52, COVER_MAX_TEXT_W - 24, letter_spacing=1.5)
        line1_y = base_y + 76
        line2_svg = ""
        sub_y = line1_y + 64
        if line2:
            line2_size = fit_font_size(line2, 102, 56, COVER_MAX_TEXT_W - 24, letter_spacing=2)
            line2_y = line1_y + 114
            line2_svg = (
                f'<text x="108" y="{line2_y}" '
                f'font-family="{html.escape(font_name)}, sans-serif" font-size="{line2_size}" '
                f'font-weight="900" letter-spacing="2" fill="{theme["accent"]}" '
                f'filter="url(#textShadow)">{html.escape(line2)}</text>'
            )
            sub_y = line2_y + 62

        sub_svg = ""
        if sub_clean:
            sub_escaped = highlight_tspans(sub_clean, theme["title_secondary"], theme["accent"])
            sub_font_size = fit_font_size(sub_clean, 36, 24, COVER_MAX_TEXT_W - 24, letter_spacing=1)
            sub_svg = (
                f'<text x="108" y="{sub_y + 24}" '
                f'font-family="{html.escape(font_name)}, sans-serif" font-size="{sub_font_size}" '
                f'font-weight="700" letter-spacing="1">{sub_escaped}</text>'
            )

        bar_h = (sub_y + 40) - (base_y - 10)
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}">
  <defs>
    <linearGradient id="botScrim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="rgb({scrim})" stop-opacity="0"/>
      <stop offset="40%" stop-color="rgb({scrim})" stop-opacity="0.78"/>
      <stop offset="100%" stop-color="rgb({scrim})" stop-opacity="0.88"/>
    </linearGradient>
    <filter id="textShadow" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="6" stdDeviation="12" flood-color="{shadow_color}" flood-opacity="{shadow_opacity}"/>
    </filter>
  </defs>
  <rect x="0" y="920" width="{TARGET_W}" height="1000" fill="url(#botScrim)"/>
  <rect x="80" y="{base_y - 10}" width="10" height="{bar_h}" rx="5" fill="{theme['accent']}"/>
  <text x="108" y="{base_y + 12}"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{eyebrow_font_size}"
        font-weight="800" letter-spacing="2" fill="{theme['accent']}">{eyebrow_text}</text>
  <text x="108" y="{line1_y}"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{line1_size}"
        font-weight="900" letter-spacing="1.5" fill="{theme['title_primary']}"
        filter="url(#textShadow)">{html.escape(line1)}</text>
  {line2_svg}
  {sub_svg}
</svg>
"""
        svg_path.write_text(svg, encoding="utf-8")
        return

    # Default: top_editorial
    eyebrow_w = min(COVER_MAX_TEXT_W, max(340, int(visual_width(eyebrow_clean) * 28 + 108)))
    eyebrow_x = (TARGET_W - eyebrow_w) // 2
    eyebrow_y = COVER_SAFE_TOP_Y
    eyebrow_font_size = fit_font_size(eyebrow_clean, 25, 18, eyebrow_w - 84, letter_spacing=2)

    line1_size = fit_font_size(line1, 94, 54, COVER_MAX_TEXT_W, letter_spacing=2)
    line1_y = eyebrow_y + 150

    line2_svg = ""
    sub_y = line1_y + 110
    if line2:
        line2_size = fit_font_size(line2, 112, 58, COVER_MAX_TEXT_W, letter_spacing=3)
        line2_y = line1_y + 132
        line2_svg = (
            f'<text x="540" y="{line2_y}" text-anchor="middle" '
            f'font-family="{html.escape(font_name)}, sans-serif" font-size="{line2_size}" '
            f'font-weight="900" letter-spacing="3" fill="{theme["accent"]}" '
            f'filter="url(#textShadow)">{html.escape(line2)}</text>'
        )
        sub_y = line2_y + 104

    sub_svg = ""
    if sub_clean:
        sub_escaped = highlight_tspans(sub_clean, theme["title_primary"], theme["accent"])
        pill_w = min(COVER_MAX_TEXT_W, max(440, int(visual_width(sub_clean) * 42 + 120)))
        pill_x = (TARGET_W - pill_w) // 2
        sub_font_size = fit_font_size(sub_clean, 38, 24, pill_w - 64, letter_spacing=1)
        sub_text_y = sub_y + 37 + int(sub_font_size * 0.34)
        sub_svg = f"""
  <rect x="{pill_x}" y="{sub_y}" width="{pill_w}" height="74" rx="37"
        fill="{theme['pill_bg']}" stroke="{theme['accent_border']}" stroke-width="2"/>
  <text x="540" y="{sub_text_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{sub_font_size}"
        font-weight="700" letter-spacing="1">{sub_escaped}</text>"""

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}">
  <defs>
    <linearGradient id="topScrim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="rgb({scrim})" stop-opacity="0.82"/>
      <stop offset="65%" stop-color="rgb({scrim})" stop-opacity="0.42"/>
      <stop offset="100%" stop-color="rgb({scrim})" stop-opacity="0"/>
    </linearGradient>
    <filter id="textShadow" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="6" stdDeviation="12" flood-color="{shadow_color}" flood-opacity="{shadow_opacity}"/>
    </filter>
  </defs>

  <rect x="0" y="0" width="{TARGET_W}" height="980" fill="url(#topScrim)"/>

  <rect x="{eyebrow_x}" y="{eyebrow_y}" width="{eyebrow_w}" height="48" rx="24"
        fill="{theme['pill_bg']}" stroke="{theme['card_border']}" stroke-width="1.5"/>
  <circle cx="{eyebrow_x + 28}" cy="{eyebrow_y + 24}" r="6" fill="{theme['accent']}"/>
  <text x="{eyebrow_x + 28 + (eyebrow_w - 28) // 2}" y="{eyebrow_y + 33}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{eyebrow_font_size}"
        font-weight="700" letter-spacing="2" fill="{theme['title_secondary']}">{eyebrow_text}</text>

  <text x="540" y="{line1_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{line1_size}"
        font-weight="900" letter-spacing="2" fill="{theme['title_primary']}"
        filter="url(#textShadow)">{html.escape(line1)}</text>
  {line2_svg}

  <rect x="492" y="{sub_y - 34}" width="96" height="5" rx="2.5" fill="{theme['accent']}"/>
  {sub_svg}
</svg>
"""
    svg_path.write_text(svg, encoding="utf-8")


def build_top_layer_svg(
    svg_path: Path,
    kicker_label: str,
    headline: str,
    theme: dict,
    font_name: str,
) -> None:
    """Layer 1: Centered 1/3-screen thesis headline + optional topic-adaptive kicker (enters at t=0)."""
    kicker_clean = kicker_label.strip()
    headline_clean = headline.strip()
    if not kicker_clean and not headline_clean:
        svg_path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}"></svg>\n',
            encoding="utf-8",
        )
        return

    scrim = theme["scrim_rgb"]
    shadow_color = "#000000" if theme["is_dark"] else "#18181B"
    shadow_op = "0.78" if theme["is_dark"] else "0.18"

    headline_svg = ""
    top_text_y = TITLE_CENTER_Y
    bot_text_y = TITLE_CENTER_Y
    if headline_clean:
        hl_lines = wrap_lines(headline_clean, max_units_per_line=12.0)[:2]
        hl_size = min(fit_font_size(ln, 60, 44, TITLE_MAX_W, letter_spacing=1.5) for ln in hl_lines)
        line_gap = int(hl_size * 1.32)
        first_ty = TITLE_CENTER_Y - ((len(hl_lines) - 1) * line_gap) // 2 + int(hl_size * 0.35)
        top_text_y = first_ty - int(hl_size * 0.85)
        bot_text_y = first_ty + (len(hl_lines) - 1) * line_gap + int(hl_size * 0.25)

        for idx, line in enumerate(hl_lines):
            ty = first_ty + idx * line_gap
            spans = highlight_tspans(line, theme["title_primary"], theme["accent"])
            headline_svg += (
                f'<text x="{TARGET_W // 2}" y="{ty}" text-anchor="middle" '
                f'font-family="{html.escape(font_name)}, sans-serif" '
                f'font-size="{hl_size}" font-weight="900" letter-spacing="1.5" '
                f'filter="url(#topShadow)">{spans}</text>\n'
            )

    badge_svg = ""
    if kicker_clean:
        badge_w = min(TITLE_MAX_W, max(240, int(visual_width(kicker_clean) * 28 + 92)))
        badge_x = (TARGET_W - badge_w) // 2
        badge_y = (top_text_y - 76) if headline_clean else (TITLE_CENTER_Y - 27)
        badge_font_size = fit_font_size(kicker_clean, 25, 18, badge_w - 64, letter_spacing=1.5)
        top_text_y = min(top_text_y, badge_y)
        bot_text_y = max(bot_text_y, badge_y + 54)
        badge_svg = f"""
  <rect x="{badge_x}" y="{badge_y}" width="{badge_w}" height="52" rx="26"
        fill="{theme['pill_bg']}" stroke="{theme['accent_border']}" stroke-width="1.8"/>
  <circle cx="{badge_x + 30}" cy="{badge_y + 26}" r="6" fill="{theme['accent']}"/>
  <text x="{badge_x + 30 + (badge_w - 30) // 2}" y="{badge_y + 35}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{badge_font_size}"
        font-weight="800" letter-spacing="1.5" fill="{theme['title_primary']}">{html.escape(kicker_clean)}</text>"""

    band_top = max(0, top_text_y - 110)
    band_bot = min(TARGET_H, bot_text_y + 110)
    band_h = max(1, band_bot - band_top)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}">
  <defs>
    <linearGradient id="bandGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="rgb({scrim})" stop-opacity="0"/>
      <stop offset="30%" stop-color="rgb({scrim})" stop-opacity="0.56"/>
      <stop offset="70%" stop-color="rgb({scrim})" stop-opacity="0.56"/>
      <stop offset="100%" stop-color="rgb({scrim})" stop-opacity="0"/>
    </linearGradient>
    <filter id="topShadow" x="-15%" y="-15%" width="130%" height="140%">
      <feDropShadow dx="0" dy="6" stdDeviation="10" flood-color="{shadow_color}" flood-opacity="{shadow_op}"/>
    </filter>
  </defs>

  <rect x="0" y="{band_top}" width="{TARGET_W}" height="{band_h}" fill="url(#bandGrad)"/>
  {badge_svg}
  {headline_svg}
</svg>
"""
    svg_path.write_text(svg, encoding="utf-8")


def compute_card_y(card_h: int, card_anchor: str) -> int:
    """Compute card top Y coordinate based on anchor mode ('lower' or 'center')."""
    if card_anchor == "center":
        return max(420, min(SAFE_BOTTOM_Y - card_h, CENTER_CARD_Y - card_h // 2))
    return SAFE_BOTTOM_Y - card_h


def build_card_layer_svg(
    svg_path: Path,
    unit: dict,
    theme: dict,
    typo_cfg: dict,
    font_name: str,
) -> bool:
    """Layer 2: Polymorphic card (hook / metrics / contrast / conclusion). Returns True if any content rendered."""
    layout = unit.get("layout", "hook")
    subtitle_text = unit.get("subtitle", "").strip()
    card_anchor = unit.get("card_anchor", "lower")
    card_tag = (unit.get("card_tag") or "").strip()
    scrim = theme["scrim_rgb"]
    card_w = 940
    card_x = (TARGET_W - card_w) // 2
    r_outer = typo_cfg["card_radius"]
    r_inner = typo_cfg["inner_radius"]
    bw = typo_cfg["border_width"]

    has_metrics = layout == "metrics" and bool(unit.get("metrics"))
    has_contrast = layout == "contrast" and bool(unit.get("contrast"))
    if not subtitle_text and not has_metrics and not has_contrast:
        svg_path.write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}"></svg>\n',
            encoding="utf-8",
        )
        return False

    body_svg = ""
    if has_metrics:
        metrics = unit["metrics"][:3]
        cols = len(metrics)
        gap = 18
        sub_header_h = 68 if subtitle_text else 16
        box_h = 240 if cols == 1 else 220
        card_h = 44 + sub_header_h + box_h + 28
        card_y = compute_card_y(card_h, card_anchor)

        header_svg = ""
        if subtitle_text:
            spans = highlight_tspans(subtitle_text, theme["title_primary"], theme["accent"])
            bar_svg = (
                f'<rect x="{card_x + 28}" y="{card_y + 34}" width="8" height="42" rx="4" fill="{theme["accent"]}"/>'
                if typo_cfg["show_left_bar"] else ""
            )
            tx = card_x + (52 if typo_cfg["show_left_bar"] else 32)
            header_svg = (
                f'{bar_svg}'
                f'<text x="{tx}" y="{card_y + 66}" font-family="{html.escape(font_name)}, sans-serif" '
                f'font-size="38" font-weight="900">{spans}</text>'
            )

        inner_w = card_w - 56 - gap * (cols - 1)
        box_w = inner_w // cols
        box_y = card_y + 36 + sub_header_h
        boxes_svg = ""
        for i, m in enumerate(metrics):
            bx = card_x + 28 + i * (box_w + gap)
            cx = bx + box_w // 2
            val = html.escape(str(m.get("value", "")))
            lbl = html.escape(str(m.get("label", "")))
            note = html.escape(str(m.get("note", "")))
            if cols == 1:
                val_size = 104 if len(val) <= 6 else 78
                lbl_y, val_y, note_y = box_y + 52, box_y + 150, box_y + 206
                lbl_size, note_size = 30, 26
            else:
                val_size = 56 if len(val) <= 6 else 44
                lbl_y, val_y, note_y = box_y + 52, box_y + 128, box_y + 184
                lbl_size, note_size = 25, 23
            boxes_svg += f"""
  <rect x="{bx}" y="{box_y}" width="{box_w}" height="{box_h}" rx="{r_inner}"
        fill="{theme['card_inner']}" stroke="{theme['accent_border']}" stroke-width="1.5"/>
  <text x="{cx}" y="{lbl_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{lbl_size}"
        font-weight="700" fill="{theme['title_secondary']}">{lbl}</text>
  <text x="{cx}" y="{val_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{val_size}"
        font-weight="900" fill="{theme['accent']}">{val}</text>
  <text x="{cx}" y="{note_y}" text-anchor="middle"
        font-family="{html.escape(font_name)}, sans-serif" font-size="{note_size}"
        font-weight="600" fill="{theme['title_secondary']}">{note}</text>"""

        geek_hdr = ""
        if typo_cfg.get("is_geek"):
            geek_hdr = (
                f'<circle cx="{card_x + 32}" cy="{card_y + 22}" r="5" fill="{theme["danger"]}"/>'
                f'<circle cx="{card_x + 50}" cy="{card_y + 22}" r="5" fill="{theme["accent"]}"/>'
                f'<circle cx="{card_x + 68}" cy="{card_y + 22}" r="5" fill="{theme["title_secondary"]}"/>'
            )

        body_svg = f"""
  <rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="{r_outer}"
        fill="{theme['card_bg']}" stroke="{theme['card_border']}" stroke-width="{bw}" filter="url(#cardShadow)"/>
  {geek_hdr}
  {header_svg}
  {boxes_svg}"""

    elif has_contrast:
        c = unit["contrast"]
        left_pct = c.get("left_pct")
        right_pct = c.get("right_pct")
        has_prob_bar = isinstance(left_pct, (int, float)) and isinstance(right_pct, (int, float)) and (left_pct + right_pct) > 0
        prob_extra_h = 34 if has_prob_bar else 0

        sub_header_h = 68 if subtitle_text else 16
        box_h = 210
        card_h = 44 + sub_header_h + box_h + prob_extra_h + 28
        card_y = compute_card_y(card_h, card_anchor)

        header_svg = ""
        if subtitle_text:
            spans = highlight_tspans(subtitle_text, theme["title_primary"], theme["accent"])
            bar_svg = (
                f'<rect x="{card_x + 28}" y="{card_y + 34}" width="8" height="42" rx="4" fill="{theme["accent"]}"/>'
                if typo_cfg["show_left_bar"] else ""
            )
            tx = card_x + (52 if typo_cfg["show_left_bar"] else 32)
            header_svg = (
                f'{bar_svg}'
                f'<text x="{tx}" y="{card_y + 66}" font-family="{html.escape(font_name)}, sans-serif" '
                f'font-size="38" font-weight="900">{spans}</text>'
            )

        gap = 20
        col_w = (card_w - 56 - gap) // 2
        box_y = card_y + 36 + sub_header_h
        lx = card_x + 28
        rx = lx + col_w + gap

        left_title = str(c.get("left_title") or "").strip()
        right_title = str(c.get("right_title") or "").strip()
        text_top_offset = 106 if (left_title or right_title) else 66

        l_lines = wrap_lines(str(c.get("left_text", "")), 9.5)[:3]
        r_lines = wrap_lines(str(c.get("right_text", "")), 9.5)[:3]
        l_svg = "".join(
            f'<text x="{lx + 24}" y="{box_y + text_top_offset + i * 44}" font-family="{html.escape(font_name)}, sans-serif" '
            f'font-size="32" font-weight="700">{highlight_tspans(ln, theme["title_secondary"], theme["danger"])}</text>'
            for i, ln in enumerate(l_lines)
        )
        r_svg = "".join(
            f'<text x="{rx + 24}" y="{box_y + text_top_offset + i * 44}" font-family="{html.escape(font_name)}, sans-serif" '
            f'font-size="32" font-weight="800">{highlight_tspans(ln, theme["title_primary"], theme["accent"])}</text>'
            for i, ln in enumerate(r_lines)
        )

        lt_svg = (
            f'<text x="{lx + 24}" y="{box_y + 48}" font-family="{html.escape(font_name)}, sans-serif" '
            f'font-size="26" font-weight="800" fill="{theme["danger"]}">{html.escape(left_title)}</text>'
            if left_title else ""
        )
        rt_svg = (
            f'<text x="{rx + 24}" y="{box_y + 48}" font-family="{html.escape(font_name)}, sans-serif" '
            f'font-size="26" font-weight="800" fill="{theme["accent"]}">{html.escape(right_title)}</text>'
            if right_title else ""
        )

        prob_svg = ""
        if has_prob_bar:
            total_p = float(left_pct) + float(right_pct)
            bar_w = card_w - 56
            bar_x = card_x + 28
            bar_y = box_y + box_h + 18
            lw = max(8, int(bar_w * (float(left_pct) / total_p)))
            rw = max(8, bar_w - lw)
            prob_svg = f"""
  <rect x="{bar_x}" y="{bar_y}" width="{lw}" height="12" rx="6" fill="{theme['danger']}"/>
  <rect x="{bar_x + lw + 4}" y="{bar_y}" width="{max(4, rw - 4)}" height="12" rx="6" fill="{theme['accent']}"/>"""

        geek_hdr = ""
        if typo_cfg.get("is_geek"):
            geek_hdr = (
                f'<circle cx="{card_x + 32}" cy="{card_y + 22}" r="5" fill="{theme["danger"]}"/>'
                f'<circle cx="{card_x + 50}" cy="{card_y + 22}" r="5" fill="{theme["accent"]}"/>'
                f'<circle cx="{card_x + 68}" cy="{card_y + 22}" r="5" fill="{theme["title_secondary"]}"/>'
            )

        body_svg = f"""
  <rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="{r_outer}"
        fill="{theme['card_bg']}" stroke="{theme['card_border']}" stroke-width="{bw}" filter="url(#cardShadow)"/>
  {geek_hdr}
  {header_svg}
  <rect x="{lx}" y="{box_y}" width="{col_w}" height="{box_h}" rx="{r_inner}"
        fill="{theme['danger_soft']}" stroke="{theme['danger_border']}" stroke-width="1.5"/>
  {lt_svg}
  {l_svg}
  <rect x="{rx}" y="{box_y}" width="{col_w}" height="{box_h}" rx="{r_inner}"
        fill="{theme['accent_soft']}" stroke="{theme['accent_border']}" stroke-width="1.5"/>
  {rt_svg}
  {r_svg}
  {prob_svg}"""

    else:
        # hook or conclusion text block
        lines = wrap_lines(subtitle_text, max_units_per_line=13.0) or [""]
        line_h = 72
        pad_y = 38
        tag_h = 46 if card_tag else 0
        card_h = pad_y * 2 + tag_h + len(lines) * line_h
        card_y = compute_card_y(card_h, card_anchor)

        if not typo_cfg["box_for_text_card"]:
            # Editorial minimal: borderless centered/clean text with hairline accent instead of a heavy box
            tag_svg = ""
            if card_tag:
                tag_svg = (
                    f'<text x="540" y="{card_y + 38}" text-anchor="middle" font-family="{html.escape(font_name)}, sans-serif" '
                    f'font-size="24" font-weight="800" letter-spacing="2" fill="{theme["accent"]}">{html.escape(card_tag)}</text>'
                )
            text_svg = ""
            for idx, line in enumerate(lines):
                ty = card_y + pad_y + tag_h + 48 + idx * line_h
                spans = highlight_tspans(line, theme["title_primary"], theme["accent"])
                text_svg += (
                    f'<text x="540" y="{ty}" text-anchor="middle" font-family="{html.escape(font_name)}, sans-serif" '
                    f'font-size="52" font-weight="900" letter-spacing="1.5" filter="url(#cardShadow)">{spans}</text>'
                )
            body_svg = f"""
  <rect x="460" y="{card_y + 10}" width="160" height="4" rx="2" fill="{theme['accent']}"/>
  {tag_svg}
  {text_svg}"""
        else:
            tag_svg = ""
            if card_tag:
                tag_svg = (
                    f'<text x="{card_x + 56}" y="{card_y + 52}" font-family="{html.escape(font_name)}, sans-serif" '
                    f'font-size="25" font-weight="800" letter-spacing="1.5" fill="{theme["accent"]}">{html.escape(card_tag)}</text>'
                )
            text_x = card_x + (56 if typo_cfg["show_left_bar"] else 38)
            bar_svg = (
                f'<rect x="{card_x + 24}" y="{card_y + 28}" width="8" height="{card_h - 56}" rx="4" fill="{theme["accent"]}"/>'
                if typo_cfg["show_left_bar"] else ""
            )
            text_svg = ""
            for idx, line in enumerate(lines):
                ty = card_y + pad_y + tag_h + 52 + idx * line_h
                spans = highlight_tspans(line, theme["title_primary"], theme["accent"])
                text_svg += (
                    f'<text x="{text_x}" y="{ty}" font-family="{html.escape(font_name)}, sans-serif" '
                    f'font-size="50" font-weight="900" letter-spacing="1">{spans}</text>'
                )
            body_svg = f"""
  <rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="{r_outer}"
        fill="{theme['card_bg']}" stroke="{theme['card_border']}" stroke-width="{bw}" filter="url(#cardShadow)"/>
  {bar_svg}
  {tag_svg}
  {text_svg}"""

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{TARGET_W}" height="{TARGET_H}" viewBox="0 0 {TARGET_W} {TARGET_H}">
  <defs>
    <linearGradient id="botGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="rgb({scrim})" stop-opacity="0"/>
      <stop offset="100%" stop-color="rgb({scrim})" stop-opacity="0.62"/>
    </linearGradient>
    <filter id="cardShadow" x="-15%" y="-15%" width="130%" height="140%">
      <feDropShadow dx="0" dy="14" stdDeviation="20" flood-color="#000000" flood-opacity="0.52"/>
    </filter>
  </defs>
  <rect x="0" y="1140" width="{TARGET_W}" height="780" fill="url(#botGrad)"/>
  {body_svg}
</svg>
"""
    svg_path.write_text(svg, encoding="utf-8")
    return True


def render_unit_with_staggered_overlays(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    rsvg_bin: str,
    raw_mp4: Path,
    unit_index: int,
    unit: dict,
    build_dir: Path,
    out_mp4: Path,
    theme: dict,
    typo_cfg: dict,
    pace_cfg: dict,
    font_name: str,
) -> float:
    """Normalize Flow clip and composite staggered 1/3-title + polymorphic card SVG layers."""
    info = probe_media(ffprobe_bin, raw_mp4)
    duration = info["duration"]
    has_audio = info["has_audio"]

    uid = unit["unit_id"]
    layout = unit.get("layout", "hook")
    kicker = (unit.get("kicker") or "").strip()
    headline = unit.get("headline", "")

    top_svg = build_dir / f"{uid}_top.svg"
    top_png = build_dir / f"{uid}_top.png"
    card_svg = build_dir / f"{uid}_card.svg"
    card_png = build_dir / f"{uid}_card.png"

    build_top_layer_svg(top_svg, kicker, headline, theme, font_name)
    render_svg_to_png(rsvg_bin, top_svg, top_png)

    has_card = build_card_layer_svg(card_svg, unit, theme, typo_cfg, font_name)
    render_svg_to_png(rsvg_bin, card_svg, card_png)

    if layout in ("metrics", "contrast", "conclusion") and headline.strip() and duration >= 4.0:
        card_delay = pace_cfg["card_delay"]
    else:
        card_delay = 0.22
    slide_px = pace_cfg["slide_px"]
    slide_dur = pace_cfg["slide_dur"]

    if has_card:
        filter_complex = (
            f"[0:v]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
            f"crop={TARGET_W}:{TARGET_H},fps={TARGET_FPS},format=yuv420p[bg];"
            f"[1:v]format=rgba,fade=t=in:st=0:d=0.30:alpha=1[top];"
            f"[2:v]format=rgba,fade=t=in:st={card_delay:.2f}:d={slide_dur:.2f}:alpha=1[card];"
            f"[bg][top]overlay=x=0:y=0:shortest=1[bg1];"
            f"[bg1][card]overlay=x=0:y='if(lt(t,{card_delay:.2f}), {slide_px}, if(lt(t,{card_delay + slide_dur:.2f}), {slide_px}*(1-(t-{card_delay:.2f})/{slide_dur:.2f})*(1-(t-{card_delay:.2f})/{slide_dur:.2f}), 0))':shortest=1,format=yuv420p[v]"
        )
        inputs = [
            "-i", str(raw_mp4),
            "-loop", "1", "-t", f"{duration:.3f}", "-i", str(top_png),
            "-loop", "1", "-t", f"{duration:.3f}", "-i", str(card_png),
        ]
        anull_idx = "3"
    else:
        filter_complex = (
            f"[0:v]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
            f"crop={TARGET_W}:{TARGET_H},fps={TARGET_FPS},format=yuv420p[bg];"
            f"[1:v]format=rgba,fade=t=in:st=0:d=0.30:alpha=1[top];"
            f"[bg][top]overlay=x=0:y=0:shortest=1,format=yuv420p[v]"
        )
        inputs = [
            "-i", str(raw_mp4),
            "-loop", "1", "-t", f"{duration:.3f}", "-i", str(top_png),
        ]
        anull_idx = "2"

    cmd = [ffmpeg_bin, "-y", *inputs]
    if not has_audio:
        cmd.extend(["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        map_audio = ["-map", f"{anull_idx}:a:0"]
    else:
        filter_complex += ";[0:a:0]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a]"
        map_audio = ["-map", "[a]"]

    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[v]",
        *map_audio,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        "-shortest",
        str(out_mp4),
    ])
    run_cmd(cmd)
    return duration


def concat_units(
    ffmpeg_bin: str,
    unit_mp4s: list[Path],
    unit_durations: list[float],
    final_mp4: Path,
    pace_cfg: dict | None = None,
) -> None:
    """Concatenate normalized unit clips with xfade + equal-power acrossfade and head/tail audio fades."""
    pace = pace_cfg or PACE_CONFIGS["cinematic"]
    cmd = [ffmpeg_bin, "-y"]
    for p in unit_mp4s:
        cmd.extend(["-i", str(p)])

    n = len(unit_mp4s)
    filters: list[str] = []

    if n == 1:
        dur = unit_durations[0]
        tail_st = max(0.0, dur - TAIL_AUDIO_FADE_SEC)
        filters.append(f"[0:v:0]fps={TARGET_FPS},format=yuv420p[v]")
        if dur > HEAD_AUDIO_FADE_SEC + TAIL_AUDIO_FADE_SEC:
            filters.append(
                f"[0:a:0]afade=t=in:st=0:d={HEAD_AUDIO_FADE_SEC:.3f},"
                f"afade=t=out:st={tail_st:.3f}:d={TAIL_AUDIO_FADE_SEC:.3f}[a]"
            )
        else:
            filters.append("[0:a:0]acopy[a]")
    else:
        trans = min(pace["trans_dur"], min(unit_durations) * 0.25)
        xfade_name = pace["xfade"]
        for i in range(n):
            filters.append(f"[{i}:v:0]settb=AVTB,fps={TARGET_FPS},format=yuv420p[v{i}]")

        cum_dur = unit_durations[0]
        prev_v = "v0"
        prev_a = "0:a:0"
        for i in range(1, n):
            offset = max(0.0, cum_dur - trans)
            out_v = "v" if i == n - 1 else f"vx{i}"
            out_a = "a_cat" if i == n - 1 else f"ax{i}"
            filters.append(
                f"[{prev_v}][v{i}]xfade=transition={xfade_name}:duration={trans:.3f}:offset={offset:.3f}[{out_v}]"
            )
            filters.append(
                f"[{prev_a}][{i}:a:0]acrossfade=d={trans:.3f}:c1=qsin:c2=qsin[{out_a}]"
            )
            cum_dur = cum_dur + unit_durations[i] - trans
            prev_v = out_v
            prev_a = out_a

        tail_st = max(0.0, cum_dur - TAIL_AUDIO_FADE_SEC)
        if cum_dur > HEAD_AUDIO_FADE_SEC + TAIL_AUDIO_FADE_SEC:
            filters.append(
                f"[a_cat]afade=t=in:st=0:d={HEAD_AUDIO_FADE_SEC:.3f},"
                f"afade=t=out:st={tail_st:.3f}:d={TAIL_AUDIO_FADE_SEC:.3f}[a]"
            )
        else:
            filters.append("[a_cat]acopy[a]")

    filter_complex = ";".join(filters)

    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        "-movflags", "+faststart",
        str(final_mp4),
    ])
    run_cmd(cmd)


def render_cover(
    ffmpeg_bin: str,
    rsvg_bin: str,
    cover_raw: Path,
    title: str,
    subtitle: str,
    eyebrow: str,
    svg_path: Path,
    png_path: Path,
    cover_out: Path,
    theme: dict,
    font_name: str,
    cover_layout: str = "top_editorial",
) -> None:
    """Scale cover_raw to 1080x1920 and composite editorial SVG title overlay."""
    build_cover_svg(svg_path, title, subtitle, eyebrow, theme, font_name, cover_layout=cover_layout)
    render_svg_to_png(rsvg_bin, svg_path, png_path)

    filter_complex = (
        f"[0:v]scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H}[bg];"
        f"[bg][1:v]overlay=0:0[out]"
    )
    run_cmd([
        ffmpeg_bin, "-y",
        "-i", str(cover_raw),
        "-i", str(png_path),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-frames:v", "1",
        str(cover_out),
    ])


def auto_ingest_random_raws(day_dir: Path, units: list[dict], ffmpeg_bin: str) -> None:
    """Auto-discover randomly-named Flow downloads in day_dir or day_dir/raw/ and move to target paths."""
    search_dirs = [day_dir]
    raw_dir = day_dir / "raw"
    if raw_dir.is_dir():
        search_dirs.append(raw_dir)

    # 1. Auto-ingest cover image if cover/cover_raw.png is missing
    cover_target = day_dir / "cover" / "cover_raw.png"
    if not cover_target.exists():
        img_exts = {".png", ".jpg", ".jpeg", ".webp"}
        img_candidates: list[Path] = []
        for d in search_dirs:
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() in img_exts and p.name != "mascot_ref.png":
                    img_candidates.append(p)
        if img_candidates:
            img_candidates.sort(key=lambda p: p.stat().st_mtime)
            src_img = img_candidates[-1]
            cover_target.parent.mkdir(parents=True, exist_ok=True)
            if src_img.suffix.lower() == ".png":
                shutil.move(str(src_img), str(cover_target))
            else:
                run_cmd([ffmpeg_bin, "-y", "-i", str(src_img), "-frames:v", "1", str(cover_target)])
                src_img.unlink()
            print(f"[auto-ingest] {src_img.name} -> cover/cover_raw.png", file=sys.stderr)

    # 2. Auto-ingest video clips in download order (oldest mtime -> earliest missing unit)
    missing_units = [u for u in units if not (day_dir / u["unit_id"] / f"{u['unit_id']}_raw.mp4").exists()]
    if missing_units:
        vid_exts = {".mp4", ".mov", ".webm"}
        vid_candidates: list[Path] = []
        for d in search_dirs:
            for p in d.iterdir():
                if p.is_file() and p.suffix.lower() in vid_exts and p.name != "final_9x16.mp4":
                    vid_candidates.append(p)
        vid_candidates.sort(key=lambda p: p.stat().st_mtime)
        for u, src_vid in zip(missing_units, vid_candidates):
            uid = u["unit_id"]
            target = day_dir / uid / f"{uid}_raw.mp4"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src_vid), str(target))
            print(f"[auto-ingest] {src_vid.name} -> {uid}/{uid}_raw.mp4", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compose <=30s 9:16 daily short video and cover from Google Flow raw assets."
    )
    parser.add_argument(
        "--day-dir",
        required=True,
        help="Path to daily directory, e.g. /root/gdrive/daily-alpha-studio/short-videos/2026-12-10",
    )
    parser.add_argument(
        "--font",
        default="Noto Sans CJK SC",
        help="Font family name for SVG overlays (default: Noto Sans CJK SC).",
    )
    parser.add_argument("--skip-video", action="store_true", help="Skip video composition.")
    parser.add_argument("--skip-cover", action="store_true", help="Skip cover composition.")
    args = parser.parse_args()

    day_dir = Path(args.day_dir).resolve()
    script_json = day_dir / "02_script_and_copy.json"
    if not script_json.exists():
        print(f"Error: Missing script file: {script_json}", file=sys.stderr)
        return 1

    ffmpeg_bin = require_binary("ffmpeg", "apt install -y ffmpeg")
    ffprobe_bin = require_binary("ffprobe", "apt install -y ffmpeg")
    rsvg_bin = require_binary("rsvg-convert", "apt install -y librsvg2-bin")

    data = json.loads(script_json.read_text(encoding="utf-8"))
    visual_style = data.get("visual_style", "cinematic_surreal")
    theme = THEMES.get(visual_style, THEMES["cinematic_surreal"])
    typo_name = data.get("typography_style") or STYLE_DEFAULT_TYPOGRAPHY.get(visual_style, "editorial_minimal")
    typo_cfg = TYPOGRAPHY_STYLES.get(typo_name, TYPOGRAPHY_STYLES["editorial_minimal"])
    pace_name = data.get("pace") or STYLE_DEFAULT_PACE.get(visual_style, "cinematic")
    pace_cfg = PACE_CONFIGS.get(pace_name, PACE_CONFIGS["cinematic"])

    units = data.get("units", [])
    auto_ingest_random_raws(day_dir, units, ffmpeg_bin)

    build_dir = day_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    result: dict = {
        "day_dir": str(day_dir),
        "build_dir": str(build_dir),
        "visual_style": visual_style,
        "typography_style": typo_name,
        "pace": pace_name,
    }

    if not args.skip_video:
        units = data.get("units", [])
        if not units:
            print("Error: 02_script_and_copy.json must contain at least 1 unit.", file=sys.stderr)
            return 1

        sub_mp4s: list[Path] = []
        unit_durs: list[float] = []
        for idx, unit in enumerate(units, start=1):
            uid = unit["unit_id"]
            raw_mp4 = day_dir / uid / f"{uid}_raw.mp4"
            if not raw_mp4.exists():
                print(f"Error: Missing raw Flow video: {raw_mp4}", file=sys.stderr)
                return 1
            sub_mp4 = build_dir / f"{uid}_sub.mp4"
            unit_dur = render_unit_with_staggered_overlays(
                ffmpeg_bin=ffmpeg_bin,
                ffprobe_bin=ffprobe_bin,
                rsvg_bin=rsvg_bin,
                raw_mp4=raw_mp4,
                unit_index=idx,
                unit=unit,
                build_dir=build_dir,
                out_mp4=sub_mp4,
                theme=theme,
                typo_cfg=typo_cfg,
                pace_cfg=pace_cfg,
                font_name=args.font,
            )
            if unit_dur > MAX_UNIT_DURATION_SEC:
                print(
                    f"Warning: {uid} duration {unit_dur:.2f}s exceeds single-unit limit {MAX_UNIT_DURATION_SEC}s.",
                    file=sys.stderr,
                )
            sub_mp4s.append(sub_mp4)
            unit_durs.append(unit_dur)

        final_mp4 = day_dir / "final_9x16.mp4"
        concat_units(ffmpeg_bin, sub_mp4s, unit_durs, final_mp4, pace_cfg=pace_cfg)
        final_info = probe_media(ffprobe_bin, final_mp4)
        result["final_video"] = str(final_mp4)
        result["unit_count"] = len(sub_mp4s)
        result["final_duration_sec"] = round(final_info["duration"], 2)
        result["within_30s_limit"] = final_info["duration"] <= MAX_TOTAL_DURATION_SEC
        if not result["within_30s_limit"]:
            print(
                f"Warning: final duration {result['final_duration_sec']}s exceeds {MAX_TOTAL_DURATION_SEC}s.",
                file=sys.stderr,
            )

    if not args.skip_cover:
        cover_cfg = data.get("cover", {})
        cover_raw = day_dir / "cover" / "cover_raw.png"
        if not cover_raw.exists():
            print(f"Error: Missing raw Flow cover image: {cover_raw}", file=sys.stderr)
            return 1
        eyebrow = cover_cfg.get("eyebrow") or f"DAILY ALPHA · {data.get('date', '')}".strip(" ·")
        cover_svg = build_dir / "cover_overlay.svg"
        cover_png = build_dir / "cover_overlay.png"
        cover_out = day_dir / "cover" / "cover_9x16.png"
        render_cover(
            ffmpeg_bin=ffmpeg_bin,
            rsvg_bin=rsvg_bin,
            cover_raw=cover_raw,
            title=cover_cfg.get("title", ""),
            subtitle=cover_cfg.get("subtitle", ""),
            eyebrow=eyebrow,
            svg_path=cover_svg,
            png_path=cover_png,
            cover_out=cover_out,
            theme=theme,
            font_name=args.font,
            cover_layout=cover_cfg.get("layout", "top_editorial"),
        )
        result["final_cover"] = str(cover_out)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
