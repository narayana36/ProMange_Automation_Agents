from services.google_places import search_place, get_place_details

business_name = "KFC Bengaluru"

try:
    place_id = search_place(business_name)

    print("Place ID:", place_id)

    if place_id:

        details = get_place_details(place_id)

        print("\nBusiness Details:")
        print("Name:", details.get("displayName", {}).get("text"))
        print("Category:", details.get("primaryTypeDisplayName", {}).get("text"))
        print("Address:", details.get("formattedAddress"))
        print("Phone:", details.get("nationalPhoneNumber"))
        print("Website:", details.get("websiteUri"))
        print("Rating:", details.get("rating"))
        print("Review Count:", details.get("userRatingCount"))

    else:
        print("Business not found")

except Exception as e:
    print("Error:", str(e))
