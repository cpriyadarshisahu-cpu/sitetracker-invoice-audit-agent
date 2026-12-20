# 5-Minute Screen Recording & SE Demo Script
**Roleplay Persona:** Sales Engineer / AI Demo Engineer presenting to **VP of Construction (Riverton Broadband Partners)**  
**Target Video Duration:** 4 minutes 30 seconds (Max 5 minutes)  

---

## ⏱️ Minute 0:00 - 0:45 | The Hook & Executive Problem Statement

**[Visual: Display Streamlit App Title Screen — "Riverton Metro FTTH Construction Job Tracking Data"]**

**Narrator / SE Speaking:**
> *"Hi everyone. Today I'm excited to show you how Riverton Broadband Partners is solving one of the costliest leakage problems in telecom construction: subcontractor invoice reconciliation.*
>
> *Right now, Corridor Line Construction submits monthly spreadsheet invoices covering dozens of FTTH jobs. Because manual cross-checking against Sitetracker takes hours, project coordinators are forced to spot-check large items and approve the rest. Riverton’s VP of Construction suspects they’re paying for work that hasn't been done—and she’s right.*
>
> *We built a Sitetracker AI Audit Agent that automatically reconciles monthly subcontractor invoices against real-time Sitetracker job statuses and PO agreed scopes in under 5 seconds."*

---

## ⏱️ Minute 0:45 - 2:00 | Live Audit & The "Executive Aha!" Moment

**[Visual: Click "Run Reconciliation" / Highlight the 4 Top Executive KPI Cards]**

**Narrator / SE Speaking:**
> *"Let's run Corridor Line's March 2026 invoice through the agent. Total billed amount: **$172,929.50** across 40 line items.*
>
> *Look at the immediate executive summary: out of $172k billed, the agent verified and approved **$116,751.50** across 27 complete lines + 3 base PO line portions. It caught **$45,705.50 in disputed charges** across 11 line items, and routed **$10,472.50 across 2 lines** into an internal PM review bucket.*
>
> *That catches over $45,000 in vendor leakage before a single dollar leaves Riverton’s bank account."*

---

## ⏱️ Minute 2:00 - 3:30 | Deep Dive into Discrepancy Categories

**[Visual: Switch to Tab 1 — "⚠️ Disputed Items (11)". Scroll through flagged table.]**

**Narrator / SE Speaking:**
> *"Let me show you how smart this audit is. The agent categorizes discrepancies into three core risk areas:*
>
> 1. **Billed Work Not Completed ($33,747.00 at Site RVT-036 alone):** *Corridor Line billed for jobs that Sitetracker shows are still 'In Progress', 'Scheduled', or 'Unassigned'. At Site RVT-036 (Two Rivers), 5 jobs were billed but zero are finished!*
> 2. **Unapproved Quantity Overruns ($5,653.50 total overbilled delta):** *On JOB-04437, Corridor Line billed for 11 units, but the contracted PO Line capped scope at 8 units. We dispute only the 3-unit excess delta ($3,750), while approving the base PO scope.*
> 3. **Internal Review Bucket ($10,472.50):** *Two lines (JOB-04433 & JOB-04434) are completed in the field but marked 'In Progress' in Sitetracker. They are routed to internal PM review and excluded from vendor dispute emails.*
>
> *Without this agent, Riverton would have leaked tens of thousands of dollars this month alone."*

---

## ⏱️ Minute 3:30 - 4:30 | Human-in-the-Loop Governance & Email Dispatch

**[Visual: Switch to Step 3 — "Human Approval Gate"]**

**Narrator / SE Speaking:**
> *"Now, how do we handle vendor communications? We don't want an AI autonomously sending unvetted emails. Safety and human governance are built into the core architecture.*
>
> *The agent automatically constructs an itemized dispute email to Corridor Line’s billing contact (`ap@corridorline.example`), breaking down the exact mathematical deltas, uncompleted job refs, and required actions.*
>
> *Notice that the email is physically locked behind a Human Approval Gate. The `send_email` tool cannot execute without a human clicking this button.*
>
> *I review the drafted email, click **'Approve & Send Dispute Email'**... and the tool executes, logging the payload and returning Message ID `msg_8841`."*

---

## ⏱️ Minute 4:30 - 5:00 | Wrap Up & Handoff Summary

**[Visual: Return to Main Summary View]**

**Narrator / SE Speaking:**
> *"In less than 5 minutes, Riverton caught over $45,000 in potential financial leakage, maintained total human control over vendor relations, and gave the VP of Construction total visibility into vendor billing integrity.*
>
> *The entire application is containerized, runs with a single command, and is ready for any Sales Engineer to present live to prospective clients. Thank you!"*
