"""
Tests for Event Parser Module

Tests parsing and validation of Guidewire CDA EventBridge events.
"""

import json
import pytest
from datetime import datetime
from pathlib import Path

from src.event_parser import EventParser, FileInfo, GuidewireEvent, parse_event
from src.exceptions import (
    EventParsingError,
    InvalidEventFormatError,
    MissingEventFieldError,
)


class TestEventParser:
    """Test cases for EventParser class."""

    @pytest.fixture
    def sample_event(self) -> dict:
        """Load sample event from file."""
        event_path = Path(__file__).parent / "sample_events" / "sample_event.json"
        with open(event_path) as f:
            return json.load(f)

    @pytest.fixture
    def parser(self) -> EventParser:
        """Create a parser instance."""
        return EventParser()

    def test_parse_valid_event(self, parser: EventParser, sample_event: dict):
        """Test parsing a valid EventBridge event."""
        result = parser.parse(sample_event)
        
        assert isinstance(result, GuidewireEvent)
        assert result.table_name == "cc_claim"
        assert result.total_file_count == 5
        assert result.total_row_count == 6300  # Sum of all row counts
        assert len(result.files) == 5

    def test_parse_json_string(self, parser: EventParser, sample_event: dict):
        """Test parsing event from JSON string."""
        event_str = json.dumps(sample_event)
        result = parser.parse(event_str)
        
        assert result.table_name == "cc_claim"
        assert result.total_file_count == 5

    def test_parse_file_info(self, parser: EventParser, sample_event: dict):
        """Test file info extraction."""
        result = parser.parse(sample_event)
        
        first_file = result.files[0]
        assert isinstance(first_file, FileInfo)
        assert first_file.file_name == "part-00000-abc123.parquet"
        assert first_file.row_count == 1250
        assert first_file.file_size_bytes == 5242880

    def test_parse_missing_files(self, parser: EventParser):
        """Test parsing event with missing files field."""
        event = {
            "detail": {
                "tableName": "test_table",
                "timestamp": "2024-01-15T10:30:00Z",
            }
        }
        
        with pytest.raises(MissingEventFieldError) as exc_info:
            parser.parse(event)
        
        assert "files" in str(exc_info.value)

    def test_parse_missing_table_name(self, parser: EventParser):
        """Test parsing event with missing table name."""
        event = {
            "detail": {
                "files": [{"filePath": "test.parquet", "rowCount": 100}],
                "timestamp": "2024-01-15T10:30:00Z",
            }
        }
        
        with pytest.raises(MissingEventFieldError) as exc_info:
            parser.parse(event)
        
        assert "tableName" in str(exc_info.value)

    def test_parse_invalid_json(self, parser: EventParser):
        """Test parsing invalid JSON string."""
        with pytest.raises(InvalidEventFormatError):
            parser.parse("not valid json")

    def test_parse_simple_file_format(self, parser: EventParser):
        """Test parsing files as simple strings."""
        event = {
            "detail": {
                "tableName": "test_table",
                "timestamp": "2024-01-15T10:30:00Z",
                "files": [
                    "path/to/file1.parquet",
                    "path/to/file2.parquet",
                ],
            }
        }
        
        result = parser.parse(event)
        
        assert result.total_file_count == 2
        assert result.files[0].file_name == "file1.parquet"
        assert result.files[0].row_count == 0  # Unknown for simple format

    def test_parse_direct_detail_payload(self, parser: EventParser):
        """Test parsing when event is the detail payload directly."""
        event = {
            "tableName": "test_table",
            "timestamp": "2024-01-15T10:30:00Z",
            "files": [
                {"filePath": "test.parquet", "rowCount": 100}
            ],
        }
        
        result = parser.parse(event)
        
        assert result.table_name == "test_table"
        assert result.total_file_count == 1

    def test_file_info_s3_key_property(self):
        """Test FileInfo s3_key property strips leading slashes."""
        file_info = FileInfo(
            file_name="test.parquet",
            file_path="/path/to/test.parquet",
            row_count=100,
        )
        
        assert file_info.s3_key == "path/to/test.parquet"

    def test_parse_event_convenience_function(self, sample_event: dict):
        """Test the parse_event convenience function."""
        result = parse_event(sample_event)
        
        assert isinstance(result, GuidewireEvent)
        assert result.table_name == "cc_claim"


class TestFileInfo:
    """Test cases for FileInfo dataclass."""

    def test_to_dict(self):
        """Test FileInfo serialization to dictionary."""
        file_info = FileInfo(
            file_name="test.parquet",
            file_path="/path/to/test.parquet",
            row_count=1000,
            file_size_bytes=1024000,
            checksum="abc123",
        )
        
        result = file_info.to_dict()
        
        assert result["file_name"] == "test.parquet"
        assert result["row_count"] == 1000
        assert result["checksum"] == "abc123"


class TestGuidewireEvent:
    """Test cases for GuidewireEvent dataclass."""

    def test_to_dict(self):
        """Test GuidewireEvent serialization to dictionary."""
        event = GuidewireEvent(
            event_id="test-123",
            event_source="guidewire.cda",
            event_type="streamingfileprocessed",
            event_time=datetime(2024, 1, 15, 10, 30, 0),
            table_name="test_table",
            manifest_id="manifest-123",
            schema_version="2.0.0",
            files=[
                FileInfo(
                    file_name="test.parquet",
                    file_path="/path/test.parquet",
                    row_count=100,
                )
            ],
            total_row_count=100,
            total_file_count=1,
            raw_event={},
        )
        
        result = event.to_dict()
        
        assert result["event_id"] == "test-123"
        assert result["table_name"] == "test_table"
        assert result["total_file_count"] == 1
        assert len(result["files"]) == 1
