"""
Structured Logging Module for Guidewire S3 Copy Job

Provides production-grade JSON structured logging with:
- Correlation ID tracking
- Context propagation
- Sensitive data redaction
- Performance timing
"""

import json
import logging
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from typing import Any, Callable, Dict, Generator, Optional, TypeVar, Union
import uuid

# Thread-local storage for context
_context = threading.local()


def get_correlation_id() -> str:
    """Get the current correlation ID from thread-local storage."""
    return getattr(_context, "correlation_id", "no-correlation-id")


def set_correlation_id(correlation_id: Optional[str] = None) -> str:
    """
    Set the correlation ID in thread-local storage.
    
    Args:
        correlation_id: Optional ID to set. If None, generates a new UUID.
        
    Returns:
        The correlation ID that was set.
    """
    if correlation_id is None:
        correlation_id = str(uuid.uuid4())
    _context.correlation_id = correlation_id
    return correlation_id


def get_context() -> Dict[str, Any]:
    """Get all context values from thread-local storage."""
    return getattr(_context, "context", {})


def set_context(**kwargs: Any) -> None:
    """Set context values in thread-local storage."""
    if not hasattr(_context, "context"):
        _context.context = {}
    _context.context.update(kwargs)


def clear_context() -> None:
    """Clear all context values from thread-local storage."""
    _context.context = {}
    _context.correlation_id = None


class CorrelationIdFilter(logging.Filter):
    """Logging filter that adds correlation ID to all log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Add correlation ID and context to the log record."""
        record.correlation_id = get_correlation_id()
        
        # Add all context values as record attributes
        for key, value in get_context().items():
            setattr(record, key, value)
            
        return True


class SensitiveDataFilter(logging.Filter):
    """Filter that redacts sensitive data from log messages."""

    SENSITIVE_KEYS = {
        "password", "secret", "token", "api_key", "access_key",
        "secret_key", "credentials", "authorization", "auth",
    }

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact sensitive data from the log record."""
        if hasattr(record, "msg") and isinstance(record.msg, str):
            record.msg = self._redact_string(record.msg)
        return True

    def _redact_string(self, text: str) -> str:
        """Redact sensitive patterns from a string."""
        for key in self.SENSITIVE_KEYS:
            # Simple pattern matching for common formats
            import re
            pattern = rf'({key}["\']?\s*[:=]\s*["\']?)([^"\'\s,}}]+)'
            text = re.sub(pattern, r"\1[REDACTED]", text, flags=re.IGNORECASE)
        return text


class StructuredJsonFormatter(logging.Formatter):
    """
    JSON formatter for structured logging.
    
    Outputs log records as single-line JSON objects suitable for
    CloudWatch Logs and log aggregation systems.
    """

    def __init__(
        self,
        service_name: str = "guidewire-s3-copy-job",
        version: str = "1.0.0",
        include_timestamp: bool = True,
    ) -> None:
        """
        Initialize the JSON formatter.
        
        Args:
            service_name: Name of the service for log identification
            version: Version of the application
            include_timestamp: Whether to include ISO timestamp
        """
        super().__init__()
        self.service_name = service_name
        self.version = version
        self.include_timestamp = include_timestamp
        
        # Context fields to include from log record
        self.context_fields = {
            "correlation_id", "job_run_id", "table_name", "source_bucket",
            "target_bucket", "file_count", "batch_id", "file_name",
            "row_count", "duration_ms",
        }

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record as JSON."""
        log_data: Dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service_name,
            "version": self.version,
        }

        if self.include_timestamp:
            log_data["timestamp"] = datetime.now(timezone.utc).isoformat()

        # Add correlation ID
        log_data["correlation_id"] = getattr(
            record, "correlation_id", "no-correlation-id"
        )

        # Add context fields if present
        for field in self.context_fields:
            if hasattr(record, field):
                value = getattr(record, field)
                if value is not None:
                    log_data[field] = value

        # Add extra fields from the log call
        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            log_data.update(record.extra_data)

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]) if record.exc_info[1] else None,
                "traceback": self.formatException(record.exc_info),
            }

        # Add source location for DEBUG and ERROR levels
        if record.levelno in (logging.DEBUG, logging.ERROR, logging.CRITICAL):
            log_data["source"] = {
                "file": record.filename,
                "line": record.lineno,
                "function": record.funcName,
            }

        return json.dumps(log_data, default=str, ensure_ascii=False)


class JobLogger:
    """
    High-level logger interface for the Glue job.
    
    Provides convenient methods for structured logging with automatic
    context propagation and timing measurements.
    """

    def __init__(
        self,
        name: str = "guidewire_s3_copy",
        level: int = logging.INFO,
    ) -> None:
        """
        Initialize the job logger.
        
        Args:
            name: Logger name
            level: Logging level
        """
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)
        
        # Prevent duplicate handlers
        if not self.logger.handlers:
            self._setup_handlers(level)

    def _setup_handlers(self, level: int) -> None:
        """Set up logging handlers with JSON formatting."""
        # Console handler with JSON formatting
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(StructuredJsonFormatter())
        console_handler.addFilter(CorrelationIdFilter())
        console_handler.addFilter(SensitiveDataFilter())
        
        self.logger.addHandler(console_handler)

    def _log(
        self,
        level: int,
        message: str,
        extra_data: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> None:
        """Internal logging method with extra data support."""
        extra = {"extra_data": extra_data or {}}
        extra["extra_data"].update(kwargs)
        self.logger.log(level, message, extra=extra)

    def debug(self, message: str, **kwargs: Any) -> None:
        """Log a debug message."""
        self._log(logging.DEBUG, message, **kwargs)

    def info(self, message: str, **kwargs: Any) -> None:
        """Log an info message."""
        self._log(logging.INFO, message, **kwargs)

    def warning(self, message: str, **kwargs: Any) -> None:
        """Log a warning message."""
        self._log(logging.WARNING, message, **kwargs)

    def error(
        self,
        message: str,
        exc_info: bool = False,
        **kwargs: Any,
    ) -> None:
        """Log an error message."""
        self.logger.error(
            message,
            exc_info=exc_info,
            extra={"extra_data": kwargs},
        )

    def critical(
        self,
        message: str,
        exc_info: bool = False,
        **kwargs: Any,
    ) -> None:
        """Log a critical message."""
        self.logger.critical(
            message,
            exc_info=exc_info,
            extra={"extra_data": kwargs},
        )

    def log_file_processed(
        self,
        file_name: str,
        row_count: int,
        duration_ms: float,
        source_bucket: str,
        target_bucket: str,
        status: str = "SUCCESS",
        file_size_bytes: Optional[int] = None,
    ) -> None:
        """
        Log a file processing event with standardized fields.
        
        Args:
            file_name: Name of the processed file
            row_count: Number of rows in the file
            duration_ms: Processing duration in milliseconds
            source_bucket: Source S3 bucket
            target_bucket: Target S3 bucket
            status: Processing status (SUCCESS, FAILED, SKIPPED)
            file_size_bytes: Optional file size in bytes
        """
        log_data = {
            "file_name": file_name,
            "row_count": row_count,
            "duration_ms": round(duration_ms, 2),
            "source_bucket": source_bucket,
            "target_bucket": target_bucket,
            "status": status,
            "event_type": "file_processed",
        }
        
        if file_size_bytes is not None:
            log_data["file_size_bytes"] = file_size_bytes

        level = logging.INFO if status == "SUCCESS" else logging.ERROR
        self._log(level, f"File processed: {file_name}", extra_data=log_data)

    def log_batch_summary(
        self,
        table_name: str,
        total_files: int,
        successful_files: int,
        failed_files: int,
        total_rows: int,
        total_duration_ms: float,
    ) -> None:
        """
        Log a batch processing summary.
        
        Args:
            table_name: Name of the table being processed
            total_files: Total number of files in the batch
            successful_files: Number of successfully processed files
            failed_files: Number of failed files
            total_rows: Total rows processed
            total_duration_ms: Total processing duration in milliseconds
        """
        success_rate = (
            (successful_files / total_files * 100) if total_files > 0 else 0
        )
        
        log_data = {
            "table_name": table_name,
            "total_files": total_files,
            "successful_files": successful_files,
            "failed_files": failed_files,
            "total_rows": total_rows,
            "total_duration_ms": round(total_duration_ms, 2),
            "success_rate_percent": round(success_rate, 2),
            "event_type": "batch_summary",
        }

        level = logging.INFO if failed_files == 0 else logging.WARNING
        self._log(
            level,
            f"Batch complete for table '{table_name}': "
            f"{successful_files}/{total_files} files, {total_rows} rows",
            extra_data=log_data,
        )


# Type variable for decorated functions
F = TypeVar("F", bound=Callable[..., Any])


def log_execution_time(
    logger: Optional[JobLogger] = None,
    operation_name: Optional[str] = None,
) -> Callable[[F], F]:
    """
    Decorator to log function execution time.
    
    Args:
        logger: Logger instance to use
        operation_name: Name of the operation for logging
        
    Returns:
        Decorated function
    """
    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            op_name = operation_name or func.__name__
            start_time = time.perf_counter()
            
            nonlocal logger
            if logger is None:
                logger = JobLogger()
            
            logger.debug(f"Starting operation: {op_name}")
            
            try:
                result = func(*args, **kwargs)
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.info(
                    f"Completed operation: {op_name}",
                    operation=op_name,
                    duration_ms=round(duration_ms, 2),
                    status="SUCCESS",
                )
                return result
            except Exception as e:
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.error(
                    f"Failed operation: {op_name}",
                    exc_info=True,
                    operation=op_name,
                    duration_ms=round(duration_ms, 2),
                    status="FAILED",
                    error=str(e),
                )
                raise
        
        return wrapper  # type: ignore
    return decorator


@contextmanager
def log_context(**kwargs: Any) -> Generator[None, None, None]:
    """
    Context manager for adding temporary context to log entries.
    
    Args:
        **kwargs: Context key-value pairs to add
        
    Yields:
        None
        
    Example:
        with log_context(table_name="claims", batch_id="123"):
            logger.info("Processing batch")  # Includes table_name and batch_id
    """
    previous_context = get_context().copy()
    set_context(**kwargs)
    try:
        yield
    finally:
        clear_context()
        set_context(**previous_context)


class Timer:
    """Context manager for timing code blocks."""

    def __init__(self) -> None:
        """Initialize the timer."""
        self.start_time: float = 0
        self.end_time: float = 0
        self.duration_ms: float = 0

    def __enter__(self) -> "Timer":
        """Start the timer."""
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, *args: Any) -> None:
        """Stop the timer and calculate duration."""
        self.end_time = time.perf_counter()
        self.duration_ms = (self.end_time - self.start_time) * 1000


def setup_logging(
    level: Union[str, int] = "INFO",
    service_name: str = "guidewire-s3-copy-job",
) -> JobLogger:
    """
    Set up logging for the application.
    
    Args:
        level: Logging level (string or int)
        service_name: Service name for log entries
        
    Returns:
        Configured JobLogger instance
    """
    # Convert string level to int if necessary
    if isinstance(level, str):
        level = getattr(logging, level.upper(), logging.INFO)
    
    # Set up root logger to capture all logs
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Add JSON handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(StructuredJsonFormatter(service_name=service_name))
    handler.addFilter(CorrelationIdFilter())
    handler.addFilter(SensitiveDataFilter())
    root_logger.addHandler(handler)
    
    # Reduce noise from boto3
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    
    return JobLogger(level=level)
