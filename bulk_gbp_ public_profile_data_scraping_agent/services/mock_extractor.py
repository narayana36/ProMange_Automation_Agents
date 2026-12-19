import random

BUSINESSES = [
    {
        "Business Name": "KFC Bengaluru",
        "Business Category": "Fast Food Restaurant",
        "Address": "Whitefield, Bengaluru",
        "Phone": "+91 9876500001",
        "Website": "https://online.kfc.co.in",
        "Rating": 4.2,
        "Total Reviews": 2345,
    },
    {
        "Business Name": "Domino's Pizza Bengaluru",
        "Business Category": "Pizza Restaurant",
        "Address": "Koramangala, Bengaluru",
        "Phone": "+91 9876500002",
        "Website": "https://www.dominos.co.in",
        "Rating": 4.1,
        "Total Reviews": 1890,
    },
    {
        "Business Name": "Starbucks Bengaluru",
        "Business Category": "Coffee Shop",
        "Address": "Indiranagar, Bengaluru",
        "Phone": "+91 9876500003",
        "Website": "https://www.starbucks.in",
        "Rating": 4.4,
        "Total Reviews": 3210,
    },
    {
        "Business Name": "McDonald's Bengaluru",
        "Business Category": "Fast Food Restaurant",
        "Address": "MG Road, Bengaluru",
        "Phone": "+91 9876500004",
        "Website": "https://www.mcdonalds.com",
        "Rating": 4.0,
        "Total Reviews": 2780,
    },
]


def get_mock_business():
    return random.choice(BUSINESSES)
