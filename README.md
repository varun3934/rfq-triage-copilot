# ⚙️ RFQ & Manufacturability Triage Co-Pilot

An AI-assisted quoting workflow tool built for rapid-prototyping and custom manufacturing Applications Engineers. It converts unstructured customer RFQ emails into structured technical specs, runs deterministic Design-for-Manufacturability (DFM) checks, and drafts ready-to-send customer clarification emails.

🔗 **Live Demo:** [Add your Streamlit Cloud URL here after Step 3]  
📄 **Product Requirements:** See [`PRD.md`](./PRD.md)  
📊 **Evaluation Logs:** See [`eval_results.csv`](./eval_results.csv)

---

### 1. Problem & Opportunity
In custom manufacturing (CNC Machining, 3D Printing, Sheet Metal), incoming RFQs routinely arrive with missing tolerances, unspecified material grades, or unfeasible process constraints. Technical sales and applications engineers spend **15–30 minutes per RFQ** manually auditing emails and drafting follow-up questions before pricing can even begin.

### 2. Product Architecture & Key Trade-Offs
Rather than relying purely on an LLM to judge engineering feasibility—which risks hallucinated tolerances—this system separates probabilistic extraction from deterministic validation:
* **Structured LLM Extraction (`Pydantic` + Groq):** Extracts explicitly stated parameters (`process`, `material`, `quantity`, `tolerances`, `surface_finish`, `post_processing`, `target_lead_time_days`) with strict `null` defaults for unmentioned fields.
* **Deterministic DFM Rule Engine (Python):** Enforces hard engineering guardrails (e.g., tight tolerances `< ±0.15 mm` flagged on FDM 3D printing, polymer/metal process mismatches, high-volume rush CNC lead-time flags).
* **Zero-Friction Action:** Generates a tailored Red / Yellow / Green readiness status and a one-click customer clarification email.

### 3. Evaluation & Guardrail Metrics
Tested against a 12-case golden benchmark suite (`eval_suite.py`) covering complete RFQs, missing specs, imperial-to-metric unit conversions (`±0.001 in`), process/material conflicts, vague inputs, and prompt-injection attempts:
* **Triage & Process Accuracy:** 12 / 12 passed across benchmark scenarios
* **Average End-to-End Latency:** ~1.04s per RFQ (range: `0.87s – 1.30s`)
* **Hallucination Guardrail:** Vague emails with zero specs reliably return `null` fields and `YELLOW` status rather than fabricated defaults.

### 4. v2 Roadmap (Next Iterations)
1. **CAD Geometry Ingestion:** Parse `.STEP` / `.STL` files to auto-extract bounding box volume, minimum wall thickness, and hole diameters.
2. **Multi-Part BOM Batching:** Support CSV/Excel BOM uploads with part-level triage rollups.
3. **CRM / ERP Integration:** Push `GREEN` RFQs directly into quoting/ERP pipelines with pre-filled routing tags.