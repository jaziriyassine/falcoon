#!/usr/bin/env python3
"""Read accessible Firebase Realtime Database data and export channel records."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

FIREBASE_URL = os.getenv(
    "FIREBASE_URL",
    "https://falcontvapps-default-rtdb.firebaseio.com"
).rstrip("/")
FIREBASE_AUTH = os.getenv("FIREBASE_AUTH", "").strip()

OUTPUT_JSON = Path("channels.json")
OUTPUT_M3U = Path("channels.m3u")
RAW_JSON = Path("firebase_raw.json")
TIMEOUT = 60

NAME_FIELDS = {
    "name", "title", "channel_name", "channelname",
    "tv_name", "channel", "label", "arabic_name"
}
CATEGORY_FIELDS = {
    "category", "category_name", "categoryname",
    "group", "group_name", "groupname"
}
STREAM_FIELDS = {
    "stream_url", "streamurl", "play_url", "playurl",
    "stream_link", "playback_url", "live_url",
    "m3u8", "mpd", "file", "source", "stream"
}
GENERIC_URL_FIELDS = {"url", "link"}
IMAGE_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico"
)
MEDIA_EXTENSIONS = (".m3u8", ".mpd", ".ts", ".mp4")


def norm(value):
    return re.sub(r"[^a-z0-9_]", "", str(value).lower())


def get_field(record, names):
    if not isinstance(record, dict):
        return None
    for key, value in record.items():
        if norm(key) in names and isinstance(value, (str, int, float)):
            value = str(value).strip()
            if value:
                return value
    return None


def looks_like_stream(value, field_name):
    if not isinstance(value, str):
        return False
    value = value.strip()
    if not value.startswith(("https://", "http://")):
        return False

    parsed = urlparse(value)
    if not parsed.netloc:
        return False

    path = parsed.path.lower()
    if path.endswith(IMAGE_EXTENSIONS):
        return False

    field = norm(field_name)
    if field in STREAM_FIELDS:
        return True

    # Generic URL/link fields are accepted only when the URL itself
    # has a recognizable media extension.
    return path.endswith(MEDIA_EXTENSIONS)


def find_stream(record):
    if not isinstance(record, dict):
        return None

    # Prefer explicit stream-related fields.
    for key, value in record.items():
        if norm(key) in STREAM_FIELDS and looks_like_stream(value, key):
            return value.strip()

    # Generic URL/link fields require a recognizable media extension.
    for key, value in record.items():
        if norm(key) in GENERIC_URL_FIELDS and looks_like_stream(value, key):
            return value.strip()

    return None


def fetch_firebase():
    url = f"{FIREBASE_URL}/.json"
    params = {"auth": FIREBASE_AUTH} if FIREBASE_AUTH else {}

    print(f"Connecting to Firebase: {FIREBASE_URL}")
    response = requests.get(
        url,
        params=params,
        headers={
            "User-Agent": "Falcon-Firebase-Extractor/1.0",
            "Accept": "application/json",
        },
        timeout=TIMEOUT,
    )

    if response.status_code in (401, 403):
        raise RuntimeError(
            f"Firebase returned HTTP {response.status_code}. "
            "The database may require authorized access. "
            "Use a valid credential only if you are authorized."
        )

    response.raise_for_status()

    try:
        return response.json()
    except requests.exceptions.JSONDecodeError as exc:
        raise RuntimeError("Firebase response was not valid JSON.") from exc


def extract_channels(data):
    found = []
    seen = set()

    def walk(node, path="", inherited_category=""):
        if isinstance(node, dict):
            category = get_field(node, CATEGORY_FIELDS) or inherited_category
            name = get_field(node, NAME_FIELDS)
            stream = find_stream(node)

            if stream and stream not in seen:
                seen.add(stream)
                found.append({
                    "name": name or "Unknown Channel",
                    "category": category or "Uncategorized",
                    "url": stream,
                    "firebase_path": path,
                })

            for key, child in node.items():
                child_path = f"{path}/{key}" if path else str(key)
                walk(child, child_path, category)

        elif isinstance(node, list):
            for index, child in enumerate(node):
                child_path = f"{path}/{index}" if path else str(index)
                walk(child, child_path, inherited_category)

    walk(data)
    return found


def safe_m3u_text(value):
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def write_outputs(raw_data, channels):
    RAW_JSON.write_text(
        json.dumps(raw_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    OUTPUT_JSON.write_text(
        json.dumps(channels, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = ["#EXTM3U"]
    for channel in channels:
        name = safe_m3u_text(channel["name"])
        category = safe_m3u_text(channel["category"])
        url = channel["url"]
        lines.append(f'#EXTINF:-1 group-title="{category}",{name}')
        lines.append(url)

    OUTPUT_M3U.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    try:
        data = fetch_firebase()
        channels = extract_channels(data)
        write_outputs(data, channels)

        print("\nExtraction finished.")
        print(f"Channels found: {len(channels)}")
        print(f"Created: {OUTPUT_JSON}")
        print(f"Created: {OUTPUT_M3U}")
        print(f"Created: {RAW_JSON}")
        if not channels:
            print(
                "No recognizable stream URLs were found. "
                "Inspect firebase_raw.json and adapt the field mapping "
                "to the actual database structure."
            )
        return 0

    except requests.RequestException as exc:
        print(f"NETWORK ERROR: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
