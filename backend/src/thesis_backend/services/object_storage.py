from pathlib import Path
import time

from minio import Minio
from minio.error import MinioException, S3Error
from urllib3.exceptions import HTTPError

from thesis_backend.config import settings


ACCESS_ERRORS = (MinioException, HTTPError, OSError)
MISSING_OBJECT_CODES = {"NoSuchKey", "NoSuchObject"}


class StorageUnavailableError(RuntimeError):
    pass


client = Minio(
    endpoint=settings.minio_endpoint,
    access_key=settings.minio_access_key,
    secret_key=settings.minio_secret_key,
    secure=settings.minio_secure,
)


def initialize_bucket() -> None:
    for attempt in range(20):
        try:
            if not client.bucket_exists(settings.minio_bucket):
                client.make_bucket(settings.minio_bucket)
            return
        except Exception:
            if attempt == 19:
                raise
            time.sleep(1)


def upload_file(
    source: Path,
    object_key: str,
    content_type: str,
) -> None:
    client.fput_object(
        bucket_name=settings.minio_bucket,
        object_name=object_key,
        file_path=str(source),
        content_type=content_type,
    )


def get_file(object_key: str):
    return client.get_object(
        bucket_name=settings.minio_bucket,
        object_name=object_key,
    )


def store_original(source: Path, object_key: str, content_type: str) -> None:
    try:
        upload_file(source, object_key, content_type)
    except ACCESS_ERRORS as error:
        raise StorageUnavailableError("CV storage is temporarily unavailable. Try again shortly.") from error


def file_exists(object_key: str) -> bool:
    try:
        client.stat_object(settings.minio_bucket, object_key)
    except S3Error as error:
        if error.code in MISSING_OBJECT_CODES:
            return False
        raise
    return True


def remove_file(object_key: str) -> None:
    try:
        client.remove_object(
            bucket_name=settings.minio_bucket,
            object_name=object_key,
        )
    except S3Error:
        pass
