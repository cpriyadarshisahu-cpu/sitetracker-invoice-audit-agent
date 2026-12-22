import re
import json
import html
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# ==========================================
# 1. MOCK TOOL SPECIFICATION (send_email)
# ==========================================
def send_email(to: str, subject: str, body: str) -> dict:
    """
    Mock email tool adhering strictly to send_email_tool_spec.md.
    Logs payload locally and returns success message object.
    """
    log_payload = {
        "event": "EMAIL_SIMULATED",
        "to": to,
        "subject": subject,
        "body_length": len(body),
        "status": "simulated"
    }
    print("[TOOL EXECUTION] send_email payload:", json.dumps(log_payload, indent=2))
    return {"status": "simulated", "message_id": "mock_8841"}


# ==========================================
# 2. UPDATED RECONCILIATION ENGINE
# ==========================================
def normalize_job_ref(ref):
    """
    RULE 3: Normalize Job Ref by stripping any '-R<number>' suffix
    and left-padding numbers to 5 digits before prepending 'JOB-'.
    Example: '4439-R2' -> 'JOB-04439', '04401' -> 'JOB-04401'.
    """
    if pd.isna(ref):
        return ""
    ref_str = str(ref).strip()
    # Strip revision tags like -R2, -R1, etc.
    clean_ref = re.sub(r'-R\d+$', '', ref_str, flags=re.IGNORECASE)
    
    if clean_ref.startswith("JOB-"):
        return clean_ref
    if clean_ref.isdigit():
        return f"JOB-{clean_ref.zfill(5)}"
    return f"JOB-{clean_ref}"

def resolve_data_path(filename: str) -> Path:
    """Find a source CSV beside the app, in its parent, or in the current directory."""
    app_dir = Path(__file__).resolve().parent
    search_dirs = (Path.cwd(), app_dir, app_dir.parent, Path("/workspace/knowledge"))
    for directory in search_dirs:
        path = directory / filename
        if path.is_file():
            return path

    searched_paths = ", ".join(str(directory / filename) for directory in search_dirs)
    raise FileNotFoundError(f"Required CSV file '{filename}' not found. Checked: {searched_paths}")


def run_reconciliation():
    """
    Executes the 3-bucket financial audit matching Corridor Line Invoice
    against Sitetracker Jobs and PO Line exports.
    """
    invoice_path = resolve_data_path("CorridorLine_Invoice_MAR2026.csv")
    jobs_path = resolve_data_path("sitetracker_jobs_export.csv")
    pos_path = resolve_data_path("sitetracker_po_lines_export.csv")

    # Load data
    inv = pd.read_csv(invoice_path, skiprows=6).dropna(how="all")
    inv = inv[inv["Job Ref"].notnull()].copy()
    
    jobs = pd.read_csv(jobs_path)
    pos = pd.read_csv(pos_path)

    # Normalize Job Ref across datasets
    inv["Normalized_Job_Num"] = inv["Job Ref"].apply(normalize_job_ref)

    # Merge Invoice with Sitetracker Jobs and PO Lines
    merged = inv.merge(jobs, left_on="Normalized_Job_Num", right_on="sitetracker__Job_Number__c", how="left")
    merged = merged.merge(pos, left_on="Normalized_Job_Num", right_on="sitetracker__st_Job__r.sitetracker__Job_Number__c", how="left", suffixes=("_inv", "_po"))

    disputed_lines = []
    check_internal_lines = []
    approved_lines = []

    for idx, row in merged.iterrows():
        line_no = idx + 1
        job_ref = row["Job Ref"]
        job_num = row["Normalized_Job_Num"]
        location = row["Location"]
        work_item = row["Work Item"]
        inv_qty = float(row["Qty"])
        inv_rate = float(row["Rate"])
        inv_total = float(row["Line Total"])
        
        status = row["sitetracker__Job_Status__c"]
        actual_end = row.get("sitetracker__Actual_End__c")
        comp_date = row.get("sitetracker__st_Job_Completion_Date__c")
        
        po_qty = float(row["sitetracker__Quantity__c"]) if pd.notna(row["sitetracker__Quantity__c"]) else None
        po_rate = float(row["sitetracker__Unit_Price__c"]) if pd.notna(row["sitetracker__Unit_Price__c"]) else None
        
        has_end_date = pd.notna(actual_end) or pd.notna(comp_date)
        
        # RULE 2: In Progress with Actual End / Completion Date -> Check Internally
        if status == "In Progress" and has_end_date:
            check_internal_lines.append({
                "Line": line_no,
                "Job Ref": job_ref,
                "Job Number": job_num,
                "Location": location,
                "Work Item": work_item,
                "Billed Amount": inv_total,
                "Status": status,
                "Actual End": actual_end,
                "Completion Date": comp_date,
                "Reason": "Completed in field (has end/completion date) but status is 'In Progress' in Sitetracker."
            })
            continue

        # Check for status issues or missing jobs
        is_completed = (status == "Completed")
        status_issue = None if is_completed else (f"Job Status is '{status}'" if pd.notna(status) else "Job Not Found in Sitetracker")

        # RULE 1: Quantity overrun on Completed jobs -> dispute only (billed_qty - po_qty) * rate
        overbilled_qty = 0.0
        disputed_amount = 0.0
        approved_amount = inv_total

        if is_completed and po_qty is not None and inv_qty > po_qty:
            overbilled_qty = inv_qty - po_qty
            disputed_amount = overbilled_qty * inv_rate
            approved_amount = inv_total - disputed_amount
        elif not is_completed:
            disputed_amount = inv_total
            approved_amount = 0.0

        line_record = {
            "Line": line_no,
            "Job Ref": job_ref,
            "Job Number": job_num,
            "Location": location,
            "Work Item": work_item,
            "Billed Amount": inv_total,
            "Approved Amount": approved_amount,
            "Disputed Amount": disputed_amount,
            "Status": status if pd.notna(status) else "MISSING"
        }

        if not is_completed:
            line_record["Reason"] = status_issue
            disputed_lines.append(line_record)
        elif disputed_amount > 0:
            line_record["Reason"] = f"Quantity Overrun: Billed {inv_qty:g} vs PO {po_qty:g} (Disputed {overbilled_qty:g} @ ${inv_rate:.2f})"
            disputed_lines.append(line_record)
            # Add approved base portion to approved list
            approved_record = line_record.copy()
            approved_record["Reason"] = f"Approved Base PO Scope ({po_qty:g} @ ${inv_rate:.2f})"
            approved_lines.append(approved_record)
        else:
            line_record["Reason"] = "Verified Completed within PO scope"
            approved_lines.append(line_record)

    df_approved = pd.DataFrame(approved_lines)
    df_disputed = pd.DataFrame(disputed_lines)
    df_check = pd.DataFrame(check_internal_lines)
    
    return df_approved, df_disputed, df_check, inv["Line Total"].sum()


# ==========================================
# 3. STREAMLIT UI & HUMAN APPROVAL GATE
# ==========================================
if __name__ == "__main__":
    st.set_page_config(page_title="Riverton Construction Invoice Auditor", layout="wide")
    st.markdown("""
    <style>
    /* Import Inter Font */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    
    html, body, [data-testid="stAppViewContainer"] {
        font-family: 'Inter', sans-serif;
        background-color: #F7F8FA;
        color: #1E2A44;
    }
    
    /* Hide Streamlit Header, Footer, and Main Menu */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header[data-testid="stHeader"] {display:none;}
    .stDeployButton {display:none;}
    
    /* Main Container Padding */
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }

    /* Custom Card Container Styling */
    .saas-card {
        background-color: #FFFFFF;
        border-radius: 12px;
        padding: 1.25rem;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05), 0 1px 2px rgba(0, 0, 0, 0.03);
        border: 1px solid #E5E7EB;
        margin-bottom: 1rem;
    }
    
    /* KPI Card Specifics */
    .kpi-title {
        font-size: 0.85rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #6B7280;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.85rem;
        font-weight: 700;
        line-height: 1.2;
        margin-bottom: 0.25rem;
    }
    .kpi-sub {
        font-size: 0.8rem;
        font-weight: 500;
        color: #4B5563;
    }
    
    /* Status Colors */
    .kpi-grey { border-left: 5px solid #6B7280; }
    .kpi-green { border-left: 5px solid #10B981; background-color: #F0FDF4; }
    .kpi-amber { border-left: 5px solid #F59E0B; background-color: #FEF3C7; }
    .kpi-red { border-left: 5px solid #EF4444; background-color: #FEF2F2; }
    
    /* Hero Alert Banner */
    .hero-banner {
        background-color: #FEF2F2;
        border: 1px solid #FCA5A5;
        border-left: 6px solid #EF4444;
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-bottom: 1.5rem;
    }
    .hero-title {
        font-size: 1.05rem;
        font-weight: 700;
        color: #991B1B;
        margin-bottom: 0.25rem;
    }
    .hero-amount {
        display: block;
        font-size: 40px;
        font-weight: 700;
        line-height: 1.1;
    }
    .hero-body {
        font-size: 0.92rem;
        color: #7F1D1D;
    }
    </style>
""", unsafe_allow_html=True)

    # --- SLIM METADATA HEADER & HERO BANNER ---
    df_approved, df_disputed, df_check, total_invoiced = run_reconciliation()

    all_invoice_lines = pd.concat(
        [df_approved, df_disputed, df_check],
        ignore_index=True
    ).drop_duplicates("Line")
    invoice_line_count = int(all_invoice_lines["Line"].nunique())

    site_line_items = all_invoice_lines.dropna(subset=["Location"])
    site_jobs = (
        site_line_items.dropna(subset=["Job Number"])
        .drop_duplicates(["Location", "Job Number"])
    )
    site_summary = site_line_items.groupby("Location").agg(
        billed_amount=("Billed Amount", "sum")
    )
    site_summary["job_count"] = site_jobs.groupby("Location")["Job Number"].nunique()
    site_summary["finished_count"] = (
        site_jobs.assign(is_finished=site_jobs["Status"].eq("Completed"))
        .groupby("Location")["is_finished"]
        .sum()
    )
    site_summary[["job_count", "finished_count"]] = (
        site_summary[["job_count", "finished_count"]].fillna(0).astype(int)
    )

    no_finished_jobs = site_summary[site_summary["finished_count"] == 0]
    hero_sites = no_finished_jobs if not no_finished_jobs.empty else site_summary
    if not hero_sites.empty:
        hero_site = str(hero_sites["billed_amount"].idxmax())
        hero_site_stats = hero_sites.loc[hero_site]
        hero_amount = float(hero_site_stats["billed_amount"])
        hero_job_count = int(hero_site_stats["job_count"])
        hero_finished_count = int(hero_site_stats["finished_count"])
        hero_jobs = site_jobs[site_jobs["Location"] == hero_site]
        status_counts = hero_jobs["Status"].value_counts()
        status_breakdown = ", ".join(
            f"{count} {status}" for status, count in status_counts.items()
        ) or "No job statuses available"
        if hero_finished_count == 0:
            hero_status_sentence = f"None of its {hero_job_count} jobs is finished."
        else:
            hero_status_sentence = (
                f"{hero_finished_count} of its {hero_job_count} jobs are finished."
            )
    else:
        hero_site = "No site data"
        hero_amount = 0.0
        hero_job_count = 0
        hero_status_sentence = "No jobs are available."
        status_breakdown = "No job statuses available"

    st.markdown(f"""
    <div style="display: flex; justify-content: space-between; align-items: center; padding-bottom: 0.75rem; border-bottom: 1px solid #E5E7EB; margin-bottom: 1.25rem;">
        <div>
            <span style="font-weight: 700; font-size: 1.1rem; color: #1E2A44;">RIVERTON BROADBAND PARTNERS</span>
            <span style="color: #9CA3AF; margin: 0 0.5rem;">|</span>
            <span style="font-size: 0.9rem; color: #4B5563; font-weight: 500;">Invoice Audit Gateway</span>
        </div>
        <div style="font-size: 0.82rem; color: #6B7280; background: #EDF2F7; padding: 0.35rem 0.75rem; border-radius: 6px;">
            <b>Invoice:</b> CLC-26-0342 &nbsp;•&nbsp; <b>PO:</b> PO-2026-0117 &nbsp;•&nbsp; <b>Vendor:</b> Corridor Line Construction
        </div>
    </div>
    
    <div class="hero-banner">
        <div class="hero-title"><span class="hero-amount">${hero_amount:,.2f}</span> billed at site {html.escape(hero_site)}. {hero_status_sentence}</div>
        <div class="hero-body">Status breakdown: {html.escape(status_breakdown)}</div>
    </div>
    """, unsafe_allow_html=True)

    disputed_total = df_disputed["Disputed Amount"].sum()
    check_total = df_check["Billed Amount"].sum()
    approved_total = df_approved["Approved Amount"].sum()

    fully_approved_count = int(
        df_approved.loc[df_approved["Disputed Amount"].eq(0), "Line"].nunique()
    )
    partial_po_count = int(
        df_approved.loc[df_approved["Disputed Amount"].gt(0), "Line"].nunique()
    )
    internal_line_count = int(df_check["Line"].nunique())
    disputed_line_count = int(df_disputed["Line"].nunique())
    pct_disputed = disputed_total / total_invoiced * 100 if total_invoiced else 0.0

k1, k2, k3, k4 = st.columns(4)

with k1:
    st.markdown(f"""
        <div class="saas-card kpi-grey">
            <div class="kpi-title">Total Invoiced</div>
            <div class="kpi-value">${total_invoiced:,.2f}</div>
            <div class="kpi-sub">{invoice_line_count} line items submitted</div>
        </div>
    """, unsafe_allow_html=True)

with k2:
    st.markdown(f"""
        <div class="saas-card kpi-green">
            <div class="kpi-title" style="color: #065F46;">Safe to Pay</div>
            <div class="kpi-value" style="color: #047857;">${approved_total:,.2f}</div>
            <div class="kpi-sub" style="color: #065F46;">{fully_approved_count} lines in full + {partial_po_count} lines up to PO quantity</div>
        </div>
    """, unsafe_allow_html=True)

with k3:
    st.markdown(f"""
        <div class="saas-card kpi-amber">
            <div class="kpi-title" style="color: #92400E;">Check Internally</div>
            <div class="kpi-value" style="color: #B45309;">${check_total:,.2f}</div>
            <div class="kpi-sub" style="color: #92400E;">{internal_line_count} lines · status and dates conflict</div>
        </div>
    """, unsafe_allow_html=True)

with k4:
    st.markdown(f"""
        <div class="saas-card kpi-red">
            <div class="kpi-title" style="color: #991B1B;">Vendor Disputed</div>
            <div class="kpi-value" style="color: #DC2626;">${disputed_total:,.2f}</div>
            <div class="kpi-sub" style="color: #991B1B;">{disputed_line_count} lines ({pct_disputed:.1f}% of total billed)</div>
        </div>
    """, unsafe_allow_html=True)

split_values = pd.DataFrame({
    "Status": ["Safe to Pay", "Check Internally", "Vendor Disputed"],
    "Amount": [approved_total, check_total, disputed_total],
})
split_values["Share"] = split_values["Amount"] / total_invoiced if total_invoiced else 0.0
split_values["Label"] = split_values.apply(
    lambda row: f"${row['Amount']:,.2f}<br>{row['Share']:.1%}",
    axis=1,
)
split_values["Category"] = "Invoice"
fig_split = px.bar(
    split_values,
    x="Amount",
    y="Category",
    color="Status",
    text="Label",
    orientation="h",
    category_orders={"Status": ["Safe to Pay", "Check Internally", "Vendor Disputed"]},
    color_discrete_map={
        "Safe to Pay": "#047857",
        "Check Internally": "#B45309",
        "Vendor Disputed": "#B91C1C",
    },
    height=80,
)
fig_split.update_traces(
    textposition="inside",
    insidetextanchor="middle",
    textfont={"size": 9, "color": "white"},
    constraintext="none",
)
fig_split.update_layout(
    barmode="stack",
    showlegend=False,
    bargap=0.375,
    margin=dict(l=0, r=0, t=0, b=0),
    xaxis=dict(range=[0, total_invoiced or 1], title="", showticklabels=False),
    yaxis=dict(title="", showticklabels=False),
)
st.plotly_chart(
    fig_split,
    width="stretch",
    config={"displayModeBar": False},
    alt="Invoice amounts split between approved, internal review, and disputed categories.",
)

st.subheader("Disputed dollars by site location", anchor=False)
site_disp = df_disputed.groupby("Location")["Disputed Amount"].sum().reset_index()
site_disp = site_disp.sort_values(by="Disputed Amount", ascending=True)
site_max_value = float(site_disp["Disputed Amount"].max()) if not site_disp.empty else 0.0

if not site_disp.empty:
    fig_site = px.bar(
        site_disp,
        y="Location",
        x="Disputed Amount",
        orientation="h",
        text_auto="$,.2f",
        color_discrete_sequence=["#EF4444"],
        height=160,
    )
    fig_site.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        xaxis=dict(
            range=[0, site_max_value * 1.25],
            title="",
            showticklabels=False,
        ),
        yaxis=dict(title=""),
        showlegend=False,
    )
    fig_site.update_traces(textposition="outside")
    st.plotly_chart(
        fig_site,
        width="stretch",
        config={"displayModeBar": False},
        alt="Disputed invoice dollars by site location, with labels fully visible.",
    )

# --- 4-STEP PROGRESS WORKFLOW NAVIGATION ---
if "workflow_step" not in st.session_state:
    st.session_state.workflow_step = 1

st.divider()

# Render Step Buttons
s1, s2, s3, s4 = st.columns(4)
with s1:
    if st.button("1. Audit Review", width="stretch", type="primary" if st.session_state.workflow_step == 1 else "secondary"):
        st.session_state.workflow_step = 1
        # --- STEP 1: AUDIT REVIEW TABLES ---
if st.session_state.workflow_step == 1:
    st.subheader("Step 1: Detailed Line Item Audit", anchor=False)

    all_locations = pd.concat(
        [df_disputed["Location"], df_check["Location"], df_approved["Location"]],
        ignore_index=True
    ).dropna().astype(str).unique()
    filter_site = st.selectbox(
        "Filter Audit Views by Site Location:",
        ["All Sites", *sorted(all_locations)]
    )
    
    t_disp, t_check, t_app = st.tabs([
        f"⚠️ Disputed Items ({disputed_line_count} Lines)",
        f"🔍 Check Internally ({internal_line_count} Lines)",
        "✅ Approved Base Scope",
    ])

    def format_table(df, site_filter):
        df_curr = df.copy()
        if site_filter != "All Sites":
            df_curr = df_curr[df_curr["Location"] == site_filter]
        
        # Remove raw index / Line column
        cols = [c for c in ["Job Ref", "Location", "Work Item", "Billed Amount", "Approved Amount", "Disputed Amount", "Status", "Reason"] if c in df_curr.columns]
        df_display = df_curr[cols].copy()
        
        # Format money columns
        for m_col in ["Billed Amount", "Approved Amount", "Disputed Amount"]:
            if m_col in df_display.columns:
                df_display[m_col] = df_display[m_col].apply(lambda x: f"${x:,.2f}")
                
        return df_display

    with t_disp:
        st.warning(f"Displaying **{disputed_line_count} disputed lines** totaling **${disputed_total:,.2f}** in vendor leakage.")
        st.dataframe(
            format_table(df_disputed, filter_site),
            width="stretch",
            hide_index=True,
            alt="Disputed invoice lines filtered by site, with amounts and reasons.",
        )

    with t_check:
        st.info(f"Displaying **{internal_line_count} internal review lines** totaling **${check_total:,.2f}** (completed in field, pending Sitetracker status update).")
        st.dataframe(
            format_table(df_check, filter_site),
            width="stretch",
            hide_index=True,
            alt="Internal-review invoice lines filtered by site, with status and completion dates.",
        )

    with t_app:
        st.success(f"Displaying verified completed work within contracted PO scope totaling **${approved_total:,.2f}**.")
        st.dataframe(
            format_table(df_approved, filter_site),
            width="stretch",
            hide_index=True,
            alt="Approved invoice amounts filtered by site, including PO-scope quantities.",
        )

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Proceed to Step 2: Message Draft ➔", type="primary"):
        st.session_state.workflow_step = 2
        st.rerun()
with s2:
    if st.button("2. Message Draft", width="stretch", type="primary" if st.session_state.workflow_step == 2 else "secondary"):
        st.session_state.workflow_step = 2
with s3:
    if st.button("3. Human Approval", width="stretch", type="primary" if st.session_state.workflow_step == 3 else "secondary"):
        st.session_state.workflow_step = 3
with s4:
    mock_completed = st.session_state.get("mock_completed", False)
    if st.button("4. Process Complete", width="stretch", type="primary" if st.session_state.workflow_step == 4 else "secondary", disabled=not mock_completed):
        st.session_state.workflow_step = 4

tab1, tab2, tab3, tab4 = st.tabs([
    f"⚠️ Disputed Items (${disputed_total:,.2f} - {disputed_line_count} lines)",
    f"🔍 Check Internally (${check_total:,.2f} - {internal_line_count} lines)",
    f"✅ Approved Items (${approved_total:,.2f})",
    "📧 Vendor Dispute Email"
])

with tab1:
    st.subheader("Line Items Flagged for Vendor Dispute", anchor=False)
    st.warning(f"Disputing **${disputed_total:,.2f}** across {disputed_line_count} line items.")
    st.dataframe(
        df_disputed,
        width="stretch",
        alt="Disputed invoice lines with billed and disputed amounts, status, and reasons.",
    )

with tab2:
    st.subheader("Internal PM Review Bucket ('Check Internally')", anchor=False)
    st.info(f"These {internal_line_count} lines are marked 'In Progress' in Sitetracker but have field completion dates. **Excluded from vendor email.**")
    st.dataframe(
        df_check,
        width="stretch",
        alt="Invoice lines held for internal review because job status and completion dates conflict.",
    )

with tab3:
    st.subheader("Approved Line Items & Base Scope", anchor=False)
    st.success(f"Verified **${approved_total:,.2f}** in completed work matching PO scope.")
    st.dataframe(
        df_approved,
        width="stretch",
        alt="Approved invoice line amounts, including approved portions within PO scope.",
    )

with tab4:
    st.subheader("Human-in-the-Loop Vendor Email Review", anchor=False)
    
    email_body_template = f"""Dear Corridor Line Accounts Payable,

We have completed the Sitetracker automated reconciliation for Invoice CLC-26-0342 (Period 01-Mar-2026 to 31-Mar-2026, PO PO-2026-0117).

RECONCILIATION FINANCIAL SUMMARY:
- Total Invoiced Amount: ${total_invoiced:,.2f}
- Approved Amount: ${approved_total:,.2f}
- Total Disputed Amount: ${disputed_total:,.2f} (11 line items)
* Note: Internal review items (${check_total:,.2f}) are being verified internally and are excluded from this notice.

ITEMIZED VENDOR DISPUTES:

1. Uncompleted / Unauthorized Field Jobs (${sum(r['Disputed Amount'] for _, r in df_disputed.iterrows() if 'Quantity Overrun' not in str(r['Reason'])):,.2f}):
   - JOB-04426 ($2,775.00) - Job Status: In Progress
   - JOB-04427 ($8,410.00) - Job Status: Scheduled
   - JOB-04428 ($1,972.00) - Job Status: Scheduled
   - JOB-04429 ($15,000.00) - Job Status: In Progress
   - JOB-04430 ($4,450.00) - Job Status: Unassigned
   - JOB-04431 ($3,915.00) - Job Status: In Progress
   - JOB-04432 ($1,700.00) - Job Status: Scheduled
   - JOB-04438 ($1,830.00) - Job Status: Cancelled

2. Quantity Overruns Exceeding PO Scope (${sum(r['Disputed Amount'] for _, r in df_disputed.iterrows() if 'Quantity Overrun' in str(r['Reason'])):,.2f}):
   - JOB-04435: Billed 1,140 FT vs PO 900 FT -> Disputed 240 FT @ $3.40/FT ($816.00)
   - JOB-04436: Billed 975 FT vs PO 900 FT -> Disputed 75 FT @ $14.50/FT ($1,087.50)
   - JOB-04437: Billed 11 EA vs PO 8 EA -> Disputed 3 EA @ $1,250.00/EA ($3,750.00)

ACTION REQUIRED:
Please adjust the disputed line items or submit approved PO Change Orders in Sitetracker before re-issuing an invoice for ${approved_total:,.2f}.

Sincerely,
Riverton Broadband Partners Construction Program Team
"""
    if "email_body" not in st.session_state:
        st.session_state.email_body = email_body_template
    if "is_approved" not in st.session_state:
        st.session_state.is_approved = False
    if "email_sent" not in st.session_state:
        st.session_state.email_sent = False
    if "mock_completed" not in st.session_state:
        st.session_state.mock_completed = False

    to_field = st.text_input("To:", value="ap@corridorline.example")
    subj_field = st.text_input("Subject:", value="Dispute Notice: Corridor Line Invoice CLC-26-0342 (March 2026)")
    st.text_area("Dispute Email Body:", value=st.session_state.email_body, height=320, disabled=True)
    st.info("Email delivery is currently a local mock. Use Step 3 to record an approval simulation; no email or Sitetracker update will occur.")
    if st.button("Review in Step 3"):
        st.session_state.workflow_step = 3
        st.rerun()

if st.session_state.workflow_step == 2:
    st.subheader("Step 2: Vendor Dispute Message Draft", anchor=False)
    st.info("The agent drafted the dispute email below based on audit findings. You can preview or edit the text before submitting for approval.")

    allow_edit = st.checkbox("✏️ Unlock Message Editor", value=False)

    if allow_edit:
        new_body = st.text_area(
            "Edit Email Body:",
            value=st.session_state.email_body,
            height=320,
            key="step2_email_body"
        )
        if new_body != st.session_state.email_body:
            st.session_state.email_body = new_body
            st.session_state.is_approved = False
            st.session_state.email_sent = False
            st.session_state.mock_completed = False
    else:
        st.text_area(
            "Email preview:",
            value=(
                "To: ap@corridorline.example\n"
                "Subject: Dispute Notice: Corridor Line Invoice CLC-26-0342 (March 2026)\n\n"
                f"{st.session_state.email_body}"
            ),
            height=320,
            disabled=True
        )

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Proceed to Step 3: Human Approval ➔", type="primary"):
        st.session_state.workflow_step = 3
        st.rerun()

if st.session_state.workflow_step == 3:
    st.subheader("Step 3: Executive Human Approval & Gate", anchor=False)
    st.markdown(f"""
        <div class="saas-card" style="background-color: #F8FAFC; border-left: 5px solid #1E2A44;">
            <div style="font-weight: 700; font-size: 1rem; color: #1E2A44; margin-bottom: 0.5rem;">📋 Executive Briefing for VP of Construction</div>
            <div style="font-size: 0.9rem; color: #334155;">
                • <b>Invoice Reviewed:</b> CLC-26-0342 (${total_invoiced:,.2f})<br>
                • <b>Recommended Vendor Payment:</b> <b>${approved_total:,.2f}</b><br>
                • <b>Vendor Dispute Total:</b> <b>${disputed_total:,.2f}</b> ({len(df_disputed)} lines)<br>
                • <b>Internal Review Bucket:</b> <b>${check_total:,.2f}</b> ({len(df_check)} lines)
            </div>
        </div>
    """, unsafe_allow_html=True)
    st.warning("The email sender is a local mock. Approving below only records a simulation; it does not email the vendor or update Sitetracker.")

    if not st.session_state.mock_completed:
        if st.button("Approve & Run Mock Email", type="primary", width="stretch"):
            response = send_email(
                "ap@corridorline.example",
                "Dispute Notice: Corridor Line Invoice CLC-26-0342 (March 2026)",
                st.session_state.email_body
            )
            if response.get("status") == "simulated":
                st.session_state.is_approved = True
                st.session_state.email_sent = False
                st.session_state.mock_completed = True
                st.session_state.msg_id = response["message_id"]
                st.session_state.mock_completed_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
                st.session_state.mock_confirmation_celebrated = False
                st.session_state.workflow_step = 4
                st.rerun()
            st.error("Mock email simulation did not complete.")
    else:
        st.success("Approval simulation already recorded. No email was delivered.")
        if st.button("View Mock Audit Trail ➔", type="primary"):
            st.session_state.workflow_step = 4
            st.rerun()

if st.session_state.workflow_step == 4:
    st.subheader("Step 4: Approval Audit Trail & Confirmation", anchor=False)
    if st.session_state.get("mock_completed", False):
        msg_id = st.session_state.get("msg_id", "mock_8841")
        completed_at = st.session_state.get("mock_completed_at", "Timestamp unavailable")
        st.markdown(f"""
            <div class="saas-card" style="border-left: 6px solid #F59E0B; background-color: #FFFBEB;">
                <div style="font-size: 1.2rem; font-weight: 700; color: #92400E; margin-bottom: 0.5rem;">APPROVAL SIMULATION RECORDED — NOT DISPATCHED</div>
                <div style="font-size: 0.9rem; color: #78350F;">
                    <b>Reference:</b> <code>{msg_id}</code><br>
                    <b>Recipient configured:</b> <code>ap@corridorline.example</code><br>
                    <b>Approval gate:</b> Passed in the local app<br>
                    <b>Timestamp:</b> {completed_at}<br>
                    <b>Audit action:</b> Mock payload recorded locally only.
                </div>
            </div>
        """, unsafe_allow_html=True)
        st.warning("No email was delivered, and no transaction or hold flag was recorded in Sitetracker.")
        if not st.session_state.get("mock_confirmation_celebrated", False):
            st.balloons()
            st.session_state.mock_confirmation_celebrated = True
    else:
        st.warning("No approval simulation has been recorded yet.")