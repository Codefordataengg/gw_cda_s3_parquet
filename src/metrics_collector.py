"""
Metrics Collector for Guidewire S3 Copy Job

Collects and publishes metrics to CloudWatch for monitoring and alerting.
"""

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError

from .config_loader import MetricsConfig
from .logger import JobLogger


@dataclass
class FileMetric:
    """Metrics for a single file operation."""
    file_name: str
    row_count: int
    file_size_bytes: int
    duration_ms: float
    success: bool
    error_code: Optional[str] = None
    retry_count: int = 0


@dataclass
class BatchMetrics:
    """Aggregated metrics for a batch operation."""
    table_name: str
    total_files: int = 0
    successful_files: int = 0
    failed_files: int = 0
    total_rows: int = 0
    total_bytes: int = 0
    total_duration_ms: float = 0
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    end_time: Optional[datetime] = None
    file_metrics: List[FileMetric] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        if self.total_files == 0:
            return 0.0
        return (self.successful_files / self.total_files) * 100
    
    @property
    def elapsed_ms(self) -> float:
        end = self.end_time or datetime.now(timezone.utc)
        return (end - self.start_time).total_seconds() * 1000
    
    @property
    def average_file_duration_ms(self) -> float:
        if self.successful_files == 0:
            return 0.0
        return self.total_duration_ms / self.successful_files
    
    @property
    def throughput_files_per_second(self) -> float:
        elapsed_seconds = self.elapsed_ms / 1000
        if elapsed_seconds == 0:
            return 0.0
        return self.successful_files / elapsed_seconds
    
    @property
    def throughput_rows_per_second(self) -> float:
        elapsed_seconds = self.elapsed_ms / 1000
        if elapsed_seconds == 0:
            return 0.0
        return self.total_rows / elapsed_seconds
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "table_name": self.table_name,
            "total_files": self.total_files,
            "successful_files": self.successful_files,
            "failed_files": self.failed_files,
            "total_rows": self.total_rows,
            "total_bytes": self.total_bytes,
            "total_duration_ms": round(self.total_duration_ms, 2),
            "elapsed_ms": round(self.elapsed_ms, 2),
            "success_rate_percent": round(self.success_rate, 2),
            "average_file_duration_ms": round(self.average_file_duration_ms, 2),
            "throughput_files_per_second": round(self.throughput_files_per_second, 2),
            "throughput_rows_per_second": round(self.throughput_rows_per_second, 2),
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
        }


class MetricsCollector:
    """
    Collects metrics and publishes to CloudWatch.
    """

    def __init__(
        self,
        config: Optional[MetricsConfig] = None,
        cloudwatch_client: Optional[Any] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        self.config = config or MetricsConfig()
        self.cloudwatch = cloudwatch_client or boto3.client("cloudwatch")
        self.logger = logger or JobLogger()
        self._batch_metrics: Optional[BatchMetrics] = None
        self._pending_metrics: List[Dict[str, Any]] = []

    def start_batch(self, table_name: str, total_files: int) -> BatchMetrics:
        self._batch_metrics = BatchMetrics(
            table_name=table_name,
            total_files=total_files,
        )
        
        self.logger.info(
            f"Started metrics collection for batch",
            table_name=table_name,
            total_files=total_files,
        )
        
        return self._batch_metrics

    def record_file_success(
        self,
        file_name: str,
        row_count: int,
        file_size_bytes: int,
        duration_ms: float,
        retry_count: int = 0,
    ) -> None:
        if self._batch_metrics is None:
            self.logger.warning("No active batch for metrics recording")
            return
        
        file_metric = FileMetric(
            file_name=file_name,
            row_count=row_count,
            file_size_bytes=file_size_bytes,
            duration_ms=duration_ms,
            success=True,
            retry_count=retry_count,
        )
        
        self._batch_metrics.file_metrics.append(file_metric)
        self._batch_metrics.successful_files += 1
        self._batch_metrics.total_rows += row_count
        self._batch_metrics.total_bytes += file_size_bytes
        self._batch_metrics.total_duration_ms += duration_ms

    def record_file_failure(
        self,
        file_name: str,
        row_count: int,
        error_code: str,
        duration_ms: float,
        retry_count: int = 0,
    ) -> None:
        if self._batch_metrics is None:
            self.logger.warning("No active batch for metrics recording")
            return
        
        file_metric = FileMetric(
            file_name=file_name,
            row_count=row_count,
            file_size_bytes=0,
            duration_ms=duration_ms,
            success=False,
            error_code=error_code,
            retry_count=retry_count,
        )
        
        self._batch_metrics.file_metrics.append(file_metric)
        self._batch_metrics.failed_files += 1

    def end_batch(self) -> BatchMetrics:
        if self._batch_metrics is None:
            raise ValueError("No active batch to end")
        
        self._batch_metrics.end_time = datetime.now(timezone.utc)
        
        self.logger.info(
            f"Completed batch metrics collection",
            **self._batch_metrics.to_dict(),
        )
        
        if self.config.enabled:
            self._publish_batch_metrics()
        
        result = self._batch_metrics
        self._batch_metrics = None
        return result

    def _publish_batch_metrics(self) -> None:
        if self._batch_metrics is None:
            return
        
        try:
            metrics = self._build_cloudwatch_metrics()
            
            for i in range(0, len(metrics), 20):
                batch = metrics[i:i + 20]
                self.cloudwatch.put_metric_data(
                    Namespace=self.config.namespace,
                    MetricData=batch,
                )
            
            self.logger.debug(
                f"Published {len(metrics)} metrics to CloudWatch",
                namespace=self.config.namespace,
            )
            
        except ClientError as e:
            self.logger.warning(
                f"Failed to publish metrics to CloudWatch: {e}",
                error=str(e),
            )

    def _build_cloudwatch_metrics(self) -> List[Dict[str, Any]]:
        if self._batch_metrics is None:
            return []
        
        timestamp = datetime.now(timezone.utc)
        dimensions = self._build_dimensions()
        
        metrics = [
            {
                "MetricName": "FilesProcessed",
                "Value": self._batch_metrics.successful_files,
                "Unit": "Count",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "FilesFailed",
                "Value": self._batch_metrics.failed_files,
                "Unit": "Count",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "TotalRowsProcessed",
                "Value": self._batch_metrics.total_rows,
                "Unit": "Count",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "BytesCopied",
                "Value": self._batch_metrics.total_bytes,
                "Unit": "Bytes",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "ProcessingDuration",
                "Value": self._batch_metrics.elapsed_ms,
                "Unit": "Milliseconds",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "SuccessRate",
                "Value": self._batch_metrics.success_rate,
                "Unit": "Percent",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
            {
                "MetricName": "ThroughputFilesPerSecond",
                "Value": self._batch_metrics.throughput_files_per_second,
                "Unit": "Count/Second",
                "Timestamp": timestamp,
                "Dimensions": dimensions,
            },
        ]
        
        return metrics

    def _build_dimensions(self) -> List[Dict[str, str]]:
        dimensions = []
        
        for key, value in self.config.dimensions.items():
            dimensions.append({"Name": key, "Value": value})
        
        if self._batch_metrics and self._batch_metrics.table_name:
            dimensions.append({
                "Name": "TableName",
                "Value": self._batch_metrics.table_name,
            })
        
        return dimensions

    def get_file_summary(self) -> List[Dict[str, Any]]:
        if self._batch_metrics is None:
            return []
        
        return [
            {
                "file_name": fm.file_name,
                "row_count": fm.row_count,
                "file_size_bytes": fm.file_size_bytes,
                "duration_ms": round(fm.duration_ms, 2),
                "success": fm.success,
                "error_code": fm.error_code,
                "retry_count": fm.retry_count,
            }
            for fm in self._batch_metrics.file_metrics
        ]

    def log_file_summary_table(self) -> None:
        if self._batch_metrics is None:
            return
        
        self.logger.info("=" * 80)
        self.logger.info("FILE PROCESSING SUMMARY")
        self.logger.info("=" * 80)
        self.logger.info(
            f"{'#':<5} {'File Name':<40} {'Rows':<12} {'Status':<10} {'Duration (ms)':<15}"
        )
        self.logger.info("-" * 80)
        
        for idx, fm in enumerate(self._batch_metrics.file_metrics, 1):
            status = "SUCCESS" if fm.success else f"FAILED ({fm.error_code})"
            file_display = fm.file_name[:37] + "..." if len(fm.file_name) > 40 else fm.file_name
            
            self.logger.info(
                f"{idx:<5} {file_display:<40} {fm.row_count:<12,} {status:<10} {fm.duration_ms:<15.2f}",
                file_name=fm.file_name,
                row_count=fm.row_count,
                status="SUCCESS" if fm.success else "FAILED",
                duration_ms=fm.duration_ms,
            )
        
        self.logger.info("=" * 80)
        self.logger.info(
            f"TOTAL: {self._batch_metrics.successful_files} succeeded, "
            f"{self._batch_metrics.failed_files} failed, "
            f"{self._batch_metrics.total_rows:,} rows processed"
        )
        self.logger.info("=" * 80)
