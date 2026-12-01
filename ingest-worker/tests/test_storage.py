import time
import uuid

import boto3
import pytest
from botocore.exceptions import ClientError

from atlas_ingest.storage import S3ObjectStore
from tests.conftest import S3_ACCESS_KEY, S3_SECRET_KEY


@pytest.fixture
def store(s3_endpoint: str) -> S3ObjectStore:
    bucket = f"test-{uuid.uuid4().hex[:12]}"
    s3 = boto3.client(
        "s3",
        endpoint_url=s3_endpoint,
        region_name="us-east-1",
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
    )
    # RustFS reports healthy a moment before it serves S3 calls; retry until it does.
    deadline = time.monotonic() + 30
    while True:
        try:
            s3.create_bucket(Bucket=bucket)
            break
        except ClientError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
    return S3ObjectStore(bucket, s3_endpoint, "us-east-1", S3_ACCESS_KEY, S3_SECRET_KEY)


def test_round_trips_objects(store: S3ObjectStore) -> None:
    store.put("tenants/t/parsed/h.docling.json", b'{"a": 1}', "application/json")

    assert store.get("tenants/t/parsed/h.docling.json") == b'{"a": 1}'


def test_missing_objects_raise(store: S3ObjectStore) -> None:
    with pytest.raises(store._s3.exceptions.NoSuchKey):
        store.get("missing")
