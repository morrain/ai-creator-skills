#!/usr/bin/env python3
"""
Compose daily 10-15s 9:16 short video and cover image from Google Flow raw assets.

Zero third-party Python dependencies (uses stdlib + ffmpeg/ffprobe).
Preserves all intermediate artifacts under <day_dir>/build/.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional


TARGET_W = 1080
TARGET_H = 1920
TARGET_FPS = 30
MIN_DURATION_SEC = 10.0
MAX_DURATION_SEC = 15.5


def require_binary(name: str) -> str:
    """Ensure required external binary exists on PATH."""
    path = shutil.which(name)
    if not path:
        raise RuntimeError(
            f"Missing required binary '{name}'. Please install ffmpeg (e.g. `apt install -y ffmpeg`)."
        )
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


def wrap_cjk_text(text: str, max_chars_per_line: int) -> str:
    """Wrap Chinese/mixed text cleanly into ASS line breaks (\\N)."""
    text = text.strip()
    if not text:
        return ""
    if len(text) <= max_chars_per_line:
        return text
    lines = []
    current = ""
    for ch in text:
        current += ch
        if len(current) >= max_chars_per_line:
            lines.append(current)
            current = ""
    if current:
        # Avoid orphan single character on the last line
        if len(current) == 1 and lines:
            lines[-1] += current
        else:
            lines.append(current)
    return r"\N".join(lines)


def write_unit_ass(
    ass_path: Path,
    subtitle_text: str,
    duration: float,
    font_name: str,
) -> None:
    """Write a 1080x1920 ASS subtitle file positioned in the bottom safe zone."""
    wrapped = wrap_cjk_text(subtitle_text, max_chars_per_line=9)
    end_sec = max(0.5, duration)
    end_ts = format_ass_time(end_sec)
    # Alignment=2 (bottom-center), MarginV=260 keeps text well above platform UI overlays
    content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {TARGET_W}
PlayResY: {TARGET_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},74,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,2,0,1,5,2,2,70,70,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,{end_ts},Default,,0,0,0,,{wrapped}
"""
    ass_path.write_text(content, encoding="utf-8")


def write_cover_ass(
    ass_path: Path,
    title: str,
    subtitle: str,
    font_name: str,
) -> None:
    """Write a 1080x1920 ASS overlay for the top negative space of the cover image."""
    wrapped_title = wrap_cjk_text(title, max_chars_per_line=7)
    events = [
        f"Dialogue: 0,0:00:00.00,0:00:05.00,CoverTitle,,0,0,0,,{wrapped_title}"
    ]
    if subtitle.strip():
        wrapped_sub = wrap_cjk_text(subtitle.strip(), max_chars_per_line=12)
        events.append(
            f"Dialogue: 0,0:00:00.00,0:00:05.00,CoverSub,,0,0,0,,{wrapped_sub}"
        )

    # Alignment=8 (top-center) places title cleanly in the top 1/3 safe area
    content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {TARGET_W}
PlayResY: {TARGET_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CoverTitle,{font_name},108,&H00141414,&H000000FF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,4,0,1,8,0,8,60,60,160,1
Style: CoverSub,{font_name},56,&H00333333,&H000000FF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,2,0,1,5,0,8,60,60,440,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{chr(10).join(events)}
"""
    ass_path.write_text(content, encoding="utf-8")


def format_ass_time(seconds: float) -> str:
    """Format seconds into ASS timestamp H:MM:SS.cc."""
    cs_total = int(round(seconds * 100))
    cs = cs_total % 100
    sec_total = cs_total // 100
    sec = sec_total % 60
    minutes = (sec_total // 60) % 60
    hours = sec_total // 3600
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape path for ffmpeg ass= filter argument."""
    s = str(path.resolve())
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def render_unit_with_subtitles(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    raw_mp4: Path,
    subtitle_text: str,
    ass_path: Path,
    out_mp4: Path,
    font_name: str,
) -> float:
    """Normalize a raw Flow clip to 1080x1920 30fps, burn ASS subtitles, preserve audio."""
    info = probe_media(ffprobe_bin, raw_mp4)
    duration = info["duration"]
    has_audio = info["has_audio"]

    write_unit_ass(ass_path, subtitle_text, duration, font_name)
    ass_escaped = escape_ffmpeg_filter_path(ass_path)

    vf = (
        f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H},fps={TARGET_FPS},format=yuv420p,"
        f"ass='{ass_escaped}'"
    )

    cmd = [ffmpeg_bin, "-y", "-i", str(raw_mp4)]
    if not has_audio:
        cmd.extend(["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"])
        map_audio = ["-map", "0:v:0", "-map", "1:a:0"]
    else:
        map_audio = ["-map", "0:v:0", "-map", "0:a:0"]

    cmd.extend([
        "-vf", vf,
        *map_audio,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
        "-shortest",
        str(out_mp4),
    ])
    run_cmd(cmd)
    return duration


def concat_units(ffmpeg_bin: str, unit_mp4s: list[Path], final_mp4: Path) -> None:
    """Concatenate normalized unit clips into final_9x16.mp4."""
    cmd = [ffmpeg_bin, "-y"]
    for p in unit_mp4s:
        cmd.extend(["-i", str(p)])

    inputs_str = "".join(f"[{i}:v:0][{i}:a:0]" for i in range(len(unit_mp4s)))
    filter_complex = f"{inputs_str}concat=n={len(unit_mp4s)}:v=1:a=1[v][a]"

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
    cover_raw: Path,
    title: str,
    subtitle: str,
    ass_path: Path,
    cover_out: Path,
    font_name: str,
) -> None:
    """Scale cover_raw to 1080x1920 and burn crisp Chinese title into top safe area."""
    write_cover_ass(ass_path, title, subtitle, font_name)
    ass_escaped = escape_ffmpeg_filter_path(ass_path)
    vf = (
        f"scale={TARGET_W}:{TARGET_H}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_W}:{TARGET_H},ass='{ass_escaped}'"
    )
    run_cmd([
        ffmpeg_bin, "-y",
        "-i", str(cover_raw),
        "-vf", vf,
        "-frames:v", "1",
        str(cover_out),
    ])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compose 10-15s 9:16 daily short video and cover from Google Flow raw assets."
    )
    parser.add_argument(
        "--day-dir",
        required=True,
        help="Path to daily directory, e.g. /root/gdrive/daily-alpha-studio/short-videos/2026-12-10",
    )
    parser.add_argument(
        "--font",
        default="Noto Sans CJK SC",
        help="Font family name for ASS subtitles and cover title (default: Noto Sans CJK SC).",
    )
    parser.add_argument("--skip-video", action="store_true", help="Skip video composition.")
    parser.add_argument("--skip-cover", action="store_true", help="Skip cover composition.")
    args = parser.parse_args()

    day_dir = Path(args.day_dir).resolve()
    script_json = day_dir / "02_script_and_copy.json"
    if not script_json.exists():
        print(f"Error: Missing script file: {script_json}", file=sys.stderr)
        return 1

    ffmpeg_bin = require_binary("ffmpeg")
    ffprobe_bin = require_binary("ffprobe")

    data = json.loads(script_json.read_text(encoding="utf-8"))
    build_dir = day_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    result: dict = {"day_dir": str(day_dir), "build_dir": str(build_dir)}

    if not args.skip_video:
        units = data.get("units", [])
        if len(units) < 2:
            print("Error: 02_script_and_copy.json must contain at least 2 units.", file=sys.stderr)
            return 1

        sub_mp4s: list[Path] = []
        for unit in units:
            uid = unit["unit_id"]
            raw_mp4 = day_dir / uid / f"{uid}_raw.mp4"
            if not raw_mp4.exists():
                print(f"Error: Missing raw Flow video: {raw_mp4}", file=sys.stderr)
                return 1
            ass_path = build_dir / f"{uid}.ass"
            sub_mp4 = build_dir / f"{uid}_sub.mp4"
            render_unit_with_subtitles(
                ffmpeg_bin=ffmpeg_bin,
                ffprobe_bin=ffprobe_bin,
                raw_mp4=raw_mp4,
                subtitle_text=unit.get("subtitle", ""),
                ass_path=ass_path,
                out_mp4=sub_mp4,
                font_name=args.font,
            )
            sub_mp4s.append(sub_mp4)

        final_mp4 = day_dir / "final_9x16.mp4"
        concat_units(ffmpeg_bin, sub_mp4s, final_mp4)
        final_info = probe_media(ffprobe_bin, final_mp4)
        result["final_video"] = str(final_mp4)
        result["final_duration_sec"] = round(final_info["duration"], 2)
        result["duration_in_range"] = MIN_DURATION_SEC <= final_info["duration"] <= MAX_DURATION_SEC
        if not result["duration_in_range"]:
            print(
                f"Warning: final duration {result['final_duration_sec']}s is outside "
                f"[{MIN_DURATION_SEC}, {MAX_DURATION_SEC}]s.",
                file=sys.stderr,
            )

    if not args.skip_cover:
        cover_cfg = data.get("cover", {})
        cover_raw = day_dir / "cover" / "cover_raw.png"
        if not cover_raw.exists():
            print(f"Error: Missing raw Flow cover image: {cover_raw}", file=sys.stderr)
            return 1
        cover_ass = build_dir / "cover.ass"
        cover_out = day_dir / "cover" / "cover_9x16.png"
        render_cover(
            ffmpeg_bin=ffmpeg_bin,
            cover_raw=cover_raw,
            title=cover_cfg.get("title", ""),
            subtitle=cover_cfg.get("subtitle", ""),
            ass_path=cover_ass,
            cover_out=cover_out,
            font_name=args.font,
        )
        result["final_cover"] = str(cover_out)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
