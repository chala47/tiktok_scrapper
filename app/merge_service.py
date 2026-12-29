import json
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path

import requests


SCRAPER_BASE_URL = os.environ.get("TIKTOK_SCRAPER_URL", "https://megatutor.awtargebeya.com").rstrip("/")
EXPORTS_ROOT = Path(os.environ.get(
    "TIKTOK_MERGE_EXPORTS_DIR",
    Path.home() / "TikTokMergeExports",
)).expanduser()
MERGE_BACKGROUND_IMAGE = Path(os.environ.get(
    "TIKTOK_MERGE_BACKGROUND_IMAGE",
    Path(__file__).resolve().parent / "background.jpg",
)).expanduser()
MAX_VIDEOS = 50
MAX_PAGES = 200
MAX_VIDEO_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_TOTAL_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024
REQUEST_TIMEOUT = (10, 120)


def _validate_date(name, value, *, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"{name} must use YYYY-MM-DD format")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{name} must use YYYY-MM-DD format") from exc
    return value


def _validate_output_settings(width, height, fps):
    settings = {}
    for name, value in (("width", width), ("height", height), ("fps", fps)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
        settings[name] = value
    if settings["width"] % 2 or settings["height"] % 2:
        raise ValueError("width and height must be even numbers")
    if settings["width"] > 3840 or settings["height"] > 3840:
        raise ValueError("width and height must not exceed 3840")
    if settings["fps"] > 60:
        raise ValueError("fps must not exceed 60")
    return settings


def _validate_video_ids(video_ids):
    if video_ids is None:
        return None
    if not isinstance(video_ids, list) or not 1 <= len(video_ids) <= MAX_VIDEOS:
        raise ValueError(f"video_ids must contain between 1 and {MAX_VIDEOS} video IDs")
    if any(not isinstance(video_id, str) or not re.fullmatch(r"\d{10,25}", video_id) for video_id in video_ids):
        raise ValueError("video_ids must contain TikTok video ID strings")
    if len(set(video_ids)) != len(video_ids):
        raise ValueError("video_ids must be unique")
    return video_ids


def get_merged_video_path(filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.mp4", filename):
        return None
    path = EXPORTS_ROOT / filename
    return path if path.is_file() else None


def _check_ffmpeg():
    for executable in ("ffmpeg", "ffprobe"):
        try:
            subprocess.run(
                [executable, "-version"],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(f"{executable} must be installed and available on PATH") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"{executable} could not run successfully") from exc


def _fetch_video_posts(session, user, start_date, end_date, max_videos):
    selected = []
    seen_video_ids = set()
    seen_cursors = set()
    cursor = None

    for _ in range(MAX_PAGES):
        params = {
            "user": user,
            "sort": "latest",
            "start_date": start_date,
        }
        if end_date:
            params["end_date"] = end_date
        if cursor:
            params["cursor"] = cursor

        response = session.get(
            f"{SCRAPER_BASE_URL}/users/videos",
            params=params,
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        page = response.json()
        if not isinstance(page, dict) or not isinstance(page.get("videos"), list):
            raise RuntimeError("The TikTok scraper returned an invalid user-videos response")

        for item in page["videos"]:
            if not isinstance(item, dict):
                continue
            video_id = item.get("id")
            created_at = item.get("created_at") or ""
            if (
                not video_id
                or item.get("type") != "video"
                or item.get("is_private")
                or str(video_id) in seen_video_ids
                or not isinstance(created_at, str)
                or created_at[:10] < start_date
                or (end_date and created_at[:10] > end_date)
            ):
                continue
            seen_video_ids.add(str(video_id))
            selected.append(item)
            if len(selected) >= max_videos:
                return selected

        next_cursor = page.get("next_cursor")
        if not page.get("has_more"):
            return selected
        if not next_cursor:
            raise RuntimeError("The TikTok scraper indicated more pages without a cursor")
        next_cursor = str(next_cursor)
        if next_cursor in seen_cursors:
            raise RuntimeError("The TikTok scraper repeated a pagination cursor")
        seen_cursors.add(next_cursor)
        cursor = next_cursor

    raise RuntimeError(f"TikTok scraper exceeded the {MAX_PAGES}-page safety limit")


def _download_video(session, video_id, destination, max_bytes):
    with session.get(
        f"{SCRAPER_BASE_URL}/videos/download",
        params={"video": str(video_id)},
        stream=True,
        timeout=REQUEST_TIMEOUT,
    ) as response:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
            raise RuntimeError(f"Scraper returned a non-video response for video {video_id}")

        size = 0
        with destination.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    size += len(chunk)
                    if size > max_bytes:
                        raise RuntimeError(f"Download for video {video_id} exceeded the size limit")
                    output.write(chunk)
        if size == 0:
            raise RuntimeError(f"Scraper returned an empty download for video {video_id}")
        return size


def _run_ffmpeg(command, *, cwd=None, progress_label="FFmpeg"):
    started_at = time.monotonic()
    print(f"{progress_label}: started", flush=True)
    command = list(command)
    try:
        progress_option_index = command.index("-y") + 1
    except ValueError:
        progress_option_index = 1
    command[progress_option_index:progress_option_index] = ["-progress", "pipe:1", "-nostats"]

    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=None,
        text=True,
        bufsize=1,
    )

    def report_progress():
        progress = {}
        for line in process.stdout:
            key, separator, value = line.strip().partition("=")
            if not separator:
                continue
            progress[key] = value
            if key == "progress":
                print(
                    f"{progress_label}: frame {progress.get('frame', '?')}, "
                    f"time {progress.get('out_time', '?')}, "
                    f"speed {progress.get('speed', '?')}",
                    flush=True,
                )
                progress.clear()

    progress_reader = threading.Thread(target=report_progress, daemon=True)
    progress_reader.start()
    try:
        process.wait(timeout=3600)
    except KeyboardInterrupt:
        print(f"{progress_label}: stopping FFmpeg...", flush=True)
        if process.poll() is None:
            try:
                process.terminate()
            except OSError:
                if process.poll() is None:
                    raise
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        progress_reader.join(timeout=10)
        print(f"{progress_label}: FFmpeg stopped", flush=True)
        raise
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        progress_reader.join(timeout=10)
        raise RuntimeError("FFmpeg exceeded the one-hour render limit") from exc

    if process.returncode:
        progress_reader.join(timeout=10)
        print(f"{progress_label}: failed after {time.monotonic() - started_at:.1f}s", flush=True)
        raise RuntimeError(f"FFmpeg exited with status {process.returncode}; see console output")
    progress_reader.join(timeout=10)
    print(f"{progress_label}: completed in {time.monotonic() - started_at:.1f}s", flush=True)


def _normalize_clip(
    source,
    destination,
    width,
    height,
    fps,
    background_image,
    progress_label="Preparing clip",
):
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
            "-of", "json", str(source),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if probe.returncode:
        raise RuntimeError((probe.stderr or "ffprobe could not read a downloaded video").strip())
    try:
        streams = json.loads(probe.stdout).get("streams", [])
    except (TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("ffprobe returned invalid stream information") from exc

    if not any(stream.get("codec_type") == "video" for stream in streams):
        raise RuntimeError(f"Downloaded media has no video stream: {source.name}")
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)

    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source),
        "-loop", "1", "-framerate", str(fps), "-i", str(background_image),
    ]
    if not has_audio:
        command.extend([
            "-f", "lavfi", "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
        ])

    audio_input = "0:a:0" if has_audio else "2:a:0"
    command.extend([
        "-filter_complex",
        (
            f"[1:v:0]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,format=rgba[background];"
            f"[0:v:0]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"setsar=1,fps={fps},format=rgba,setpts=PTS-STARTPTS[foreground];"
            "[background][foreground]"
            "overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto,"
            "format=yuv420p,setpts=PTS-STARTPTS[video]"
        ),
        "-map", "[video]",
        "-map", audio_input,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-ac", "2",
    ])
    if has_audio:
        command.extend(["-af", "aresample=44100,asetpts=PTS-STARTPTS,apad"])
    command.extend(["-shortest", "-movflags", "+faststart", str(destination)])
    _run_ffmpeg(command, progress_label=progress_label)


def _video_frame_count(clip):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=nb_frames", "-of", "json", str(clip),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode:
        raise RuntimeError((result.stderr or f"ffprobe could not inspect {clip.name}").strip())
    try:
        streams = json.loads(result.stdout).get("streams", [])
        frame_count = int(streams[0]["nb_frames"])
    except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                "-show_entries", "stream=nb_read_frames", "-of", "json", str(clip),
            ],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode:
            raise RuntimeError((result.stderr or f"ffprobe could not inspect {clip.name}").strip())
        try:
            streams = json.loads(result.stdout).get("streams", [])
            frame_count = int(streams[0]["nb_read_frames"])
        except (IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"ffprobe returned an invalid frame count for {clip.name}") from exc
    if frame_count < 1:
        raise RuntimeError(f"Normalized clip has an invalid frame count: {clip.name}")
    return frame_count


def _concatenate_clips(clips, output_file, fps, crossfade_duration):
    filter_parts = []
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    video_labels = []
    audio_labels = []
    durations = []
    for index, clip in enumerate(clips):
        frame_count = _video_frame_count(clip)
        duration = frame_count / fps
        durations.append(duration)
        command.extend(["-i", str(clip)])
        filter_parts.extend([
            (
                f"[{index}:v:0]setpts=PTS-STARTPTS,fps={fps},"
                f"trim=end_frame={frame_count},settb=AVTB,setpts=PTS-STARTPTS,"
                f"format=yuv420p[v{index}]"
            ),
            (
                f"[{index}:a:0]aresample=44100,asetpts=PTS-STARTPTS,"
                f"apad,atrim=duration={duration:.9f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            ),
        ])

    if crossfade_duration and len(clips) > 1:
        if any(duration <= crossfade_duration for duration in durations):
            raise ValueError("crossfade_duration must be shorter than every video clip")
        video_label = "v0"
        audio_label = "a0"
        elapsed = durations[0]
        for index in range(1, len(clips)):
            next_video = f"vx{index}"
            next_audio = f"ax{index}"
            offset = elapsed - crossfade_duration
            filter_parts.extend([
                (
                    f"[{video_label}][v{index}]"
                    f"xfade=transition=fade:duration={crossfade_duration:.9f}:"
                    f"offset={offset:.9f}[{next_video}]"
                ),
                (
                    f"[{audio_label}][a{index}]"
                    f"acrossfade=d={crossfade_duration:.9f}:c1=tri:c2=tri[{next_audio}]"
                ),
            ])
            video_label = next_video
            audio_label = next_audio
            elapsed += durations[index] - crossfade_duration
        filter_parts.extend([
            f"[{video_label}]null[vout]",
            f"[{audio_label}]anull[aout]",
        ])
    else:
        concat_inputs = "".join(
            f"[v{index}][a{index}]" for index in range(len(clips))
        )
        filter_parts.append(
            f"{concat_inputs}concat=n={len(clips)}:v=1:a=1[vout][aout]"
        )

    command.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-ac", "2",
        "-movflags", "+faststart",
        str(output_file),
    ])
    print(
        f"Rendering {len(clips)} clips at {fps} fps with "
        f"{crossfade_duration:g}s crossfades...",
        flush=True,
    )
    _run_ffmpeg(command, progress_label="Final render")
    if not output_file.is_file() or output_file.stat().st_size == 0:
        raise RuntimeError("FFmpeg completed without producing a merged video")


def merge_tiktok_user_videos(
    *,
    user,
    start_date=None,
    end_date=None,
    max_videos=20,
    video_ids=None,
    width=1920,
    height=1080,
    fps=30,
    crossfade_duration=0.5,
    background_image=None,
):
    if not isinstance(user, str) or not user.strip():
        raise ValueError("user is required")
    video_ids = _validate_video_ids(video_ids)
    start_date = _validate_date("start_date", start_date, required=video_ids is None)
    end_date = _validate_date("end_date", end_date)
    if start_date and end_date and end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    if isinstance(max_videos, bool) or not isinstance(max_videos, int) or not 1 <= max_videos <= MAX_VIDEOS:
        raise ValueError(f"max_videos must be between 1 and {MAX_VIDEOS}")
    settings = _validate_output_settings(width, height, fps)
    if isinstance(crossfade_duration, bool):
        raise ValueError("crossfade_duration must be a number between 0 and 5 seconds")
    try:
        crossfade_duration = float(crossfade_duration)
    except (TypeError, ValueError) as exc:
        raise ValueError("crossfade_duration must be a number between 0 and 5 seconds") from exc
    if not math.isfinite(crossfade_duration) or not 0 <= crossfade_duration <= 5:
        raise ValueError("crossfade_duration must be between 0 and 5 seconds")
    crossfade_frames = round(crossfade_duration * settings["fps"])
    if crossfade_duration and crossfade_frames == 0:
        raise ValueError("crossfade_duration must be at least one output frame")
    crossfade_duration = crossfade_frames / settings["fps"]
    background_image = Path(background_image).expanduser().resolve() if background_image else MERGE_BACKGROUND_IMAGE.resolve()
    if not background_image.is_file():
        raise FileNotFoundError(f"Background image not found: {background_image}")
    if background_image.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("background_image must be a JPEG, PNG, or WebP image")

    _check_ffmpeg()
    user = user.strip()
    if video_ids is None:
        print(
            f"Fetching @{user}'s videos from {start_date}"
            f"{f' through {end_date}' if end_date else ''}...",
            flush=True,
        )
    with requests.Session() as session:
        videos = (
            _fetch_video_posts(session, user, start_date, end_date, max_videos)
            if video_ids is None
            else [{"id": video_id} for video_id in video_ids]
        )
        if not videos:
            raise ValueError("No downloadable video posts were found in the requested date range")
        print(f"Found {len(videos)} videos to download and render.", flush=True)

        EXPORTS_ROOT.mkdir(parents=True, exist_ok=True)
        exports_root = EXPORTS_ROOT.resolve()
        username = re.sub(r"[^A-Za-z0-9_-]+", "_", user.lstrip("@")).strip("_")[:40] or "user"
        filename_date = start_date or "selected"
        output_file = exports_root / f"{username}_{filename_date}_{uuid.uuid4().hex[:8]}.mp4"

        try:
            with tempfile.TemporaryDirectory(prefix="tiktok-merge-") as temporary_dir:
                work_dir = Path(temporary_dir)
                normalized_clips = []
                total_download_bytes = 0
                for index, video in enumerate(videos):
                    source = work_dir / f"source_{index:03d}.mp4"
                    normalized = work_dir / f"clip_{index:03d}.mp4"
                    label = f"[{index + 1}/{len(videos)}] video {video['id']}"
                    remaining_bytes = MAX_TOTAL_DOWNLOAD_BYTES - total_download_bytes
                    if remaining_bytes <= 0:
                        raise RuntimeError("The TikTok downloads exceeded the total size limit")
                    print(f"{label}: downloading...", flush=True)
                    total_download_bytes += _download_video(
                        session,
                        video["id"],
                        source,
                        min(MAX_VIDEO_DOWNLOAD_BYTES, remaining_bytes),
                    )
                    print(
                        f"{label}: downloaded; compositing background and encoding clip...",
                        flush=True,
                    )
                    _normalize_clip(
                        source,
                        normalized,
                        **settings,
                        background_image=background_image,
                        progress_label=f"{label} preparation",
                    )
                    normalized_clips.append(normalized)
                _concatenate_clips(normalized_clips, output_file, fps, crossfade_duration)
        except BaseException:
            if output_file.exists():
                output_file.unlink()
            raise

    result = {
        "filename": output_file.name,
        "download_url": f"/download_tiktok_merged_video/{output_file.name}",
        "video_count": len(videos),
        "video_ids": [str(video["id"]) for video in videos],
        "width": settings["width"],
        "height": settings["height"],
        "fps": settings["fps"],
        "crossfade_duration": crossfade_duration if len(videos) > 1 else 0,
        "size_bytes": output_file.stat().st_size,
    }
    print(
        f"Merge complete: {output_file.resolve()} "
        f"({len(videos)} videos, {settings['width']}x{settings['height']} at {settings['fps']} fps).",
        flush=True,
    )
    return result
