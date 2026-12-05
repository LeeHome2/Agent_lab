"""Optional desktop OAuth and private resumable upload for replay MP4s."""

import json
import re
from pathlib import Path

from app.tekken_capture import ReplayError, require_owned, save_json

SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def authorize(client_config: Path, token_file: Path) -> None:
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        raise ReplayError("Install the Tekken Worker OAuth dependencies.") from None
    if token_file.exists():
        raise ReplayError("A local token file already exists. Move it aside before authorizing a different channel.")
    try:
        with client_config.open(encoding="utf-8") as stream:
            config = json.load(stream)
        if not isinstance(config, dict) or "installed" not in config:
            raise ValueError("Desktop OAuth client required")
        flow = InstalledAppFlow.from_client_config(config, [SCOPE], autogenerate_code_verifier=True)
        credentials = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=180)
        save_json(token_file, json.loads(credentials.to_json()))
    except ReplayError:
        raise
    except Exception:
        raise ReplayError("YouTube authorization did not complete. Check the desktop OAuth client and channel access.") from None


class PrivateYouTube:
    def __init__(self, token_file: Path):
        try:
            import httplib2
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_httplib2 import AuthorizedHttp
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload
        except ImportError:
            raise ReplayError("Install the optional YouTube Worker dependencies.") from None
        try:
            credentials = Credentials.from_authorized_user_file(str(token_file), scopes=[SCOPE])
            if not credentials.valid:
                credentials.refresh(Request())
            self.media_file = MediaFileUpload
            self.service = build(
                "youtube", "v3", http=AuthorizedHttp(credentials, http=httplib2.Http(timeout=20)),
                cache_discovery=False, static_discovery=True,
            )
        except Exception:
            raise ReplayError("The local YouTube token is missing, expired or invalid. Authorize the intended channel.") from None

    def __call__(self, file: Path, title: str, still_owned) -> str:
        require_owned(still_owned)
        title = title.strip().replace("<", "").replace(">", "").strip()
        if not title or len(title) > 100 or file.suffix.lower() != ".mp4":
            raise ReplayError("YouTube requires an MP4 and a nonempty title of at most 100 characters.")
        try:
            request = self.service.videos().insert(
                part="id,snippet,status",
                notifySubscribers=False,
                body={
                    "snippet": {"title": title, "categoryId": "20"},
                    "status": {"privacyStatus": "private"},
                },
                media_body=self.media_file(str(file), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
            )
            result = None
            while result is None:
                require_owned(still_owned)
                _, result = request.next_chunk(num_retries=0)
            video_id = result.get("id")
            if (not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id)
                    or result.get("status", {}).get("privacyStatus") != "private"):
                raise ValueError("Unexpected YouTube upload receipt")
            return video_id
        except ReplayError:
            raise
        except Exception:
            raise ReplayError("YouTube did not confirm a private upload. Check YouTube Studio before retrying.") from None
