"""
Bedrock AI Meeting Analyzer (File Upload) - Lambda function.

Flow: User uploads a .txt file -> API Gateway -> Lambda
      -> Amazon Bedrock -> analysis saved to S3.
"""

import base64
import email
import json
import os
from datetime import datetime

import boto3
import botocore.config


REGION = os.environ.get("AWS_REGION", "us-west-2")
MODEL_ID = os.environ["BEDROCK_MODEL_ID"]
S3_BUCKET = os.environ["S3_BUCKET"]

bedrock = boto3.client(
    "bedrock-runtime",
    region_name=REGION,
    config=botocore.config.Config(
        read_timeout=300,
        retries={"max_attempts": 3},
    ),
)
s3 = boto3.client("s3")


def extract_txt_file(event: dict) -> tuple[str, str]:
    """Extract the uploaded filename and text from an API Gateway event."""
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    content_type = headers.get("content-type", "")

    raw_body = event.get("body") or ""
    body_bytes = (
        base64.b64decode(raw_body)
        if event.get("isBase64Encoded")
        else raw_body.encode("utf-8")
    )

    if "multipart/form-data" in content_type:
        raw_message = (
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8") + body_bytes
        )
        message = email.message_from_bytes(raw_message)

        for part in message.walk():
            filename = part.get_filename()
            if filename:
                payload = part.get_payload(decode=True) or b""
                return filename, payload.decode("utf-8", errors="replace").strip()

    return (
        "meeting_notes.txt",
        body_bytes.decode("utf-8", errors="replace").strip(),
    )


def analyze_meeting_notes(notes: str) -> str:
    """Send meeting notes to Claude on Bedrock and return a structured analysis."""
    system_prompt = (
        "You are an expert executive assistant. Analyze the provided meeting notes "
        "and output a clean, structured report with these exact sections:\n"
        "1. Executive Summary (2-3 sentences)\n"
        "2. Key Decisions Made (bullet points)\n"
        "3. Action Items (bullet points with Owner and Deadline if mentioned)\n"
        "4. Open Questions / Blockers (bullet points)\n"
        "Keep it concise, accurate, and grounded strictly in the provided notes."
    )

    try:
        response = bedrock.converse(
            modelId=MODEL_ID,
            system=[{"text": system_prompt}],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "text": f"Here are the meeting notes:\n\n{notes}",
                        }
                    ],
                }
            ],
            inferenceConfig={"maxTokens": 4096, "temperature": 0.2},
        )
        blocks = response["output"]["message"]["content"]
        return "".join(
            block["text"] for block in blocks if "text" in block
        ).strip()
    except Exception as error:
        print(f"Error analyzing meeting notes: {error}")
        return ""


def save_to_s3(content: str, s3_bucket: str, s3_key: str) -> bool:
    """Upload text content to S3."""
    try:
        s3.put_object(
            Bucket=s3_bucket,
            Key=s3_key,
            Body=content.encode("utf-8"),
            ContentType="text/plain; charset=utf-8",
        )
        print(f"Saved to s3://{s3_bucket}/{s3_key}")
        return True
    except Exception as error:
        print(f"Error saving to S3: {error}")
        return False


def lambda_handler(event, context):
    """Handle the API Gateway meeting-notes upload."""
    cors_headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }

    if (
        event.get("requestContext", {}).get("http", {}).get("method")
        == "OPTIONS"
    ):
        return {"statusCode": 200, "headers": cors_headers, "body": ""}

    filename, notes_text = extract_txt_file(event)

    if not filename.lower().endswith(".txt"):
        return {
            "statusCode": 400,
            "headers": cors_headers,
            "body": json.dumps({"error": "Only .txt files are supported."}),
        }

    if not notes_text:
        return {
            "statusCode": 400,
            "headers": cors_headers,
            "body": json.dumps({"error": "Uploaded .txt file is empty."}),
        }

    analysis = analyze_meeting_notes(notes_text)
    if not analysis:
        return {
            "statusCode": 500,
            "headers": cors_headers,
            "body": json.dumps(
                {
                    "error": (
                        "Bedrock analysis failed - check CloudWatch logs."
                    )
                }
            ),
        }

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    base_name = filename.rsplit(".", 1)[0]
    output_key = f"meeting-analysis/{timestamp}-{base_name}-analysis.txt"

    if not save_to_s3(analysis, S3_BUCKET, output_key):
        return {
            "statusCode": 500,
            "headers": cors_headers,
            "body": json.dumps(
                {"error": "Failed to save analysis to S3."}
            ),
        }

    return {
        "statusCode": 200,
        "headers": cors_headers,
        "body": json.dumps(
            {
                "message": "Meeting analysis complete",
                "input_file": filename,
                "s3_location": f"s3://{S3_BUCKET}/{output_key}",
                "analysis": analysis,
            }
        ),
    }
