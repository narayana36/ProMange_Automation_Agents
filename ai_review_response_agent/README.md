# Agent 4 - AI Intelligent Review Auto-Response

Agent 4 generates contextual public review replies in bulk, preserves one result per input row, checks reply uniqueness across store and brand history, flags sensitive cases for human review, and records approval decisions in an SQLite audit log. The report includes the fields requested in the Agent 4 specification, including sentiment, response, uniqueness, language, guardrail, approval, publishing, and error status.

## The Application User Interface with Streamlit
![alt text](<Screenshot 2026-12-18 221256.png>)

## Setup on Windows

Create python environment: 
```bash 
python -m venv venv
```
Activate Environment:
```bash
.\venv\Scripts\Activate
```
Install required libraries: 
```bash 
pip install -r requirements.txt
```
Run the application: 
```bash
streamlit run app.py
```

Demo mode needs no Gemini key. For real AI, fill `GEMINI_API_KEY` in `.env`, disable Demo mode and set `USE_SEMANTIC_EMBEDDINGS` if desired (the app toggle controls embeddings). Live requests incur quotas and may have charges depending on your account.

## Input

Required Excel (`.xlsx`) headers: `GBP Location ID`, `Business Name`, `Brand Name`, `Review Text`, `Star Rating`.
`Review ID` and `Business Category` are optional. Placeholder `locations/DEMO1` IDs are test-only.
The sidebar configures reply language (English, Telugu, Tamil, Kannada, Malayalam, or a custom language), brand voice, brand instructions, optional template/structure guidance, and the similarity threshold. The uploader accepts Excel workbooks only.
For each uploaded file, use the rows-to-process number control (+/-) to choose any count from 1 to the number of uploaded records. It defaults to 5, or fewer when the file has fewer than 5 rows.
`sample_reviews.xlsx` contains 10 fictional examples for testing, including the four short positive-review examples from the specification. In Demo mode, those four reviews show distinct illustrative replies; they are not copied from real customers or GBP listings.

## Optional Google Business Profile publishing

1. The Google Cloud project must be approved for Business Profile APIs. Enable the Business Profile Reviews API (`businessprofilereviews.googleapis.com`) and create a Google OAuth **Desktop app** client.
2. Save the downloaded client file as `credentials.json` in this folder, or set `GBP_OAUTH_CLIENT_SECRETS_FILE` in `.env` to its path. Keep both the client file and `.gbp_token.json` private; they are excluded by `.gitignore`.
3. Use verified locations managed by the signed-in Google account. Input rows must include the real GBP `locations/{locationId}` and the exact `reviewId` returned by the Reviews API. The sample workbook uses fake IDs and cannot be published.
4. Generate and human-approve a reply first. In **Publish to GBP**, confirm the public action and click publish. On first use, a browser opens for OAuth consent. The app checks for an existing owner reply and refuses to replace a different reply.
5. Google can moderate replies asynchronously. The app records `Published`, `Pending`, or `Failed` based on the API result and current moderation state. An API request that is accepted may still be pending moderation.

The integration uses Google's Reviews API `v1alpha`, which Google currently identifies as an alpha release and may change. See the [Reviews API guide](https://developers.google.com/my-business/content/reviews-api) and [migration guide](https://developers.google.com/my-business/content/reviews-migration). API access and OAuth publishing cannot be exercised without an approved Cloud project, authorized account, and real GBP review IDs.

## Reliability notes

* Every row with a valid input schema produces one output record, including row-level validation or Gemini failures. Verify `status` and `error` in the exported report. A 50-row input produces a 50-row *current-run* report, not necessarily 50 successful generations. Missing required headers are reported as an input-level error.
* Retries are limited to three per row; repeated reruns may consume extra Gemini quota. If a request fails its row is marked `failed`.
* Technical provider errors are converted to short, actionable messages in the app and report. Rate limits/quota, OAuth and permission failures, invalid GBP IDs, network timeouts, and temporary service outages each have specific guidance; raw provider traces are not shown to reviewers.
* The demo mode generates example templates and can be repetitive. Uniqueness score = `1 - max_similarity`, 1 is more unique. In live mode, drafts exceeding the configurable similarity limit are regenerated up to three times; persistent matches are flagged. The default limit is a heuristic, not a calibrated performance guarantee.
* History lookup compares against the 200 most recent generated replies across stores and brands. Semantic mode compares up to 30 prior replies using Gemini embeddings; if embedding fails, the record notes a TF-IDF fallback in `error`.
* Negative/mixed sentiment, sensitive, legal, medical, financial or refund concerns, and unsupported commitment terms are flagged for human review. Rules can miss context; review before publication.
* Approvals and publishing attempts are stored with the actor and UTC timestamp. Flagged replies require explicit human review acknowledgment, logged as an override; empty replies, unsupported promises, and contact details remain blocked. Publishing is only available for approved replies.
* Each processing run receives distinct internal row IDs so reruns do not overwrite previous decisions. The database stores generated content and audit history locally. Use a separate DB_PATH when switching to an incompatible older schema.
* Email addresses and phone numbers are redacted from text sent to Gemini and removed from generated replies; other personal or confidential information still needs to be removed from input before live processing.

## Test plan

1. Upload `sample_reviews.xlsx` in Demo mode and process the first 5 rows (or select a larger count).
2. Check one report row per input and the failed-row `error` column by adding an invalid star rating.
3. Check sensitive and negative rows remain flagged and approval is blocked.
4. Approve a clear positive response after entering an approver name. Check the Audit tab.
5. Optionally turn off Demo mode to test Gemini and semantic embeddings with a valid key.

GBP publishing is implemented as an optional local OAuth flow and runs only after explicit human approval and publish confirmation. The exported input list and statuses remain the authoritative run count.
