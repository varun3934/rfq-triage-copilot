import time
import streamlit as st
from backend.triage_engine import analyze_rfq

# Page Config
st.set_page_config(
    page_title="RFQ & Manufacturability Triage Co-Pilot",
    page_icon="⚙️",
    layout="wide",
)

# Sample RFQs for 1-Click Demo Testing
SAMPLE_RFQS = {
    "🔴 Red Flag: Tight Tolerance on FDM": (
        "Hi, we need 25 brackets made via FDM 3D printing in ABS. "
        "Critical mating holes require ±0.03 mm tolerance. Need this delivered in 5 days.\n"
        "Thanks, Rahul"
    ),
    "🟡 Yellow Flag: Missing CNC Specs": (
        "Hello team, please quote 40 units of our housing cover via CNC machining. "
        "We need delivery within 10 days. Let me know the pricing.\n"
        "Regards, Priya"
    ),
    "🟢 Green Flag: Complete Sheet Metal RFQ": (
        "Hi, looking for a quote for 100 laser-cut and bent enclosures in Sheet Metal, "
        "Material: SS304 (1.5 mm thick). Standard tolerance ISO 2768-m, brushed finish, "
        "with M4 PEM clinch nuts installed. Target lead time is 14 days.\n"
        "Best, Karthik"
    ),
    "🔴 Red Flag: Material vs. Process Mismatch": (
        "Can you SLA 3D print 10 custom heat sink blocks in Aluminum 6061? "
        "Tolerance ±0.1 mm, anodized black, needed in 7 days.\n"
        "- Vikram"
    ),
}

# Initialize session state for text area
if "rfq_input" not in st.session_state:
    st.session_state.rfq_input = SAMPLE_RFQS["🔴 Red Flag: Tight Tolerance on FDM"]

# Header
st.title("⚙️ RFQ & Manufacturability Triage Co-Pilot")
st.caption(
    "AI-assisted spec extraction + deterministic DFM feasibility checks for rapid prototyping & custom manufacturing."
)

# Sidebar: PM Context & Guardrails
with st.sidebar:
    st.header("Product Guardrails (v1)")
    st.markdown(
        """
        - **Zero-Guess Extraction:** Missing fields stay `null` instead of hallucinating defaults.
        - **Deterministic DFM Rules:** Hard engineering checks override LLM confidence.
        - **Supported Processes:** CNC Machining, FDM, SLA, SLS, Sheet Metal.
        """
    )
    st.divider()
    st.markdown("**Target North Star Metric**")
    st.metric(label="Review & Draft Time", value="< 2 min", delta="-90% vs. manual 20 min")

# Main Two-Column Layout
left_col, right_col = st.columns([1, 1.15], gap="large")

with left_col:
    st.subheader("1. Incoming Customer RFQ")
    st.markdown("**Quick-Load Test Scenarios:**")

    btn_cols = st.columns(2)
    sample_items = list(SAMPLE_RFQS.items())
    for idx, (label, text) in enumerate(sample_items):
        with btn_cols[idx % 2]:
            if st.button(label, use_container_width=True):
                st.session_state.rfq_input = text

    rfq_text = st.text_area(
        "Paste raw customer email or RFQ text below:",
        key="rfq_input",
        height=210,
        placeholder="Paste customer RFQ email here...",
    )

    run_btn = st.button("Run Triage Analysis", type="primary", use_container_width=True)

with right_col:
    st.subheader("2. Quote-Readiness Assessment")

    if run_btn:
        if not rfq_text.strip():
            st.warning("Please enter or select an RFQ before running triage.")
        else:
            with st.spinner("Extracting specs & validating DFM rules..."):
                start_time = time.perf_counter()
                try:
                    result = analyze_rfq(rfq_text)
                    latency = time.perf_counter() - start_time
                except Exception as e:
                    st.error(f"Triage failed: {e}")
                    st.stop()

            status = result["status"]
            label = result["status_label"]

            # Status Banner + Latency Metric
            banner_col, metric_col = st.columns([3, 1])
            with banner_col:
                if status == "GREEN":
                    st.success(f"**GREEN — {label}**")
                elif status == "YELLOW":
                    st.warning(f"**YELLOW — {label}**")
                else:
                    st.error(f"**RED — {label}**")
            with metric_col:
                st.metric("Latency", f"{latency:.2f}s")

            # Alerts Section
            if result["red_flags"]:
                st.markdown("#### 🚨 Engineering & Feasibility Flags")
                for flag in result["red_flags"]:
                    st.error(flag)

            if result["missing_critical"] or result["missing_recommended"]:
                st.markdown("#### 📋 Missing Information Checklist")
                for item in result["missing_critical"]:
                    st.markdown(f"- 🔴 **Required:** {item}")
                for item in result["missing_recommended"]:
                    st.markdown(f"- 🟡 **Recommended:** {item}")

            # Extracted Specs Table
            st.markdown("#### 🔍 Extracted Specifications")
            ext = result["extracted"]
            spec_rows = [
                {"Parameter": "Manufacturing Process", "Extracted Value": ext["process"]},
                {"Parameter": "Material & Grade", "Extracted Value": ext["material"] or "⚠️ Missing"},
                {"Parameter": "Order Quantity", "Extracted Value": str(ext["quantity"]) if ext["quantity"] else "⚠️ Missing"},
                {"Parameter": "Dimensional Tolerances", "Extracted Value": ext["tolerances"] or "— Not Specified"},
                {"Parameter": "Surface Finish", "Extracted Value": ext["surface_finish"] or "— Not Specified"},
                {"Parameter": "Post-Processing / Hardware", "Extracted Value": ext["post_processing"] or "— None"},
                {"Parameter": "Target Lead Time", "Extracted Value": f"{ext['target_lead_time_days']} days" if ext["target_lead_time_days"] else "— Not Specified"},
            ]
            st.table(spec_rows)

            # Actionable Clarification Email
            st.markdown("#### ✉️ Customer Response Draft (One-Click Copy)")
            st.code(result["clarification_email"], language="text")
    else:
        st.info("Select a sample RFQ on the left (or paste your own) and click **Run Triage Analysis**.")