"""
Guidewire CDA S3 Cross-Account Copy - AWS Glue Python Shell Job

Main entry point for the Glue job that copies Parquet files from
Guidewire CDA S3 bucket to your AWS account's S3 bucket.

This job is triggered by EventBridge events from Guidewire CDA lifecycle
notifications (e.g., streamingfileprocessed).

Usage:
    aws glue start-job-run --job-name guidewire-s3-copy-job --arguments '{
        "--SOURCE_BUCKET": "guidewire-cda-bucket",
        "--TARGET_BUCKET": "your-target-bucket",
        "--CROSS_ACCOUNT_ROLE_ARN": "arn:aws:iam::123456789012:role/CrossAccountRole",
        "--EVENT_PAYLOAD": "{\"files\": [...], \"tableName\": \"claims\"}"
    }'
"""

import json
import sys
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# AWS Glue imports
try:
    from awsglue.utils import getResolvedOptions
    RUNNING_IN_GLUE = True
except ImportError:
    RUNNING_IN_GLUE = False

# Local imports
from src.config_loader import ConfigLoader, JobConfig
from src.event_parser import EventParser, GuidewireEvent
from src.exceptions import (
    BatchProcessingError,
    ConfigurationError,
    EventParsingError,
    GuidewireS3CopyError,
)
from src.logger import (
    JobLogger,
    Timer,
    clear_context,
    set_context,
    set_correlation_id,
    setup_logging,
)
from src.metrics_collector import MetricsCollector
from src.s3_operations import BatchCopyResult, S3CopyOperations


class GuidewireS3CopyJob:
    """
    Main job class for Guidewire CDA to S3 file copying.
    
    Orchestrates the entire copy process including:
    - Configuration loading
    - Event parsing
    - File copying with retry
    - Metrics collection and reporting
    """

    def __init__(
        self,
        glue_args: Optional[Dict[str, str]] = None,
        config_path: Optional[str] = None,
    ) -> None:
        """
        Initialize the job.
        
        Args:
            glue_args: Glue job arguments
            config_path: Path to YAML configuration file
        """
        self.glue_args = glue_args or {}
        self.config_path = config_path
        
        # Initialize correlation ID for this job run
        job_run_id = self.glue_args.get("JOB_RUN_ID", datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"))
        self.correlation_id = set_correlation_id(f"gw-s3-copy-{job_run_id}")
        
        # Will be initialized during run()
        self.logger: Optional[JobLogger] = None
        self.config: Optional[JobConfig] = None
        self.metrics: Optional[MetricsCollector] = None

    def run(self) -> int:
        """
        Execute the job.
        
        Returns:
            Exit code (0 for success, 1 for failure)
        """
        exit_code = 0
        
        try:
            # Phase 1: Setup and Configuration
            self._initialize_logging()
            self._log_job_start()
            self._load_configuration()
            
            # Phase 2: Parse Event
            event = self._parse_event()
            
            # Set context for all subsequent logging
            set_context(
                table_name=event.table_name,
                file_count=event.total_file_count,
                source_bucket=self.config.source.bucket,
                target_bucket=self.config.target.bucket,
            )
            
            # Phase 3: Initialize Components
            self._initialize_metrics()
            s3_ops = S3CopyOperations(
                config=self.config,
                metrics=self.metrics,
                logger=self.logger,
            )
            
            # Phase 4: Execute Copy
            result = s3_ops.copy_files(
                files=event.files,
                table_name=event.table_name,
            )
            
            # Phase 5: Handle Results
            exit_code = self._handle_results(result, event)
            
        except ConfigurationError as e:
            self._log_error("Configuration error", e)
            exit_code = 1
        except EventParsingError as e:
            self._log_error("Event parsing error", e)
            exit_code = 1
        except GuidewireS3CopyError as e:
            self._log_error("Job execution error", e)
            exit_code = 1
        except Exception as e:
            self._log_error("Unexpected error", e)
            exit_code = 1
        finally:
            self._log_job_end(exit_code)
            clear_context()
        
        return exit_code

    def _initialize_logging(self) -> None:
        """Initialize the logging system."""
        log_level = self.glue_args.get("LOG_LEVEL", "INFO")
        self.logger = setup_logging(level=log_level)

    def _log_job_start(self) -> None:
        """Log job start information."""
        self.logger.info(
            "=" * 80,
        )
        self.logger.info(
            "GUIDEWIRE CDA S3 COPY JOB - STARTING",
        )
        self.logger.info(
            "=" * 80,
        )
        self.logger.info(
            f"Job started",
            correlation_id=self.correlation_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            running_in_glue=RUNNING_IN_GLUE,
        )
        
        # Log sanitized arguments (exclude sensitive data)
        safe_args = {
            k: v for k, v in self.glue_args.items()
            if "SECRET" not in k.upper() and "PASSWORD" not in k.upper()
        }
        # Truncate EVENT_PAYLOAD for logging
        if "EVENT_PAYLOAD" in safe_args:
            payload = safe_args["EVENT_PAYLOAD"]
            safe_args["EVENT_PAYLOAD"] = payload[:200] + "..." if len(payload) > 200 else payload
        
        self.logger.info(f"Job arguments: {safe_args}")

    def _load_configuration(self) -> None:
        """Load and validate job configuration."""
        self.logger.info("Loading configuration...")
        
        loader = ConfigLoader(
            config_path=self.config_path,
            glue_args=self.glue_args,
            logger=self.logger,
        )
        
        self.config = loader.load()
        
        self.logger.info(
            "Configuration loaded successfully",
            source_bucket=self.config.source.bucket,
            target_bucket=self.config.target.bucket,
            target_prefix=self.config.target.prefix,
            max_retries=self.config.retry.max_attempts,
            continue_on_error=self.config.processing.continue_on_error,
        )

    def _parse_event(self) -> GuidewireEvent:
        """Parse the EventBridge event payload."""
        self.logger.info("Parsing event payload...")
        
        event_payload = self.glue_args.get("EVENT_PAYLOAD")
        if not event_payload:
            raise EventParsingError(
                message="EVENT_PAYLOAD argument is required but not provided",
            )
        
        parser = EventParser(
            expected_source=self.config.event.source,
            expected_detail_type=self.config.event.detail_type,
            required_fields=self.config.event.required_fields,
            logger=self.logger,
        )
        
        event = parser.parse(event_payload)
        
        self.logger.info(
            f"Event parsed successfully",
            event_id=event.event_id,
            table_name=event.table_name,
            total_files=event.total_file_count,
            total_rows=event.total_row_count,
        )
        
        return event

    def _initialize_metrics(self) -> None:
        """Initialize the metrics collector."""
        self.metrics = MetricsCollector(
            config=self.config.metrics,
            logger=self.logger,
        )

    def _handle_results(
        self,
        result: BatchCopyResult,
        event: GuidewireEvent,
    ) -> int:
        """
        Handle the batch copy results.
        
        Args:
            result: Batch copy result
            event: Original event
            
        Returns:
            Exit code (0 for success, 1 for failure)
        """
        self.logger.info("=" * 80)
        self.logger.info("JOB RESULTS SUMMARY")
        self.logger.info("=" * 80)
        
        self.logger.info(
            f"Table: {result.table_name}",
        )
        self.logger.info(
            f"Files: {result.successful_copies}/{result.total_files} succeeded "
            f"({result.success_rate:.1f}%)",
        )
        self.logger.info(
            f"Rows: {result.total_rows:,} processed",
        )
        self.logger.info(
            f"Data: {result.total_bytes / 1024 / 1024:.2f} MB copied",
        )
        self.logger.info(
            f"Duration: {result.total_duration_ms / 1000:.2f} seconds",
        )
        
        if result.has_failures:
            failed_files = result.get_failed_files()
            self.logger.warning(
                f"Failed files: {failed_files}",
                failed_count=len(failed_files),
            )
            
            # Log each failure
            for copy_result in result.results:
                if not copy_result.success:
                    self.logger.error(
                        f"FAILED: {copy_result.file_name}",
                        file_name=copy_result.file_name,
                        error_code=copy_result.error_code,
                        error=copy_result.error,
                    )
            
            # Determine exit code based on failure threshold
            if result.failed_copies == result.total_files:
                self.logger.error("ALL files failed to copy!")
                return 1
            elif result.failed_copies > self.config.alerting.failure_threshold:
                self.logger.warning(
                    f"Failure threshold exceeded: {result.failed_copies} > "
                    f"{self.config.alerting.failure_threshold}",
                )
                return 1
            else:
                self.logger.warning(
                    f"Some files failed but within threshold, marking as success",
                )
                return 0
        
        self.logger.info("All files copied successfully!")
        return 0

    def _log_error(self, message: str, error: Exception) -> None:
        """Log an error with full context."""
        if self.logger:
            self.logger.error(
                f"{message}: {error}",
                exc_info=True,
                error_type=type(error).__name__,
                error_details=error.to_dict() if hasattr(error, "to_dict") else str(error),
            )
        else:
            print(f"ERROR: {message}: {error}", file=sys.stderr)
            traceback.print_exc()

    def _log_job_end(self, exit_code: int) -> None:
        """Log job completion information."""
        if self.logger:
            status = "SUCCESS" if exit_code == 0 else "FAILED"
            self.logger.info("=" * 80)
            self.logger.info(
                f"GUIDEWIRE CDA S3 COPY JOB - {status}",
            )
            self.logger.info("=" * 80)
            self.logger.info(
                f"Job completed",
                correlation_id=self.correlation_id,
                exit_code=exit_code,
                status=status,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )


def get_glue_args() -> Dict[str, str]:
    """
    Get Glue job arguments.
    
    Returns:
        Dictionary of job arguments
    """
    if RUNNING_IN_GLUE:
        # Define all expected parameters
        expected_params = [
            "JOB_NAME",
            "SOURCE_BUCKET",
            "TARGET_BUCKET",
            "TARGET_PREFIX",
            "CROSS_ACCOUNT_ROLE_ARN",
            "EXTERNAL_ID",
            "EVENT_PAYLOAD",
            "MAX_RETRIES",
            "RETRY_BASE_DELAY",
            "LOG_LEVEL",
            "BATCH_SIZE",
            "CONTINUE_ON_ERROR",
            "STORAGE_CLASS",
            "SERVER_SIDE_ENCRYPTION",
            "KMS_KEY_ID",
            "SNS_TOPIC_ARN",
            "DLQ_QUEUE_URL",
            "METRICS_NAMESPACE",
            "ENVIRONMENT",
        ]
        
        # Get all provided arguments
        args = getResolvedOptions(sys.argv, expected_params)
        return {f"--{k}" if not k.startswith("--") else k: v for k, v in args.items()}
    else:
        # For local testing, parse command line arguments
        args = {}
        i = 1
        while i < len(sys.argv):
            if sys.argv[i].startswith("--"):
                key = sys.argv[i]
                if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--"):
                    args[key] = sys.argv[i + 1]
                    i += 2
                else:
                    args[key] = "true"
                    i += 1
            else:
                i += 1
        return args


def main() -> int:
    """
    Main entry point for the Glue job.
    
    Returns:
        Exit code
    """
    try:
        glue_args = get_glue_args()
        job = GuidewireS3CopyJob(glue_args=glue_args)
        return job.run()
    except Exception as e:
        print(f"FATAL ERROR: {e}", file=sys.stderr)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
