import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GOOGLE_API_KEY")


def search_place(business_name):

    if not API_KEY:
        raise ValueError("GOOGLE_API_KEY is missing")

    url = "https://places.googleapis.com/v1/places:searchText"

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": "places.id,places.displayName",
    }

    payload = {"textQuery": business_name}

    response = requests.post(url, headers=headers, json=payload, timeout=20)

    print("HTTP Status:", response.status_code)

    if response.status_code == 429:
        raise requests.exceptions.HTTPError(
            "Google Places API quota exceeded", response=response
        )

    response.raise_for_status()

    data = response.json()

    places = data.get("places", [])

    if not places:
        return None

    return places[0]["id"]


def get_place_details(place_id):

    if not API_KEY:
        raise ValueError("Google API key is missing")

    url = f"https://places.googleapis.com/v1/places/{place_id}"

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": (
            "id,"
            "displayName,"
            "primaryTypeDisplayName,"
            "formattedAddress,"
            "nationalPhoneNumber,"
            "websiteUri,"
            "rating,"
            "userRatingCount,"
            "regularOpeningHours,"
            "editorialSummary,"
            "accessibilityOptions,allowsDogs,curbsidePickup,delivery,dineIn,"
            "goodForChildren,goodForGroups,goodForWatchingSports,liveMusic,"
            "menuForChildren,outdoorSeating,parkingOptions,paymentOptions,"
            "reservable,restroom,servesBeer,servesBreakfast,servesBrunch,"
            "servesCocktails,servesCoffee,servesDessert,servesDinner,"
            "servesLunch,servesVegetarianFood,takeout"
        ),
    }

    response = requests.get(url, headers=headers, timeout=30)

    print("Details HTTP Status:", response.status_code)

    if not response.ok:
        print("API Error:", response.text)
        response.raise_for_status()

    return response.json()


def extract_business_details(business_name):
    """
    Search for a business and retrieve real Google Places data.
    """

    place_id = search_place(business_name)

    if not place_id:
        return None

    details = get_place_details(place_id)

    if not details:
        return None

    hours = details.get("regularOpeningHours", {})
    opening_hours = hours.get("weekdayDescriptions", [])

    return {
        "Place ID": details.get("id", place_id),
        "Business Name": details.get("displayName", {}).get("text", ""),
        "Business Category": details.get("primaryTypeDisplayName", {}).get("text", ""),
        "Address": details.get("formattedAddress", ""),
        "Phone": details.get("nationalPhoneNumber", ""),
        "Website": details.get("websiteUri", ""),
        "Rating": details.get("rating"),
        "Total Reviews": details.get("userRatingCount"),
        "Business Hours": " | ".join(opening_hours),
        "Description": (details.get("editorialSummary") or {}).get("text", ""),
        "Additional Attributes": _format_additional_attributes(details),
    }


def extract_business_by_place_id(place_id):
    """
    Retrieve business details using an existing Google Place ID.
    """

    if not place_id:
        return None

    details = get_place_details(place_id)

    if not details:
        return None

    opening_hours = details.get("regularOpeningHours") or {}

    weekdays = opening_hours.get("weekdayDescriptions", [])

    return {
        "Place ID": details.get("id", place_id),
        "Business Name": (details.get("displayName") or {}).get("text", ""),
        "Business Category": (details.get("primaryTypeDisplayName") or {}).get(
            "text", ""
        ),
        "Address": details.get("formattedAddress", ""),
        "Phone": details.get("nationalPhoneNumber", ""),
        "Website": details.get("websiteUri", ""),
        "Rating": details.get("rating"),
        "Total Reviews": details.get("userRatingCount"),
        "Business Hours": " | ".join(weekdays),
        "Description": (details.get("editorialSummary") or {}).get("text", ""),
        "Additional Attributes": _format_additional_attributes(details),
    }


def _format_additional_attributes(details):
    attribute_fields = (
        "accessibilityOptions",
        "allowsDogs",
        "curbsidePickup",
        "delivery",
        "dineIn",
        "goodForChildren",
        "goodForGroups",
        "goodForWatchingSports",
        "liveMusic",
        "menuForChildren",
        "outdoorSeating",
        "parkingOptions",
        "paymentOptions",
        "reservable",
        "restroom",
        "servesBeer",
        "servesBreakfast",
        "servesBrunch",
        "servesCocktails",
        "servesCoffee",
        "servesDessert",
        "servesDinner",
        "servesLunch",
        "servesVegetarianFood",
        "takeout",
    )
    attributes = {field: details[field] for field in attribute_fields if field in details}
    if not attributes:
        return ""

    def label(value):
        value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(value))
        return value.replace("_", " ").strip().title()

    def readable(value):
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if isinstance(value, dict):
            return ", ".join(
                f"{label(key)}: {readable(item)}" for key, item in value.items()
            )
        if isinstance(value, list):
            return ", ".join(readable(item) for item in value)
        if isinstance(value, str):
            return label(value)
        return str(value)

    return "; ".join(
        f"{label(field)}: {readable(value)}"
        for field, value in attributes.items()
    )
