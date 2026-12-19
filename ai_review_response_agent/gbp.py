"""Optional Google Business Profile review-reply integration.

Uses the Reviews API with a local OAuth desktop client. Publishing is a
separate, audited action and should only follow an explicit human approval.
OAuth tokens and client secrets belong in local configuration, not source code.
"""
import os
import re
from pathlib import Path
from urllib.parse import quote

from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from errors import friendly_error

SCOPE = "https://www.googleapis.com/auth/business.manage"
API_ROOT = "https://businessprofilereviews.googleapis.com/v1alpha"


def _token_path():
    return Path(os.getenv("GBP_TOKEN_FILE", ".gbp_token.json"))


def get_credentials(interactive=False):
    """Load/refresh a saved OAuth token or start the local consent flow."""
    token_path = _token_path()
    credentials = None
    if token_path.is_file():
        credentials = Credentials.from_authorized_user_file(str(token_path), [SCOPE])

    if credentials and credentials.expired and credentials.refresh_token:
        # Refresh the saved consent when possible so the user need not repeat
        # the browser sign-in for every publishing session.
        credentials.refresh(Request())
        token_path.write_text(credentials.to_json(), encoding="utf-8")
    if credentials and credentials.valid:
        return credentials
    if not interactive:
        raise RuntimeError("Connect a Google Business Profile account before publishing.")

    client_file = os.getenv("GBP_OAUTH_CLIENT_SECRETS_FILE", "credentials.json")
    if not Path(client_file).is_file():
        raise RuntimeError(
            "Set GBP_OAUTH_CLIENT_SECRETS_FILE to your Google OAuth desktop client JSON file."
        )
    flow = InstalledAppFlow.from_client_secrets_file(client_file, scopes=[SCOPE])
    credentials = flow.run_local_server(port=0, open_browser=True, prompt="consent")
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    return credentials


def _review_resource(location_id, review_id):
    """Normalize GBP resource IDs and ensure a full review path matches its store."""
    location = str(location_id or "").strip().strip("/")
    if location.startswith("accounts/"):
        match = re.fullmatch(r"accounts/[^/]+/(locations/[^/]+)", location)
        if not match:
            raise ValueError("GBP Location ID must be locations/{locationId}.")
        location = match.group(1)
    if not re.fullmatch(r"locations/[^/]+", location):
        raise ValueError("GBP Location ID must be locations/{locationId}.")

    review = str(review_id or "").strip().strip("/")
    if review.startswith("locations/"):
        match = re.fullmatch(r"locations/([^/]+)/reviews/([^/]+)", review)
        if not match or f"locations/{match.group(1)}" != location:
            raise ValueError("Review ID must belong to the selected GBP location.")
        review = match.group(2)
    if not review or "/" in review:
        raise ValueError("Review ID must be the GBP review ID from the Reviews API.")
    return f"{location}/reviews/{review}"


def publish_reply(location_id, review_id, comment, credentials):
    """Publish an approved reply and return Google's current moderation state.

    Read the review first to avoid replacing a different owner reply. After
    sending, read it again because Google's acceptance does not mean moderation
    has already made the response public.
    """
    resource = _review_resource(location_id, review_id)
    url = f"{API_ROOT}/{quote(resource, safe='/')}"
    session = AuthorizedSession(credentials)
    existing_response = session.get(url, timeout=30)
    existing_response.raise_for_status()
    existing_review = existing_response.json()
    existing_reply = existing_review.get("reviewReply") or {}
    if existing_reply.get("comment") and existing_reply.get("comment") != comment:
        raise ValueError(
            "This review already has a different owner reply. It was left untouched to avoid overwriting it."
        )
    if existing_reply.get("comment") == comment:
        reply = existing_reply
    else:
        response = session.patch(f"{url}/reply", json={"comment": comment}, timeout=30)
        response.raise_for_status()
        reply = response.json()

    # Google moderation is asynchronous. Read the review back and report its
    # current state instead of assuming an accepted request is already public.
    try:
        review_response = session.get(url, timeout=30)
        review_response.raise_for_status()
        review = review_response.json()
        reply_state = (review.get("reviewReply") or {}).get("reviewReplyState", "PENDING")
        verification_error = ""
    except Exception as ex:
        reply_state = "PENDING"
        verification_error = ("Google accepted the reply, but its moderation status could not be checked. "
                              + friendly_error(ex, "Google Business Profile"))
    state = {"APPROVED": "published", "PENDING": "pending", "REJECTED": "failed"}.get(
        reply_state, "pending"
    )
    return {
        "status": state,
        "published_at": reply.get("updateTime", "") if state == "published" else "",
        "moderation_state": reply_state,
        "error": verification_error,
    }
