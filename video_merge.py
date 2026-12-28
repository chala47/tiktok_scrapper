"""Download a user's TikTok videos and render them into one MP4."""
import json
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from marshmallow import ValidationError, missing, validate

from schema_fields import BaseSchema, CountryCodeField, DateField, NonNegativeNumber, PositiveInt, StrippedString
from tiktok import refs, users, videos
from tiktok.fetch import TikTokBadRequest, TikTokBlocked, TikTokNotFound, TikTokUpstreamError
from tiktok.schemas import UserRefField


SCRAPER_ROOT = Path(__file__).resolve().parent
MERGED_VIDEOS_ROOT = Path(os.environ.get(
    "MERGED_VIDEOS_DIR",
    SCRAPER_ROOT / "data" / "merged-videos",
)).expanduser()
BACKGROUND_IMAGE = Path(os.environ.get(
    "MERGE_BACKGROUND_IMAGE",
    SCRAPER_ROOT / "merge-background.jpg",
)).expanduser()
MAX_VIDEOS = 10
MAX_PAGES = 200
MAX_VIDEO_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_TOTAL_DOWNLOAD_BYTES = 1024 * 1024 * 1024
_MERGE_LOCK = threading.Lock()


class MergeBusyError(RuntimeError):
    """Another video merge is already using the renderer."""


class UserVideoMergeSchema(BaseSchema):
    user = UserRefField()
    start_date = DateField(required=True, load_default=missing)
    end_date = DateField()
    max_videos = PositiveInt(max_value=MAX_VIDEOS, load_default=5)
    width = PositiveInt(max_value=3840, load_default=1920)
    height = PositiveInt(max_value=3840, load_default=1080)
    fps = PositiveInt(max_value=60, load_default=30)
    crossfade_duration = NonNegativeNumber(
        validate=validate.Range(min=0, max=5),
        load_default=0.5,
    )
    country = CountryCodeField(load_default=None)

    def load(self, data, *args, **kwargs):
        result = super().load(data, *args, **kwargs)
        if result["end_date"] and result["end_date"] < result["start_date"]:
            raise ValidationError({"end_date": ["Must be on or after start_date."]})
        if result["width"] % 2 or result["height"] % 2:
            raise ValidationError({"width": ["Width and height must be even numbers."]})
        if result["fps"] == 0:
            raise ValidationError({"fps": ["Must be greater than zero."]})
        if result["crossfade_duration"]:
            frames = round(result["crossfade_duration"] * result["fps"])
            if frames < 1:
                raise ValidationError({"crossfade_duration": ["Must be at least one output frame."]})
            result["crossfade_duration"] = frames / result["fps"]
        return result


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


def _fetch_video_posts(user, start_date, end_date, max_videos, country):
    user_ref = refs.resolve_user(user) if isinstance(user, str) else user
    selected = []
    seen_ids = set()
    seen_cursors = set()
    cursor = None

    for _ in range(MAX_PAGES):
        page = users.get_posts(
            user_ref,
            sort="latest",
            cursor=cursor,
            country=country,
            start_date=start_date,
            end_date=end_date,
        )
        for video in page["videos"]:
            video_id = video.get("id")
            created_at = video.get("created_at") or ""
            if (
                not video_id
                or video.get("type") != "video"
                or video.get("is_private")
                or str(video_id) in seen_ids
                or not isinstance(created_at, str)
                or not created_at[:10] >= start_date
                or (end_date and created_at[:10] > end_date)
            ):
                continue
            seen_ids.add(str(video_id))
            selected.append(video)
            if len(selected) >= max_videos:
                return selected

        next_cursor = page.get("next_cursor")
        if not page.get("has_more"):
            return selected
        if not next_cursor:
            raise RuntimeError("TikTok returned more user videos without a pagination cursor")
        cursor = str(next_cursor)
        if cursor in seen_cursors:
            raise RuntimeError("TikTok repeated a user-videos pagination cursor")
        seen_cursors.add(cursor)

    raise RuntimeError(f"TikTok pagination exceeded the {MAX_PAGES}-page safety limit")


def _download_video(video_id, destination, country, remaining_bytes):
    result = videos.download({"id": str(video_id)}, country=country)
    content = result.get("content")
    content_type = result.get("content_type", "").split(";", 1)[0].lower()
    if not isinstance(content, bytes) or not content:
        raise RuntimeError(f"TikTok returned an empty download for video {video_id}")
    if not content_type.startswith("video/"):
        raise RuntimeError(f"TikTok returned a non-video download for video {video_id}")
    if len(content) > min(MAX_VIDEO_DOWNLOAD_BYTES, remaining_bytes):
        raise RuntimeError(f"Download for video {video_id} exceeded the configured size limit")
    destination.write_bytes(content)
    return len(content)


def _probe_video(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "stream=codec_type,duration:format=duration",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode:
        raise RuntimeError((result.stderr or f"ffprobe could not inspect {path.name}").strip())
    try:
        metadata = json.loads(result.stdout)
        streams = metadata.get("streams", [])
        video_stream = next(
            (stream for stream in streams if stream.get("codec_type") == "video"),
            None,
        )
        if not video_stream:
            raise RuntimeError(f"Downloaded media has no video stream: {path.name}")
        duration = float(video_stream.get("duration") or metadata["format"]["duration"])
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"ffprobe returned invalid video metadata for {path.name}") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise RuntimeError(f"Downloaded media is not a valid video: {path.name}")
    return duration, any(stream.get("codec_type") == "audio" for stream in streams)


def _run_ffmpeg(command, progress_label):
    started_at = time.monotonic()
    print(f"{progress_label}: starting FFmpeg...", flush=True)
    command = list(command)
    try:
        progress_index = command.index("-y") + 1
    except ValueError:
        progress_index = 1
    command[progress_index:progress_index] = ["-progress", "pipe:1", "-nostats"]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=None,
        text=True,
        bufsize=1,
    )

    def print_progress():
        values = {}
        for line in process.stdout:
            key, separator, value = line.strip().partition("=")
            if not separator:
                continue
            values[key] = value
            if key == "progress":
                print(
                    f"{progress_label}: frame {values.get('frame', '?')}, "
                    f"time {values.get('out_time', '?')}, "
                    f"speed {values.get('speed', '?')}",
                    flush=True,
                )
                values.clear()

    reader = threading.Thread(target=print_progress, daemon=True)
    reader.start()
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
        reader.join(timeout=10)
        print(f"{progress_label}: FFmpeg stopped", flush=True)
        raise
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        reader.join(timeout=10)
        raise RuntimeError("FFmpeg exceeded the one-hour render limit") from exc

    reader.join(timeout=10)
    if process.returncode:
        if process.returncode < 0:
            raise RuntimeError(
                f"FFmpeg was terminated by signal {-process.returncode}; "
                "the host may have stopped it because of a resource limit"
            )
        raise RuntimeError(f"FFmpeg exited with status {process.returncode}; see server output")
    print(f"{progress_label}: finished in {time.monotonic() - started_at:.1f}s", flush=True)


def _render_command(sources, metadata, output_file, background_image, width, height, fps, crossfade_duration):
    count = len(sources)
    background_input = count
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-filter_complex_threads", "1", "-y",
    ]
    for source in sources:
        command.extend(["-i", str(source)])
    command.extend(["-loop", "1", "-framerate", str(fps), "-i", str(background_image)])

    filter_parts = []
    background_scale = (
        f"[{background_input}:v]scale={width}:{height}:"
        f"force_original_aspect_ratio=increase,crop={width}:{height},setsar=1,format=yuv420p"
    )
    if count == 1:
        filter_parts.append(f"{background_scale}[bg0]")
    else:
        background_labels = "".join(f"[bg{index}]" for index in range(count))
        filter_parts.append(f"{background_scale},split={count}{background_labels}")
    durations = []
    for index, (duration, has_audio) in enumerate(metadata):
        frame_count = max(1, round(duration * fps))
        clip_duration = frame_count / fps
        durations.append(clip_duration)
        filter_parts.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"setsar=1,fps={fps},trim=end_frame={frame_count},"
            f"settb=AVTB,setpts=N/({fps}*TB),format=yuv420p[fg{index}]"
        )
        filter_parts.append(
            f"[bg{index}][fg{index}]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto,"
            f"format=yuv420p,trim=end_frame={frame_count},"
            f"settb=AVTB,setpts=N/({fps}*TB)[v{index}]"
        )
        if has_audio:
            filter_parts.append(
                f"[{index}:a]aresample=44100,asetpts=PTS-STARTPTS,"
                f"apad,atrim=duration={clip_duration:.9f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )
        else:
            filter_parts.append(
                f"anullsrc=channel_layout=stereo:sample_rate=44100,"
                f"atrim=duration={clip_duration:.9f},"
                f"asetpts=PTS-STARTPTS[a{index}]"
            )

    if count > 1 and crossfade_duration:
        if any(duration <= crossfade_duration for duration in durations):
            raise ValueError("crossfade_duration must be shorter than every video clip")
        video_label, audio_label = "v0", "a0"
        elapsed = durations[0]
        for index in range(1, count):
            next_video, next_audio = f"vx{index}", f"ax{index}"
            offset = elapsed - crossfade_duration
            filter_parts.extend([
                f"[{video_label}][v{index}]"
                f"xfade=transition=fade:duration={crossfade_duration:.9f}:"
                f"offset={offset:.9f}[{next_video}]",
                f"[{audio_label}][a{index}]"
                f"acrossfade=d={crossfade_duration:.9f}:c1=tri:c2=tri[{next_audio}]",
            ])
            video_label, audio_label = next_video, next_audio
            elapsed += durations[index] - crossfade_duration
        filter_parts.extend([f"[{video_label}]null[vout]", f"[{audio_label}]anull[aout]"])
    else:
        inputs = "".join(f"[v{index}][a{index}]" for index in range(count))
        filter_parts.append(f"{inputs}concat=n={count}:v=1:a=1[vout][aout]")

    command.extend([
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-threads", "1",
        "-r", str(fps), "-vsync", "1",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart", str(output_file),
    ])
    return command


def _merge_user_videos(
    *,
    user,
    start_date,
    end_date=None,
    max_videos=5,
    width=1920,
    height=1080,
    fps=30,
    crossfade_duration=0.5,
    country=None,
):
    params = UserVideoMergeSchema().load({
        "user": user,
        "start_date": start_date,
        "end_date": end_date,
        "max_videos": max_videos,
        "width": width,
        "height": height,
        "fps": fps,
        "crossfade_duration": crossfade_duration,
        "country": country,
    })
    if params["width"] % 2 or params["height"] % 2:
        raise ValueError("width and height must be even numbers")
    background_image = BACKGROUND_IMAGE.resolve()
    if not background_image.is_file():
        raise FileNotFoundError(f"Background image not found: {background_image}")
    _check_ffmpeg()

    print(
        f"Fetching {params['user'].get('username') or 'TikTok user'}'s videos from {params['start_date']}"
        f"{' through ' + params['end_date'] if params['end_date'] else ''}...",
        flush=True,
    )
    selected = _fetch_video_posts(
        params["user"], params["start_date"], params["end_date"],
        params["max_videos"], params["country"],
    )
    if not selected:
        raise ValueError("No downloadable video posts were found in the requested date range")
    print(f"Found {len(selected)} video posts.", flush=True)

    MERGED_VIDEOS_ROOT.mkdir(parents=True, exist_ok=True)
    user_name = params["user"].get("username") or params["user"].get("sec_uid") or "user"
    username = re.sub(r"[^A-Za-z0-9_-]+", "_", user_name).strip("_")[:40] or "user"
    filename = f"{username}_{params['start_date']}_{uuid.uuid4().hex[:8]}.mp4"
    output_file = MERGED_VIDEOS_ROOT / filename
    total_bytes = 0
    try:
        with tempfile.TemporaryDirectory(prefix="tiktok-merge-") as temporary:
            temp_root = Path(temporary)
            sources, metadata = [], []
            for index, post in enumerate(selected):
                video_id = str(post["id"])
                source = temp_root / f"source_{index:03d}.mp4"
                remaining = MAX_TOTAL_DOWNLOAD_BYTES - total_bytes
                if remaining <= 0:
                    raise RuntimeError("TikTok downloads exceeded the total size limit")
                print(f"[{index + 1}/{len(selected)}] Downloading video {video_id}...", flush=True)
                total_bytes += _download_video(video_id, source, params["country"], remaining)
                info = _probe_video(source)
                if params["crossfade_duration"] and info[0] <= params["crossfade_duration"]:
                    raise ValueError(
                        f"Video {video_id} is too short for a "
                        f"{params['crossfade_duration']:g}s crossfade"
                    )
                sources.append(source)
                metadata.append(info)
                print(
                    f"[{index + 1}/{len(selected)}] Downloaded {video_id} "
                    f"({info[0]:.1f}s); {total_bytes / (1024 * 1024):.1f} MB total.",
                    flush=True,
                )

            command = _render_command(
                sources,
                metadata,
                output_file,
                background_image,
                params["width"],
                params["height"],
                params["fps"],
                params["crossfade_duration"],
            )
            _run_ffmpeg(command, f"Rendering {len(sources)} clips")
    except BaseException:
        if output_file.exists():
            output_file.unlink()
        raise

    download_url = f"/videos/merged/{filename}"
    print(f"Merge complete: {download_url}", flush=True)
    return {
        "filename": filename,
        "download_url": download_url,
        "video_count": len(selected),
        "video_ids": [str(post["id"]) for post in selected],
        "width": params["width"],
        "height": params["height"],
        "fps": params["fps"],
        "crossfade_duration": params["crossfade_duration"] if len(selected) > 1 else 0,
        "background_image": background_image.name,
        "size_bytes": output_file.stat().st_size,
    }


def merge_user_videos(
    *,
    user=None,
    username=None,
    sec_uid=None,
    start_date,
    end_date=None,
    max_videos=5,
    width=1920,
    height=1080,
    fps=30,
    crossfade_duration=0.5,
    country=None,
):
    if user is None:
        supplied_refs = [value for value in (username, sec_uid) if value]
        if len(supplied_refs) != 1:
            raise ValueError("provide exactly one of user, username, or sec_uid")
        user = supplied_refs[0]
    elif username or sec_uid:
        raise ValueError("provide the user reference only once")

    if isinstance(user, dict):
        username = user.get("username")
        sec_uid = user.get("sec_uid")
        supplied_refs = [value for value in (username, sec_uid) if value]
        if len(supplied_refs) != 1:
            raise ValueError("user reference must include a username or sec_uid")
        user = supplied_refs[0]

    if not _MERGE_LOCK.acquire(blocking=False):
        raise MergeBusyError("A video merge is already running; retry after it finishes")
    try:
        return _merge_user_videos(
            user=user,
            start_date=start_date,
            end_date=end_date,
            max_videos=max_videos,
            width=width,
            height=height,
            fps=fps,
            crossfade_duration=crossfade_duration,
            country=country,
        )
    finally:
        _MERGE_LOCK.release()


def download_merged_video(filename):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.mp4", filename):
        return None
    path = MERGED_VIDEOS_ROOT / filename
    if not path.is_file():
        return None
    return path


__all__ = [
    "BACKGROUND_IMAGE",
    "MERGED_VIDEOS_ROOT",
    "MergeBusyError",
    "TikTokBadRequest",
    "TikTokBlocked",
    "TikTokNotFound",
    "TikTokUpstreamError",
    "UserVideoMergeSchema",
    "download_merged_video",
    "merge_user_videos",
]
