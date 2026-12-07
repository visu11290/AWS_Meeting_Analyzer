# Meeting Analyzer Lambda

Lambda function that accepts an uploaded `.txt` meeting transcript, sends it to
Amazon Bedrock, and stores the structured meeting analysis in S3.

## AWS configuration

1. Create a Python 3.13 AWS Lambda function.
2. Set the Lambda handler to `lambda_function.lambda_handler`.
3. Set the function timeout to at least 1 minute. Five minutes is recommended.
4. Configure these Lambda environment variables:
   - `S3_BUCKET` — your private S3 bucket name
   - `BEDROCK_MODEL_ID` — enabled Bedrock model or inference profile
5. Add permissions for:
   - `bedrock:InvokeModel`
   - `s3:PutObject` for `arn:aws:s3:::<your-bucket>/meeting-analysis/*`
   - Basic CloudWatch Logs permissions
6. Ensure access to the selected Bedrock model is enabled in the Lambda region.

## API Gateway

Create a `POST` route and connect it to the Lambda function:

```text
/meeting-analysis
```

Enable the API Gateway binary-media type `multipart/form-data` when the API does not
automatically pass the upload as base64 content.

## Upload examples

Multipart file upload:

```bash
curl -X POST "<api-url>/meeting-analysis" \
  -F "file=@meeting-notes.txt"
```

Raw text upload:

```bash
curl -X POST "<api-url>/meeting-analysis" \
  -H "Content-Type: text/plain" \
  --data-binary "@meeting-notes.txt"
```

## Upload to Lambda

AWS Lambda includes boto3, so `lambda_function.py` can be uploaded directly in the
console. The included `requirements.txt` is available for local development and
custom packaging.
