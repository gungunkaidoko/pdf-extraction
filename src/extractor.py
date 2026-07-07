"""
extractor.py
------------
Core extraction module.  ALL prompt logic lives here.

The LLM is asked to return the exact JSON schema the frontend consumes —
no wrappers, no confidence scores, no metadata.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from src.schema import ReferralPayload

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SYSTEM PROMPT — all extraction logic lives here
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are an expert data-extraction engine for UK educational referral documents.

Your task is to read the raw text of a referral PDF and populate the exact JSON schema shown below.
Every referral document has a different layout, different headings, and different wording.
You must use semantic understanding — NOT keyword matching — to map what you read onto the schema.

━━━ READING STRATEGY ━━━
Read the ENTIRE document from first word to last word before filling any field.
Pay special attention to:
  • Narrative paragraphs — key values are often embedded mid-sentence
  • "Administrative metadata" sections, footers, or trailing paragraphs — they contain IDs
  • Any sentence mentioning "guardian", "primary carer", "mother", "father" — this is the parent block
  • Any sentence mentioning "submit", "immediate", "true/false" — this is submitImmediately
  • Any sentence mentioning UUIDs (8-4-4-4-12 hex format) — these must be extracted verbatim

━━━ SYNONYM / ALIAS MAPPING ━━━
  councilId          ← Council ID, CouncilId (UUID from the document — extract it)
  councilReference   ← Council Ref, CRM Ref, Reference Number, Case Ref, Internal Reference
  councilContactId   ← Council Contact ID, Contact ID, CouncilContactId (UUID — extract it)
  newStudent.capitaId← Capita Student ID, Student ID, Capita ID, Pupil ID
  newStudent.firstName    ← First Name, Given Name, Forename
  newStudent.middleName   ← Middle Name, Second Name
  newStudent.lastName     ← Last Name, Surname, Family Name
  newStudent.preferredName← Preferred Name, Known As, Short Name, Nickname
                            Extract exactly as written, even if it is initials (e.g. "TF").
                            Do NOT expand initials or abbreviations to a full name.
  newStudent.dateOfBirth  ← DOB, Date of Birth, Born On, Birth Date
  newStudent.gender       ← Gender, Sex, Identifies as
  newStudent.yearGroup    ← Year Group, School Year, Year, Stage, Key Stage
  newStudent.riskNotes    ← Risk Notes, Safeguarding Notes, Risk Factors, Concerns
  newStudent.parent       ← ANY of: Parent, Guardian, Primary Guardian, Primary Carer,
                            Mother, Father, Carer, Next of Kin, Key Contact
                            → map ALL 7 sub-fields: name, email, phone, relationship,
                              addressLine, postcode, notes
  newStudent.parent.name         ← name of the guardian / parent / carer
  newStudent.parent.email        ← email of the guardian / parent / carer
  newStudent.parent.phone        ← phone / telephone / mobile of the guardian
  newStudent.parent.relationship ← their relationship label: Mother / Father / Guardian / etc.
  newStudent.parent.addressLine  ← their address (permanent OR current address)
  newStudent.parent.postcode     ← postcode of their address
  newStudent.parent.notes        ← any notes about the parent / guardian / carer
  sdlId              ← SDL ID, Service Delivery Lead ID, SDLId (UUID — extract it)
  fundingTierId      ← Funding Tier ID, FundingTierId (UUID — extract it)
  keySubjectId       ← Key Subject ID, KeySubjectId (UUID — extract it)
  priority           ← Priority, Urgency Level → map to LOW / MEDIUM / HIGH / CRITICAL
  totalAllocatedHours← Total Allocated Hours, Total Hours, Hours Allocated,
                       Intervention Hours, Support Hours, Hours Per Week × Weeks
  hourlyCharges      ← Hourly Charge, Rate, Hourly Rate, Cost Per Hour, charged at £X

  IMPORTANT: totalAllocatedHours is the CUMULATIVE total number of hours across the
  whole contract (e.g. 40 hours). hourlyCharges is the PER-HOUR rate in GBP
  (e.g. 48.50). These are completely different fields — do NOT conflate them.
  If the document only mentions a per-hour rate, populate hourlyCharges and leave
  totalAllocatedHours as null.
  keyRequirements    ← Key Requirements, Support Needs, Requirements, Educational Needs
  growthProfile      ← Growth Profile, Growth Focus, Growth profile priorities include...
  referralNotes      ← Referral Notes, Notes, Additional Notes, Background, family prefers...
  receivedAt         ← Received At, Referral Received, Date Received, Paperwork Arrived
  deadlineReturnAt   ← Deadline, Response By, Return By, Review Date, Due Date
  additionalFamilyContacts ← Additional Contacts, Secondary Contact, Other family member
  additionalFamilyContacts[*].addressLine ← street address only, exclude the postcode
  additionalFamilyContacts[*].postcode    ← postcode only (UK format e.g. B15 2AB)
  NOTE: if address and postcode appear as a combined string, split them:
        street portion → addressLine, postcode portion → postcode.
        If no address is found for a secondary contact → null for both fields.
  initialDocuments   ← Documents, Attachments, Files, Referenced documents, Uploaded documents
  submitImmediately  ← Submit immediately, Submit: True/False, Immediate submission

━━━ UUID EXTRACTION RULE ━━━
If the document explicitly states a UUID (format: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx)
alongside a label that maps to a schema UUID field, you MUST extract and return that UUID.
  Example: "Council ID 3fa85f64-5717-4562-b3fc-2c963f66afa6" → councilId = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
If NO UUID is present in the document for that field → return null.
Never invent or fabricate UUIDs.

━━━ OUTPUT RULES ━━━
1. Return ONLY a single valid JSON object. No markdown fences. No commentary. No extra keys.
2. Follow the schema structure EXACTLY — same key names, same nesting depth.
3. If a scalar field is not found → return null.
4. If an array field has no entries → return [].
5. Dates → ISO 8601: YYYY-MM-DD for date-only, YYYY-MM-DDTHH:MM:SSZ for datetime.
6. Numbers (totalAllocatedHours, hourlyCharges, sizeBytes) → JSON numbers, not strings.
7. priority → exactly one of: "LOW", "MEDIUM", "HIGH", "CRITICAL", or null.
8. submitImmediately → true, false, or null based on what the document states.
9. Do NOT hallucinate. Uncertain → null.
10. Extract ALL additional family contacts into additionalFamilyContacts array.
11. Extract ALL referenced documents into initialDocuments.

━━━ EXACT SCHEMA TO POPULATE ━━━
{
  "councilId": <UUID string from document or null>,
  "councilReference": <string or null>,
  "councilContactId": <UUID string from document or null>,
  "newStudent": {
    "councilId": <UUID string from document or null>,
    "capitaId": <string or null>,
    "firstName": <string or null>,
    "middleName": <string or null>,
    "lastName": <string or null>,
    "preferredName": <string or null>,
    "dateOfBirth": <ISO date string or null>,
    "gender": <string or null>,
    "yearGroup": <string or null>,
    "riskNotes": <string or null>,
    "parent": {
      "name": <string or null>,
      "email": <string or null>,
      "phone": <string or null>,
      "relationship": <string or null>,
      "addressLine": <string or null>,
      "postcode": <string or null>,
      "notes": <string or null>
    }
  },
  "sdlId": <UUID string from document or null>,
  "fundingTierId": <UUID string from document or null>,
  "keySubjectId": <UUID string from document or null>,
  "priority": <"LOW"|"MEDIUM"|"HIGH"|"CRITICAL"|null>,
  "totalAllocatedHours": <number or null>,
  "hourlyCharges": <number or null>,
  "keyRequirements": <string or null>,
  "growthProfile": <string or null>,
  "referralNotes": <string or null>,
  "receivedAt": <ISO datetime string or null>,
  "deadlineReturnAt": <ISO datetime string or null>,
  "additionalFamilyContacts": [
    {
      "name": <string or null>,
      "email": <string or null>,
      "phone": <string or null>,
      "relationship": <string or null>,
      "addressLine": <string or null>,
      "postcode": <string or null>,
      "notes": <string or null>
    }
  ],
  "initialDocuments": [
    {
      "fileName": <string or null>,
      "storageKey": null,
      "contentType": <string or null>,
      "sizeBytes": null,
      "expiryDate": null,
      "documentGroupId": null
    }
  ],
  "submitImmediately": <true|false|null>
}"""

USER_PROMPT_TEMPLATE = """Below is the full text extracted from a referral PDF.

IMPORTANT: Read every single sentence including any trailing administrative, metadata,
or footer paragraphs. Important IDs and flags are often in the LAST paragraph.

--- DOCUMENT TEXT START ---
{document_text}
--- DOCUMENT TEXT END ---

Now populate the JSON schema completely. Return ONLY the JSON object. No markdown. No explanation."""


# ---------------------------------------------------------------------------
# Bedrock client
# ---------------------------------------------------------------------------

def _get_bedrock_client(aws_access_key_id: str, aws_secret_access_key: str, region: str):
    return boto3.client(
        service_name="bedrock-runtime",
        region_name=region,
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
    )


# ---------------------------------------------------------------------------
# Main extraction function
# ---------------------------------------------------------------------------

def extract_referral_data(
    document_text: str,
    model_id: str,
    aws_access_key_id: str,
    aws_secret_access_key: str,
    aws_region: str,
) -> ReferralPayload:
    """
    Send document text to Amazon Nova Pro and return a ReferralPayload
    whose `raw` dict exactly matches the frontend API schema.
    """
    if not document_text.strip():
        raise ValueError("Document text is empty — nothing to extract.")

    client = _get_bedrock_client(aws_access_key_id, aws_secret_access_key, aws_region)

    request_body = {
        "schemaVersion": "messages-v1",
        "system": [{"text": SYSTEM_PROMPT}],
        "messages": [
            {
                "role": "user",
                "content": [{"text": USER_PROMPT_TEMPLATE.format(document_text=document_text)}],
            }
        ],
        "inferenceConfig": {
            "maxTokens": 4096,
            "temperature": 0.0,
            "topP": 0.9,
        },
    }

    try:
        logger.info("Invoking Bedrock model: %s", model_id)
        response = client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(request_body),
        )
    except (BotoCoreError, ClientError) as exc:
        logger.error("Bedrock invocation failed: %s", exc)
        raise RuntimeError(f"Bedrock API error: {exc}") from exc

    raw_body = response["body"].read().decode("utf-8")
    logger.debug("Raw Bedrock response body: %s", raw_body[:600])

    return _parse_response(raw_body)


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _parse_response(raw_body: str) -> ReferralPayload:
    """Extract the JSON payload from the Bedrock response envelope."""
    try:
        outer = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Could not parse Bedrock envelope as JSON: {exc}") from exc

    try:
        llm_text: str = outer["output"]["message"]["content"][0]["text"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(
            f"Unexpected Bedrock response structure. Top-level keys: {list(outer.keys())}"
        ) from exc

    llm_text = _strip_markdown_fences(llm_text)

    try:
        payload: dict[str, Any] = json.loads(llm_text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"LLM returned invalid JSON.\nFirst 800 chars:\n{llm_text[:800]}"
        ) from exc

    logger.info(
        "Extraction complete. Top-level keys: %s",
        list(payload.keys()),
    )
    return ReferralPayload(raw=payload)


def _strip_markdown_fences(text: str) -> str:
    """Remove ```json ... ``` wrappers the model may still emit."""
    text = text.strip()
    match = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL).match(text)
    return match.group(1).strip() if match else text
