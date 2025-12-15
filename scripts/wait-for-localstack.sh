#!/bin/bash
# =============================================================================
# WAIT FOR LOCALSTACK
# =============================================================================
#
# Waits for LocalStack to be ready before running tests
#
# =============================================================================

set -e

LOCALSTACK_URL="${LOCALSTACK_URL:-http://localhost:4566}"
MAX_ATTEMPTS=30
SLEEP_TIME=2

echo "Waiting for LocalStack at $LOCALSTACK_URL..."

for i in $(seq 1 $MAX_ATTEMPTS); do
    if curl -s "$LOCALSTACK_URL/_localstack/health" | grep -q '"s3": "available"'; then
        echo "✓ LocalStack is ready!"
        
        # Initialize buckets
        echo "Creating test buckets..."
        
        export AWS_ACCESS_KEY_ID=test
        export AWS_SECRET_ACCESS_KEY=test
        export AWS_DEFAULT_REGION=us-east-1
        
        aws --endpoint-url="$LOCALSTACK_URL" s3 mb s3://test-source-bucket 2>/dev/null || true
        aws --endpoint-url="$LOCALSTACK_URL" s3 mb s3://test-target-bucket 2>/dev/null || true
        aws --endpoint-url="$LOCALSTACK_URL" s3 mb s3://test-glue-scripts 2>/dev/null || true
        
        echo "✓ Test buckets created"
        exit 0
    fi
    
    echo "Attempt $i/$MAX_ATTEMPTS: LocalStack not ready yet..."
    sleep $SLEEP_TIME
done

echo "✗ LocalStack failed to start within $((MAX_ATTEMPTS * SLEEP_TIME)) seconds"
exit 1
