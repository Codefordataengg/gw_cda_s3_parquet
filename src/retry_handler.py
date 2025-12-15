"""
Retry Handler for Guidewire S3 Copy Job

Provides robust retry logic with:
- Exponential backoff
- Jitter for thundering herd prevention
- Configurable retry policies
- Detailed retry logging
"""

import random
import time
from functools import wraps
from typing import Any, Callable, Optional, Set, Tuple, Type, TypeVar, Union

from botocore.exceptions import ClientError

from .config_loader import RetryConfig
from .exceptions import RetryExhaustedError, S3ThrottlingError
from .logger import JobLogger, Timer

# Type variable for decorated functions
F = TypeVar("F", bound=Callable[..., Any])


class RetryPolicy:
    """
    Retry policy configuration and decision logic.
    
    Determines whether an error is retryable and calculates
    delay between retry attempts.
    """

    DEFAULT_RETRYABLE_CODES: Set[str] = {
        "SlowDown",
        "ServiceUnavailable",
        "InternalError",
        "RequestTimeout",
        "RequestTimeTooSkewed",
        "ThrottlingException",
        "Throttling",
        "ProvisionedThroughputExceededException",
        "TransientError",
        "ServiceException",
        "InternalServerError",
        "BandwidthLimitExceeded",
    }

    NON_RETRYABLE_CODES: Set[str] = {
        "AccessDenied",
        "InvalidAccessKeyId",
        "InvalidSecurityToken",
        "ExpiredToken",
        "SignatureDoesNotMatch",
        "InvalidBucketName",
        "NoSuchBucket",
        "NoSuchKey",
        "InvalidParameterValue",
        "MalformedXML",
        "InvalidRequest",
    }

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        multiplier: float = 2.0,
        jitter: float = 0.1,
        retryable_codes: Optional[Set[str]] = None,
    ) -> None:
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.multiplier = multiplier
        self.jitter = jitter
        self.retryable_codes = retryable_codes or self.DEFAULT_RETRYABLE_CODES

    @classmethod
    def from_config(cls, config: RetryConfig) -> "RetryPolicy":
        return cls(
            max_attempts=config.max_attempts,
            base_delay=config.base_delay,
            max_delay=config.max_delay,
            multiplier=config.multiplier,
            jitter=config.jitter,
            retryable_codes=set(config.retryable_errors),
        )

    def is_retryable(self, error: Exception) -> bool:
        if isinstance(error, ClientError):
            error_code = error.response.get("Error", {}).get("Code", "")
            if error_code in self.NON_RETRYABLE_CODES:
                return False
            if error_code in self.retryable_codes:
                return True
            status_code = error.response.get("ResponseMetadata", {}).get(
                "HTTPStatusCode", 0
            )
            if status_code in (429, 500, 502, 503, 504):
                return True
            return False
        
        if hasattr(error, "is_retryable"):
            return getattr(error, "is_retryable", False)
        
        error_type = type(error).__name__
        transient_types = {
            "ConnectionError",
            "TimeoutError",
            "ConnectionResetError",
            "BrokenPipeError",
            "ReadTimeoutError",
            "ConnectTimeoutError",
        }
        return error_type in transient_types

    def calculate_delay(self, attempt: int) -> float:
        base = self.base_delay * (self.multiplier ** (attempt - 1))
        delay = min(base, self.max_delay)
        jitter_range = delay * self.jitter
        jitter_value = random.uniform(-jitter_range, jitter_range)
        return max(0, delay + jitter_value)

    def get_error_info(self, error: Exception) -> Tuple[str, str]:
        if isinstance(error, ClientError):
            error_code = error.response.get("Error", {}).get("Code", "Unknown")
            error_message = error.response.get("Error", {}).get("Message", str(error))
            return error_code, error_message
        return type(error).__name__, str(error)


class RetryHandler:
    """
    Retry handler for executing operations with retry logic.
    """

    def __init__(
        self,
        policy: Optional[RetryPolicy] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        self.policy = policy or RetryPolicy()
        self.logger = logger or JobLogger()

    def execute(
        self,
        operation: Callable[[], Any],
        operation_name: str = "operation",
        context: Optional[dict] = None,
    ) -> Any:
        context = context or {}
        last_error: Optional[Exception] = None
        
        for attempt in range(1, self.policy.max_attempts + 1):
            try:
                with Timer() as timer:
                    result = operation()
                
                if attempt > 1:
                    self.logger.info(
                        f"Operation '{operation_name}' succeeded on attempt {attempt}",
                        operation=operation_name,
                        attempt=attempt,
                        duration_ms=timer.duration_ms,
                        **context,
                    )
                
                return result
                
            except Exception as e:
                last_error = e
                error_code, error_message = self.policy.get_error_info(e)
                
                if not self.policy.is_retryable(e):
                    self.logger.error(
                        f"Non-retryable error in '{operation_name}': {error_code}",
                        operation=operation_name,
                        attempt=attempt,
                        error_code=error_code,
                        error_message=error_message,
                        is_retryable=False,
                        **context,
                    )
                    raise
                
                if attempt >= self.policy.max_attempts:
                    self.logger.error(
                        f"Retry exhausted for '{operation_name}' after {attempt} attempts",
                        operation=operation_name,
                        attempt=attempt,
                        max_attempts=self.policy.max_attempts,
                        error_code=error_code,
                        error_message=error_message,
                        **context,
                    )
                    raise RetryExhaustedError(
                        operation=operation_name,
                        max_attempts=self.policy.max_attempts,
                        last_error=e,
                        details=context,
                    )
                
                delay = self.policy.calculate_delay(attempt)
                
                self.logger.warning(
                    f"Retrying '{operation_name}' (attempt {attempt}/{self.policy.max_attempts}) "
                    f"after {delay:.2f}s delay",
                    operation=operation_name,
                    attempt=attempt,
                    max_attempts=self.policy.max_attempts,
                    delay_seconds=delay,
                    error_code=error_code,
                    error_message=error_message,
                    **context,
                )
                
                time.sleep(delay)
        
        raise RetryExhaustedError(
            operation=operation_name,
            max_attempts=self.policy.max_attempts,
            last_error=last_error,
            details=context,
        )


def with_retry(
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    multiplier: float = 2.0,
    jitter: float = 0.1,
    retryable_exceptions: Optional[Tuple[Type[Exception], ...]] = None,
    logger: Optional[JobLogger] = None,
) -> Callable[[F], F]:
    """
    Decorator for adding retry logic to functions.
    """
    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            policy = RetryPolicy(
                max_attempts=max_attempts,
                base_delay=base_delay,
                max_delay=max_delay,
                multiplier=multiplier,
                jitter=jitter,
            )
            handler = RetryHandler(policy=policy, logger=logger)
            
            def operation() -> Any:
                return func(*args, **kwargs)
            
            return handler.execute(
                operation=operation,
                operation_name=func.__name__,
                context={"function": func.__name__},
            )
        
        return wrapper  # type: ignore
    return decorator


class RetryableOperation:
    """
    Context manager for retryable operations with detailed tracking.
    """

    def __init__(
        self,
        handler: RetryHandler,
        operation_name: str,
        context: Optional[dict] = None,
    ) -> None:
        self.handler = handler
        self.operation_name = operation_name
        self.context = context or {}
        self.attempt = 0
        self.success = False
        self.last_error: Optional[Exception] = None

    def __enter__(self) -> "RetryableOperation":
        self.attempt += 1
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        if exc_type is None:
            self.success = True
            return False
        
        self.last_error = exc_val
        
        if not self.handler.policy.is_retryable(exc_val):
            return False
        
        if self.attempt >= self.handler.policy.max_attempts:
            return False
        
        delay = self.handler.policy.calculate_delay(self.attempt)
        
        self.handler.logger.warning(
            f"Retrying '{self.operation_name}' after error",
            operation=self.operation_name,
            attempt=self.attempt,
            delay_seconds=delay,
            **self.context,
        )
        
        time.sleep(delay)
        return True
