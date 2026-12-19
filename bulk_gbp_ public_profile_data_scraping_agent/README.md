# Agent 1 - Bulk GBP Public Profile Data Extraction

A working Python and Streamlit prototype for processing Google Maps / Google Business Profile (GBP) links and Place IDs from Excel. It retrieves place details through the Google Places API (New), reports a result for each row, and creates an Excel download.

This repository is the implementation for the GBP data extraction agent. It is designed to demonstrate a runnable prototype, clear separation of responsibilities, row-level error handling, and an explicit account of matching and data-availability limits.

# The Application User Interface with Streamlit

![](<Screenshot 2026-12-18 190535.png>) 

## Git repository link

Add the Git URL:

- **GBP Public Profile Data Extraction Agent (this repository):** `https://github.com/narayana36/ProMange_Automation_Agents.git`


## What the prototype does

1. Reads an uploaded `.xlsx` file and checks its input columns.
2. Processes the selected rows (the default is up to five records).
3. If a row has a `Place ID`, requests details for that specific Google Places record. Otherwise, validates the supported Google Maps URL, extracts its query/name, and searches Places.
4. Normalizes returned fields, including available description and business attributes, into a consistent result row.
5. Shows progress and per-row results in Streamlit and offers an `output.xlsx` download.

The application uses Google Places API requests. It does not scrape Google Maps web pages.

## Implementation and design

The code separates the user interface and batch workflow (`app.py`), URL handling (`services/url_parser.py`), and Google Places requests and response normalization (`services/google_places.py`). A single shared worker processes one submitted batch, while the Streamlit fragment refreshes the progress display. Successful name searches are cached only for the current batch. Errors such as invalid input, missing results, API permissions, timeouts, connection failures, and quota exhaustion are captured per row.

Direct Place ID lookup is the preferred way to target a particular listing. A name search such as `KFC Bengaluru` can return another branch: the app currently takes the first Places search result. Such a row is marked `Success` when details are returned, and its `Error Details` field states that the exact GBP location was not verified. The status means data was retrieved; it does not certify an exact branch match.

### How the implementation addresses the assignment

| Expectation | Prototype evidence |
| --- | --- |
| Submit a runnable implementation | `app.py` launches a Streamlit application; the operator uploads and processes an Excel workbook. |
| Solve the bulk lookup workflow | Rows can use a direct Place ID or a supported URL search; results are normalized and downloadable. |
| Handle real-world failures | Each row records validation, not-found, quota, permission, timeout, and connection outcomes in `Status` and `Error Details`. |
| Demonstrate technical structure | UI/batch workflow, URL parsing, and API access are separated into `app.py` and `services/`. |
| Make the implementation reviewable | This guide documents setup, inputs, output schema, external API behavior, and known limits. |

## Technologies

- Python
- Streamlit
- Google Places API (New), accessed with `requests`
- Pandas and OpenPyXL for Excel input and output
- `python-dotenv` for loading the API key from a local environment file

Pinned Python dependencies are listed in [`requirements.txt`](requirements.txt).

## Setup

### Prerequisites

- Python 3.11 or later (recommended for the pinned dependency versions).
- A Google Maps Platform project with Places API (New) enabled and an API key authorized to call it.
- Internet access for Places requests. API usage can incur charges depending on the fields requested and the account's pricing and quota configuration.

### Windows PowerShell

From the repository directory:

Create Python Environment:
```bash
py -m venv .venv
```
Activate Environment:
```bash
.\.venv\Scripts\Activate
```
Install required libraries:
```bash
pip install -r requirements.txt
```

Open `.env` and set `GOOGLE_API_KEY` to your key. Keep `.env` private and out of Git. 

### Then start the application:

```bash
streamlit run app.py
```

Streamlit prints the local address to open in a browser.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Set `GOOGLE_API_KEY` in `.env`, then run:

```bash
streamlit run app.py
```

## Excel input

The workbook must include at least one of these columns:

| Column | Required | Description |
| --- | --- | --- |
| `GBP Profile URL` | One of URL or Place ID | Supported HTTPS Google Maps search URL or named place URL. |
| `Place ID` | No |It is required while Google Places API(new) is not worked | A Google Place ID. When present for a row, this takes precedence and the URL may be blank. |
| `Profile ID` | No | Optional row identifier used to detect duplicate IDs. If missing or blank, the app generates one. |

Example:

| GBP Profile URL | Place ID | Profile ID |
| --- | --- | --- |
| *(blank)* | `ChIJxxxxxxxxxxxxxxxxxx` | `GBP001` |
| `https://www.google.com/maps/search/?api=1&query=KFC+Bengaluru` | *(blank)* | `GBP002` |

Use a distinct `Profile ID` for each row. A duplicate is reported as failed. In the app, select the number of records to process and click **Start Processing**. Rows after the selected limit are not included in that run.

## Output workbook

The downloaded workbook contains these columns:

1. `GBP Profile URL`
2. `Place ID`
3. `Business Name`
4. `Business Category`
5. `Address`
6. `Phone`
7. `Website`
8. `Business Hours`
9. `Rating`
10. `Total Reviews`
11. `Description`
12. `Additional Attributes`
13. `Scraped Date`
14. `Status`
15. `Error Details`

`Description` is populated from Google's editorial summary when it is returned. `Additional Attributes` is formatted as readable text, for example `Delivery: Yes; Dine In: Yes; Payment Options: Cash Only`. Google may omit either field or individual attributes for a place, so blank values are possible and are not filled with guesses.

### Status meanings

- **Success:** The API returned place details. For URL-only text searches, check `Error Details` because the first search result may be a different branch.
- **Failed:** The row could not be processed, the API returned no place, or a request/permission/quota error occurred. `Error Details` records the reason where available.

### Troubleshooting

| Message or symptom | Check |
| --- | --- |
| `GOOGLE_API_KEY is missing` | Confirm `.env` is in the project root and contains `GOOGLE_API_KEY=...`; restart Streamlit after changing it. |
| API authentication or permission error | Confirm Places API (New) is enabled for the key's Cloud project and review key restrictions, permissions, and billing configuration. |
| Google Places API daily quota exceeded | Review the project's quota and billing. The batch stops making additional API calls after a detected 429 response. |
| `Missing URL`, `Invalid URL`, or `Unsupported URL` | Use a supported HTTPS Google Maps search/place URL, or provide a Place ID in the spreadsheet. |
| Wrong branch appears for a URL search | Supply the intended branch's Place ID; a broad text query is ambiguous and uses the first result returned. |
| Description or attributes are blank | The API may not provide those fields for that place, or the API project may not be entitled to the requested fields. |

## Architecture

```text
Excel workbook
     |
Streamlit upload, column checks, row limit
     |
Per row: Place ID lookup OR URL validation and query extraction
     |
Google Places API (New): Place Details OR Text Search then Place Details
     |
Normalize available fields, status, timestamp, and row error
     |
Results preview and output.xlsx download
```

## API fields, billing, and data limitations

The field mask requests profile details, editorial summary, and business attributes. Google groups fields into pricing tiers; requesting fields such as `editorialSummary` and several attributes can result in a higher-priced Places request. Confirm current pricing, billing, and quota settings for the Cloud project before processing a batch. See [Place data fields](https://developers.google.com/maps/documentation/places/web-service/data-fields) and [Places API usage and billing](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing).

This prototype supports HTTPS URLs on `google.com`, `www.google.com`, and `maps.google.com` for `/maps/search` with a query or `/maps/place/...` paths. It does not currently follow short links, resolve CID URLs, or parse every Maps URL form. Although `services/url_parser.py` contains a helper for reading `query_place_id`, the main batch pipeline uses the explicit Excel `Place ID` column for direct lookup.

Google Places may not return every requested field. Place IDs identify Places records and can change or become obsolete; follow Google's current guidance when storing and refreshing them. Place details and business content are subject to Google's terms, attribution rules, and restrictions on caching, export, retention, and redistribution. An API key does not grant blanket permission for unrestricted bulk storage or resale. Review the [Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies) before using or distributing exported data.

## Project structure

```text
.
├── app.py                         # Streamlit interface and batch processing
├── services/
│   ├── google_places.py            # Places API requests and field normalization
│   ├── url_parser.py               # Maps URL parsing helpers
│   └── mock_extractor.py           # Development helper; not used for live output
├── data/                           # Local example workbook; inspect before publishing
├── test_api.py                     # Legacy API diagnostic; may use live quota
├── test_places.py                  # Live Places API diagnostic; may use live quota
├── test_url_parser.py              # URL parser examples
├── requirements.txt
├── .env.example                    # Empty API-key template
├── .gitignore
└── README.md
```

Local files such as `.env`, virtual environments, caches, and generated reports should not be committed. Review any workbook under `data/` and any output workbook for sensitive or licensed data before adding it to a public repository.


## Verification

The scripts named `test_places.py` and `test_api.py` make live API requests and may consume quota. `test_api.py` is an older diagnostic and is not aligned with the current Places API service; do not rely on it as a validation of the current app. `test_url_parser.py` exercises the URL helper but does not verify the full Streamlit batch workflow. A basic syntax check can be run with:

```bash
python app.py services/google_places.py services/url_parser.py
```

No live API request is required just to start the Streamlit interface; a working key and available quota are needed to process records.
