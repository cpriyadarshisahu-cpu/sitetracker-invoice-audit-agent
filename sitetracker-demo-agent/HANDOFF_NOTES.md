# Sitetracker Demo Agent — Handoff Notes

## Overview

A Streamlit dashboard for reconciling the Corridor Line March 2026 invoice against Sitetracker job and purchase-order exports. The app presents audit summaries, detail tables, location filtering, and a four-step human-review workflow.

## UI and workflow

- Four KPI cards appear in one row, ordered Total Invoiced, Safe to Pay, Check Internally, and Vendor Disputed. Safe-to-pay and internal-review subtitles derive their line counts from the audit data.
- The hero callout derives its billed amount, site, job count, completion status, and status breakdown from the source data.
- A full-width, no-legend stacked invoice bar sits immediately below the KPI cards. Its 40px bar labels each category with its dollar amount and percentage.
- The site dispute chart gives labels 25% headroom so the largest site's amount remains visible.
- The Streamlit header is hidden; the page uses a light gray background. Workflow and section subheaders disable anchor links.
- Step 1 provides disputed, internal-review, and approved tables with a location filter.
- Step 2 previews the vendor dispute message. The editor is locked until **Unlock Message Editor** is selected.
- Editing the message clears the approval and mock-completion state.
- Step 3 presents an executive summary and requires an explicit approval click to run the mock sender.
- Step 4 displays a timestamped audit confirmation for the mock run.
- Detail tabs for the audit buckets and email preview are also available.

## Important: email is not delivered

`send_email()` is a local stub. It prints a payload to the console and returns a mock reference; it does not send email or update Sitetracker. The Step 3 and Step 4 UI labels this as a simulation. Configure and test an approved email provider and any Sitetracker integration separately before using this for real communications.

## Financial baseline for supplied CSVs

The current source files reconcile to:

| Category | Amount | Count |
|---|---:|---:|
| Total invoiced | $172,929.50 | 40 unique invoice lines |
| Safe to pay | $116,751.50 | 27 completed lines plus 3 partial PO-scope amounts |
| Check internally | $10,472.50 | 2 lines |
| Vendor disputed | $45,705.50 | 11 lines (26.4% of invoice) |

The three overrun lines contribute both a partial approved PO amount and a disputed overage, so category record counts overlap; the source invoice still has 40 unique lines. Some explanatory email text and UI labels contain scenario-specific job references or counts. Review them if the input data changes.

## Required data files

The app requires these CSV files:

- `CorridorLine_Invoice_MAR2026.csv`
- `sitetracker_jobs_export.csv`
- `sitetracker_po_lines_export.csv`

The app searches the current working directory, its own directory, its parent directory, and `/workspace/knowledge`. Keep the real CSVs in an approved private location; they are excluded by `.gitignore` and should not be added to a public repository or shared project ZIP. A ZIP containing only this app folder will need the CSVs supplied separately to run the reconciliation.

## Run locally

From the `sitetracker-demo-agent` directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit and keep the terminal session running.

## Dependencies and validation

Dependencies are listed in `requirements.txt` (`pandas`, `plotly`, and `streamlit`). The current app passed Python syntax validation and a Streamlit headless render check. The four financial totals above were checked against the supplied CSVs.
The dashboard was also loaded in a local browser to verify the four-card row, hidden Streamlit header, hero content, chart labels, and site-label visibility.
