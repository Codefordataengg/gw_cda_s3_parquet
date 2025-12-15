"""
Guidewire CDA S3 Cross-Account Copy Job

A production-ready AWS Glue Python Shell job for copying Parquet files
from Guidewire Cloud Data Access (CDA) S3 buckets to your AWS S3 bucket.
"""

__version__ = "1.0.0"
__author__ = "Your Team"

from .config_loader import ConfigLoader, JobConfig, load_config
from .event_parser import EventParser, FileInfo, GuidewireEvent, parse_event
from .exceptions import (
    BatchProcessingError,
    ConfigurationError,
    CrossAccountError,
    EventParsingError,
    GuidewireS3CopyError,
    InvalidConfigurationError,
    InvalidEventFormatError,
    MissingConfigurationError,
    MissingEventFieldError,
    ProcessingError,
    RetryExhaustedError,
    RoleAssumptionError,
    S3AccessDeniedError,
    S3CopyError,
    S3ObjectNotFoundError,
    S3OperationError,
    S3ThrottlingError,
)
from .logger import (
    JobLogger,
    Timer,
    clear_context,
    get_context,
    get_correlation_id,
    log_context,
    log_execution_time,
    set_context,
    set_correlation_id,
    setup_logging,
)
from .metrics_collector import BatchMetrics, FileMetric, MetricsCollector
from .retry_handler import RetryHandler, RetryPolicy, with_retry
from .s3_operations import (
    BatchCopyResult,
    CopyResult,
    CrossAccountS3Client,
    S3CopyOperations,
)

__all__ = [
    # Version
    "__version__",
    # Config
    "ConfigLoader",
    "JobConfig",
    "load_config",
    # Events
    "EventParser",
    "FileInfo",
    "GuidewireEvent",
    "parse_event",
    # Exceptions
    "GuidewireS3CopyError",
    "ConfigurationError",
    "MissingConfigurationError",
    "InvalidConfigurationError",
    "EventParsingError",
    "MissingEventFieldError",
    "InvalidEventFormatError",
    "S3OperationError",
    "S3AccessDeniedError",
    "S3ObjectNotFoundError",
    "S3CopyError",
    "S3ThrottlingError",
    "CrossAccountError",
    "RoleAssumptionError",
    "ProcessingError",
    "BatchProcessingError",
    "RetryExhaustedError",
    # Logging
    "JobLogger",
    "Timer",
    "setup_logging",
    "set_correlation_id",
    "get_correlation_id",
    "set_context",
    "get_context",
    "clear_context",
    "log_context",
    "log_execution_time",
    # Metrics
    "MetricsCollector",
    "BatchMetrics",
    "FileMetric",
    # Retry
    "RetryHandler",
    "RetryPolicy",
    "with_retry",
    # S3 Operations
    "S3CopyOperations",
    "CrossAccountS3Client",
    "CopyResult",
    "BatchCopyResult",
]
