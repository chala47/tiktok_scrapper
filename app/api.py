import logging
import os
from datetime import datetime

import requests
from flask import Flask, jsonify, request, send_file

if __package__:
    from .merge_service import get_merged_video_path, merge_tiktok_user_videos
else:
    from merge_service import get_merged_video_path, merge_tiktok_user_videos


app = Flask(__name__)
logger = logging.getLogger(__name__)


def _json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({
            "success": False,
            "output": "",
            "error": "A JSON object body is required",
        }), 400)
    return data, None


def _execute(action, operation):
    data, error_response = _json_body()
    if error_response:
        return error_response
    try:
        output = operation(data)
        return jsonify({"success": True, "output": output, "error": ""})
    except FileNotFoundError as exc:
        return jsonify({"success": False, "output": "", "error": str(exc)}), 404
    except (TypeError, ValueError) as exc:
        return jsonify({"success": False, "output": "", "error": str(exc)}), 400
    except requests.RequestException as exc:
        logger.exception("%s failed while fetching media", action)
        return jsonify({"success": False, "output": "", "error": str(exc)}), 502
    except Exception as exc:
        logger.exception("%s failed", action)
        return jsonify({"success": False, "output": "", "error": str(exc)}), 500


@app.route("/health", methods=["GET"])
def health_check():
    return jsonify({"status": "healthy", "timestamp": datetime.now().isoformat()})


@app.route("/merge_tiktok_user_videos", methods=["POST"])
def merge_tiktok_user_videos_route():
    fields = (
        "user", "start_date", "end_date", "max_videos", "video_ids", "width", "height", "fps",
        "crossfade_duration",
    )
    return _execute("merge_tiktok_user_videos", lambda data: merge_tiktok_user_videos(**{
        key: data[key] for key in fields if key in data
    }))


@app.route("/download_tiktok_merged_video/<filename>", methods=["GET"])
def download_tiktok_merged_video_route(filename):
    path = get_merged_video_path(filename)
    if path is None:
        return jsonify({"success": False, "output": "", "error": "Merged video not found"}), 404
    return send_file(path, as_attachment=True, download_name=path.name)


def run():
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "").lower() == "true",
        threaded=False,
    )
