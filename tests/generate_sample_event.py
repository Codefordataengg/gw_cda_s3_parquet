#!/usr/bin/env python3
"""
Generate Sample EventBridge Events for Testing

This script generates sample Guidewire CDA EventBridge events with
a configurable number of files for testing purposes.

Usage:
    python generate_sample_event.py --files 500 --output event_500_files.json
    python generate_sample_event.py --files 100 --table pc_policy
"""

import argparse
import json
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List


def generate_file_entry(
    index: int,
    table_name: str,
    year: int = 2024,
    month: int = 1,
    day: int = 15,
) -> Dict[str, Any]:
    """Generate a single file entry."""
    partition_path = f"{table_name}/year={year}/month={month:02d}/day={day:02d}"
    file_id = uuid.uuid4().hex[:12]
    file_name = f"part-{index:05d}-{file_id}.parquet"
    
    # Randomize row count and file size for realistic data
    row_count = random.randint(500, 5000)
    # Approximate 4KB per row for Parquet
    file_size = row_count * random.randint(3000, 5000)
    
    return {
        "fileName": file_name,
        "filePath": f"{partition_path}/{file_name}",
        "rowCount": row_count,
        "fileSize": file_size,
        "checksum": uuid.uuid4().hex,
        "partitionValues": {
            "year": str(year),
            "month": f"{month:02d}",
            "day": f"{day:02d}",
        },
    }


def generate_event(
    num_files: int,
    table_name: str = "cc_claim",
    source: str = "guidewire.cda",
    detail_type: str = "streamingfileprocessed",
) -> Dict[str, Any]:
    """Generate a complete EventBridge event."""
    event_id = str(uuid.uuid4())
    timestamp = datetime.now(timezone.utc)
    
    # Generate file entries
    files: List[Dict[str, Any]] = []
    for i in range(num_files):
        # Distribute files across multiple days
        day = (i % 28) + 1
        month = ((i // 28) % 12) + 1
        files.append(generate_file_entry(i, table_name, day=day, month=month))
    
    # Calculate totals
    total_rows = sum(f["rowCount"] for f in files)
    total_size = sum(f["fileSize"] for f in files)
    
    event = {
        "version": "0",
        "id": event_id,
        "detail-type": detail_type,
        "source": source,
        "account": "123456789012",
        "time": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "region": "us-east-1",
        "resources": [],
        "detail": {
            "eventId": f"evt-{uuid.uuid4().hex[:12]}",
            "eventType": detail_type,
            "timestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tableName": table_name,
            "schemaVersion": "2.0.0",
            "manifestId": f"manifest-{timestamp.strftime('%Y%m%d%H%M%S')}",
            "files": files,
            "metadata": {
                "totalFiles": num_files,
                "totalRows": total_rows,
                "totalSizeBytes": total_size,
                "sourceSystem": "ClaimCenter",
                "environment": "production",
                "processingTimestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        },
    }
    
    return event


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate sample Guidewire CDA EventBridge events"
    )
    parser.add_argument(
        "--files", "-f",
        type=int,
        default=500,
        help="Number of files to include in the event (default: 500)",
    )
    parser.add_argument(
        "--table", "-t",
        type=str,
        default="cc_claim",
        help="Table name (default: cc_claim)",
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=None,
        help="Output file path (default: stdout)",
    )
    parser.add_argument(
        "--pretty", "-p",
        action="store_true",
        help="Pretty print JSON output",
    )
    
    args = parser.parse_args()
    
    # Generate event
    event = generate_event(
        num_files=args.files,
        table_name=args.table,
    )
    
    # Format output
    indent = 2 if args.pretty else None
    json_output = json.dumps(event, indent=indent, default=str)
    
    # Write output
    if args.output:
        with open(args.output, "w") as f:
            f.write(json_output)
        print(f"Generated event with {args.files} files saved to: {args.output}")
        
        # Print summary
        total_rows = sum(f["rowCount"] for f in event["detail"]["files"])
        total_size_mb = sum(f["fileSize"] for f in event["detail"]["files"]) / 1024 / 1024
        print(f"  Table: {args.table}")
        print(f"  Files: {args.files}")
        print(f"  Total Rows: {total_rows:,}")
        print(f"  Total Size: {total_size_mb:.2f} MB")
    else:
        print(json_output)


if __name__ == "__main__":
    main()
