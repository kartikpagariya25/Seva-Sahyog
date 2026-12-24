import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage

from core.models import SevaSettings

SIGNATURES = {"pdf": b"%PDF", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}


class PrivateStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.PRIVATE_FILES_ROOT)

    def url(self, name):
        raise ValueError("Private files are served only through permission-checked views.")


private_storage = PrivateStorage()


def private_path(instance, filename):
    extension = filename.rsplit(".", 1)[-1].lower()
    return f"{instance._meta.model_name}/{uuid.uuid4().hex}.{extension}"


def clean_upload(upload, required: bool = True):
    if not upload:
        if required:
            raise ValidationError("Choose a file to upload.")
        return None
    extension = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if extension not in SIGNATURES:
        raise ValidationError("Upload a PDF, JPG or PNG file.")
    limit = SevaSettings.load().max_upload_mb
    if upload.size > limit * 1024 * 1024:
        raise ValidationError(f"The file is larger than {limit} MB.")
    content = upload.read()
    if not content.startswith(SIGNATURES[extension]):
        raise ValidationError("The file content does not match its type.")
    return ContentFile(content, name=f"upload.{extension}")
