"""
Tests for S3 Operations Module

Tests S3 copy operations with mocked AWS services.
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

from botocore.exceptions import ClientError

from src.config_loader import (
    CrossAccountConfig,
    JobConfig,
    RetryConfig,
    S3CopyConfig,
    S3SourceConfig,
    S3TargetConfig,
)
from src.event_parser import FileInfo
from src.s3_operations import (
    BatchCopyResult,
    CopyResult,
    CrossAccountS3Client,
    S3CopyOperations,
)
from src.exceptions import (
    RoleAssumptionError,
    S3AccessDeniedError,
    S3ObjectNotFoundError,
)


class TestCrossAccountS3Client:
    """Test cases for CrossAccountS3Client class."""

    @pytest.fixture
    def config(self) -> CrossAccountConfig:
        """Create a cross-account configuration."""
        return CrossAccountConfig(
            role_arn="arn:aws:iam::123456789012:role/TestRole",
            session_duration=3600,
        )

    @pytest.fixture
    def client(self, config: CrossAccountConfig) -> CrossAccountS3Client:
        """Create a CrossAccountS3Client instance."""
        return CrossAccountS3Client(cross_account_config=config)

    @patch("src.s3_operations.boto3")
    def test_assume_role_success(self, mock_boto3, client: CrossAccountS3Client):
        """Test successful role assumption."""
        # Mock STS client
        mock_sts = MagicMock()
        mock_sts.assume_role.return_value = {
            "Credentials": {
                "AccessKeyId": "AKIATEST",
                "SecretAccessKey": "secret",
                "SessionToken": "token",
                "Expiration": datetime.now(timezone.utc),
            }
        }
        mock_boto3.client.return_value = mock_sts
        
        # Trigger role assumption
        source_client = client.get_source_client()
        
        # Verify assume_role was called
        mock_sts.assume_role.assert_called_once()
        call_kwargs = mock_sts.assume_role.call_args[1]
        assert call_kwargs["RoleArn"] == "arn:aws:iam::123456789012:role/TestRole"

    @patch("src.s3_operations.boto3")
    def test_assume_role_failure(self, mock_boto3, client: CrossAccountS3Client):
        """Test role assumption failure."""
        # Mock STS client to raise error
        mock_sts = MagicMock()
        mock_sts.assume_role.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Not authorized"}},
            "AssumeRole",
        )
        mock_boto3.client.return_value = mock_sts
        
        with pytest.raises(RoleAssumptionError):
            client.get_source_client()

    @patch("src.s3_operations.boto3")
    def test_get_target_client(self, mock_boto3, client: CrossAccountS3Client):
        """Test getting target S3 client."""
        mock_s3 = MagicMock()
        mock_boto3.client.return_value = mock_s3
        
        target_client = client.get_target_client()
        
        assert target_client is not None
        mock_boto3.client.assert_called()


class TestS3CopyOperations:
    """Test cases for S3CopyOperations class."""

    @pytest.fixture
    def config(self) -> JobConfig:
        """Create a job configuration."""
        return JobConfig(
            source=S3SourceConfig(bucket="source-bucket"),
            target=S3TargetConfig(bucket="target-bucket", prefix="guidewire/"),
            cross_account=CrossAccountConfig(
                role_arn="arn:aws:iam::123456789012:role/TestRole"
            ),
            copy=S3CopyConfig(),
            retry=RetryConfig(max_attempts=2, base_delay=0.1),
        )

    @pytest.fixture
    def files(self) -> list:
        """Create sample file list."""
        return [
            FileInfo(
                file_name="file1.parquet",
                file_path="/table/file1.parquet",
                row_count=1000,
                file_size_bytes=1024000,
            ),
            FileInfo(
                file_name="file2.parquet",
                file_path="/table/file2.parquet",
                row_count=2000,
                file_size_bytes=2048000,
            ),
        ]

    @patch.object(CrossAccountS3Client, "get_source_client")
    @patch.object(CrossAccountS3Client, "get_target_client")
    def test_copy_files_success(
        self,
        mock_get_target,
        mock_get_source,
        config: JobConfig,
        files: list,
    ):
        """Test successful batch file copy."""
        # Setup mocks
        mock_source = MagicMock()
        mock_target = MagicMock()
        mock_get_source.return_value = mock_source
        mock_get_target.return_value = mock_target
        
        # Mock head_object response
        mock_source.head_object.return_value = {"ContentLength": 1024000}
        
        # Create operations instance
        ops = S3CopyOperations(config=config)
        
        # Execute copy
        result = ops.copy_files(files=files, table_name="test_table")
        
        # Verify results
        assert isinstance(result, BatchCopyResult)
        assert result.total_files == 2
        assert result.successful_copies == 2
        assert result.failed_copies == 0
        assert result.success_rate == 100.0

    @patch.object(CrossAccountS3Client, "get_source_client")
    @patch.object(CrossAccountS3Client, "get_target_client")
    def test_copy_files_partial_failure(
        self,
        mock_get_target,
        mock_get_source,
        config: JobConfig,
        files: list,
    ):
        """Test batch copy with some failures."""
        # Setup mocks
        mock_source = MagicMock()
        mock_target = MagicMock()
        mock_get_source.return_value = mock_source
        mock_get_target.return_value = mock_target
        
        # First file succeeds, second fails
        mock_source.head_object.side_effect = [
            {"ContentLength": 1024000},
            ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "Not found"}},
                "HeadObject",
            ),
        ]
        
        # Create operations instance
        ops = S3CopyOperations(config=config)
        
        # Execute copy
        result = ops.copy_files(files=files, table_name="test_table")
        
        # Verify results
        assert result.successful_copies == 1
        assert result.failed_copies == 1
        assert result.has_failures

    @patch.object(CrossAccountS3Client, "get_source_client")
    @patch.object(CrossAccountS3Client, "get_target_client")
    def test_build_target_key_with_prefix(
        self,
        mock_get_target,
        mock_get_source,
        config: JobConfig,
    ):
        """Test target key building with prefix."""
        ops = S3CopyOperations(config=config)
        
        target_key = ops._build_target_key("table/file.parquet")
        
        assert target_key == "guidewire/table/file.parquet"


class TestCopyResult:
    """Test cases for CopyResult dataclass."""

    def test_successful_result(self):
        """Test creating a successful copy result."""
        result = CopyResult(
            file_name="test.parquet",
            source_path="s3://source/test.parquet",
            target_path="s3://target/test.parquet",
            row_count=1000,
            file_size_bytes=1024000,
            duration_ms=150.5,
            success=True,
        )
        
        assert result.success
        assert result.error is None
        assert result.row_count == 1000

    def test_failed_result(self):
        """Test creating a failed copy result."""
        result = CopyResult(
            file_name="test.parquet",
            source_path="s3://source/test.parquet",
            target_path="s3://target/test.parquet",
            row_count=1000,
            file_size_bytes=0,
            duration_ms=50.0,
            success=False,
            error="Access denied",
            error_code="AccessDenied",
        )
        
        assert not result.success
        assert result.error_code == "AccessDenied"


class TestBatchCopyResult:
    """Test cases for BatchCopyResult dataclass."""

    def test_success_rate_calculation(self):
        """Test success rate calculation."""
        result = BatchCopyResult(
            table_name="test",
            total_files=10,
            successful_copies=8,
            failed_copies=2,
            total_rows=10000,
            total_bytes=10240000,
            total_duration_ms=5000,
            results=[],
        )
        
        assert result.success_rate == 80.0
        assert result.has_failures

    def test_get_failed_files(self):
        """Test getting list of failed files."""
        results = [
            CopyResult(
                file_name="success.parquet",
                source_path="s3://s/success.parquet",
                target_path="s3://t/success.parquet",
                row_count=100,
                file_size_bytes=1000,
                duration_ms=10,
                success=True,
            ),
            CopyResult(
                file_name="failed.parquet",
                source_path="s3://s/failed.parquet",
                target_path="s3://t/failed.parquet",
                row_count=100,
                file_size_bytes=0,
                duration_ms=10,
                success=False,
                error="Error",
            ),
        ]
        
        batch_result = BatchCopyResult(
            table_name="test",
            total_files=2,
            successful_copies=1,
            failed_copies=1,
            total_rows=100,
            total_bytes=1000,
            total_duration_ms=20,
            results=results,
        )
        
        failed = batch_result.get_failed_files()
        
        assert len(failed) == 1
        assert "failed.parquet" in failed
