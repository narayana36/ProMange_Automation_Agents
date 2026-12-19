"""Convert technical exceptions into concise, user-facing guidance."""
import json


def _details(exc):
    """Collect provider error clues for matching without showing raw payloads."""
    parts = [type(exc).__name__, str(exc)]
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None) or getattr(exc, "status_code", None)
    if status:
        parts.append(str(status))
    if response is not None:
        try:
            payload = response.json()
            parts.append(json.dumps(payload, ensure_ascii=False)[:2000])
        except Exception:
            parts.append(str(getattr(response, "text", ""))[:2000])
    code = getattr(exc, "code", None)
    if code:
        parts.append(str(code))
    return " ".join(parts).lower(), status


def friendly_error(exc, service="Agent"):
    """Return actionable, non-sensitive guidance for a caught exception."""
    details, status = _details(exc)
    service_name = str(service or "Agent")
    gbp = "business profile" in service_name.lower() or service_name.lower() == "gbp"
    ai = "gemini" in service_name.lower() or "embedding" in service_name.lower()

    # Check quotas before generic permission or server errors: providers often
    # wrap a rate-limit response in a larger error payload.
    if any(term in details for term in ("429", "rate limit", "rate_limit", "resource_exhausted",
                                        "quota exceeded", "quota_exceeded", "too many requests")):
        if gbp:
            return ("Google Business Profile API rate limit or quota reached. Wait a minute before retrying "
                    "and check your Google Cloud API quota and usage limits.")
        if ai:
            return ("Gemini API rate limit or quota reached. Wait before retrying, "
                    "or check the Gemini API quota and billing for your project.")
        return "The service temporarily limited requests. Wait briefly, then try again."

    if any(term in details for term in ("invalid_grant", "access_denied", "oauth", "redirect_uri_mismatch")):
        return ("Google sign-in could not be completed. Check the OAuth desktop-client file, finish the "
                "consent step, and confirm the signed-in account can manage this Business Profile.")

    if status in (401, 403) or any(term in details for term in (
            "permission_denied", "insufficientpermission", "api has not been used", "service_disabled",
            "invalid api key", "api_key_invalid", "unauthenticated")):
        if gbp:
            return ("Google denied access. Confirm the OAuth account manages this verified location, "
                    "the Business Profile Reviews API is enabled, and the Cloud project is approved for access.")
        if ai:
            return "Gemini denied access. Check that GEMINI_API_KEY is valid and that the selected model is enabled for its project."
        return "Access was denied. Check the account permissions and service configuration, then try again."

    if status == 404 or any(term in details for term in ("not_found", "not found", "does not exist")):
        if gbp:
            return ("Google could not find this review. Check that the GBP location and review IDs are exact, "
                    "and that the location is verified and managed by the signed-in account.")
        return "The requested item could not be found. Check the input values and try again."

    if status == 400:
        if gbp:
            return "Google rejected this reply request. Check the review/location IDs and make sure the reply text is valid."
        return "The service could not use this request. Check the input values and try again."

    if any(term in details for term in ("timeout", "timed out", "connectionerror", "connection reset",
                                        "temporarily unavailable", "network is unreachable")):
        return "The network request timed out or could not connect. Check your internet connection and retry in a moment."

    if status and status >= 500:
        if gbp:
            return "Google Business Profile is temporarily unavailable. Wait a few minutes, verify the reply status in Google, then retry if needed."
        if ai:
            return "Gemini is temporarily unavailable. Wait a few minutes and retry this row."
        return "The service is temporarily unavailable. Wait a few minutes and try again."

    if "upload" in service_name.lower() and any(term in details for term in (
            "parsererror", "decode", "excel", "zipfile", "unsupported format", "file is not a zip")):
        return "The uploaded file could not be read. Please use a valid Excel (.xlsx) workbook with the required columns."

    # These are validation messages created by this app, not raw provider errors.
    safe_prefixes = (
        "missing columns:", "missing required cell value", "star rating must be",
        "set gemini_api_key", "gbp location id must be", "review id must be",
        "this review already has a different owner reply", "customer contact details cannot be",
        "unsupported operational claims or promises cannot be approved", "empty reply cannot be approved",
        "approver name required", "publisher name required", "only approved replies may be published",
        "this record has no generated reply", "this reply is already marked published",
        "this flagged reply requires an explicit human review override",
        "invalid publishing status", "unknown row", "unsupported action", "invalid approval",
    )
    message = str(exc).strip()
    if message.lower().startswith(safe_prefixes):
        return message

    if gbp:
        return ("Google Business Profile could not publish this reply. Check the review ID, location access, "
                "OAuth setup, and API availability. If the request may have reached Google, verify the reply in GBP before retrying.")
    if ai:
        return "AI reply generation failed after retries. Check your API key, model access, and connection, then retry this row."
    return "This item could not be processed. Check the input values and try again; technical details were hidden for safety."
