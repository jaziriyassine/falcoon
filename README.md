# Falcon Firebase Extractor

GitHub Actions workflow to read an **authorized** Firebase Realtime Database
and export recognizable channel records to JSON and M3U.

## Files

- `falcon_firebase_extractor.py` — extraction script
- `requirements.txt` — Python dependency
- `.github/workflows/extractor.yml` — manual GitHub Actions workflow

## Setup

1. Create a GitHub repository (Public or Private).
2. Upload all files while preserving the `.github/workflows` folder.
3. Open **Actions** and enable workflows if GitHub prompts you.
4. Open **Falcon Firebase Extractor** and click **Run workflow**.
5. Open the completed run and download the `Falcon-TV-Channels` artifact.

## Firebase access

The default database URL is:
`https://falcontvapps-default-rtdb.firebaseio.com`

If you own or are authorized to read the database and it requires a Firebase
Realtime Database REST authentication token, add a repository secret named
`FIREBASE_AUTH`. Do not commit tokens, passwords, service-account keys, or
other credentials to the repository.

Optionally, set a repository variable named `FIREBASE_URL` to a different
Realtime Database URL. If unset, the default URL above is used.

A 401/403 response means the database denied access. This workflow does not
bypass Firebase security rules.

## Output

The artifact contains:

- `channels.json` — extracted records (name, category, URL, Firebase path)
- `channels.m3u` — playlist using the recognized stream URLs
- `firebase_raw.json` — raw database response for troubleshooting

The raw database file may contain private data. Keep the repository and
downloaded artifact private and handle the file securely.

Artifacts are retained for 7 days. The workflow runs only when manually started.
