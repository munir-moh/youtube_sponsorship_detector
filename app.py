<<<<<<< HEAD
"""Local YouTube sponsorship dashboard and API."""
import csv
import hashlib
import hmac
import io
import json
import os
import re
import time
from urllib.parse import parse_qs, quote, urlparse
import xml.etree.ElementTree as ET

import click
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request
import requests

from dataclass.detector import YoutubeSponsorshipDetector
from dataclass.publication import Publication
from storage import Store
from youtube import CHANNEL_ID, InputError, YouTubeAPI, YouTubeError, video_id
=======
from flask import Flask, request
from markupsafe import Markup
import traceback
from youtube import YouTubeAPI
from dataclass.publication import Publication
from agents.detector.detector import YoutubeSponsorshipDetector
>>>>>>> 4215df41f2b64beec0a37445668ad00c610ebaa5

load_dotenv()


<<<<<<< HEAD
def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        DATABASE=os.getenv("DATABASE_PATH") or os.path.join(app.instance_path, "sponsorship.sqlite3"),
        YOUTUBE_API_KEY=os.getenv("YOUTUBE_API_KEY"),
        AI_ENABLED=os.getenv("AI_ENABLED", "").lower() == "true",
        WEBHOOK_BASE_URL=os.getenv("WEBHOOK_BASE_URL", "").rstrip("/"),
        WEBHOOK_TOKEN=os.getenv("WEBHOOK_TOKEN", ""),
        WEBSUB_SECRET=os.getenv("WEBSUB_SECRET", ""),
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    if config:
        app.config.update(config)
    store = Store(app.config["DATABASE"])
    youtube = app.config.get("YOUTUBE_CLIENT") or YouTubeAPI(app.config["YOUTUBE_API_KEY"])
    detector = YoutubeSponsorshipDetector()
    app.extensions["sponsorship_store"] = store
=======
@app.route('/')
def home():
    # YoutubeSponsorshipDetector().crew().kickoff(inputs={
    #     "description": "@nala.money - sure update for FX transfer this period and beyond. Download @nala.money app with my code SABINUS. use to send love home and get the “investor”.",
    # })
    return "Hello, Flask!"
>>>>>>> 4215df41f2b64beec0a37445668ad00c610ebaa5

    def webhook_ready():
        return bool(app.config["WEBHOOK_BASE_URL"].startswith("https://")
                    and re.fullmatch(r"[A-Za-z0-9_-]{16,}", app.config["WEBHOOK_TOKEN"])
                    and app.config["WEBSUB_SECRET"])

    def analyze_video(ident, force=False, use_ai=False, expected_channel=None, refresh=False):
        if use_ai and not app.config["AI_ENABLED"]:
            raise InputError("AI analysis is disabled in the server configuration.")
        cached = None
        if not force and not refresh:
            cached = store.latest(ident)
            if cached and (not expected_channel or cached["video"]["channel_id"] == expected_channel):
                # An AI request should not reuse a rules-only analysis.
                if not use_ai or cached["result"].get("ai_requested"):
                    return cached
        video = youtube.video(ident)
        if expected_channel and video["channel_id"] != expected_channel:
            raise InputError("Video does not belong to the tracked channel.")
        if refresh:
            cached = store.latest(ident)
            if (cached and cached["video"] == video
                    and cached["result"].get("ai_requested") == use_ai):
                return cached
        result = detector.analyze(video["description"], use_ai=use_ai)
        result["ai_requested"] = use_ai
        return store.save_analysis(video, result)

    def check_channel(channel):
        processed = 0
        failures = []
        try:
            for ident in youtube.recent_uploads(channel["uploads"]):
                if store.is_seen(channel["id"], ident):
                    continue
                try:
                    analyze_video(ident, use_ai=app.config["AI_ENABLED"], expected_channel=channel["id"])
                except InputError as exc:
                    failures.append(str(exc))
                    continue
                store.mark_seen(channel["id"], ident)
                processed += 1
            error = failures[0] if failures else None
            store.checked(channel["id"], error)
            result = {"channel_id": channel["id"], "processed": processed}
            if error:
                result["error"] = error
            return result
        except (InputError, YouTubeError) as exc:
            store.checked(channel["id"], str(exc))
            return {"channel_id": channel["id"], "processed": processed, "error": str(exc)}

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise InputError("Send a JSON object.")
        return data

    def text_field(data, field):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise InputError("Provide " + field + ".")
        return value.strip()

    @app.before_request
    def same_origin_writes():
        # Browser requests from another origin cannot change local state.
        origin = request.headers.get("Origin")
        if request.method in {"POST", "DELETE", "PUT", "PATCH"} and origin:
            if origin.rstrip("/") != request.host_url.rstrip("/"):
                return jsonify(error="Cross-origin requests are not allowed."), 403

    @app.errorhandler(InputError)
    def bad_input(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(YouTubeError)
    def upstream_error(exc):
        return jsonify(error=str(exc)), 502

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="Request is too large."), 413

    @app.get("/")
    def home():
        return render_template("index.html", ai_enabled=app.config["AI_ENABLED"], webhook_ready=webhook_ready())

    @app.post("/api/analyze")
    def analyze_endpoint():
        data = body()
        ident = video_id(text_field(data, "url"))
        return jsonify(analyze_video(ident, force=data.get("force") is True, use_ai=data.get("use_ai") is True))

    @app.get("/api/videos/<ident>")
    def video_endpoint(ident):
        return jsonify(youtube.video(video_id(ident)))

    @app.get("/api/analyses")
    def analyses_endpoint():
        status = request.args.get("status", "")
        if status not in {"", "detected", "none"}:
            raise InputError("Invalid status filter.")
        try:
            offset = int(request.args.get("offset", "0"))
        except ValueError as exc:
            raise InputError("Invalid offset.") from exc
        if offset < 0:
            raise InputError("Invalid offset.")
        return jsonify(store.analyses(request.args.get("q", ""), status, offset=offset))

    @app.get("/api/analyses/<int:ident>")
    def analysis_endpoint(ident):
        result = store.analysis(ident)
        return (jsonify(result), 200) if result else (jsonify(error="Analysis not found."), 404)

    @app.get("/api/brands")
    def brands_endpoint():
        brands = {}
        for item in store.analyses(limit=1000000):
            for finding in item["result"]["findings"]:
                brand = finding["brand"]
                if brand:
                    key = brand.casefold()
                    brands.setdefault(key, {"name": brand, "analysis_ids": set()})["analysis_ids"].add(item["id"])
        return jsonify(sorted(
            [{"name": b["name"], "count": len(b["analysis_ids"])} for b in brands.values()],
            key=lambda b: b["name"].casefold(),
        ))

    @app.get("/api/export")
    def export_endpoint():
        status = request.args.get("status", "")
        if status not in {"", "detected", "none"}:
            raise InputError("Invalid status filter.")
        items = store.analyses(request.args.get("q", ""), status, limit=1000000)
        if request.args.get("format") == "json":
            return Response(json.dumps(items, ensure_ascii=False), mimetype="application/json",
                            headers={"Content-Disposition": "attachment; filename=analyses.json"})
        def safe(value):
            value = str(value or "")
            return "'" + value if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else value
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["analysis_id", "video_id", "title", "channel", "analyzed_at", "brand", "type", "evidence", "code"])
        for item in items:
            v = item["video"]
            for finding in item["result"]["findings"] or [{}]:
                writer.writerow([safe(x) for x in [
                    item["id"], v["id"], v["title"], v["channel_title"], item["created_at"],
                    finding.get("brand"), finding.get("type"), finding.get("evidence"), finding.get("discount_code"),
                ]])
        return Response(output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=analyses.csv"})

    @app.route("/api/channels", methods=["GET", "POST"])
    def channels_endpoint():
        if request.method == "GET":
            return jsonify(store.channels())
        channel = youtube.channel(text_field(body(), "channel"))
        baseline = youtube.recent_uploads(channel["uploads"])
        created = store.add_channel(channel, baseline)
        return jsonify({"channel": store.channel(channel["id"]), "created": created}), 201 if created else 200

    @app.delete("/api/channels/<ident>")
    def remove_channel(ident):
        return (jsonify(ok=True), 200) if store.remove_channel(ident) else (jsonify(error="Channel not found."), 404)

    @app.post("/api/channels/check")
    def check_all():
        return jsonify([check_channel(channel) for channel in store.channels()])

    @app.post("/api/channels/<ident>/check")
    def check_one(ident):
        channel = store.channel(ident)
        if not channel:
            return jsonify(error="Channel not found."), 404
        return jsonify(check_channel(channel))

    @app.post("/api/channels/<ident>/subscription")
    def subscription(ident):
        if not webhook_ready():
            raise InputError("Configure the HTTPS webhook URL, token and WebSub secret first.")
        if not store.channel(ident) or not CHANNEL_ID.fullmatch(ident):
            raise InputError("Channel is not tracked.")
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            raise InputError("Send a JSON object.")
        mode = data.get("mode", "subscribe")
        if mode not in {"subscribe", "unsubscribe"}:
            raise InputError("Invalid subscription mode.")
        callback = app.config["WEBHOOK_BASE_URL"] + "/webhooks/youtube/" + quote(app.config["WEBHOOK_TOKEN"])
        topic = "https://www.youtube.com/xml/feeds/videos.xml?channel_id=" + ident
        try:
            response = requests.post("https://pubsubhubbub.appspot.com/subscribe", data={
                "hub.mode": mode, "hub.topic": topic, "hub.callback": callback,
                "hub.secret": app.config["WEBSUB_SECRET"],
            }, timeout=20)
            if not response.ok:
                raise YouTubeError("The WebSub hub rejected the subscription request.")
        except requests.RequestException as exc:
            raise YouTubeError("Could not reach the WebSub hub.") from exc
        return jsonify(message="Subscription request submitted. The hub will verify the callback.")

    @app.route("/webhooks/youtube/<token>", methods=["GET", "POST"])
    def webhook(token):
        if not webhook_ready() or not hmac.compare_digest(token, app.config["WEBHOOK_TOKEN"]):
            return "", 404
        if request.method == "GET":
            topic = urlparse(request.args.get("hub.topic", ""))
            ident = parse_qs(topic.query).get("channel_id", [""])[0]
            mode = request.args.get("hub.mode")
            if (topic.scheme != "https" or topic.netloc != "www.youtube.com"
                    or topic.path != "/xml/feeds/videos.xml" or mode not in {"subscribe", "unsubscribe"}
                    or not store.channel(ident) or not request.args.get("hub.challenge")):
                return "", 404
            return Response(request.args["hub.challenge"], mimetype="text/plain")
        raw = request.get_data()
        signature = request.headers.get("X-Hub-Signature", "")
        algorithm, _, digest = signature.partition("=")
        if algorithm not in {"sha1", "sha256"}:
            return "", 403
        expected = hmac.new(app.config["WEBSUB_SECRET"].encode(), raw, getattr(hashlib, algorithm)).hexdigest()
        if not hmac.compare_digest(digest, expected):
            return "", 403
        try:
            publications = Publication.from_xml(raw)
        except ET.ParseError:
            return "", 400
        for publication in publications:
            channel_id = publication.channel_id
            ident = publication.id
            if not store.channel(channel_id):
                continue
            try:
                ident = video_id(ident)
                analyze_video(ident, use_ai=app.config["AI_ENABLED"], expected_channel=channel_id, refresh=True)
                store.mark_seen(channel_id, ident)
            except (InputError, YouTubeError):
                return "", 503
        return "", 200

    # Preserve the original metadata URL, including its historical spelling.
    @app.get("/youtube-pubications")
    @app.get("/youtube-publications")
    def legacy_metadata():
        ids = request.args.get("publication_ids", "").split(",")
        if not ids or len(ids) > 50:
            raise InputError("Provide up to 50 video IDs.")
        return jsonify(youtube.get_youtube_videos(",".join(video_id(i) for i in ids)))

    @app.cli.command("monitor")
    @click.option("--once", is_flag=True, help="Check all channels once and exit.")
    @click.option("--interval", default=300, type=click.IntRange(min=60), show_default=True, help="Seconds between checks.")
    def monitor(once, interval):
        """Poll tracked channels for new uploads."""
        try:
            while True:
                for channel in store.channels():
                    click.echo(json.dumps(check_channel(channel)))
                if once:
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            click.echo("Monitor stopped.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
