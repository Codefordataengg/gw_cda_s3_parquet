"""
Configuration Loader for Guidewire S3 Copy Job

Handles loading and validating configuration from multiple sources:
- YAML configuration files
- Environment variables
- Glue job parameters
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

from .exceptions import (
    ConfigurationError,
    InvalidConfigurationError,
    MissingConfigurationError,
)
from .logger import JobLogger


@dataclass
class S3SourceConfig:
    """S3 source bucket configuration."""
    bucket: str
    prefix_filter: str = ""


@dataclass
class S3TargetConfig:
    """S3 target bucket configuration."""
    bucket: str
    prefix: str = "guidewire/"
    storage_class: str = "STANDARD"


@dataclass
class CrossAccountConfig:
    """Cross-account access configuration."""
    role_arn: str
    session_duration: int = 3600
    external_id: str = ""


@dataclass
class S3CopyConfig:
    """S3 copy operation configuration."""
    multipart_threshold: int = 104857600  # 100 MB
    multipart_chunksize: int = 104857600  # 100 MB
    max_concurrency: int = 10
    verify_checksum: bool = True
    server_side_encryption: str = "AES256"
    kms_key_id: str = ""


@dataclass
class RetryConfig:
    """Retry configuration."""
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    multiplier: float = 2.0
    jitter: float = 0.1
    retryable_errors: List[str] = field(default_factory=lambda: [
        "SlowDown",
        "ServiceUnavailable",
        "InternalError",
        "RequestTimeout",
        "ThrottlingException",
    ])


@dataclass
class ProcessingConfig:
    """Processing configuration."""
    batch_size: int = 100
    file_timeout: int = 300
    job_timeout: int = 3600
    continue_on_error: bool = True
    enable_checkpointing: bool = False
    checkpoint_path: str = ""


@dataclass
class EventConfig:
    """Event configuration."""
    source: str = "guidewire.cda"
    detail_type: str = "streamingfileprocessed"
    required_fields: List[str] = field(default_factory=lambda: [
        "files", "tableName", "timestamp"
    ])
    optional_fields: List[str] = field(default_factory=lambda: [
        "rowCount", "schemaVersion", "manifestId"
    ])


@dataclass
class MetricsConfig:
    """Metrics configuration."""
    enabled: bool = True
    namespace: str = "Guidewire/S3Copy"
    dimensions: Dict[str, str] = field(default_factory=dict)


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str = "INFO"
    format: str = "json"
    include_stacktrace: bool = True


@dataclass
class AlertingConfig:
    """Alerting configuration."""
    sns_topic_arn: str = ""
    failure_threshold: int = 10
    alert_on_start: bool = False
    alert_on_completion: bool = True
    alert_on_file_failure: bool = False


@dataclass
class DLQConfig:
    """Dead Letter Queue configuration."""
    enabled: bool = True
    queue_url: str = ""
    include_payload: bool = True
    retention_seconds: int = 1209600  # 14 days


@dataclass
class JobConfig:
    """Complete job configuration."""
    # Job metadata
    job_name: str = "guidewire-s3-copy-job"
    job_version: str = "1.0.0"
    
    # S3 configuration
    source: S3SourceConfig = field(default_factory=lambda: S3SourceConfig(bucket=""))
    target: S3TargetConfig = field(default_factory=lambda: S3TargetConfig(bucket=""))
    cross_account: CrossAccountConfig = field(
        default_factory=lambda: CrossAccountConfig(role_arn="")
    )
    copy: S3CopyConfig = field(default_factory=S3CopyConfig)
    
    # Operation configuration
    retry: RetryConfig = field(default_factory=RetryConfig)
    processing: ProcessingConfig = field(default_factory=ProcessingConfig)
    event: EventConfig = field(default_factory=EventConfig)
    
    # Observability configuration
    metrics: MetricsConfig = field(default_factory=MetricsConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    alerting: AlertingConfig = field(default_factory=AlertingConfig)
    dlq: DLQConfig = field(default_factory=DLQConfig)


class ConfigLoader:
    """
    Configuration loader that merges config from multiple sources.
    
    Priority (highest to lowest):
    1. Glue job parameters (command-line arguments)
    2. Environment variables
    3. YAML configuration files
    4. Default values
    """

    # Mapping of Glue parameters to config paths
    PARAM_MAPPING = {
        "--SOURCE_BUCKET": "source.bucket",
        "--TARGET_BUCKET": "target.bucket",
        "--TARGET_PREFIX": "target.prefix",
        "--CROSS_ACCOUNT_ROLE_ARN": "cross_account.role_arn",
        "--EXTERNAL_ID": "cross_account.external_id",
        "--MAX_RETRIES": "retry.max_attempts",
        "--RETRY_BASE_DELAY": "retry.base_delay",
        "--LOG_LEVEL": "logging.level",
        "--BATCH_SIZE": "processing.batch_size",
        "--FILE_TIMEOUT": "processing.file_timeout",
        "--JOB_TIMEOUT": "processing.job_timeout",
        "--CONTINUE_ON_ERROR": "processing.continue_on_error",
        "--STORAGE_CLASS": "target.storage_class",
        "--SERVER_SIDE_ENCRYPTION": "copy.server_side_encryption",
        "--KMS_KEY_ID": "copy.kms_key_id",
        "--SNS_TOPIC_ARN": "alerting.sns_topic_arn",
        "--DLQ_QUEUE_URL": "dlq.queue_url",
        "--METRICS_NAMESPACE": "metrics.namespace",
        "--ENVIRONMENT": "metrics.dimensions.Environment",
    }

    def __init__(
        self,
        config_path: Optional[Union[str, Path]] = None,
        glue_args: Optional[Dict[str, str]] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        """
        Initialize the configuration loader.
        
        Args:
            config_path: Path to YAML configuration file
            glue_args: Glue job arguments dictionary
            logger: Logger instance
        """
        self.config_path = Path(config_path) if config_path else None
        self.glue_args = glue_args or {}
        self.logger = logger or JobLogger()
        self._config_data: Dict[str, Any] = {}

    def load(self) -> JobConfig:
        """
        Load configuration from all sources and return a JobConfig object.
        
        Returns:
            Validated JobConfig object
            
        Raises:
            ConfigurationError: If configuration loading or validation fails
        """
        try:
            # Start with defaults
            self._config_data = self._get_defaults()
            
            # Load from YAML file if provided
            if self.config_path and self.config_path.exists():
                yaml_config = self._load_yaml()
                self._merge_config(yaml_config)
                self.logger.debug(f"Loaded config from YAML: {self.config_path}")
            
            # Apply environment variables
            self._apply_environment_variables()
            
            # Apply Glue job parameters (highest priority)
            self._apply_glue_parameters()
            
            # Resolve variable substitutions
            self._resolve_variables()
            
            # Build and validate the config object
            config = self._build_config()
            self._validate_config(config)
            
            self.logger.info(
                "Configuration loaded successfully",
                source_bucket=config.source.bucket,
                target_bucket=config.target.bucket,
                log_level=config.logging.level,
            )
            
            return config
            
        except ConfigurationError:
            raise
        except Exception as e:
            raise ConfigurationError(
                message=f"Failed to load configuration: {str(e)}",
                cause=e,
            )

    def _get_defaults(self) -> Dict[str, Any]:
        """Get default configuration values."""
        return {
            "job": {
                "name": "guidewire-s3-copy-job",
                "version": "1.0.0",
            },
            "source": {
                "bucket": "",
                "prefix_filter": "",
            },
            "target": {
                "bucket": "",
                "prefix": "guidewire/",
                "storage_class": "STANDARD",
            },
            "cross_account": {
                "role_arn": "",
                "session_duration": 3600,
                "external_id": "",
            },
            "copy": {
                "multipart_threshold": 104857600,
                "multipart_chunksize": 104857600,
                "max_concurrency": 10,
                "verify_checksum": True,
                "server_side_encryption": "AES256",
                "kms_key_id": "",
            },
            "retry": {
                "max_attempts": 3,
                "base_delay": 1.0,
                "max_delay": 60.0,
                "multiplier": 2.0,
                "jitter": 0.1,
                "retryable_errors": [
                    "SlowDown",
                    "ServiceUnavailable",
                    "InternalError",
                    "RequestTimeout",
                    "ThrottlingException",
                ],
            },
            "processing": {
                "batch_size": 100,
                "file_timeout": 300,
                "job_timeout": 3600,
                "continue_on_error": True,
                "enable_checkpointing": False,
                "checkpoint_path": "",
            },
            "event": {
                "source": "guidewire.cda",
                "detail_type": "streamingfileprocessed",
                "required_fields": ["files", "tableName", "timestamp"],
                "optional_fields": ["rowCount", "schemaVersion", "manifestId"],
            },
            "metrics": {
                "enabled": True,
                "namespace": "Guidewire/S3Copy",
                "dimensions": {"Environment": "production"},
            },
            "logging": {
                "level": "INFO",
                "format": "json",
                "include_stacktrace": True,
            },
            "alerting": {
                "sns_topic_arn": "",
                "failure_threshold": 10,
                "alert_on_start": False,
                "alert_on_completion": True,
                "alert_on_file_failure": False,
            },
            "dlq": {
                "enabled": True,
                "queue_url": "",
                "include_payload": True,
                "retention_seconds": 1209600,
            },
        }

    def _load_yaml(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        try:
            with open(self.config_path, "r") as f:
                return yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            raise ConfigurationError(
                message=f"Invalid YAML in configuration file: {self.config_path}",
                cause=e,
            )
        except IOError as e:
            raise ConfigurationError(
                message=f"Cannot read configuration file: {self.config_path}",
                cause=e,
            )

    def _merge_config(self, new_config: Dict[str, Any]) -> None:
        """Deep merge new configuration into existing config data."""
        self._config_data = self._deep_merge(self._config_data, new_config)

    def _deep_merge(
        self,
        base: Dict[str, Any],
        override: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Deep merge two dictionaries."""
        result = base.copy()
        
        for key, value in override.items():
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
                
        return result

    def _apply_environment_variables(self) -> None:
        """Apply environment variables to configuration."""
        env_mapping = {
            "SOURCE_BUCKET": "source.bucket",
            "TARGET_BUCKET": "target.bucket",
            "TARGET_PREFIX": "target.prefix",
            "CROSS_ACCOUNT_ROLE_ARN": "cross_account.role_arn",
            "EXTERNAL_ID": "cross_account.external_id",
            "MAX_RETRIES": "retry.max_attempts",
            "LOG_LEVEL": "logging.level",
            "ENVIRONMENT": "metrics.dimensions.Environment",
            "SNS_TOPIC_ARN": "alerting.sns_topic_arn",
            "DLQ_QUEUE_URL": "dlq.queue_url",
        }
        
        for env_var, config_path in env_mapping.items():
            value = os.environ.get(env_var)
            if value:
                self._set_nested_value(config_path, value)
                self.logger.debug(f"Applied env var {env_var} to {config_path}")

    def _apply_glue_parameters(self) -> None:
        """Apply Glue job parameters to configuration."""
        for param, config_path in self.PARAM_MAPPING.items():
            # Try both with and without leading dashes
            value = self.glue_args.get(param) or self.glue_args.get(param.lstrip("-"))
            if value:
                # Convert string values to appropriate types
                converted_value = self._convert_value(value)
                self._set_nested_value(config_path, converted_value)
                self.logger.debug(f"Applied Glue param {param} to {config_path}")

    def _convert_value(self, value: str) -> Any:
        """Convert string value to appropriate type."""
        # Boolean conversion
        if value.lower() in ("true", "yes", "1"):
            return True
        if value.lower() in ("false", "no", "0"):
            return False
        
        # Integer conversion
        try:
            return int(value)
        except ValueError:
            pass
        
        # Float conversion
        try:
            return float(value)
        except ValueError:
            pass
        
        return value

    def _set_nested_value(self, path: str, value: Any) -> None:
        """Set a value in nested dictionary using dot notation."""
        keys = path.split(".")
        current = self._config_data
        
        for key in keys[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]
        
        current[keys[-1]] = value

    def _get_nested_value(
        self,
        path: str,
        default: Any = None,
    ) -> Any:
        """Get a value from nested dictionary using dot notation."""
        keys = path.split(".")
        current = self._config_data
        
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return default
        
        return current

    def _resolve_variables(self) -> None:
        """Resolve ${VAR} and ${VAR:default} patterns in config values."""
        self._config_data = self._resolve_dict(self._config_data)

    def _resolve_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Recursively resolve variables in a dictionary."""
        result = {}
        for key, value in data.items():
            if isinstance(value, dict):
                result[key] = self._resolve_dict(value)
            elif isinstance(value, str):
                result[key] = self._resolve_string(value)
            elif isinstance(value, list):
                result[key] = [
                    self._resolve_string(item) if isinstance(item, str) else item
                    for item in value
                ]
            else:
                result[key] = value
        return result

    def _resolve_string(self, value: str) -> str:
        """Resolve ${VAR} and ${VAR:default} patterns in a string."""
        pattern = r'\$\{([^}:]+)(?::([^}]*))?\}'
        
        def replace(match: re.Match) -> str:
            var_name = match.group(1)
            default = match.group(2) or ""
            
            # Check environment variable first
            env_value = os.environ.get(var_name)
            if env_value:
                return env_value
            
            # Check Glue args
            glue_value = self.glue_args.get(f"--{var_name}") or self.glue_args.get(var_name)
            if glue_value:
                return glue_value
            
            return default
        
        return re.sub(pattern, replace, value)

    def _build_config(self) -> JobConfig:
        """Build JobConfig object from loaded data."""
        data = self._config_data
        
        return JobConfig(
            job_name=data.get("job", {}).get("name", "guidewire-s3-copy-job"),
            job_version=data.get("job", {}).get("version", "1.0.0"),
            source=S3SourceConfig(**data.get("source", {})),
            target=S3TargetConfig(**data.get("target", {})),
            cross_account=CrossAccountConfig(**data.get("cross_account", {})),
            copy=S3CopyConfig(**data.get("copy", {})),
            retry=RetryConfig(**data.get("retry", {})),
            processing=ProcessingConfig(**data.get("processing", {})),
            event=EventConfig(**data.get("event", {})),
            metrics=MetricsConfig(**data.get("metrics", {})),
            logging=LoggingConfig(**data.get("logging", {})),
            alerting=AlertingConfig(**data.get("alerting", {})),
            dlq=DLQConfig(**data.get("dlq", {})),
        )

    def _validate_config(self, config: JobConfig) -> None:
        """Validate the configuration."""
        errors = []
        
        # Required fields
        if not config.source.bucket:
            errors.append("source.bucket is required")
        if not config.target.bucket:
            errors.append("target.bucket is required")
        if not config.cross_account.role_arn:
            errors.append("cross_account.role_arn is required")
        
        # Value validation
        if config.retry.max_attempts < 1:
            errors.append("retry.max_attempts must be >= 1")
        if config.retry.base_delay < 0:
            errors.append("retry.base_delay must be >= 0")
        if config.processing.batch_size < 1:
            errors.append("processing.batch_size must be >= 1")
        
        # Storage class validation
        valid_storage_classes = {
            "STANDARD", "STANDARD_IA", "INTELLIGENT_TIERING",
            "ONEZONE_IA", "GLACIER", "DEEP_ARCHIVE",
        }
        if config.target.storage_class not in valid_storage_classes:
            errors.append(
                f"target.storage_class must be one of: {valid_storage_classes}"
            )
        
        # Log level validation
        valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if config.logging.level.upper() not in valid_log_levels:
            errors.append(
                f"logging.level must be one of: {valid_log_levels}"
            )
        
        if errors:
            raise InvalidConfigurationError(
                config_key="multiple",
                value="see details",
                expected="valid configuration",
                details={"validation_errors": errors},
            )


def load_config(
    config_path: Optional[str] = None,
    glue_args: Optional[Dict[str, str]] = None,
) -> JobConfig:
    """
    Convenience function to load configuration.
    
    Args:
        config_path: Optional path to YAML config file
        glue_args: Optional Glue job arguments
        
    Returns:
        Validated JobConfig object
    """
    loader = ConfigLoader(config_path=config_path, glue_args=glue_args)
    return loader.load()
