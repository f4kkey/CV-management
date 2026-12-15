import logging
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from minio.error import S3Error

from thesis_backend.services import object_storage

logger = logging.getLogger(__name__)


def stream_original(object_key: str, filename: str, media_type: str) -> StreamingResponse:
    try:
        response = object_storage.get_file(object_key)
    except object_storage.ACCESS_ERRORS as error:
        if isinstance(error, S3Error) and error.code in object_storage.MISSING_OBJECT_CODES:
            raise HTTPException(404, "The original CV file is missing.") from error
        logger.warning("Original CV storage unavailable", exc_info=True)
        raise HTTPException(503, "CV storage is temporarily unavailable. Try again shortly.") from error

    def stream():
        try:
            while chunk := response.read(1024 * 1024):
                yield chunk
        finally:
            response.close()
            response.release_conn()

    return StreamingResponse(
        stream(),
        media_type=media_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename, safe='')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
