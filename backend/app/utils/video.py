"""FFmpeg and FFprobe video validation, metadata extraction, thumbnailing, and optional conversion."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def ffmpeg_available() -> dict[str, bool]:
    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
    }


def classify_aspect_ratio(width: Optional[int], height: Optional[int]) -> str:
    if not width or not height:
        return "unknown"
    ratio = width / height
    if abs(ratio - (9 / 16)) <= 0.08:
        return "9:16"
    if abs(ratio - (16 / 9)) <= 0.08:
        return "16:9"
    if abs(ratio - 1.0) <= 0.08:
        return "1:1"
    if abs(ratio - (4 / 5)) <= 0.06:
        return "4:5"
    g = math.gcd(width, height)
    return f"{width // g}:{height // g}"


def probe_media(file_path: Path) -> dict[str, Any]:
    """Run ffprobe to inspect real media metadata."""
    result: dict[str, Any] = {
        "file_size_bytes": file_path.stat().st_size if file_path.exists() else 0,
        "duration_sec": None,
        "width": None,
        "height": None,
        "aspect_ratio": "unknown",
        "video_codec": "",
        "audio_codec": "",
        "fps": None,
        "format_name": "",
        "is_image": file_path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"},
        "probe_error": None,
    }

    if not shutil.which("ffprobe"):
        result["probe_error"] = "ffprobe tidak ditemukan di PATH sistem."
        return result

    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            result["probe_error"] = proc.stderr.strip() or "Gagal membaca metadata media dengan ffprobe."
            return result
        data = json.loads(proc.stdout)
        fmt = data.get("format", {})
        result["format_name"] = fmt.get("format_name", "")
        if fmt.get("duration"):
            try:
                result["duration_sec"] = round(float(fmt["duration"]), 2)
            except ValueError:
                pass

        for stream in data.get("streams", []):
            ctype = stream.get("codec_type")
            if ctype == "video" and not result["video_codec"]:
                result["video_codec"] = stream.get("codec_name", "")
                result["width"] = stream.get("width")
                result["height"] = stream.get("height")
                r_fps = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or ""
                if "/" in r_fps:
                    num, den = r_fps.split("/", 1)
                    try:
                        if float(den) > 0:
                            result["fps"] = round(float(num) / float(den), 2)
                    except ValueError:
                        pass
            elif ctype == "audio" and not result["audio_codec"]:
                result["audio_codec"] = stream.get("codec_name", "")

        result["aspect_ratio"] = classify_aspect_ratio(result["width"], result["height"])
    except Exception as exc:
        result["probe_error"] = str(exc)

    return result


def validate_media(meta: dict[str, Any], filename: str) -> tuple[str, dict[str, Any]]:
    """Validate media compatibility across YouTube, Instagram, TikTok, and Facebook."""
    ext = Path(filename).suffix.lower()
    errors: list[str] = []
    warnings: list[str] = []
    platform_compat: dict[str, dict[str, Any]] = {}

    if meta.get("probe_error"):
        return "invalid", {"errors": [meta["probe_error"]], "warnings": [], "platforms": {}}

    is_image = meta.get("is_image", False)
    if is_image:
        if ext not in {".jpg", ".jpeg", ".png"}:
            warnings.append("Format gambar terbaik untuk Instagram/Facebook adalah JPEG atau PNG.")
        platform_compat = {
            "youtube": {"compatible": False, "reason": "YouTube Data API v3 hanya mendukung upload video (gambar hanya untuk thumbnail)."},
            "instagram": {"compatible": ext in {".jpg", ".jpeg", ".png"}, "reason": "Didukung sebagai foto feed (butuh URL HTTPS publik)."},
            "tiktok": {"compatible": False, "reason": "Workflow video TikTok membutuhkan file video MP4/MOV/WebM."},
            "facebook": {"compatible": True, "reason": "Didukung untuk foto Facebook Page."},
        }
        return ("valid" if not warnings else "warning"), {
            "errors": errors,
            "warnings": warnings,
            "platforms": platform_compat,
        }

    # Video validation
    vcodec = (meta.get("video_codec") or "").lower()
    acodec = (meta.get("audio_codec") or "").lower()
    duration = meta.get("duration_sec") or 0.0
    width = meta.get("width") or 0
    height = meta.get("height") or 0
    aspect = meta.get("aspect_ratio") or "unknown"
    size_mb = (meta.get("file_size_bytes") or 0) / (1024 * 1024)

    if not vcodec:
        errors.append("Tidak ditemukan stream video yang valid.")
    if ext != ".mp4":
        warnings.append(f"Kontainer '{ext}' terdeteksi. MP4 (H.264 + AAC) direkomendasikan untuk kompatibilitas lintas platform.")
    if vcodec and vcodec not in {"h264", "hevc", "h265", "vp9", "av1"}:
        warnings.append(f"Codec video '{vcodec}' mungkin tidak didukung semua platform. Disarankan H.264.")
    if not acodec:
        warnings.append("Tidak terdeteksi stream audio.")
    elif acodec not in {"aac", "mp3", "opus"}:
        warnings.append(f"Codec audio '{acodec}' disarankan dikonversi ke AAC untuk kompatibilitas Instagram/TikTok/Facebook.")

    # Platform specific checks
    yt_short_ok = aspect in {"9:16", "1:1"} and duration <= 180
    platform_compat["youtube"] = {
        "compatible": len(errors) == 0 and duration > 0,
        "suggested_format": "short" if yt_short_ok else "video",
        "notes": "Siap untuk YouTube Shorts." if yt_short_ok else "Siap untuk YouTube Video reguler.",
    }

    ig_reel_ok = (ext == ".mp4") and (vcodec in {"h264", "hevc"}) and (3 <= duration <= 900) and (size_mb <= 1024)
    platform_compat["instagram"] = {
        "compatible": ig_reel_ok and len(errors) == 0,
        "suggested_format": "reel" if aspect == "9:16" else "video",
        "notes": (
            "Memenuhi spesifikasi Instagram Reels (MP4 H.264/HEVC)."
            if ig_reel_ok
            else "Instagram Reels membutuhkan MP4 (H.264/HEVC), durasi 3–900 detik, dan ukuran <= 1 GB."
        ),
    }

    tt_ok = (ext in {".mp4", ".mov", ".webm"}) and (3 <= duration <= 600) and (size_mb <= 4096)
    platform_compat["tiktok"] = {
        "compatible": tt_ok and len(errors) == 0,
        "suggested_format": "short",
        "notes": (
            "Memenuhi spesifikasi teknis dasar TikTok Video."
            if tt_ok
            else "TikTok membutuhkan MP4/MOV/WebM, durasi 3–600 detik."
        ),
    }

    fb_reel_ok = (ext == ".mp4") and (aspect == "9:16") and (3 <= duration <= 90) and (width >= 540 and height >= 960)
    platform_compat["facebook"] = {
        "compatible": len(errors) == 0 and duration > 0,
        "suggested_format": "reel" if fb_reel_ok else "video",
        "notes": (
            "Memenuhi spesifikasi Facebook Page Reels (9:16, 3–90 detik, >=540x960)."
            if fb_reel_ok
            else "Akan diunggah sebagai Facebook Page Video (untuk Reels disarankan 9:16, 3–90 detik, >=540x960)."
        ),
    }

    status = "invalid" if errors else ("warning" if warnings else "valid")
    return status, {"errors": errors, "warnings": warnings, "platforms": platform_compat}


def generate_thumbnail(video_path: Path, output_path: Path, timestamp_sec: float = 1.0) -> bool:
    """Extract a JPEG thumbnail from video using FFmpeg."""
    if not shutil.which("ffmpeg"):
        return False
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(max(0.0, timestamp_sec)),
        "-i",
        str(video_path),
        "-vframes",
        "1",
        "-vf",
        "scale=480:-1",
        "-q:v",
        "3",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode != 0 and timestamp_sec > 0:
        # Fallback to frame 0 for very short videos
        cmd[3] = "0"
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    return proc.returncode == 0 and output_path.exists()


def convert_video_copy(
    input_path: Path,
    output_path: Path,
    crf: int = 23,
    max_height: Optional[int] = None,
) -> tuple[bool, str]:
    """Optional user-approved MP4 H.264/AAC conversion/compression. Never overwrites the original file."""
    if not shutil.which("ffmpeg"):
        return False, "ffmpeg tidak ditemukan di PATH sistem."
    if input_path.resolve() == output_path.resolve():
        return False, "Output tidak boleh menimpa file video asli."

    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-i", str(input_path)]
    if max_height:
        cmd.extend(["-vf", f"scale=-2:'min({max_height},ih)'"])
    cmd.extend([
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(output_path),
    ])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)
    if proc.returncode != 0:
        return False, proc.stderr[-500:] if proc.stderr else "FFmpeg gagal memproses video."
    return True, "Konversi/kompresi berhasil disimpan sebagai salinan baru."
