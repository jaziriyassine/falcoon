
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

import requests

# ==========================================
# FALCON TV CATALOGUE EXPORTER
# ==========================================

BASE_URL = os.getenv(
    "FALCON_API_BASE",
    "https://delivery.fallakatv.eu.org/a/core/api/2"
).strip()

TIMEOUT = 25
DELAY_SECONDS = 0.25

OUTPUT_JSON = "channels.json"
OUTPUT_M3U = "channels.m3u"
OUTPUT_CATEGORIES = "categories.json"

session = requests.Session()

session.headers.update({
    "User-Agent": "Falcon-Catalogue-Exporter/1.0",
    "Accept": "application/json"
})

NAME_KEYS = {
    "name", "title", "channelname", "channel_name",
    "tvname", "tv_name", "label"
}

ID_KEYS = {
    "id", "categoryid", "category_id", "catid"
}

CATEGORY_NAME_KEYS = {
    "name", "title", "categoryname", "category_name"
}

LOGO_KEYS = {
    "logo", "image", "icon", "thumbnail", "poster"
}

STREAM_KEYS = {
    "streamurl", "stream_url",
    "playurl", "play_url",
    "url", "link", "m3u8", "mpd", "stream"
}

DRM_KEYS = {
    "drm", "drmtype", "drm_type",
    "drmdata", "drm_data", "licenseurl"
}


def norm(value):
    return re.sub(
        r"[^a-z0-9]",
        "",
        str(value).lower()
    )



def request_json(params):
    print(f"[DEBUG] Request URL: {BASE_URL}")
    print(f"[DEBUG] Parameters: {params}")

    try:
        response = session.get(
            BASE_URL,
            params=params,
            timeout=TIMEOUT
        )

        print(f"[DEBUG] HTTP Status: {response.status_code}")
        print(f"[DEBUG] Content-Type: {response.headers.get('Content-Type')}")
        print(f"[DEBUG] Final URL: {response.url}")

        response.raise_for_status()

        try:
            return response.json()

        except ValueError:
            print("\n[ERROR] Server did not return valid JSON.")
            print("[DEBUG] Response body (first 1500 characters):")
            print(response.text[:1500])
            raise RuntimeError(
                "API response is not valid JSON. "
                "Check the response details above."
            )

    except requests.RequestException as exc:
        print(f"[NETWORK ERROR] {exc}")
        raise

def find_list(payload, preferred_keys):

    if isinstance(payload, list):
        return payload

    if isinstance(payload, dict):

        normalized = {
            norm(key): value
            for key, value in payload.items()
        }

        for key in preferred_keys:

            value = normalized.get(norm(key))

            if isinstance(value, list):
                return value

        for value in payload.values():

            result = find_list(
                value,
                preferred_keys
            )

            if result is not None:
                return result

    return None


def get_value(record, accepted):

    if not isinstance(record, dict):
        return None

    for key, value in record.items():

        if norm(key) in accepted:

            if isinstance(value, (str, int, float)):

                value = str(value).strip()

                if value:
                    return value

    return None


def has_drm(record):

    if not isinstance(record, dict):
        return False

    for key, value in record.items():

        if norm(key) in DRM_KEYS:

            if value not in (
                None, "", False, 0, "0",
                "none", "None"
            ):
                return True

    return False


def direct_stream(record):

    if not isinstance(record, dict):
        return None

    if has_drm(record):
        return None

    for key, value in record.items():

        if norm(key) in STREAM_KEYS:

            if isinstance(value, str):

                value = value.strip()
                parsed = urlparse(value)

                if (
                    parsed.scheme in ("http", "https")
                    and parsed.netloc
                ):

                    path = parsed.path.lower()

                    if path.endswith((
                        ".m3u8",
                        ".mpd",
                        ".ts",
                        ".mp4"
                    )):
                        return value

    return None


def fetch_categories():

    print("[1/3] Requesting categories...")

    payload = request_json({
        "method": "category",
        "event": "view"
    })

    items = find_list(
        payload,
        ("categories", "data", "result", "items")
    )

    if items is None:
        raise RuntimeError(
            "Could not identify categories in API response."
        )

    categories = []

    for item in items:

        if not isinstance(item, dict):
            continue

        category_id = get_value(
            item,
            ID_KEYS
        )

        name = get_value(
            item,
            CATEGORY_NAME_KEYS
        )

        if category_id is None:
            continue

        categories.append({
            "id": category_id,
            "name": name or f"Category {category_id}"
        })

    return categories


def fetch_channels(category):

    payload = request_json({
        "method": "channels",
        "categoryid": category["id"]
    })

    items = find_list(
        payload,
        ("channels", "data", "result", "items")
    )

    if items is None:

        print(
            f"[WARN] No channel list found: "
            f"{category['name']}"
        )

        return []

    output = []

    for item in items:

        if not isinstance(item, dict):
            continue

        name = get_value(
            item,
            NAME_KEYS
        )

        logo = get_value(
            item,
            LOGO_KEYS
        )

        stream = direct_stream(item)

        output.append({
            "name": name or "Unnamed channel",
            "category": category["name"],
            "category_id": category["id"],
            "logo": logo,
            "stream_url": stream,
            "stream_available": bool(stream),
            "stream_protected_or_unrecognized": (
                stream is None and has_drm(item)
            )
        })

    return output


def write_outputs(categories, channels):

    with open(
        OUTPUT_CATEGORIES,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            categories,
            file,
            ensure_ascii=False,
            indent=2
        )

    with open(
        OUTPUT_JSON,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            channels,
            file,
            ensure_ascii=False,
            indent=2
        )

    lines = ["#EXTM3U"]

    for channel in channels:

        url = channel.get("stream_url")

        if not url:
            continue

        name = (
            channel["name"]
            .replace("\r", " ")
            .replace("\n", " ")
            .strip()
        )

        group = (
            channel["category"]
            .replace('"', "'")
            .replace("\r", " ")
            .replace("\n", " ")
            .strip()
        )

        lines.append(
            f'#EXTINF:-1 group-title="{group}",{name}'
        )

        lines.append(url)

    with open(
        OUTPUT_M3U,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "\n".join(lines) + "\n"
        )


def main():

    try:

        if not BASE_URL.startswith((
            "https://",
            "http://"
        )):
            raise RuntimeError(
                "FALCON_API_BASE must be an HTTP(S) URL."
            )

        categories = fetch_categories()

        print(
            f"[OK] Categories found: {len(categories)}"
        )

        channels = []

        for index, category in enumerate(
            categories,
            start=1
        ):

            print(
                f"[2/3] ({index}/{len(categories)}) "
                f"Fetching: {category['name']}"
            )

            try:

                channels.extend(
                    fetch_channels(category)
                )

            except requests.HTTPError as error:

                print(
                    f"[WARN] Category request failed: {error}"
                )

            time.sleep(DELAY_SECONDS)

        # Remove duplicate records
        unique = []
        seen = set()

        for channel in channels:

            key = (
                channel["category_id"],
                channel["name"].casefold(),
                channel.get("stream_url") or ""
            )

            if key not in seen:

                seen.add(key)
                unique.append(channel)

        write_outputs(
            categories,
            unique
        )

        stream_count = sum(
            bool(channel["stream_url"])
            for channel in unique
        )

        print("\n========== SUMMARY ==========")

        print("Categories:", len(categories))
        print("Channel records:", len(unique))
        print("Direct media URLs:", stream_count)

        print("Created:", OUTPUT_CATEGORIES)
        print("Created:", OUTPUT_JSON)
        print("Created:", OUTPUT_M3U)

        print("=============================")

        if not stream_count:

            print(
                "No direct non-DRM media URLs were returned. "
                "Channel metadata may still be available."
            )

        return 0

    except requests.RequestException as error:

        print("[NETWORK ERROR]", error)
        return 1

    except Exception as error:

        print("[ERROR]", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
