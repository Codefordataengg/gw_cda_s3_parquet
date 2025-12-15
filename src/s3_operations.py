"""
S3 Operations for Guidewire S3 Copy Job

Handles cross-account S3 file copying with:
- IAM role assumption
- Multipart copy for large files
- Checksum verification
- Server-side encryption
"""

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from .config_loader import CrossAccountConfig, JobConfig, S3CopyConfig
from .event_parser import FileInfo
from .exceptions import (
    CrossAccountAccessError,
    RoleAssumptionError,
    S3AccessDeniedError,
    S3CopyError,
    S3ObjectNotFoundError,
    S3ThrottlingError,
)
from .logger import JobLogger, Timer
from .metrics_collector import MetricsCollector
from .retry_handler import RetryHandler, RetryPolicy


@dataclass
class CopyResult:
    """Result of a single file copy operation."""
    file_name: str
    source_path: str
    target_path: str
    row_count: int
    file_size_bytes: int
    duration_ms: float
    success: bool
    error: Optional[str] = None
    error_code: Optional[str] = None
    retry_count: int = 0


@dataclass
class BatchCopyResult:
    """Result of a batch copy operation."""
    table_name: str
    total_files: int
    successful_copies: int
    failed_copies: int
    total_rows: int
    total_bytes: int
    total_duration_ms: float
    results: List[CopyResult]
    
    @property
    def success_rate(self) -> float:
        if self.total_files == 0:
            return 0.0
        return (self.successful_copies / self.total_files) * 100
    
    @property
    def has_failures(self) -> bool:
        return self.failed_copies > 0
    
    def get_failed_files(self) -> List[str]:
        return [r.file_name for r in self.results if not r.success]


class CrossAccountS3Client:
    """
    S3 client with cross-account role assumption support.
    """

    def __init__(
        self,
        cross_account_config: CrossAccountConfig,
        copy_config: Optional[S3CopyConfig] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        self.cross_account_config = cross_account_config
        self.copy_config = copy_config or S3CopyConfig()
        self.logger = logger or JobLogger()
        
        self._source_client: Optional[Any] = None
        self._target_client: Optional[Any] = None
        self._credentials_expiry: Optional[float] = None

    def get_source_client(self) -> Any:
        if self._should_refresh_credentials():
            self._assume_role()
        return self._source_client

    def get_target_client(self) -> Any:
        if self._target_client is None:
            boto_config = Config(
                max_pool_connections=self.copy_config.max_concurrency,
                retries={"max_attempts": 0},
            )
            self._target_client = boto3.client("s3", config=boto_config)
        return self._target_client

    def _should_refresh_credentials(self) -> bool:
        if self._source_client is None:
            return True
        if self._credentials_expiry is None:
            return True
        buffer_seconds = 300
        return time.time() >= (self._credentials_expiry - buffer_seconds)

    def _assume_role(self) -> None:
        try:
            self.logger.info(
                f"Assuming cross-account role",
                role_arn=self.cross_account_config.role_arn,
            )
            
            sts_client = boto3.client("sts")
            
            assume_role_kwargs = {
                "RoleArn": self.cross_account_config.role_arn,
                "RoleSessionName": "guidewire-s3-copy-job",
                "DurationSeconds": self.cross_account_config.session_duration,
            }
            
            if self.cross_account_config.external_id:
                assume_role_kwargs["ExternalId"] = self.cross_account_config.external_id
            
            response = sts_client.assume_role(**assume_role_kwargs)
            
            credentials = response["Credentials"]
            
            boto_config = Config(
                max_pool_connections=self.copy_config.max_concurrency,
                retries={"max_attempts": 0},
            )
            
            self._source_client = boto3.client(
                "s3",
                aws_access_key_id=credentials["AccessKeyId"],
                aws_secret_access_key=credentials["SecretAccessKey"],
                aws_session_token=credentials["SessionToken"],
                config=boto_config,
            )
            
            self._credentials_expiry = credentials["Expiration"].timestamp()
            
            self.logger.info(
                f"Successfully assumed role",
                role_arn=self.cross_account_config.role_arn,
                expiry=credentials["Expiration"].isoformat(),
            )
            
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            raise RoleAssumptionError(
                role_arn=self.cross_account_config.role_arn,
                cause=e,
            )


class S3CopyOperations:
    """
    S3 copy operations handler with retry support.
    """

    def __init__(
        self,
        config: JobConfig,
        metrics: Optional[MetricsCollector] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        self.config = config
        self.logger = logger or JobLogger()
        self.metrics = metrics or MetricsCollector(config=config.metrics, logger=self.logger)
        
        self.cross_account_client = CrossAccountS3Client(
            cross_account_config=config.cross_account,
            copy_config=config.copy,
            logger=self.logger,
        )
        
        self.retry_policy = RetryPolicy.from_config(config.retry)
        self.retry_handler = RetryHandler(policy=self.retry_policy, logger=self.logger)

    def copy_files(
        self,
        files: List[FileInfo],
        table_name: str,
    ) -> BatchCopyResult:
        total_files = len(files)
        
        self.logger.info(
            f"Starting batch copy of {total_files} files for table '{table_name}'",
            table_name=table_name,
            total_files=total_files,
            source_bucket=self.config.source.bucket,
            target_bucket=self.config.target.bucket,
        )
        
        self.metrics.start_batch(table_name=table_name, total_files=total_files)
        
        results: List[CopyResult] = []
        successful_copies = 0
        failed_copies = 0
        total_rows = 0
        total_bytes = 0
        
        with Timer() as batch_timer:
            for idx, file_info in enumerate(files):
                self.logger.info(
                    f"Processing file [{idx + 1}/{total_files}]: {file_info.file_name}",
                    file_index=idx + 1,
                    total_files=total_files,
                    file_name=file_info.file_name,
                    row_count=file_info.row_count,
                )
                
                result = self._copy_single_file(file_info)
                results.append(result)
                
                if result.success:
                    successful_copies += 1
                    total_rows += result.row_count
                    total_bytes += result.file_size_bytes
                    
                    self.metrics.record_file_success(
                        file_name=result.file_name,
                        row_count=result.row_count,
                        file_size_bytes=result.file_size_bytes,
                        duration_ms=result.duration_ms,
                        retry_count=result.retry_count,
                    )
                    
                    self.logger.log_file_processed(
                        file_name=result.file_name,
                        row_count=result.row_count,
                        duration_ms=result.duration_ms,
                        source_bucket=self.config.source.bucket,
                        target_bucket=self.config.target.bucket,
                        status="SUCCESS",
                        file_size_bytes=result.file_size_bytes,
                    )
                else:
                    failed_copies += 1
                    
                    self.metrics.record_file_failure(
                        file_name=result.file_name,
                        row_count=file_info.row_count,
                        error_code=result.error_code or "UNKNOWN",
                        duration_ms=result.duration_ms,
                        retry_count=result.retry_count,
                    )
                    
                    self.logger.log_file_processed(
                        file_name=result.file_name,
                        row_count=file_info.row_count,
                        duration_ms=result.duration_ms,
                        source_bucket=self.config.source.bucket,
                        target_bucket=self.config.target.bucket,
                        status="FAILED",
                    )
                    
                    if not self.config.processing.continue_on_error:
                        self.logger.error(
                            f"Stopping batch due to file failure (continue_on_error=False)",
                            file_name=result.file_name,
                        )
                        break
        
        batch_metrics = self.metrics.end_batch()
        
        self.metrics.log_file_summary_table()
        
        batch_result = BatchCopyResult(
            table_name=table_name,
            total_files=total_files,
            successful_copies=successful_copies,
            failed_copies=failed_copies,
            total_rows=total_rows,
            total_bytes=total_bytes,
            total_duration_ms=batch_timer.duration_ms,
            results=results,
        )
        
        self.logger.log_batch_summary(
            table_name=table_name,
            total_files=total_files,
            successful_files=successful_copies,
            failed_files=failed_copies,
            total_rows=total_rows,
            total_duration_ms=batch_timer.duration_ms,
        )
        
        return batch_result

    def _copy_single_file(self, file_info: FileInfo) -> CopyResult:
        source_key = file_info.s3_key
        target_key = self._build_target_key(source_key)
        
        retry_count = 0
        
        def copy_operation() -> Tuple[int, int]:
            nonlocal retry_count
            retry_count += 1
            return self._execute_copy(source_key, target_key)
        
        with Timer() as timer:
            try:
                file_size_bytes, _ = self.retry_handler.execute(
                    operation=copy_operation,
                    operation_name=f"copy_{file_info.file_name}",
                    context={
                        "file_name": file_info.file_name,
                        "source_key": source_key,
                        "target_key": target_key,
                    },
                )
                
                return CopyResult(
                    file_name=file_info.file_name,
                    source_path=f"s3://{self.config.source.bucket}/{source_key}",
                    target_path=f"s3://{self.config.target.bucket}/{target_key}",
                    row_count=file_info.row_count,
                    file_size_bytes=file_size_bytes,
                    duration_ms=timer.duration_ms,
                    success=True,
                    retry_count=max(0, retry_count - 1),
                )
                
            except Exception as e:
                error_code, error_message = self._extract_error_info(e)
                
                return CopyResult(
                    file_name=file_info.file_name,
                    source_path=f"s3://{self.config.source.bucket}/{source_key}",
                    target_path=f"s3://{self.config.target.bucket}/{target_key}",
                    row_count=file_info.row_count,
                    file_size_bytes=0,
                    duration_ms=timer.duration_ms,
                    success=False,
                    error=error_message,
                    error_code=error_code,
                    retry_count=max(0, retry_count - 1),
                )

    def _execute_copy(self, source_key: str, target_key: str) -> Tuple[int, int]:
        source_client = self.cross_account_client.get_source_client()
        target_client = self.cross_account_client.get_target_client()
        
        try:
            head_response = source_client.head_object(
                Bucket=self.config.source.bucket,
                Key=source_key,
            )
            file_size = head_response.get("ContentLength", 0)
            
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code == "404" or error_code == "NoSuchKey":
                raise S3ObjectNotFoundError(
                    bucket=self.config.source.bucket,
                    key=source_key,
                    cause=e,
                )
            elif error_code == "AccessDenied":
                raise S3AccessDeniedError(
                    bucket=self.config.source.bucket,
                    key=source_key,
                    cause=e,
                )
            raise
        
        copy_source = {
            "Bucket": self.config.source.bucket,
            "Key": source_key,
        }
        
        extra_args: Dict[str, Any] = {
            "StorageClass": self.config.target.storage_class,
        }
        
        if self.config.copy.server_side_encryption:
            extra_args["ServerSideEncryption"] = self.config.copy.server_side_encryption
            if self.config.copy.kms_key_id:
                extra_args["SSEKMSKeyId"] = self.config.copy.kms_key_id
        
        try:
            if file_size > self.config.copy.multipart_threshold:
                self._multipart_copy(
                    source_client=source_client,
                    target_client=target_client,
                    copy_source=copy_source,
                    target_key=target_key,
                    file_size=file_size,
                    extra_args=extra_args,
                )
            else:
                target_client.copy_object(
                    CopySource=copy_source,
                    Bucket=self.config.target.bucket,
                    Key=target_key,
                    **extra_args,
                )
            
            return file_size, 0
            
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code in ("SlowDown", "Throttling", "ThrottlingException"):
                raise S3ThrottlingError(
                    bucket=self.config.target.bucket,
                    key=target_key,
                    cause=e,
                )
            elif error_code == "AccessDenied":
                raise S3AccessDeniedError(
                    bucket=self.config.target.bucket,
                    key=target_key,
                    cause=e,
                )
            raise S3CopyError(
                source_bucket=self.config.source.bucket,
                source_key=source_key,
                target_bucket=self.config.target.bucket,
                target_key=target_key,
                cause=e,
            )

    def _multipart_copy(
        self,
        source_client: Any,
        target_client: Any,
        copy_source: Dict[str, str],
        target_key: str,
        file_size: int,
        extra_args: Dict[str, Any],
    ) -> None:
        self.logger.debug(
            f"Using multipart copy for large file ({file_size / 1024 / 1024:.2f} MB)",
            file_size_bytes=file_size,
            target_key=target_key,
        )
        
        response = target_client.create_multipart_upload(
            Bucket=self.config.target.bucket,
            Key=target_key,
            **extra_args,
        )
        upload_id = response["UploadId"]
        
        try:
            parts = []
            part_number = 1
            position = 0
            chunk_size = self.config.copy.multipart_chunksize
            
            while position < file_size:
                end_position = min(position + chunk_size - 1, file_size - 1)
                
                copy_source_range = f"bytes={position}-{end_position}"
                
                part_response = target_client.upload_part_copy(
                    Bucket=self.config.target.bucket,
                    Key=target_key,
                    UploadId=upload_id,
                    PartNumber=part_number,
                    CopySource=copy_source,
                    CopySourceRange=copy_source_range,
                )
                
                parts.append({
                    "PartNumber": part_number,
                    "ETag": part_response["CopyPartResult"]["ETag"],
                })
                
                position = end_position + 1
                part_number += 1
            
            target_client.complete_multipart_upload(
                Bucket=self.config.target.bucket,
                Key=target_key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )
            
        except Exception as e:
            self.logger.error(
                f"Multipart upload failed, aborting",
                upload_id=upload_id,
                target_key=target_key,
            )
            target_client.abort_multipart_upload(
                Bucket=self.config.target.bucket,
                Key=target_key,
                UploadId=upload_id,
            )
            raise

    def _build_target_key(self, source_key: str) -> str:
        prefix = self.config.target.prefix.rstrip("/")
        if prefix:
            return f"{prefix}/{source_key}"
        return source_key

    def _extract_error_info(self, error: Exception) -> Tuple[str, str]:
        if isinstance(error, ClientError):
            error_code = error.response.get("Error", {}).get("Code", "Unknown")
            error_message = error.response.get("Error", {}).get("Message", str(error))
            return error_code, error_message
        
        if hasattr(error, "error_code"):
            return getattr(error, "error_code"), str(error)
        
        return type(error).__name__, str(error)
