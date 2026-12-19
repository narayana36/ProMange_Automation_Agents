from urllib.parse import urlparse, parse_qs, unquote


def extract_business_name(url):

    try:

        if "query=" in url:

            parsed = urlparse(url)

            params = parse_qs(parsed.query)

            query = params.get("query", [""])[0]

            business = unquote(query)

            business = business.replace("+", " ")

            return business

        if "/place/" in url:

            business = url.split("/place/")[1]

            business = business.split("?")[0]

            business = business.replace("+", " ")

            return business

        return "Business Not Found"

    except Exception:
        return "Business Not Found"


from urllib.parse import urlparse, parse_qs


def resolve_gbp_url(url):
    """
    Extract a Google Place ID or business search query
    from a supported Google Maps URL.
    """

    if not isinstance(url, str) or not url.strip():
        return {"type": "invalid", "value": None, "error": "Missing URL"}

    parsed = urlparse(url.strip())
    hostname = (parsed.hostname or "").lower()

    allowed_hosts = {"google.com", "www.google.com", "maps.google.com"}

    if parsed.scheme != "https" or hostname not in allowed_hosts:
        return {"type": "invalid", "value": None, "error": "Unsupported URL"}

    params = parse_qs(parsed.query)
    path = parsed.path

    # Case 1: URL containing a Place ID
    if path.rstrip("/") == "/maps/search":

        place_ids = params.get("query_place_id", [])

        if place_ids and "query" in params:
            return {"type": "place_id", "value": place_ids[0], "error": ""}

        queries = params.get("query", [])

        if queries and queries[0].strip():
            return {"type": "search", "value": queries[0].strip(), "error": ""}

    # Case 2: Named Google Maps place URL
    if "/maps/place/" in path:

        place_name = path.split("/maps/place/", 1)[1]
        place_name = place_name.split("/")[0]

        if place_name:
            return {
                "type": "search",
                "value": place_name.replace("+", " "),
                "error": "",
            }

    return {
        "type": "unsupported",
        "value": None,
        "error": "Could not resolve Google Maps URL",
    }
