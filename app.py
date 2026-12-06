import os
import re
import urllib.parse
from flask import Flask, jsonify, request
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})


def format_duration(seconds):
    if not seconds:
        return ""
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def normalize_entry(entry):
    if not entry:
        return None
    vid_id = entry.get("id") or ""
    if vid_id.startswith("http"):
        m = re.search(r"[?&]v=([A-Za-z0-9_-]{6,})", vid_id)
        vid_id = m.group(1) if m else vid_id
    if not vid_id:
        return None

    thumb_url = f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"
    return {
        "id": vid_id,
        "title": entry.get("title") or "Sem título",
        "channel": entry.get("channel") or entry.get("uploader") or "Canal",
        "channel_id": entry.get("channel_id") or "",
        "channel_url": entry.get("channel_url") or entry.get("uploader_url") or "",
        "duration": format_duration(entry.get("duration")),
        "thumb": thumb_url,
        "thumbnail": thumb_url,
    }


@app.get("/")
def root():
    return jsonify({
        "ok": True,
        "service": "pypipedub-render-backend",
        "endpoints": ["/api/ping", "/api/search?q=musica&limit=200", "/api/track/<video_id>"],
    })


@app.get("/api/ping")
def ping():
    return jsonify({"ok": True, "service": "pypipedub-render-backend"})


@app.get("/api/search")
def search():
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify([])

    try:
        limit = int(request.args.get("limit", "200"))
    except ValueError:
        limit = 200
    limit = max(1, min(200, limit))

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 25,
    }

    results = []
    seen = set()
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{q}", download=False)
            for entry in info.get("entries") or []:
                item = normalize_entry(entry)
                if item and item["id"] not in seen:
                    seen.add(item["id"])
                    results.append(item)
                    if len(results) >= limit:
                        break
        return jsonify(results)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.get("/api/track/<video_id>")
def track(video_id):
    clean_id = urllib.parse.unquote(video_id).strip()
    if not clean_id:
        return jsonify({"error": "ID inválido"}), 400

    url = f"https://www.youtube.com/watch?v={clean_id}"
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 25,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        formats = [f for f in (info.get("formats") or []) if f.get("url")]
        prog = [
            f for f in formats
            if (f.get("vcodec") or "none") != "none" and (f.get("acodec") or "none") != "none"
        ]
        prog.sort(key=lambda f: f.get("height") or 0, reverse=True)

        audio_only = [
            f for f in formats
            if (f.get("vcodec") or "none") == "none" and (f.get("acodec") or "none") != "none"
        ]
        audio_only.sort(key=lambda f: f.get("abr") or 0, reverse=True)

        video_url = prog[0]["url"] if prog else (info.get("url") or "")
        audio_url = audio_only[0]["url"] if audio_only else video_url

        return jsonify({
            "id": clean_id,
            "title": info.get("title") or "Sem título",
            "channel": info.get("channel") or info.get("uploader") or "Canal",
            "duration": format_duration(info.get("duration")),
            "thumb": f"https://i.ytimg.com/vi/{clean_id}/hqdefault.jpg",
            "video_url": video_url,
            "audio_url": audio_url,
            "video_proxy_url": video_url,
            "audio_proxy_url": audio_url,
            "subtitles": [],
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
