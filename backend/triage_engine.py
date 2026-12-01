import os
import re
import json
from typing import Optional, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from groq import Groq

load_dotenv()

# 1. Define Strict Extraction Schema (Guardrail against hallucinated formats)
class RFQExtraction(BaseModel):
    process: Literal[
        "CNC Machining", "FDM 3D Printing", "SLA 3D Printing",
        "SLS 3D Printing", "Sheet Metal", "Unknown"
    ] = Field(description="Manufacturing process explicitly stated or clearly implied. Use 'Unknown' if not stated.")
    material: Optional[str] = Field(
        default=None,
        description="Material and grade (e.g., 'Aluminum 6061', 'ABS', 'SS304'). Return null if missing."
    )
    quantity: Optional[int] = Field(
        default=None,
        description="Part quantity as an integer. Return null if missing."
    )
    tolerances: Optional[str] = Field(
        default=None,
        description="Dimensional tolerance stated (e.g., '±0.05 mm', 'ISO 2768-m'). Return null if missing."
    )
    tightest_tolerance_mm: Optional[float] = Field(
        default=None,
        description="Numeric value in mm of the tightest bilateral tolerance (e.g., '±0.05 mm' -> 0.05). Return null if not numeric/missing."
    )
    surface_finish: Optional[str] = Field(
        default=None,
        description="Surface finish requested (e.g., 'Black Anodized', 'As-machined'). Return null if missing."
    )
    post_processing: Optional[str] = Field(
        default=None,
        description="Secondary operations like tapped threads, heat-set inserts, welding, or heat treatment. Return null if none."
    )
    target_lead_time_days: Optional[int] = Field(
        default=None,
        description="Requested lead time converted to integer days (e.g., '2 weeks' -> 14). Return null if missing."
    )
    customer_name: Optional[str] = Field(
        default=None,
        description="Name of sender if present, else null."
    )


# 2. Deterministic Engineering Rule Engine (Zero LLM Guesswork)
def evaluate_triage(extracted: RFQExtraction) -> dict:
    missing_critical = []
    missing_recommended = []
    red_flags = []

    # Check missing fields
    if extracted.process == "Unknown":
        missing_critical.append("Manufacturing Process (e.g., CNC Machining, FDM, SLA, Sheet Metal)")
    if not extracted.material:
        missing_critical.append("Material & Grade (e.g., Aluminum 6061, ABS, SS304)")
    if not extracted.quantity:
        missing_critical.append("Order Quantity")

    if not extracted.tolerances and extracted.process in ["CNC Machining", "Sheet Metal"]:
        missing_recommended.append("Dimensional Tolerance Standard (e.g., ISO 2768-m or ±0.1 mm)")
    if not extracted.surface_finish and extracted.process in ["CNC Machining", "Sheet Metal"]:
        missing_recommended.append("Surface Finish (e.g., As-machined, Bead-blasted, Anodized)")

    # Engineering Rule 1: Tolerance vs. Process Feasibility
    if extracted.process == "FDM 3D Printing" and extracted.tightest_tolerance_mm is not None:
        if extracted.tightest_tolerance_mm < 0.15:
            red_flags.append(
                f"Tolerance Conflict: ±{extracted.tightest_tolerance_mm} mm requested on FDM 3D Printing "
                "(typical standard FDM capability is ±0.2 mm to ±0.5 mm). Recommend CNC Machining or post-machining."
            )

    # Engineering Rule 2: Material vs. Process Mismatch
    mat_lower = (extracted.material or "").lower()
    metals = ["aluminum", "aluminium", "steel", "ss304", "ss316", "brass", "titanium", "copper"]
    plastics_3dp = ["pla", "petg", "resin", "tpu"]

    if extracted.process in ["FDM 3D Printing", "SLA 3D Printing", "SLS 3D Printing"]:
        if any(m in mat_lower for m in metals):
            red_flags.append(
                f"Material/Process Mismatch: '{extracted.material}' cannot be produced via standard {extracted.process}. "
                "Confirm if CNC Machining or DMLS Metal 3D Printing is intended."
            )

    if extracted.process in ["CNC Machining", "Sheet Metal"]:
        if any(p in mat_lower for p in plastics_3dp):
            red_flags.append(
                f"Material/Process Mismatch: '{extracted.material}' is typically a 3D printing polymer, not standard for {extracted.process}."
            )

    # Engineering Rule 3: Lead Time Realism
    if (
        extracted.process == "CNC Machining"
        and extracted.quantity is not None
        and extracted.target_lead_time_days is not None
        and extracted.quantity >= 50
        and extracted.target_lead_time_days <= 3
    ):
        red_flags.append(
            f"Lead Time Risk: {extracted.quantity} CNC parts requested in {extracted.target_lead_time_days} day(s) "
            "is likely unfeasible without expedited tooling/scheduling."
        )

    # Determine Final Status
    if red_flags:
        status = "RED"
        status_label = "High Risk / Engineering Conflict"
    elif missing_critical or missing_recommended:
        status = "YELLOW"
        status_label = "Needs Clarification Before Quoting"
    else:
        status = "GREEN"
        status_label = "Ready to Quote"

    # Build Customer Clarification Email
    email_draft = build_clarification_email(extracted, status, missing_critical, missing_recommended, red_flags)

    return {
        "status": status,
        "status_label": status_label,
        "extracted": extracted.model_dump(),
        "missing_critical": missing_critical,
        "missing_recommended": missing_recommended,
        "red_flags": red_flags,
        "clarification_email": email_draft,
    }


def build_clarification_email(extracted: RFQExtraction, status: str, critical: list, recommended: list, red_flags: list) -> str:
    greeting = f"Hi {extracted.customer_name}," if extracted.customer_name else "Hi Team,"

    if status == "GREEN":
        return (
            f"{greeting}\n\n"
            f"Thank you for sharing your RFQ for {extracted.quantity}x {extracted.material} parts "
            f"({extracted.process}). We have all required technical specifications and are preparing "
            "your quotation now. We will share pricing and lead time shortly.\n\nBest regards,\nApplications Engineering Team"
        )

    lines = [
        greeting,
        "",
        "Thank you for sending over your RFQ. Before we finalize accurate pricing and lead time, could you please clarify the following items?",
        ""
    ]

    for item in red_flags:
        lines.append(f"- [Technical Review] {item}")
    for item in critical:
        lines.append(f"- [Required] Please confirm: {item}")
    for item in recommended:
        lines.append(f"- [Recommended] Please specify: {item}")

    lines.extend([
        "",
        "Once confirmed, we will turn around your quote right away.",
        "",
        "Best regards,",
        "Applications Engineering Team"
    ])
    return "\n".join(lines)

# 3. Main Entry Function - Groq API

def analyze_rfq(raw_rfq_text: str) -> dict:

    # Initialize Groq client
    client = Groq(
        api_key=os.getenv("GROQ_API_KEY")
    )

    system_prompt = (
        "You are an expert Manufacturing Applications Engineer "
        "extracting specifications from incoming customer RFQs. "

        "Extract ONLY facts explicitly stated in the text. "
        "NEVER guess, assume, or infer default materials, quantities, "
        "or tolerances if the customer did not write them. "

        "Leave unmentioned fields as null. "
        "Return only valid JSON matching the provided schema."
    )

    # Send request to Groq
    response = client.chat.completions.create(

        model="openai/gpt-oss-20b",

        messages=[
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": raw_rfq_text
            }
        ],

        # Structured JSON output
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "rfq_extraction",
                "strict": False,
                "schema": RFQExtraction.model_json_schema()
            }
        }
    )

    # Extract model response
    response_text = response.choices[0].message.content

    if not response_text:
        raise ValueError("Groq returned an empty response.")

    # Validate JSON against Pydantic schema
    extracted = RFQExtraction.model_validate_json(response_text)

    # Pass extracted data to deterministic rule engine
    return evaluate_triage(extracted)



# Quick CLI Test
if __name__ == "__main__":
    sample_rfq = """
    Hi, we need 25 brackets made via FDM 3D printing in ABS.
    Critical mating holes require ±0.03 mm tolerance. Need this delivered in 5 days.
    Thanks, Rahul
    """
    result = analyze_rfq(sample_rfq)
    import json
    print(json.dumps(result, indent=2))