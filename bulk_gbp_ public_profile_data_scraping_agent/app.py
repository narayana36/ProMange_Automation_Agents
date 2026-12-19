import io
from datetime import datetime
from urllib.parse import urlparse, parse_qs

import pandas as pd
import requests
import streamlit as st

from services.url_parser import extract_business_name
from services.google_places import (
    extract_business_by_place_id,
    extract_business_details,
)
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

# ==========================================
# 1. PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Bulk GBP Data Extraction Agent",
    page_icon="📍",
    layout="wide",
)

# =====================================
# 2.Background Processing Configuration
# =====================================


@st.cache_resource
def get_executor():
    """
    Shared executor for background processing.
    One batch job runs at a time.
    """
    return ThreadPoolExecutor(max_workers=1)


executor = get_executor()

# ==========================================
# 3. REQUIRED OUTPUT COLUMNS
# ==========================================

OUTPUT_COLUMNS = [
    "GBP Profile URL",
    "Place ID",
    "Business Name",
    "Business Category",
    "Address",
    "Phone",
    "Website",
    "Business Hours",
    "Rating",
    "Total Reviews",
    "Description",
    "Additional Attributes",
    "Scraped Date",
    "Status",
    "Error Details",
]


# ==========================================
# 4. URL VALIDATION
# ==========================================


from urllib.parse import urlparse, parse_qs


def get_url_status(url):

    if pd.isna(url) or not str(url).strip():
        return "Missing URL"

    try:
        parsed = urlparse(str(url).strip())

        if parsed.scheme != "https":
            return "Invalid URL"

        hostname = (parsed.hostname or "").lower()

        allowed_hosts = {
            "google.com",
            "www.google.com",
            "maps.google.com",
        }

        if hostname not in allowed_hosts:
            return "Invalid URL"

        path = parsed.path.rstrip("/")

        if path == "/maps/search":

            params = parse_qs(parsed.query)

            if params.get("query", [""])[0].strip():
                return "Valid"

            return "Invalid URL"

        if path.startswith("/maps/place/"):

            business = path.split("/maps/place/", 1)[1]

            if business.strip():
                return "Valid"

        return "Unsupported URL"

    except (ValueError, TypeError):
        return "Invalid URL"


# ==========================================
# 5. GOOGLE PLACES API CACHING
# ==========================================


def get_business_cached(business_name, cache):

    cache_key = business_name.strip().casefold()

    # Return cached successful response
    if cache_key in cache:
        return cache[cache_key]

    # Call Google Places API
    details = extract_business_details(business_name)

    # Cache successful response
    if details:
        cache[cache_key] = details

    return details


# ==========================================
# 6. CREATE OUTPUT RECORD
# ==========================================


def create_result(url, status, details=None, error_message=""):

    details = details or {}

    return {
        "GBP Profile URL": ("" if pd.isna(url) else str(url)),
        "Place ID": details.get("Place ID", ""),
        "Business Name": details.get("Business Name", ""),
        "Business Category": details.get("Business Category", ""),
        "Address": details.get("Address", ""),
        "Phone": details.get("Phone", ""),
        "Website": details.get("Website", ""),
        "Business Hours": details.get("Business Hours", ""),
        "Rating": details.get("Rating"),
        "Total Reviews": details.get("Total Reviews"),
        "Description": details.get("Description", ""),
        "Additional Attributes": details.get("Additional Attributes", ""),
        "Scraped Date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Status": status,
        "Error Details": error_message,
    }


# =====================================
# 7. BACKGROUND BATCH PROCESSOR
# =====================================


def process_batch(processing_df, job):
    processed_data = []
    business_cache = {}
    quota_exceeded = False
    seen_profile_ids = set()

    for position, (_, row) in enumerate(processing_df.iterrows()):
        url = row.get("GBP Profile URL", "")
        profile_id = row["Profile ID"]
        raw_place_id = row.get("Place ID", "")
        place_id = str(raw_place_id).strip() if pd.notna(raw_place_id) else ""

        try:
            if profile_id in seen_profile_ids:
                result = create_result(
                    url, "Failed", error_message="Duplicate Profile ID"
                )
            else:
                seen_profile_ids.add(profile_id)
                details = None
                error_message = ""

                if place_id:
                    if quota_exceeded:
                        error_message = "API quota exceeded. Further API calls stopped."
                    else:
                        try:
                            details = extract_business_by_place_id(place_id)
                        except requests.exceptions.HTTPError as e:
                            response = e.response
                            status_code = (
                                response.status_code if response is not None else None
                            )
                            if status_code == 429:
                                quota_exceeded = True
                                error_message = "Google Places API daily quota exceeded"
                            elif status_code in (401, 403):
                                error_message = "API authentication or permission error"
                            elif status_code == 404:
                                error_message = "Place ID not found"
                            elif status_code and status_code >= 500:
                                error_message = (
                                    f"Google Places server error: {status_code}"
                                )
                            else:
                                error_message = (
                                    f"Google Places API error: {status_code or e}"
                                )
                        except requests.exceptions.Timeout:
                            error_message = "Google Places API request timed out"
                        except requests.exceptions.ConnectionError:
                            error_message = "Unable to connect to Google Places API"
                        except requests.exceptions.RequestException as e:
                            error_message = f"API request failed: {e}"
                else:
                    url_status = get_url_status(url)
                    if url_status != "Valid":
                        error_message = url_status
                    else:
                        business_name = extract_business_name(url)
                        if not business_name or business_name == "Business Not Found":
                            error_message = "Could not resolve business from GBP URL"
                        elif quota_exceeded:
                            error_message = (
                                "API quota exceeded. Further API calls stopped."
                            )
                        else:
                            try:
                                details = get_business_cached(
                                    business_name, business_cache
                                )
                            except requests.exceptions.HTTPError as e:
                                response = e.response
                                status_code = (
                                    response.status_code
                                    if response is not None
                                    else None
                                )
                                if status_code == 429:
                                    quota_exceeded = True
                                    error_message = (
                                        "Google Places API daily quota exceeded"
                                    )
                                elif status_code in (401, 403):
                                    error_message = (
                                        "API authentication or permission error"
                                    )
                                elif status_code == 404:
                                    error_message = "Business profile not found"
                                elif status_code and status_code >= 500:
                                    error_message = (
                                        f"Google Places server error: {status_code}"
                                    )
                                else:
                                    error_message = (
                                        f"Google Places API error: {status_code or e}"
                                    )
                            except requests.exceptions.Timeout:
                                error_message = "Google Places API request timed out"
                            except requests.exceptions.ConnectionError:
                                error_message = "Unable to connect to Google Places API"
                            except requests.exceptions.RequestException as e:
                                error_message = f"API request failed: {e}"

                if details:
                    result = create_result(
                        url,
                        "Success",
                        details=details,
                        error_message=(
                            "Business found through text search; exact GBP location not verified"
                            if not place_id
                            else ""
                        ),
                    )
                elif error_message:
                    result = create_result(url, "Failed", error_message=error_message)
                else:
                    result = create_result(
                        url,
                        "Failed",
                        error_message=(
                            "Place ID returned no place details"
                            if place_id
                            else "No matching business returned by Google Places"
                        ),
                    )
        except Exception as e:
            result = create_result(url, "Failed", error_message=str(e))

        if place_id and not result.get("Place ID"):
            result["Place ID"] = place_id

        processed_data.append(result)
        with job["lock"]:
            job["completed"] = position + 1

    return pd.DataFrame(processed_data, columns=OUTPUT_COLUMNS)


# =====================================
# 8. BACKGROUND JOB STATE
# =====================================


def create_job(total_records):

    return {"total": total_records, "completed": 0, "lock": Lock()}


# ==========================================
# 7. STREAMLIT UI
# ==========================================

st.title("📍 Bulk GBP Public Profile Data Scraping Agent")

st.markdown("""
    Upload an Excel file containing Google Business
    Profile URLs. You can also include a `Place ID` column to fetch a specific listing directly.

    The agent validates URLs, retrieves available
    business information, tracks processing status,
    and prepares an Excel report.
    """)

uploaded_file = st.file_uploader("Upload Excel File", type=["xlsx"])


# ==========================================
# 10. READ INPUT EXCEL
# ==========================================

if uploaded_file is not None:

    try:
        df = pd.read_excel(uploaded_file)

    except Exception as e:
        st.error(f"Unable to read Excel: {e}")
        st.stop()

    df.columns = df.columns.str.strip()

    if "GBP Profile URL" not in df.columns and "Place ID" not in df.columns:
        st.error(
            "Excel must contain a 'GBP Profile URL' column, a 'Place ID' column, or both."
        )
        st.stop()

    if "GBP Profile URL" not in df.columns:
        df["GBP Profile URL"] = ""

    if "Place ID" not in df.columns:
        df["Place ID"] = ""

    if df.empty:
        st.warning("Uploaded Excel contains no records.")
        st.stop()

    # Profile ID is optional
    if "Profile ID" not in df.columns:

        df["Profile ID"] = [f"GBP{i:03d}" for i in range(1, len(df) + 1)]

    df["Profile ID"] = [
        str(value).strip() if pd.notna(value) and str(value).strip() else f"GBP{i:03d}"
        for i, value in enumerate(df["Profile ID"], start=1)
    ]

    if "show_uploaded_data" not in st.session_state:
        st.session_state["show_uploaded_data"] = True

    toggle_label = (
        "Hide Uploaded Data"
        if st.session_state["show_uploaded_data"]
        else "Show Uploaded Data"
    )

    summary_col, toggle_col = st.columns([6, 2], vertical_alignment="center")
    summary_col.write(f"Total Uploaded Records: {len(df)}")

    if toggle_col.button(
        toggle_label, key="toggle_uploaded_data", use_container_width=True
    ):
        st.session_state["show_uploaded_data"] = not st.session_state[
            "show_uploaded_data"
        ]

    if st.session_state["show_uploaded_data"]:
        st.subheader("Uploaded Data")
        st.dataframe(df, use_container_width=True)

    # ======================================
    # 11. TEST RECORD LIMIT
    # ======================================

    max_records = st.number_input(
        "Number of records to process",
        min_value=1,
        max_value=len(df),
        value=min(5, len(df)),
        step=1,
    )

    processing_df = df.head(int(max_records)).copy()

    # ======================================
    # 12. BACKGROUND PROCESSING
    # ======================================

    if "gbp_job_future" not in st.session_state:
        st.session_state["gbp_job_future"] = None

    if "gbp_job_state" not in st.session_state:
        st.session_state["gbp_job_state"] = None

    if "gbp_results" not in st.session_state:
        st.session_state["gbp_results"] = None

    current_future = st.session_state["gbp_job_future"]

    job_running = current_future is not None and not current_future.done()

    if st.button("🚀 Start Processing", disabled=job_running):

        job = create_job(len(processing_df))

        future = executor.submit(process_batch, processing_df.copy(), job)

        st.session_state["gbp_job_future"] = future
        st.session_state["gbp_job_state"] = job
        st.session_state["gbp_results"] = None

        st.success("Background processing started!")

    # ======================================
    # 13. BACKGROUND PROGRESS
    # ======================================

    @st.fragment(run_every="2s")
    def show_background_progress():

        future = st.session_state.get("gbp_job_future")

        job = st.session_state.get("gbp_job_state")

        if future is None or job is None:
            return

        with job["lock"]:
            completed = job["completed"]
            total = job["total"]

        percentage = completed / total if total else 0

        st.progress(min(percentage, 1.0))

        st.write(f"Processed {completed} of {total} profiles")

        if not future.done():

            st.info("Background processing in progress...")
            return

        try:

            if st.session_state["gbp_results"] is None:

                st.session_state["gbp_results"] = future.result()

            output_df = st.session_state["gbp_results"]

            st.success("Background processing completed!")

        except Exception as error:

            st.error(f"Background processing failed: {error}")
            return

        # ======================================
        # 14. RESULTS AND DASHBOARD
        # ======================================

        total_count = len(output_df)

        success_count = int((output_df["Status"] == "Success").sum())

        failed_count = int((output_df["Status"] == "Failed").sum())

        col1, col2, col3 = st.columns(3)

        col1.metric("Total Profiles", total_count)

        col2.metric("Success", success_count)

        col3.metric("Failed", failed_count)

        st.subheader("Processing Results")

        st.dataframe(output_df, use_container_width=True)

        # ======================================
        # 15. EXCEL EXPORT
        # ======================================

        excel_buffer = io.BytesIO()

        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:

            output_df.to_excel(writer, index=False, sheet_name="GBP Results")

        st.download_button(
            label="📥 Download Output Excel",
            data=excel_buffer.getvalue(),
            file_name="output.xlsx",
            mime=(
                "application/vnd.openxmlformats-officedocument." "spreadsheetml.sheet"
            ),
        )

    show_background_progress()
