import io
import json
from pathlib import Path
from wsgiref.util import setup_testing_defaults

import bottle
import pytest
from marshmallow import ValidationError

import routes
import video_merge


def test_merge_schema_applies_defaults_and_validates_options():
    result = video_merge.UserVideoMergeSchema().load({
        "user": "@creator",
        "start_date": "2026-12-20",
    })

    assert result["max_videos"] == 5
    assert result["width"] == 1920
    assert result["height"] == 1080
    assert result["fps"] == 30
    assert result["crossfade_duration"] == 0.5
    assert result["user"] == {"username": "creator", "sec_uid": None}

    with pytest.raises(ValidationError):
        video_merge.UserVideoMergeSchema().load({
            "user": "creator",
            "start_date": "2026-12-20",
            "width": 1919,
        })


def test_fetch_video_posts_skips_photos_and_respects_date_window(monkeypatch):
    pages = [
        {
            "videos": [
                {"id": "photo", "type": "photo", "created_at": "2026-12-21T00:00:00Z"},
                {"id": "old", "type": "video", "created_at": "2026-12-19T00:00:00Z"},
                {"id": "first", "type": "video", "created_at": "2026-12-20T00:00:00Z"},
            ],
            "has_more": True,
            "next_cursor": "123",
        },
        {
            "videos": [
                {"id": "last", "type": "video", "created_at": "2026-12-22T00:00:00Z"},
            ],
            "has_more": False,
            "next_cursor": None,
        },
    ]
    calls = []

    def get_posts(*args, **kwargs):
        calls.append((args, kwargs.copy()))
        return pages[len(calls) - 1]

    monkeypatch.setattr(video_merge.users, "get_posts", get_posts)
    posts = video_merge._fetch_video_posts(
        "creator", "2026-12-20", "2026-12-22", 5, None,
    )

    assert [post["id"] for post in posts] == ["first", "last"]
    assert calls[0][0][0] == {"username": "creator", "sec_uid": None}
    assert calls[1][1]["cursor"] == "123"
    assert calls[0][1]["start_date"] == "2026-12-20"
    assert calls[0][1]["end_date"] == "2026-12-22"


def test_merge_returns_download_url_for_rendered_file(tmp_path, monkeypatch):
    background = tmp_path / "background.jpg"
    background.write_bytes(b"image")
    output_dir = tmp_path / "exports"
    selected = [
        {"id": "video-one", "type": "video"},
        {"id": "video-two", "type": "video"},
    ]
    downloaded = []

    def fake_download(video, country=None):
        downloaded.append(video["id"])
        return {
            "content": b"video-data",
            "content_type": "video/mp4",
        }

    def fake_render(command, label):
        Path(command[-1]).write_bytes(b"rendered mp4")

    monkeypatch.setattr(video_merge, "BACKGROUND_IMAGE", background)
    monkeypatch.setattr(video_merge, "MERGED_VIDEOS_ROOT", output_dir)
    monkeypatch.setattr(video_merge, "_check_ffmpeg", lambda: None)
    monkeypatch.setattr(video_merge, "_fetch_video_posts", lambda *args: selected)
    monkeypatch.setattr(video_merge.videos, "download", fake_download)
    monkeypatch.setattr(video_merge, "_probe_video", lambda path: (8.0, True))
    monkeypatch.setattr(video_merge, "_run_ffmpeg", fake_render)

    result = video_merge.merge_user_videos(
        user="@creator",
        start_date="2026-12-20",
    )

    assert downloaded == ["video-one", "video-two"]
    assert result["video_count"] == 2
    assert result["crossfade_duration"] == 0.5
    assert result["download_url"].startswith("/videos/merged/")
    assert video_merge.download_merged_video(result["filename"]).is_file()


@pytest.mark.parametrize(
    "reference",
    [
        {"username": "creator", "sec_uid": None},
        {"username": None, "sec_uid": "MS4wLjABAAAAabcdefghijklmnopqrst"},
    ],
)
def test_merge_accepts_resolved_user_reference_keywords(reference, monkeypatch):
    captured = {}

    def merge(**kwargs):
        captured.update(kwargs)
        return {"ok": True}

    monkeypatch.setattr(video_merge, "_merge_user_videos", merge)

    assert video_merge.merge_user_videos(**reference, start_date="2026-12-20") == {"ok": True}
    assert captured["user"] == reference["username"] or captured["user"] == reference["sec_uid"]


def test_merge_rejects_conflicting_user_reference_forms():
    with pytest.raises(ValueError, match="only once"):
        video_merge.merge_user_videos(
            user="creator",
            username="other",
            start_date="2026-12-20",
        )


def test_merge_endpoint_serves_the_same_host_download_url(monkeypatch):
    result = {
        "filename": "creator_2026-12-20_ab12cd34.mp4",
        "download_url": "/videos/merged/creator_2026-12-20_ab12cd34.mp4",
        "video_count": 1,
    }
    monkeypatch.setattr(routes, "merge_user_videos", lambda **kwargs: result)
    payload = json.dumps({
        "user": "creator",
        "start_date": "2026-12-20",
    }).encode("utf-8")
    environ = {}
    setup_testing_defaults(environ)
    environ.update({
        "PATH_INFO": "/videos/merge-user",
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(payload)),
        "wsgi.input": io.BytesIO(payload),
    })
    status = []

    def start_response(value, headers, exc_info=None):
        status.append(value)

    body = b"".join(
        bottle.default_app()(environ, start_response)
    )

    assert status == ["201 Created"]
    assert json.loads(body)["download_url"] == result["download_url"]


def test_merge_endpoint_maps_username_keyword_to_user(monkeypatch):
    captured = {}

    def fake_merge(**kwargs):
        captured.update(kwargs)
        return {"ok": True}

    monkeypatch.setattr(routes, "merge_user_videos", fake_merge)
    payload = json.dumps({
        "username": "creator",
        "sec_uid": None,
        "start_date": "2026-12-20",
    }).encode("utf-8")
    environ = {}
    setup_testing_defaults(environ)
    environ.update({
        "PATH_INFO": "/videos/merge-user",
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(payload)),
        "wsgi.input": io.BytesIO(payload),
    })
    status = []

    def start_response(value, headers, exc_info=None):
        status.append(value)

    body = b"".join(bottle.default_app()(environ, start_response))

    assert status == ["201 Created"]
    assert json.loads(body) == {"ok": True}
    assert captured == {"user": "creator", "start_date": "2026-12-20"}


def test_merge_endpoint_returns_busy_if_another_render_is_running(monkeypatch):
    def raise_busy(**kwargs):
        raise video_merge.MergeBusyError("busy")

    monkeypatch.setattr(routes, "merge_user_videos", raise_busy)
    payload = json.dumps({
        "user": "creator",
        "start_date": "2026-12-20",
    }).encode("utf-8")
    environ = {}
    setup_testing_defaults(environ)
    environ.update({
        "PATH_INFO": "/videos/merge-user",
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(payload)),
        "wsgi.input": io.BytesIO(payload),
    })
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = dict(headers)

    body = b"".join(bottle.default_app()(environ, start_response))

    assert captured["status"] == "503 Service Unavailable"
    assert captured["headers"]["Retry-After"] == "60"
    assert json.loads(body)["error"] == "busy"


def test_merge_command_builds_overlay_and_crossfade_graph(tmp_path):
    first = tmp_path / "first.mp4"
    second = tmp_path / "second.mp4"
    background = tmp_path / "background.jpg"
    output = tmp_path / "result.mp4"
    command = video_merge._render_command(
        [first, second],
        [(10.0, True), (8.0, False)],
        output,
        background,
        1920,
        1080,
        30,
        0.5,
    )

    graph = command[command.index("-filter_complex") + 1]
    assert "[2:v]scale=1920:1080" in graph
    assert "overlay=(W-w)/2:(H-h)/2" in graph
    assert "xfade=transition=fade:duration=0.500000000" in graph
    assert "acrossfade=d=0.500000000" in graph
    assert "format=yuv420p" in graph
    assert command[command.index("-filter_complex_threads") + 1] == "1"
    assert command[command.index("-threads") + 1] == "1"
    assert command[command.index("-vsync") + 1] == "1"
    assert command[-1] == str(output)


def test_download_rejects_path_traversal():
    assert video_merge.download_merged_video("..\\secret.mp4") is None
