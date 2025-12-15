"""
Event Parser for Guidewire CDA EventBridge Events

Handles parsing and validation of EventBridge events from Guidewire CDA
lifecycle notifications (e.g., streamingfileprocessed).
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from .exceptions import (
    EventParsingError,
    InvalidEventFormatError,
    MissingEventFieldError,
)
from .logger import JobLogger


@dataclass
class FileInfo:
    """Information about a single file from the event."""
    file_name: str
    file_path: str
    row_count: int
    file_size_bytes: Optional[int] = None
    checksum: Optional[str] = None
    partition_values: Optional[Dict[str, str]] = None
    schema_version: Optional[str] = None
    
    @property
    def s3_key(self) -> str:
        """Get the S3 key (path) for this file."""
        return self.file_path.lstrip("/")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization."""
        return {
            "file_name": self.file_name,
            "file_path": self.file_path,
            "row_count": self.row_count,
            "file_size_bytes": self.file_size_bytes,
            "checksum": self.checksum,
            "partition_values": self.partition_values,
            "schema_version": self.schema_version,
        }


@dataclass
class GuidewireEvent:
    """Parsed Guidewire CDA event."""
    # Event metadata
    event_id: str
    event_source: str
    event_type: str
    event_time: datetime
    
    # Guidewire-specific data
    table_name: str
    manifest_id: Optional[str]
    schema_version: Optional[str]
    
    # File information
    files: List[FileInfo]
    
    # Aggregated statistics
    total_row_count: int
    total_file_count: int
    
    # Raw event for reference
    raw_event: Dict[str, Any] = field(repr=False)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for logging/serialization."""
        return {
            "event_id": self.event_id,
            "event_source": self.event_source,
            "event_type": self.event_type,
            "event_time": self.event_time.isoformat(),
            "table_name": self.table_name,
            "manifest_id": self.manifest_id,
            "schema_version": self.schema_version,
            "total_row_count": self.total_row_count,
            "total_file_count": self.total_file_count,
            "files": [f.to_dict() for f in self.files],
        }


class EventParser:
    """
    Parser for Guidewire CDA EventBridge events.
    
    Supports multiple event formats and provides detailed validation
    with helpful error messages.
    """

    def __init__(
        self,
        expected_source: str = "guidewire.cda",
        expected_detail_type: str = "streamingfileprocessed",
        required_fields: Optional[List[str]] = None,
        logger: Optional[JobLogger] = None,
    ) -> None:
        """
        Initialize the event parser.
        
        Args:
            expected_source: Expected event source
            expected_detail_type: Expected event detail type
            required_fields: List of required fields in the event detail
            logger: Logger instance
        """
        self.expected_source = expected_source
        self.expected_detail_type = expected_detail_type
        self.required_fields = required_fields or ["files", "tableName"]
        self.logger = logger or JobLogger()

    def parse(self, event: Union[str, Dict[str, Any]]) -> GuidewireEvent:
        """
        Parse an EventBridge event from Guidewire CDA.
        
        Args:
            event: Event payload (JSON string or dictionary)
            
        Returns:
            Parsed GuidewireEvent object
            
        Raises:
            EventParsingError: If parsing fails
            MissingEventFieldError: If required fields are missing
            InvalidEventFormatError: If event format is invalid
        """
        try:
            # Parse JSON string if necessary
            event_data = self._parse_json(event)
            
            self.logger.debug(
                "Parsing event",
                event_keys=list(event_data.keys()) if isinstance(event_data, dict) else None,
            )
            
            # Handle different event envelope formats
            event_data = self._unwrap_event(event_data)
            
            # Extract and validate metadata
            metadata = self._extract_metadata(event_data)
            
            # Extract detail/payload
            detail = self._extract_detail(event_data)
            
            # Validate required fields
            self._validate_required_fields(detail)
            
            # Parse files
            files = self._parse_files(detail)
            
            # Build the parsed event
            parsed_event = GuidewireEvent(
                event_id=metadata["event_id"],
                event_source=metadata["event_source"],
                event_type=metadata["event_type"],
                event_time=metadata["event_time"],
                table_name=self._extract_table_name(detail),
                manifest_id=detail.get("manifestId"),
                schema_version=detail.get("schemaVersion"),
                files=files,
                total_row_count=sum(f.row_count for f in files),
                total_file_count=len(files),
                raw_event=event_data,
            )
            
            self.logger.info(
                f"Parsed event with {parsed_event.total_file_count} files, "
                f"{parsed_event.total_row_count} total rows",
                table_name=parsed_event.table_name,
                file_count=parsed_event.total_file_count,
                total_rows=parsed_event.total_row_count,
                event_id=parsed_event.event_id,
            )
            
            # Log individual file details
            self._log_file_details(files)
            
            return parsed_event
            
        except (EventParsingError, MissingEventFieldError, InvalidEventFormatError):
            raise
        except Exception as e:
            raise EventParsingError(
                message=f"Unexpected error parsing event: {str(e)}",
                event_data=event_data if isinstance(event, dict) else None,
                cause=e,
            )

    def _parse_json(self, event: Union[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Parse JSON string to dictionary if necessary."""
        if isinstance(event, str):
            try:
                return json.loads(event)
            except json.JSONDecodeError as e:
                raise InvalidEventFormatError(
                    message=f"Invalid JSON in event payload: {str(e)}",
                    cause=e,
                )
        elif isinstance(event, dict):
            return event
        else:
            raise InvalidEventFormatError(
                message=f"Event must be a JSON string or dictionary, got {type(event).__name__}",
            )

    def _unwrap_event(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Unwrap event from potential nested structures.
        
        Handles cases where the event might be nested in:
        - Glue job arguments (--EVENT_PAYLOAD parameter)
        - SNS message wrapper
        - Step Functions input
        """
        # Check for nested JSON string in common wrapper fields
        for wrapper_field in ["body", "Message", "event", "payload", "Payload"]:
            if wrapper_field in event_data:
                nested = event_data[wrapper_field]
                if isinstance(nested, str):
                    try:
                        return json.loads(nested)
                    except json.JSONDecodeError:
                        pass
                elif isinstance(nested, dict):
                    return nested
        
        return event_data

    def _extract_metadata(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract event metadata from the envelope."""
        # EventBridge format
        if "source" in event_data and "detail-type" in event_data:
            return {
                "event_id": event_data.get("id", "unknown"),
                "event_source": event_data.get("source", self.expected_source),
                "event_type": event_data.get("detail-type", self.expected_detail_type),
                "event_time": self._parse_timestamp(event_data.get("time")),
            }
        
        # Fallback for direct detail payload
        return {
            "event_id": event_data.get("eventId", event_data.get("id", "unknown")),
            "event_source": event_data.get("source", self.expected_source),
            "event_type": event_data.get("eventType", self.expected_detail_type),
            "event_time": self._parse_timestamp(
                event_data.get("timestamp", event_data.get("time"))
            ),
        }

    def _parse_timestamp(self, timestamp: Optional[Union[str, int, float]]) -> datetime:
        """Parse timestamp from various formats."""
        if timestamp is None:
            return datetime.utcnow()
        
        if isinstance(timestamp, (int, float)):
            # Unix timestamp (seconds or milliseconds)
            if timestamp > 1e12:  # Milliseconds
                return datetime.utcfromtimestamp(timestamp / 1000)
            return datetime.utcfromtimestamp(timestamp)
        
        if isinstance(timestamp, str):
            # Try ISO format first
            for fmt in [
                "%Y-%m-%dT%H:%M:%S.%fZ",
                "%Y-%m-%dT%H:%M:%SZ",
                "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%d %H:%M:%S",
            ]:
                try:
                    return datetime.strptime(timestamp, fmt)
                except ValueError:
                    continue
        
        # Fallback to current time
        self.logger.warning(f"Could not parse timestamp: {timestamp}, using current time")
        return datetime.utcnow()

    def _extract_detail(self, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Extract the detail/payload section from the event."""
        # EventBridge format
        if "detail" in event_data:
            detail = event_data["detail"]
            if isinstance(detail, str):
                try:
                    return json.loads(detail)
                except json.JSONDecodeError:
                    pass
            elif isinstance(detail, dict):
                return detail
        
        # Return the event data itself if no detail wrapper
        return event_data

    def _validate_required_fields(self, detail: Dict[str, Any]) -> None:
        """Validate that all required fields are present."""
        missing_fields = []
        
        for field in self.required_fields:
            # Check both camelCase and snake_case versions
            if field not in detail and self._to_snake_case(field) not in detail:
                missing_fields.append(field)
        
        if missing_fields:
            raise MissingEventFieldError(
                field_name=", ".join(missing_fields),
                event_data=detail,
            )

    def _to_snake_case(self, name: str) -> str:
        """Convert camelCase to snake_case."""
        import re
        return re.sub(r'(?<!^)(?=[A-Z])', '_', name).lower()

    def _extract_table_name(self, detail: Dict[str, Any]) -> str:
        """Extract table name from event detail."""
        table_name = (
            detail.get("tableName")
            or detail.get("table_name")
            or detail.get("TableName")
            or detail.get("table")
        )
        
        if not table_name:
            raise MissingEventFieldError(
                field_name="tableName",
                event_data=detail,
            )
        
        return str(table_name)

    def _parse_files(self, detail: Dict[str, Any]) -> List[FileInfo]:
        """Parse file information from event detail."""
        # Get files array
        files_data = (
            detail.get("files")
            or detail.get("Files")
            or detail.get("file_list")
            or []
        )
        
        if not files_data:
            raise MissingEventFieldError(
                field_name="files",
                event_data=detail,
            )
        
        if not isinstance(files_data, list):
            raise InvalidEventFormatError(
                message=f"'files' must be a list, got {type(files_data).__name__}",
                event_data=detail,
            )
        
        files = []
        for idx, file_data in enumerate(files_data):
            try:
                file_info = self._parse_single_file(file_data, idx)
                files.append(file_info)
            except Exception as e:
                self.logger.warning(
                    f"Failed to parse file at index {idx}: {str(e)}",
                    file_data=str(file_data)[:200],
                )
                # Continue processing other files
        
        if not files:
            raise InvalidEventFormatError(
                message="No valid files found in event",
                event_data=detail,
            )
        
        return files

    def _parse_single_file(
        self,
        file_data: Union[str, Dict[str, Any]],
        index: int,
    ) -> FileInfo:
        """Parse a single file entry from the files array."""
        # Handle simple string format (just file path)
        if isinstance(file_data, str):
            return FileInfo(
                file_name=file_data.split("/")[-1],
                file_path=file_data,
                row_count=0,  # Unknown for simple format
            )
        
        if not isinstance(file_data, dict):
            raise InvalidEventFormatError(
                message=f"File entry at index {index} must be string or object",
            )
        
        # Extract file path (try multiple field names)
        file_path = (
            file_data.get("filePath")
            or file_data.get("file_path")
            or file_data.get("path")
            or file_data.get("key")
            or file_data.get("s3Key")
            or file_data.get("s3_key")
        )
        
        if not file_path:
            raise MissingEventFieldError(
                field_name=f"files[{index}].filePath",
                event_data=file_data,
            )
        
        # Extract file name (derive from path if not provided)
        file_name = (
            file_data.get("fileName")
            or file_data.get("file_name")
            or file_data.get("name")
            or file_path.split("/")[-1]
        )
        
        # Extract row count
        row_count = int(
            file_data.get("rowCount")
            or file_data.get("row_count")
            or file_data.get("rows")
            or file_data.get("recordCount")
            or 0
        )
        
        # Extract optional fields
        file_size = file_data.get("fileSize") or file_data.get("file_size") or file_data.get("size")
        if file_size is not None:
            file_size = int(file_size)
        
        return FileInfo(
            file_name=file_name,
            file_path=file_path,
            row_count=row_count,
            file_size_bytes=file_size,
            checksum=file_data.get("checksum") or file_data.get("md5"),
            partition_values=file_data.get("partitionValues") or file_data.get("partition_values"),
            schema_version=file_data.get("schemaVersion") or file_data.get("schema_version"),
        )

    def _log_file_details(self, files: List[FileInfo]) -> None:
        """Log details of each file in the event."""
        self.logger.info(
            "File manifest details:",
            total_files=len(files),
        )
        
        for idx, file_info in enumerate(files):
            self.logger.info(
                f"  [{idx + 1}/{len(files)}] {file_info.file_name}",
                file_name=file_info.file_name,
                file_path=file_info.file_path,
                row_count=file_info.row_count,
                file_size_bytes=file_info.file_size_bytes,
            )


def parse_event(
    event: Union[str, Dict[str, Any]],
    logger: Optional[JobLogger] = None,
) -> GuidewireEvent:
    """
    Convenience function to parse an event.
    
    Args:
        event: Event payload
        logger: Optional logger instance
        
    Returns:
        Parsed GuidewireEvent object
    """
    parser = EventParser(logger=logger)
    return parser.parse(event)
