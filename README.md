# Riverton Invoice Audit Agent

An agent that checks a subcontractor's invoice against Sitetracker before it gets paid. It finds lines billed for work that isn't finished, flags quantities above the purchase order, drafts a dispute email to the vendor, and sends nothing until a named person approves the exact message.

Built for the Sitetracker AI Demo Engineer take-home exercise.

---

## The finding

Corridor Line Construction's March 2026 invoice (CLC-26-0342) totals **$172,929.50** across 40 lines.

| | Amount | Share | Lines |
|---|---|---|---|
| Safe to pay | $116,751.50 | 67.5% | 27 in full + 3 up to PO quantity |
| Check internally | $10,472.50 | 6.1% | 2 |
| Dispute | $45,705.50 | 26.4% | 11 |

**The headline:** Corridor Line billed **$33,747.00 for site RVT-036 (Two Rivers)**, and none of its 5 jobs is finished in Sitetracker. Two are Scheduled, two are In Progress, and one has no crew assigned.

Riverton's VP of Construction suspected they were paying for work that hadn't been done. This shows it, line by line, from their own data.

---

## Quick start

You need Python 3.10 or newer.

```bash
git clone <repo-url>
cd sitetracker-invoice-audit-agent

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

The app opens at `http://localhost:8501` with the March 2026 files already loaded.

**Optional, AI-written email:** copy `.env.example` to `.env` and add your `ANTHROPIC_API_KEY`. Without a key, the app uses a built-in template and everything else works the same.

**Check the numbers:** `pytest -q`

---

## How to demo it

1. **Banner:** open on the RVT-036 finding. Say it, then pause.
2. **Cards and split bar:** what's safe to pay, what to check, what to dispute.
3. **Disputed dollars by site:** most of the problem sits on one site.
4. **Step 1, Audit Review:** filter by site. Every line has a reason you can trace to a Sitetracker job and PO line.
5. **Step 2, Message Draft:** the dispute email, ready to edit.
6. **Step 3, Human Approval:** a named person approves the exact text. Edit one word and the approval is cancelled.
7. **Step 4, Sent:** the log shows who approved it, when, and what went out.

The full spoken script and answers to 19 likely customer questions are in **`SE_Guide.pdf`**.

---

## How it decides

Fixed rules decide every line. The AI never calculates or chooses what to dispute.

| Rule | Result |
|---|---|
| Job is Scheduled, Unassigned, or In Progress with no completion date | Dispute the full line |
| Job is Cancelled | Dispute the full line |
| Job is Completed but billed quantity is above the PO | Pay the PO quantity, dispute only the excess |
| Job is In Progress but already has a completion date | Check internally first; leave it out of the vendor email |
| Everything else | Safe to pay |

Example: on JOB-04437 at RVT-042, Corridor Line billed 11 poles against a PO for 8. The agent approves $10,000.00 and disputes $3,750.00.

---

## The approval gate

The tool spec says `send_email` must never run without a person approving that specific message. Here's how that's enforced:

- The AI only returns text. It has no access to `send_email`.
- `send_email` is called only from the approval step, after a named person approves.
- Any edit after approval cancels it, so the message has to be approved again.
- Every send is logged with the approver, the time, and the exact text.

`send_email` is a stub, as the spec requires. It logs the message and returns success. Nothing is actually emailed.

---

## How AI is used

- **The AI writes:** the summary and the dispute email, from the audit results.
- **Code decides:** matching, rules and every dollar amount.
- **Validation:** dollar figures in the AI draft are checked against the audit results. If one doesn't match, the draft is discarded and the template is used.
- **During the build:** I used AI to help read the files and write the code, then checked every disputed line and total by hand against the CSVs before trusting the output.

---

## Assumptions

The brief and the data left some things open. These are the calls I made:

- Only Completed jobs can be billed. If Riverton allows progress billing, In Progress lines would need a different rule.
- A cancelled job is disputed in full.
- Approved extra quantity would appear as an updated PO line. Change orders kept elsewhere aren't visible here.
- `4432-R2` is the same job as `04432`. The vendor's sheet drops the leading zero and adds a revision marker.
- Job numbers missing from both files (04412, 04424, 04425) are numbering gaps, not missing work.
- Dates are day first (24/03/2026 = 24 March).
- Riverton can pay the undisputed part of an invoice and hold the rest.

The full list, with what to say if a customer challenges one, is in `SE_Guide.pdf`.

---

## What's stubbed, and what's not supported

**Stubbed:**
- Sitetracker data comes from the CSV exports in `data/`, standing in for a live connection.
- `send_email` logs instead of sending.

**Not supported yet:**
- **Excel (.xlsx) invoices.** Small change: read with `pd.read_excel()` and reuse the same parsing.
- **PDF invoices.** Needs an extraction step plus a check that the lines add up to the invoice total, with failures sent to a person.
- **Other vendors' layouts** with different column names need a mapping step.

---

## Project structure

```
sitetracker-invoice-audit-agent/
├── app.py                  # Streamlit app: dashboard, audit steps, approval
├── data/
│   ├── CorridorLine_Invoice_MAR2026.csv
│   ├── sitetracker_jobs_export.csv
│   └── sitetracker_po_lines_export.csv
├── prompts/
│   └── system_prompt.txt   # The prompt, as plain text
├── tests/                  # Checks totals against hand-calculated numbers
├── .streamlit/config.toml  # Theme and hidden toolbar
├── .env.example            # Optional API key
├── requirements.txt
├── NOTES.md                # What broke, what I stubbed, what's next, AI usage
├── SE_Guide.pdf            # Sales Engineer handoff guide
└── README.md
```

---

## What I'd build next

- Read jobs and PO lines directly from Sitetracker, and write the dispute status back onto the invoice line.
- Track a monthly dispute rate per subcontractor for vendor reviews.
- Accept Excel and PDF invoices.

**What I'd never build:** auto-sending disputes or auto-rejecting invoices. Money and vendor relationships need a person.

---

## Tech stack

Python, pandas, Streamlit, Plotly, and the Anthropic API (optional).
