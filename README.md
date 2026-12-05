# InkBridge

AI-powered document-to-system automation. Photograph filled paper registers, and InkBridge reads
every row (handwritten or printed), checks it, lets a person confirm the uncertain cells, maps the
paper's columns onto the destination app's fields, and delivers the records by Excel/CSV/JSON
export, REST API, or by typing them into the destination's web form automatically.

It ships configured for the **GF-TASAD community outreach client register** (paper) →
**Mediflow "Record MALARIA Test"** form (destination).

```
 Photos / scans / PDFs
        │
        ▼
 ┌─────────────── FastAPI backend ───────────────────────────────────────────┐
 │ 1 Preprocess (OpenCV)   find sheet, perspective-correct, rotate, deskew,  │
 │                         flatten lighting                                  │
 │ 2 OCR                   Google Document AI Form Parser: table cells +     │
 │                         handwriting + per-cell confidence                 │
 │ 3 Structure             match printed headers to the paper form's columns │
 │ 4 Validate (code)       phone/age/sex/date/code rules, spill-over repair, │
 │                         duplicates, confidence → "needs review" flags     │
 │ 5 AI assist (optional)  OpenAI re-reads only flagged rows → suggestions;  │
 │                         reads pages where no table was found              │
 │ 6 Map                   synonyms + fuzzy match (+ AI for leftovers),      │
 │                         value maps (M → Male), transforms                 │
 │ 7 Deliver               Excel/CSV/JSON · webhook · Playwright form filler │
 └───────────────────────────────────────────────────────────────────────────┘
        │
        ▼
 Next.js app: upload → review grid beside the sheet image → mapping → transfer
```

The LLM is never the source of truth. OCR produces the reading, deterministic code validates it,
a person approves it, and AI only *suggests* (a violet chip the reviewer can click to accept).

## Run it locally

Needs Python 3.11–3.13 and Node 20+.

```bash
# backend
cd backend
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                  # OCR_PROVIDER=demo works with no accounts
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
cp .env.local.example .env.local
npm run dev                           # http://localhost:3000
```

With `OCR_PROVIDER=demo` the app runs end to end with **synthetic** rows (it does not read the
image). That's for trying the workflow. To read real sheets, configure one of the providers below.

Tests: `cd backend && .venv/bin/python -m pytest`

## Reading real sheets

### Google Document AI (recommended primary OCR)

1. In Google Cloud, enable the Document AI API.
2. Document AI → Processors → create a **Form Parser** processor (it extracts tables and handwriting).
   Note its processor ID and region (`us` or `eu`).
3. Create a service account with role *Document AI API User*, download its JSON key.
4. In `backend/.env`:
   ```
   OCR_PROVIDER=google
   GOOGLE_PROJECT_ID=your-project
   GOOGLE_LOCATION=us
   GOOGLE_PROCESSOR_ID=abc123...
   GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/key.json
   ```

### OpenAI (optional, recommended alongside Google)

Set `OPENAI_API_KEY`. With Google as the OCR provider, OpenAI then:
- re-reads only the rows validation flagged and attaches suggestions,
- reads pages where Document AI found no usable table,
- suggests mappings for required destination fields the rules couldn't match.

You can also use `OCR_PROVIDER=openai` on its own (vision model reads the sheet against the column
list, with strict JSON output). It's simpler to set up; Document AI gives calibrated per-cell
confidence, which makes the review highlighting more trustworthy.

## Adding forms and destinations (no code)

- **Paper forms**: list the columns left to right, each with a type (`text`, `name`, `age`, `int`,
  `phone`, `enum`, `date`), whether it's required, other header wordings (`aliases`), and for codes
  what they mean (`{"NR": "Non-Reactive", "R": "Reactive"}`).
- **Destinations**: list the app's fields as labelled on screen, with dropdown `options`,
  `multi` for chip/checkbox groups, `default`, and `generated` for fields the app fills itself
  (e.g. Mediflow's client code). Choose delivery: export, webhook, or browser.
- **Mapping** is suggested automatically the first time a form meets a destination ("Name of
  Client" → "Client Name", "M" → "Male", sheet date → "Actual Test Date") and saved once you
  adjust it, so every later batch reuses it.

## Delivering to Mediflow

Mediflow is a Dreamflow (Flutter web) app with no public API, so there are two ways in:

1. **Fill the web form automatically** (Transfer tab). Requires Playwright on the machine running
   the API: `pip install playwright==1.48.0 && playwright install chromium` (1.48 still supports
   macOS 12; newer releases need macOS 13+). A visible Chrome window opens with a saved profile:
   log in to Mediflow once, then InkBridge switches on Flutter's accessibility layer, finds each
   field by its label, fills it, and presses **Save & Sync** for every verified record.
   - Start with **Test on 1 record**: it fills the form but never submits.
   - In Destinations → Mediflow → connection settings, set `form_steps` to the clicks that open
     the Malaria form from the app's home screen (e.g. `{"action": "click", "text": "Malaria"}`),
     and `success_text` to the message Mediflow shows after saving, so a record is only marked
     transferred once Mediflow confirms it.
   - The date picker is skipped by default (`"test_date": {"kind": "skip"}`); Mediflow fills
     today's date. Remove the skip if its date field accepts typing.
   - Fields whose label the filler can't find can be given a CSS `selector` in `field_overrides`.
2. **Entry assistant** (works everywhere): steps through verified records in Mediflow's field order
   with one-click copy and a "mark as transferred" button. Still manual, but no reading or
   deciphering handwriting.

If TASAD can expose an API, switch the destination to *webhook* and set the URL and headers. That's
the most reliable path.

## Production setup

| Piece | Where |
|---|---|
| Frontend | Vercel: root `frontend/`, env `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` |
| API | Render: `render.yaml` blueprint; upload the GCP key as a secret file at `/etc/secrets/gcp.json` |
| Database | Supabase Postgres: set `DATABASE_URL` (pooler string, `postgresql+psycopg://…`); tables are created on startup |
| Files | Supabase Storage: run `supabase/setup.sql`, set `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY` |
| Auth | Supabase Auth: the API verifies the user's JWT via the project's JWKS; every row is scoped to `owner_id` |

Browser-automation transfer needs a desktop session and a logged-in browser, so run it from a
local copy of the API (or a worker on an office machine), not from Render.

## Getting good results

- Photograph straight on, in daylight, whole sheet in frame, one sheet per photo. Original camera
  photos, not WhatsApp-forwarded copies (WhatsApp shrinks them to ~1000 px, which costs accuracy on
  small handwriting).
- If a sheet comes out sideways, use the rotate buttons above the image; the page is re-read.
- The review threshold (`REVIEW_CONFIDENCE_THRESHOLD`, default 0.80) decides what gets highlighted.

## Project layout

```
backend/app/
  pipeline/preprocess.py    OpenCV clean-up
  pipeline/ocr/             google_docai.py · openai_vision.py · demo.py
  pipeline/structuring.py   OCR table → template columns
  pipeline/normalize.py     validation rules, spill-over repair, duplicates
  pipeline/llm_repair.py    AI second opinion on flagged rows
  pipeline/runner.py        orchestration (background task)
  mapping/engine.py         field mapping suggest/apply
  transfer/                 export.py · webhook.py · browser.py
  routers/                  REST API
  seed.py                   TASAD register + Mediflow Malaria form
frontend/src/
  app/                      dashboard, new batch, batch workspace, forms, destinations, login
  components/batch/         page viewer, review grid, mapping editor, transfer panel
```

## Next steps worth doing

- Move processing to a job queue (e.g. a Render worker + Redis) for large batches; FastAPI
  background tasks are fine for tens of sheets.
- Draw OCR bounding boxes on the image and highlight the cell being edited.
- Use corrections as feedback: per-form vocabularies (street names, common names) to improve
  matching over time.
- Audit log of who changed and verified what (important for health data), and data-retention
  settings for uploaded images.
