from services.google_places import search_place, get_place_details
import requests
import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GOOGLE_API_KEY")
business_name = "KFC Bengaluru"

place_id = search_place(business_name)

print("Place ID:", place_id)

if place_id:
    details = get_place_details(place_id)

    print(details)
else:
    print("No place found.")


def search_place(business_name):

    url = "https://maps.googleapis.com/maps/api/place/textsearch/json"

    params = {"query": business_name, "key": API_KEY}

    response = requests.get(url, params=params)

    data = response.json()

    print(data)  # ADD THIS

    if not data.get("results"):
        return None

    return data["results"][0]["place_id"]
