import datetime
import logging

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files import File
from django.http import HttpRequest
from django.utils import timezone

logger = logging.getLogger(__name__)

MAX_UPLOAD_MB = 10
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
UPLOAD_TOO_LARGE_MESSAGE = (
    f"This file is too large (the limit is {MAX_UPLOAD_MB} MB). "
    "Please compress it and submit again."
)
UPLOAD_SIZE_ATTRS = {
    "data-max-bytes": MAX_UPLOAD_BYTES,
    "data-too-large-message": UPLOAD_TOO_LARGE_MESSAGE,
}


def validate_upload_size(f: File) -> None:
    if f.size > MAX_UPLOAD_BYTES:
        raise ValidationError(UPLOAD_TOO_LARGE_MESSAGE)


class AuthHttpRequest(HttpRequest):
    user: User


def get_days_since(t: datetime.datetime | None) -> float | None:
    if t is None:
        return None
    return (timezone.now() - t).total_seconds() / (3600 * 24)
