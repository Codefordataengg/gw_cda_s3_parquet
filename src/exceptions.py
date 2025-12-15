"""
Custom Exceptions for Guidewire S3 Copy Job

This module defines a hierarchy of custom exceptions for precise error handling
and categorization throughout the application.
"""

from typing import Any, Dict, List, Optional


class GuidewireS3CopyError(Exception):
    """Base exception for all Guidewire S3 Copy job errors."""

    def __init__(
        self,
        message: str,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        """
        Initialize the base exception.

        Args:
            message: Human-readable error message
            error_code: Machine-readable error code for categorization
            details: Additional context about the error
            cause: The underlying exception that caused this error
        """
        super().__init__(message)
        self.message = message
        self.error_code = error_code or "UNKNOWN_ERROR"
        self.details = details or {}
        self.cause = cause

    def to_dict(self) -> Dict[str, Any]:
        """Convert exception to dictionary for logging/serialization."""
        return {
            "error_type": self.__class__.__name__,
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details,
            "cause": str(self.cause) if self.cause else None,
        }

    def __str__(self) -> str:
        """Return string representation of the error."""
        parts = [f"[{self.error_code}] {self.message}"]
        if self.details:
            parts.append(f"Details: {self.details}")
        if self.cause:
            parts.append(f"Caused by: {self.cause}")
        return " | ".join(parts)


# =============================================================================
# Configuration Errors
# =============================================================================


class ConfigurationError(GuidewireS3CopyError):
    """Raised when there's a configuration-related error."""

    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        details = details or {}
        if config_key:
            details["config_key"] = config_key
        super().__init__(
            message=message,
            error_code="CONFIG_ERROR",
            details=details,
            cause=cause,
        )


class MissingConfigurationError(ConfigurationError):
    """Raised when a required configuration value is missing."""

    def __init__(
        self,
        config_key: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=f"Required configuration '{config_key}' is missing",
            config_key=config_key,
            details=details,
        )
        self.error_code = "MISSING_CONFIG"


class InvalidConfigurationError(ConfigurationError):
    """Raised when a configuration value is invalid."""

    def __init__(
        self,
        config_key: str,
        value: Any,
        expected: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        details = details or {}
        details.update({"value": str(value), "expected": expected})
        super().__init__(
            message=f"Invalid configuration for '{config_key}': expected {expected}",
            config_key=config_key,
            details=details,
        )
        self.error_code = "INVALID_CONFIG"


# =============================================================================
# Event Parsing Errors
# =============================================================================


class EventParsingError(GuidewireS3CopyError):
    """Raised when there's an error parsing the EventBridge event."""

    def __init__(
        self,
        message: str,
        event_data: Optional[Dict[str, Any]] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        details = details or {}
        if event_data:
            # Truncate large event data for logging
            details["event_preview"] = str(event_data)[:500]
        super().__init__(
            message=message,
            error_code="EVENT_PARSE_ERROR",
            details=details,
            cause=cause,
        )


class MissingEventFieldError(EventParsingError):
    """Raised when a required field is missing from the event."""

    def __init__(
        self,
        field_name: str,
        event_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=f"Required field '{field_name}' is missing from event",
            event_data=event_data,
            details={"missing_field": field_name},
        )
        self.error_code = "MISSING_EVENT_FIELD"


class InvalidEventFormatError(EventParsingError):
    """Raised when the event format is invalid."""

    def __init__(
        self,
        message: str,
        event_data: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=message,
            event_data=event_data,
            cause=cause,
        )
        self.error_code = "INVALID_EVENT_FORMAT"


# =============================================================================
# S3 Operation Errors
# =============================================================================


class S3OperationError(GuidewireS3CopyError):
    """Base exception for S3 operation errors."""

    def __init__(
        self,
        message: str,
        bucket: Optional[str] = None,
        key: Optional[str] = None,
        error_code: str = "S3_ERROR",
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
        is_retryable: bool = False,
    ) -> None:
        details = details or {}
        if bucket:
            details["bucket"] = bucket
        if key:
            details["key"] = key
        details["is_retryable"] = is_retryable
        super().__init__(
            message=message,
            error_code=error_code,
            details=details,
            cause=cause,
        )
        self.bucket = bucket
        self.key = key
        self.is_retryable = is_retryable


class S3AccessDeniedError(S3OperationError):
    """Raised when access to S3 is denied."""

    def __init__(
        self,
        bucket: str,
        key: Optional[str] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=f"Access denied to S3 resource: s3://{bucket}/{key or ''}",
            bucket=bucket,
            key=key,
            error_code="S3_ACCESS_DENIED",
            cause=cause,
            is_retryable=False,  # Access denied is not retryable
        )


class S3ObjectNotFoundError(S3OperationError):
    """Raised when an S3 object is not found."""

    def __init__(
        self,
        bucket: str,
        key: str,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=f"S3 object not found: s3://{bucket}/{key}",
            bucket=bucket,
            key=key,
            error_code="S3_NOT_FOUND",
            cause=cause,
            is_retryable=False,
        )


class S3CopyError(S3OperationError):
    """Raised when an S3 copy operation fails."""

    def __init__(
        self,
        source_bucket: str,
        source_key: str,
        target_bucket: str,
        target_key: str,
        cause: Optional[Exception] = None,
        is_retryable: bool = True,
    ) -> None:
        super().__init__(
            message=f"Failed to copy s3://{source_bucket}/{source_key} to s3://{target_bucket}/{target_key}",
            bucket=source_bucket,
            key=source_key,
            error_code="S3_COPY_FAILED",
            details={
                "source_bucket": source_bucket,
                "source_key": source_key,
                "target_bucket": target_bucket,
                "target_key": target_key,
            },
            cause=cause,
            is_retryable=is_retryable,
        )


class S3ThrottlingError(S3OperationError):
    """Raised when S3 requests are being throttled."""

    def __init__(
        self,
        bucket: str,
        key: Optional[str] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=f"S3 request throttled for bucket: {bucket}",
            bucket=bucket,
            key=key,
            error_code="S3_THROTTLED",
            cause=cause,
            is_retryable=True,  # Throttling is retryable
        )


# =============================================================================
# Cross-Account Errors
# =============================================================================


class CrossAccountError(GuidewireS3CopyError):
    """Base exception for cross-account operation errors."""

    def __init__(
        self,
        message: str,
        role_arn: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        details = details or {}
        if role_arn:
            details["role_arn"] = role_arn
        super().__init__(
            message=message,
            error_code="CROSS_ACCOUNT_ERROR",
            details=details,
            cause=cause,
        )


class RoleAssumptionError(CrossAccountError):
    """Raised when IAM role assumption fails."""

    def __init__(
        self,
        role_arn: str,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=f"Failed to assume IAM role: {role_arn}",
            role_arn=role_arn,
            cause=cause,
        )
        self.error_code = "ROLE_ASSUMPTION_FAILED"


class CrossAccountAccessError(CrossAccountError):
    """Raised when cross-account access is denied."""

    def __init__(
        self,
        role_arn: str,
        resource: str,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=f"Cross-account access denied to {resource} using role {role_arn}",
            role_arn=role_arn,
            details={"resource": resource},
            cause=cause,
        )
        self.error_code = "CROSS_ACCOUNT_ACCESS_DENIED"


# =============================================================================
# Processing Errors
# =============================================================================


class ProcessingError(GuidewireS3CopyError):
    """Raised when there's an error during file processing."""

    def __init__(
        self,
        message: str,
        file_name: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        details = details or {}
        if file_name:
            details["file_name"] = file_name
        super().__init__(
            message=message,
            error_code="PROCESSING_ERROR",
            details=details,
            cause=cause,
        )


class BatchProcessingError(ProcessingError):
    """Raised when batch processing fails."""

    def __init__(
        self,
        message: str,
        failed_files: List[str],
        total_files: int,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(
            message=message,
            details={
                "failed_files": failed_files,
                "failed_count": len(failed_files),
                "total_files": total_files,
                "success_count": total_files - len(failed_files),
            },
            cause=cause,
        )
        self.error_code = "BATCH_PROCESSING_ERROR"
        self.failed_files = failed_files
        self.total_files = total_files


class FileValidationError(ProcessingError):
    """Raised when file validation fails."""

    def __init__(
        self,
        file_name: str,
        validation_error: str,
    ) -> None:
        super().__init__(
            message=f"File validation failed for '{file_name}': {validation_error}",
            file_name=file_name,
            details={"validation_error": validation_error},
        )
        self.error_code = "FILE_VALIDATION_ERROR"


# =============================================================================
# Retry Errors
# =============================================================================


class RetryExhaustedError(GuidewireS3CopyError):
    """Raised when all retry attempts have been exhausted."""

    def __init__(
        self,
        operation: str,
        max_attempts: int,
        last_error: Optional[Exception] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        details = details or {}
        details.update({
            "operation": operation,
            "max_attempts": max_attempts,
        })
        super().__init__(
            message=f"Retry exhausted for '{operation}' after {max_attempts} attempts",
            error_code="RETRY_EXHAUSTED",
            details=details,
            cause=last_error,
        )
        self.operation = operation
        self.max_attempts = max_attempts


# =============================================================================
# Timeout Errors
# =============================================================================


class TimeoutError(GuidewireS3CopyError):
    """Raised when an operation times out."""

    def __init__(
        self,
        operation: str,
        timeout_seconds: int,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        details = details or {}
        details.update({
            "operation": operation,
            "timeout_seconds": timeout_seconds,
        })
        super().__init__(
            message=f"Operation '{operation}' timed out after {timeout_seconds} seconds",
            error_code="TIMEOUT",
            details=details,
        )
