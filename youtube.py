"""YouTube Data API access and input parsing."""
import re
import os
from urllib.parse import parse_qs, urlparse

import requests
from dotenv import load_dotenv

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}


def parse_url(value):
    try:
        parsed = urlparse(value if "://" in value else "https://" + value)
        _ = parsed.hostname
        return parsed
    except ValueError as exc:
        raise InputError("Enter a valid YouTube URL.") from exc


class InputError(ValueError):
    pass


class YouTubeError(RuntimeError):
    """An upstream request failed. Messages never include API keys."""


def video_id(value):
    value = (value or "").strip()
    if VIDEO_ID.fullmatch(value):
        return value
    parsed = parse_url(value)
    host = (parsed.hostname or "").lower()
    parts = parsed.path.strip("/").split("/")
    candidate = ""
    if parsed.scheme not in {"http", "https"}:
        raise InputError("Enter a valid YouTube video URL or video ID.")
    if host == "youtu.be" and len(parts) == 1:
        candidate = parts[0]
    elif host in YOUTUBE_HOSTS:
        if parts == ["watch"]:
            candidate = parse_qs(parsed.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}:
            candidate = parts[1]
    if not VIDEO_ID.fullmatch(candidate):
        raise InputError("Enter a valid YouTube video URL or video ID.")
    return candidate


def channel_reference(value):
    value = (value or "").strip()
    if CHANNEL_ID.fullmatch(value):
        return {"id": value}
    if value.startswith("@") and re.fullmatch(r"@[\w.-]{1,100}", value):
        return {"forHandle": value}
    parsed = parse_url(value)
    if parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in YOUTUBE_HOSTS:
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "channel" and CHANNEL_ID.fullmatch(parts[1]):
            return {"id": parts[1]}
        if len(parts) == 1 and re.fullmatch(r"@[\w.-]{1,100}", parts[0]):
            return {"forHandle": parts[0]}
    raise InputError("Enter a YouTube channel ID, @handle, or channel URL.")


class YouTubeAPI:
    def __init__(self, api_key=None, session=None):
        if api_key is None:
            load_dotenv()
        self.api_key = api_key if api_key is not None else os.getenv("YOUTUBE_API_KEY")
        self.session = session or requests.Session()

    def _get(self, resource, **params):
        if not self.api_key:
            raise YouTubeError("Set YOUTUBE_API_KEY in .env to retrieve YouTube data.")
        try:
            response = self.session.get(
                "https://www.googleapis.com/youtube/v3/" + resource,
                params={**params, "key": self.api_key}, timeout=20,
            )
            if response.status_code == 403:
                raise YouTubeError("YouTube denied the request. Check API access and quota.")
            if not response.ok:
                raise YouTubeError("YouTube returned an unsuccessful response.")
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            raise YouTubeError("Could not reach or decode the YouTube API response.") from exc

    def get_youtube_videos(self, publication_ids):
        return self._get("videos", part="snippet,statistics", id=publication_ids)

    def video(self, ident):
        items = self.get_youtube_videos(ident).get("items", [])
        if not items:
            raise InputError("Video was not found or is not publicly accessible.")
        item = items[0]
        snippet = item.get("snippet", {})
        return {
            "id": item["id"], "title": snippet.get("title", ""),
            "description": snippet.get("description", ""),
            "channel_id": snippet.get("channelId", ""),
            "channel_title": snippet.get("channelTitle", ""),
            "published_at": snippet.get("publishedAt", ""),
            "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url", ""),
            "statistics": item.get("statistics", {}),
        }

    def channel(self, reference):
        items = self._get("channels", part="snippet,contentDetails", **channel_reference(reference)).get("items", [])
        if not items:
            raise InputError("Channel was not found or is not publicly accessible.")
        item = items[0]
        return {
            "id": item["id"], "title": item["snippet"]["title"],
            "uploads": item["contentDetails"]["relatedPlaylists"]["uploads"],
        }

    def recent_uploads(self, playlist_id):
        items = self._get("playlistItems", part="contentDetails", playlistId=playlist_id, maxResults=50).get("items", [])
        return [item["contentDetails"]["videoId"] for item in items if item.get("contentDetails", {}).get("videoId")]
