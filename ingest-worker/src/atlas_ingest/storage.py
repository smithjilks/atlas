"""Object storage port and its S3 adapter."""

from typing import Protocol

import boto3
from botocore.config import Config


class ObjectStore(Protocol):
    def get(self, key: str) -> bytes: ...
    def put(self, key: str, data: bytes, content_type: str) -> None: ...


class S3ObjectStore:
    """Reads and writes one bucket through the S3 API (RustFS locally, any S3 store elsewhere)."""

    def __init__(
        self,
        bucket: str,
        endpoint: str | None,
        region: str,
        access_key: str,
        secret_key: str,
    ) -> None:
        self._bucket = bucket
        self._s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            # Self-hosted stores address buckets by path, not by host name.
            config=Config(s3={"addressing_style": "path"}, retries={"mode": "standard"}),
        )

    def get(self, key: str) -> bytes:
        response = self._s3.get_object(Bucket=self._bucket, Key=key)
        return response["Body"].read()

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=data, ContentType=content_type)
