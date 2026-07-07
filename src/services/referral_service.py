"""
referral_service.py
-------------------
Orchestration: PDF text → LLM → validation → ReferralPayload.
"""

from __future__ import annotations

import logging
import os

from src.extractor import extract_referral_data
from src.schema import ReferralPayload
from src.services.pdf_service import extract_text_from_pdf
from src.validator import validate_result

logger = logging.getLogger(__name__)


def process_referral_pdf(
    file_bytes: bytes,
    model_id: str | None = None,
    aws_access_key_id: str | None = None,
    aws_secret_access_key: str | None = None,
    aws_region: str | None = None,
) -> ReferralPayload:
    """
    Full pipeline:
      1. Extract plain text from PDF.
      2. Send to Bedrock LLM → receive exact API-schema JSON.
      3. Validate / normalise the result.
      4. Return ReferralPayload.
    """
    if model_id is None:
        model_id = (
            os.environ.get("INFERENCE_PROFILE")        # full ARN
            or os.environ.get("INFERENCE_PROFILE_ID")  # short cross-region ID
            or os.environ.get("BEDROCK_MODEL_ID")      # suggested env var name
            or os.environ.get("MODEL_ID")              # legacy
            or "apac.amazon.nova-pro-v1:0"
        )
        if not any([
            os.environ.get("INFERENCE_PROFILE"),
            os.environ.get("INFERENCE_PROFILE_ID"),
            os.environ.get("BEDROCK_MODEL_ID"),
            os.environ.get("MODEL_ID"),
        ]):
            logger.warning(
                "No model ID found in environment — falling back to "
                "'apac.amazon.nova-pro-v1:0'. Set INFERENCE_PROFILE or "
                "BEDROCK_MODEL_ID in your .env if deploying outside APAC."
            )
    aws_access_key_id     = aws_access_key_id     or os.environ.get("AWS_ACCESS_KEY_ID", "")
    aws_secret_access_key = aws_secret_access_key or os.environ.get("AWS_SECRET_ACCESS_KEY", "")
    aws_region            = aws_region            or (
        os.environ.get("AWS_REGION")            # standard AWS SDK env var
        or os.environ.get("AWS_DEFAULT_REGION") # boto3 fallback
        or "ap-south-1"
    )
    if not aws_access_key_id or not aws_secret_access_key:
        raise EnvironmentError(
            "AWS credentials not found. Set AWS_ACCESS_KEY_ID and "
            "AWS_SECRET_ACCESS_KEY in your .env file."
        )

    logger.info("Step 1/3 — extracting PDF text")
    document_text = extract_text_from_pdf(file_bytes)

    logger.info("Step 2/3 — calling Bedrock LLM (%s)", model_id)
    result = extract_referral_data(
        document_text=document_text,
        model_id=model_id,
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
        aws_region=aws_region,
    )

    logger.info("Step 3/3 — validating & normalising result")
    result = validate_result(result)

    return result
