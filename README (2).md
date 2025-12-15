# Guidewire CDA S3 Cross-Account File Copy - AWS Glue Job

## Overview

This AWS Glue Python Shell job handles cross-account S3 file copying from Guidewire Cloud Data Access (CDA) S3 buckets to your AWS account's S3 bucket. It is triggered by EventBridge events (e.g., `streamingfileprocessed`) from Guidewire CDA lifecycle notifications.

## Architecture

```
┌─────────────────┐    ┌──────────────┐    ┌─────────────┐    ┌──────────────┐
│ Guidewire CDA   │───▶│  EventBridge │───▶│  Glue Job   │───▶│ Target S3    │
│ S3 Bucket       │    │  (Events)    │    │  (This Job) │    │ Bucket       │
└─────────────────┘    └──────────────┘    └─────────────┘    └──────────────┘
```

## Features

- **Production-Ready**: Enterprise-grade code with comprehensive error handling
- **Advanced Logging**: Structured JSON logging with correlation IDs for traceability
- **Retry Mechanism**: Exponential backoff with configurable retry policies
- **File Tracking**: Detailed logging of all processed files with row counts
- **Metrics Collection**: Performance metrics and processing statistics
- **Dead Letter Queue Support**: Failed events can be routed for manual intervention
- **Idempotency**: Safe to retry without duplicate processing
- **Cross-Account Support**: Handles IAM role assumption for cross-account access

## Project Structure

```
guidewire-s3-copy-job/
├── README.md                 # This file
├── requirements.txt          # Python dependencies
├── config/
│   ├── config.yaml          # Main configuration
│   └── logging_config.yaml  # Logging configuration
├── src/
│   ├── __init__.py
│   ├── main.py              # Entry point for Glue job
│   ├── config_loader.py     # Configuration management
│   ├── event_parser.py      # EventBridge event parsing
│   ├── s3_operations.py     # S3 copy operations
│   ├── retry_handler.py     # Retry logic with backoff
│   ├── metrics_collector.py # Metrics and statistics
│   ├── logger.py            # Structured logging setup
│   └── exceptions.py        # Custom exceptions
├── tests/
│   ├── __init__.py
│   ├── test_event_parser.py
│   ├── test_s3_operations.py
│   └── sample_events/
│       └── sample_event.json
└── deploy/
    ├── glue_job_definition.json
    └── iam_policy.json
```

## Configuration

### Environment Variables / Glue Job Parameters

| Parameter | Description | Required | Default |
|-----------|-------------|----------|---------|
| `--SOURCE_BUCKET` | Guidewire CDA S3 bucket name | Yes | - |
| `--TARGET_BUCKET` | Your AWS S3 bucket name | Yes | - |
| `--TARGET_PREFIX` | Prefix for target files | No | `guidewire/` |
| `--CROSS_ACCOUNT_ROLE_ARN` | IAM role ARN for cross-account access | Yes | - |
| `--MAX_RETRIES` | Maximum retry attempts | No | `3` |
| `--RETRY_BASE_DELAY` | Base delay for exponential backoff (seconds) | No | `1` |
| `--LOG_LEVEL` | Logging level | No | `INFO` |
| `--EVENT_PAYLOAD` | JSON payload from EventBridge | Yes | - |

## Deployment

### 1. Upload to S3

```bash
# Create deployment package
zip -r glue_job_package.zip src/ config/ requirements.txt

# Upload to S3
aws s3 cp glue_job_package.zip s3://your-glue-assets-bucket/scripts/
aws s3 cp src/main.py s3://your-glue-assets-bucket/scripts/
```

### 2. Create Glue Job

```bash
aws glue create-job --cli-input-json file://deploy/glue_job_definition.json
```

### 3. Configure EventBridge Rule

Create an EventBridge rule to trigger the Glue job when Guidewire CDA events are received.

## Usage

### Manual Execution

```bash
aws glue start-job-run \
  --job-name guidewire-s3-copy-job \
  --arguments '{
    "--SOURCE_BUCKET": "guidewire-cda-bucket",
    "--TARGET_BUCKET": "your-target-bucket",
    "--CROSS_ACCOUNT_ROLE_ARN": "arn:aws:iam::123456789012:role/CrossAccountRole",
    "--EVENT_PAYLOAD": "{\"files\": [...], \"tableName\": \"claims\"}"
  }'
```

## Monitoring

### CloudWatch Logs

The job emits structured JSON logs to CloudWatch. Key log fields:

- `correlation_id`: Unique ID for tracing the entire job run
- `file_name`: Individual file being processed
- `row_count`: Number of rows in the file
- `status`: SUCCESS, FAILED, RETRY
- `duration_ms`: Processing time in milliseconds

### CloudWatch Metrics

Custom metrics published to `Guidewire/S3Copy` namespace:

- `FilesProcessed`: Count of successfully copied files
- `FilesFailed`: Count of failed file copies
- `TotalRowsProcessed`: Sum of all row counts
- `ProcessingDuration`: Total job duration

## Error Handling

| Error Type | Handling Strategy |
|------------|-------------------|
| Transient S3 errors | Retry with exponential backoff |
| Access Denied | Log and fail immediately (no retry) |
| Invalid Event | Log error, skip processing |
| Network timeout | Retry with increased timeout |

## License

Internal Use Only - Your Organization

## Support

Contact: your-team@company.com
