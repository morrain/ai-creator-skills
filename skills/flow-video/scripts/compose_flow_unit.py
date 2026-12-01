#!/usr/bin/env python3
"""
Flow Unit Composer
Normalizes a raw Google Flow clip (unit_XX_raw.mp4), aligns its duration to the
exact Edge-TTS unit audio duration, replaces the audio track, and burns unit-local
ASS subtitles so the output matches the self-contained unit_XX_<aspect>.mp4 contract.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile


ASPECT_MAP = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}


def get_media_duration(path):
    """Returns exact media duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        path,
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    raw = res.stdout.strip()
    try:
        data = json.loads(raw)
        dur = float(data["format"]["duration"])
    except (ValueError, KeyError, TypeError):
        dur = float(raw)
    if dur <= 0:
        raise ValueError(f"Invalid duration ({dur}) for {path}")
    return dur


def format_ass_timestamp(seconds):
    """Formats seconds into ASS timestamp H:MM:SS.cc."""
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis >= 100:
        secs += 1
        centis -= 100
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def load_unit_subtitles(timestamps_path, unit_id, audio_duration):
    """Extracts unit-local subtitle entries shifted to t=0."""
    if not timestamps_path or not os.path.exists(timestamps_path):
        return []

    with open(timestamps_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    unit_entry = None
    if isinstance(data, dict) and "timeline" in data:
        for item in data["timeline"]:
            if unit_id is None or item.get("unit_id") == unit_id:
                unit_entry = item
                break
    elif isinstance(data, dict) and "subtitles" in data:
        unit_entry = data
    elif isinstance(data, list):
        return [
            {
                "text": s["text"],
                "start": max(0.0, float(s["start"])),
                "end": min(audio_duration, float(s["end"])),
            }
            for s in data
            if float(s["end"]) > float(s["start"])
        ]

    if not unit_entry:
        return []

    offset = float(unit_entry.get("start_seconds", 0.0))
    entries = []
    for sub in unit_entry.get("subtitles", []):
        st = max(0.0, float(sub["start"]) - offset)
        et = min(audio_duration, float(sub["end"]) - offset)
        if et > st and sub.get("text"):
            entries.append({"text": sub["text"], "start": st, "end": et})
    return entries


def write_unit_ass(entries, ass_path, width, height, font_name="PingFang SC"):
    """Writes a clean, high-contrast, box-free ASS subtitle file sized for target aspect."""
    is_portrait = height > width
    font_size = 56 if is_portrait else 48
    margin_v = 260 if is_portrait else 64
    margin_lr = 80 if is_portrait else 120

    header = f"""[Script Info]
Title: Flow Unit Subtitles
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00FFFFFF,&H00000000,&H000F172A,&H00000000,1,0,0,0,100,100,0,0,1,4,1,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    prev_end_cs = 0
    for sub in entries:
        start_cs = max(prev_end_cs, int(round(max(0.0, sub["start"]) * 100)))
        end_cs = int(round(max(0.0, sub["end"]) * 100))
        if end_cs <= start_cs:
            continue
        prev_end_cs = end_cs
        st = format_ass_timestamp(start_cs / 100.0)
        et = format_ass_timestamp(end_cs / 100.0)
        lines.append(f"Dialogue: 0,{st},{et},Default,,0,0,0,,{sub['text']}")

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(lines) + "\n")


def build_video_filter(video_dur, audio_dur, width, height, ass_path=None):
    """Builds FFmpeg vf chain for aspect normalization, duration alignment, and optional ASS burn-in."""
    filters = [
        f"scale={width}:{height}:force_original_aspect_ratio=increase",
        f"crop={width}:{height}",
        "fps=30",
        "format=yuv420p",
    ]

    ratio = audio_dur / video_dur
    if 0.75 <= ratio <= 1.30:
        filters.append(f"setpts={ratio:.6f}*PTS")
    elif ratio < 0.75:
        # Video is much longer than audio: gentle speedup + trim
        filters.append("setpts=0.8*PTS")
        filters.append(f"trim=duration={audio_dur:.3f}")
        filters.append("setpts=PTS-STARTPTS")
    else:
        # Video is much shorter than audio: gentle slowdown + clone last frame
        slowed_dur = video_dur * 1.25
        pad_dur = max(0.0, audio_dur - slowed_dur)
        filters.append("setpts=1.25*PTS")
        if pad_dur > 0.01:
            filters.append(f"tpad=stop_mode=clone:stop_duration={pad_dur:.3f}")

    if ass_path:
        escaped = ass_path.replace("\\", "\\\\").replace(":", "\\:")
        filters.append(f"ass='{escaped}'")

    return ",".join(filters)


def compose_unit(raw_video, audio_path, output_path, aspect="9:16", timestamps_path=None, unit_id=None, font_name="PingFang SC"):
    """Composes a self-contained unit MP4 with aligned duration, Edge-TTS audio, and burned-in ASS subtitles."""
    if aspect not in ASPECT_MAP:
        raise ValueError(f"Unsupported aspect '{aspect}'. Choose from {list(ASPECT_MAP.keys())}")

    width, height = ASPECT_MAP[aspect]
    video_dur = get_media_duration(raw_video)
    audio_dur = get_media_duration(audio_path)

    subtitles = load_unit_subtitles(timestamps_path, unit_id, audio_dur)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        ass_path = None
        if subtitles:
            ass_path = os.path.join(tmpdir, "unit_subtitles.ass")
            write_unit_ass(subtitles, ass_path, width, height, font_name=font_name)

        vf = build_video_filter(video_dur, audio_dur, width, height, ass_path=ass_path)
        cmd = [
            "ffmpeg", "-y",
            "-i", raw_video,
            "-i", audio_path,
            "-vf", vf,
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-t", f"{audio_dur:.3f}",
            output_path,
        ]
        subprocess.run(cmd, check=True)

    return {
        "output": output_path,
        "aspect": aspect,
        "raw_video_duration": round(video_dur, 3),
        "audio_duration": round(audio_dur, 3),
        "subtitle_count": len(subtitles),
    }


def main():
    parser = argparse.ArgumentParser(description="Compose a self-contained Flow video unit with audio & subtitles.")
    parser.add_argument("--raw-video", required=True, help="Path to unit_XX_raw.mp4 downloaded from Google Flow")
    parser.add_argument("--audio", required=True, help="Path to unit Edge-TTS audio (public/audio.mp3)")
    parser.add_argument("--output", required=True, help="Output path (e.g. unit_01_9x16.mp4)")
    parser.add_argument("--aspect", default="9:16", choices=list(ASPECT_MAP.keys()), help="Target aspect ratio")
    parser.add_argument("--timestamps", default=None, help="Path to timestamps.json")
    parser.add_argument("--unit-id", default=None, help="Unit ID in timestamps.json (e.g. 'Unit 01')")
    parser.add_argument("--font-name", default="PingFang SC", help="Subtitle font name")
    args = parser.parse_args()

    result = compose_unit(
        raw_video=args.raw_video,
        audio_path=args.audio,
        output_path=args.output,
        aspect=args.aspect,
        timestamps_path=args.timestamps,
        unit_id=args.unit_id,
        font_name=args.font_name,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
