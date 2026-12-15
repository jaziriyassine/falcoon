
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import requests

# ==========================================
# FALCON TV FIREBASE EXTRACTOR
# ==========================================

DEFAULT_FIREBASE_URL = (
    "https://falcontvapps-default-rtdb.firebaseio.com"
)

FIREBASE_URL = (
    os.getenv("FIREBASE_URL", "").strip()
    or DEFAULT_FIREBASE_URL
).rstrip("/")

FIREBASE_AUTH = os.getenv("FIREBASE_AUTH", "").strip()

TIMEOUT = 60

session = requests.Session()

session.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json"
})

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
    ".png", ".jpg", ".jpeg", ".webp",
    ".gif", ".svg", ".ico"
)

MEDIA_EXTENSIONS = (
    ".m3u8", ".mpd", ".ts", ".mp4"
)


def normalize(value):
    return re.sub(
        r"[^a-z0-9_]",
        "",
        str(value).lower()
    )


def get_field(data, fields):
    if not isinstance(data, dict):
        return None

    for key, value in data.items():
        if normalize(key) in fields:
            if isinstance(value, (str, int, float)):
                value = str(value).strip()
                if value:
                    return value

    return None


def is_stream_url(value, field_name):
    if not isinstance(value, str):
        return False

    value = value.strip()

    if not value.startswith(("http://", "https://")):
        return False

    parsed = urlparse(value)

    if not parsed.netloc:
        return False

    path = parsed.path.lower()

    if path.endswith(IMAGE_EXTENSIONS):
        return False

    field = normalize(field_name)

    if field in STREAM_FIELDS:
        return True

    if path.endswith(MEDIA_EXTENSIONS):
        return True

    return False


def get_stream(data):
    if not isinstance(data, dict):
        return None

    # Explicit stream fields
    for key, value in data.items():
        if normalize(key) in STREAM_FIELDS:
            if is_stream_url(value, key):
                return value.strip()

    # Generic URL fields
    for key, value in data.items():
        if normalize(key) in GENERIC_URL_FIELDS:
            if is_stream_url(value, key):
                return value.strip()

    return None


def fetch_firebase():

    url = f"{FIREBASE_URL}/.json"

    params = {}

    if FIREBASE_AUTH:
        params["auth"] = FIREBASE_AUTH

    print("Connecting to Firebase:")
    print(url)

    response = session.get(
        url,
        params=params,
        timeout=TIMEOUT
    )

    if response.status_code in (401, 403):
        raise RuntimeError(
            f"Firebase access denied: HTTP {response.status_code}. "
            "Authorized access is required."
        )

    response.raise_for_status()

    data = response.json()

    if data is None:
        raise RuntimeError(
            "Firebase database is empty or unavailable."
        )

    print("[OK] Firebase data received.")

    return data


def extract_channels(data):

    channels = []
    visited = set()

    def walk(node, path="", inherited_category=""):

        if isinstance(node, dict):

            category = (
                get_field(node, CATEGORY_FIELDS)
                or inherited_category
            )

            name = get_field(node, NAME_FIELDS)

            stream = get_stream(node)

            if stream and stream not in visited:

                visited.add(stream)

                channel = {
                    "name": name or "Unknown Channel",
                    "category": category or "Uncategorized",
                    "url": stream,
                    "firebase_path": path
                }

                channels.append(channel)

                print(
                    f"[CHANNEL] {channel['name']} "
                    f"| {channel['category']}"
                )

            for key, value in node.items():

                child_path = (
                    f"{path}/{key}" if path else str(key)
                )

                walk(
                    value,
                    child_path,
                    category
                )

        elif isinstance(node, list):

            for index, value in enumerate(node):

                child_path = f"{path}/{index}"

                walk(
                    value,
                    child_path,
                    inherited_category
                )

    walk(data)

    return channels


def save_files(data, channels):

    with open(
        "firebase_raw.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2
        )

    with open(
        "channels.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            channels,
            file,
            ensure_ascii=False,
            indent=2
        )

    with open(
        "channels.m3u",
        "w",
        encoding="utf-8"
    ) as file:

        file.write("#EXTM3U\n")

        for channel in channels:

            name = channel["name"].replace(
                "\n", " "
            ).replace("\r", " ")

            category = channel["category"].replace(
                "\n", " "
            ).replace("\r", " ")

            file.write(
                f'#EXTINF:-1 group-title="{category}",{name}\n'
            )

            file.write(channel["url"] + "\n")

    print("[OK] channels.json saved")
    print("[OK] channels.m3u saved")
    print("[OK] firebase_raw.json saved")


def main():

    try:

        data = fetch_firebase()

        print("[2] Extracting channels...")

        channels = extract_channels(data)

        print("[3] Saving files...")

        save_files(data, channels)

        print("\n========== SUMMARY ==========")
        print("Total channels:", len(channels))
        print("JSON: channels.json")
        print("M3U: channels.m3u")
        print("RAW: firebase_raw.json")
        print("=============================")

        if not channels:
            print(
                "WARNING: No recognizable stream URLs found. "
                "Inspect firebase_raw.json to understand "
                "the actual Firebase structure."
            )

    except requests.RequestException as error:

        print("[NETWORK ERROR]", error)
        sys.exit(1)

    except Exception as error:

        print("[ERROR]", error)
        sys.exit(1)


if __name__ == "__main__":
    main()
