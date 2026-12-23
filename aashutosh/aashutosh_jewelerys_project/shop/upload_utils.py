import os
import uuid
from PIL import Image, UnidentifiedImageError
from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from django.utils.text import slugify

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}
ALLOWED_PIL_FORMATS = {'JPEG', 'PNG', 'WEBP', 'GIF', 'BMP'}
ALLOWED_VIDEO_EXTENSIONS = {'.mp4', '.webm', '.mov', '.m4v'}

MAX_IMAGE_UPLOAD_SIZE_MB = 15
MAX_IMAGE_UPLOAD_SIZE_BYTES = MAX_IMAGE_UPLOAD_SIZE_MB * 1024 * 1024

MAX_VIDEO_UPLOAD_SIZE_MB = 50
MAX_VIDEO_UPLOAD_SIZE_BYTES = MAX_VIDEO_UPLOAD_SIZE_MB * 1024 * 1024

MAX_AGGREGATE_PRODUCT_MEDIA_MB = 45
MAX_AGGREGATE_PRODUCT_MEDIA_BYTES = MAX_AGGREGATE_PRODUCT_MEDIA_MB * 1024 * 1024


@deconstructible
class SafeUploadPath:
    """
    Generate short, URL-safe, collision-free upload paths so long phone/WhatsApp
    filenames or special characters never exceed DB column length limits.
    """

    def __init__(self, subfolder):
        self.subfolder = subfolder.strip('/')

    def __call__(self, instance, filename):
        base, ext = os.path.splitext(filename or 'file')
        clean_base = slugify(base)[:40] or 'media'
        clean_ext = ext.lower()[:10]
        unique_suffix = uuid.uuid4().hex[:8]
        return f"{self.subfolder}/{clean_base}-{unique_suffix}{clean_ext}"


def _reset_file_pointer(file_obj):
    if hasattr(file_obj, 'seek'):
        try:
            file_obj.seek(0)
        except Exception:
            pass


def validate_image_upload(file_obj):
    """Validate uploaded image extension, size, MIME type, and actual image bytes."""
    if not file_obj:
        return
    # Skip content re-verification for already-persisted FieldFiles when path wasn't re-uploaded
    if not hasattr(file_obj, 'temporary_file_path') and not hasattr(file_obj, 'content_type'):
        return

    ext = os.path.splitext(getattr(file_obj, 'name', '') or '')[1].lower()
    if ext and ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValidationError(
            f"Unsupported image format '{ext}'. Allowed formats: {allowed}."
        )

    content_type = (getattr(file_obj, 'content_type', '') or '').lower()
    if content_type and not (content_type.startswith('image/') and 'svg' not in content_type):
        raise ValidationError(f"Unsupported image MIME type '{content_type}'.")

    size = getattr(file_obj, 'size', None)
    if size is not None:
        if size == 0:
            raise ValidationError("The uploaded image file is empty.")
        if size > MAX_IMAGE_UPLOAD_SIZE_BYTES:
            raise ValidationError(
                f"Image file size exceeds the {MAX_IMAGE_UPLOAD_SIZE_MB} MB limit."
            )

    # Verify actual image binary signature via Pillow
    try:
        _reset_file_pointer(file_obj)
        with Image.open(file_obj) as img:
            img.verify()
            if (img.format or '').upper() not in ALLOWED_PIL_FORMATS:
                raise ValidationError(
                    f"Unsupported image format '{img.format}'. Allowed: JPEG, PNG, WEBP, GIF, BMP."
                )
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError("Upload a valid, uncorrupted image file.")
    finally:
        _reset_file_pointer(file_obj)


def validate_video_upload(file_obj):
    """Validate uploaded video extension, size, MIME type, and container magic bytes."""
    if not file_obj:
        return
    if not hasattr(file_obj, 'temporary_file_path') and not hasattr(file_obj, 'content_type'):
        return

    ext = os.path.splitext(getattr(file_obj, 'name', '') or '')[1].lower()
    if ext and ext not in ALLOWED_VIDEO_EXTENSIONS:
        allowed = ', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))
        raise ValidationError(
            f"Unsupported video format '{ext}'. Allowed formats: {allowed}."
        )

    content_type = (getattr(file_obj, 'content_type', '') or '').lower()
    if content_type and not (
        content_type.startswith('video/') or content_type == 'application/octet-stream'
    ):
        raise ValidationError(f"Unsupported video MIME type '{content_type}'.")

    size = getattr(file_obj, 'size', None)
    if size is not None:
        if size == 0:
            raise ValidationError("The uploaded video file is empty.")
        if size > MAX_VIDEO_UPLOAD_SIZE_BYTES:
            raise ValidationError(
                f"Video file size exceeds the {MAX_VIDEO_UPLOAD_SIZE_MB} MB limit."
            )

    try:
        _reset_file_pointer(file_obj)
        header = file_obj.read(32)
        if ext in {'.mp4', '.mov', '.m4v'} and b'ftyp' not in header[:16]:
            raise ValidationError("Invalid MP4/MOV video file header.")
        if ext == '.webm' and not header.startswith(b'\x1a\x45\xdf\xa3'):
            raise ValidationError("Invalid WebM video file header.")
    finally:
        _reset_file_pointer(file_obj)
