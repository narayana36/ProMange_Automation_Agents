from services.url_parser import resolve_gbp_url

test_urls = [
    ("https://www.google.com/maps/search/" "?api=1&query=KFC+Bengaluru"),
    (
        "https://www.google.com/maps/search/"
        "?api=1&query=KFC+Bengaluru"
        "&query_place_id=ChIJhyg_mcERrjsRxTE4QgzeMIY"
    ),
    "https://www.google.com/maps/place/Starbucks+Indiranagar",
    "https://facebook.com/business",
    "",
]


for url in test_urls:
    result = resolve_gbp_url(url)

    print("\nInput:", url)
    print("Result:", result)
