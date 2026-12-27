from pathlib import Path
from uuid import uuid4

from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, JsonResponse
from django.urls import reverse
from django.utils.text import get_valid_filename
from django.views.decorators.http import require_GET, require_POST
from PIL import Image, UnidentifiedImageError


IMAGE_FORMATS = {'GIF': '.gif', 'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}
MAX_MEDIA_UPLOAD_BYTES = 16 * 1024 * 1024


def _detect_upload(uploaded_file):
    """Identify media from file contents instead of trusting the browser MIME."""
    uploaded_file.seek(0)
    header = uploaded_file.read(16)
    uploaded_file.seek(0)

    if header.startswith(b'%PDF-'):
        uploaded_file.seek(max(0, uploaded_file.size - 1024))
        has_end_marker = b'%%EOF' in uploaded_file.read(1024)
        uploaded_file.seek(0)
        if has_end_marker:
            return 'document', '.pdf'

    try:
        image = Image.open(uploaded_file)
        image_format = image.format
        width, height = image.size
        if width * height > 25_000_000:
            return None, None
        image.verify()
        extension = IMAGE_FORMATS.get(image_format)
        if extension:
            uploaded_file.seek(0)
            return 'image', extension
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        pass
    finally:
        uploaded_file.seek(0)

    if header.startswith(b'ID3') or (len(header) > 1 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0):
        return 'audio', '.mp3'
    if header.startswith(b'OggS'):
        return 'audio', '.ogg'
    if len(header) >= 12 and header.startswith(b'RIFF') and header[8:12] == b'WAVE':
        return 'audio', '.wav'
    if header.startswith(b'\x1a\x45\xdf\xa3'):
        return 'audio', '.webm'
    return None, None


@staff_member_required
@require_POST
def upload_editor_media(request):
    uploaded_file = request.FILES.get('file')
    if not uploaded_file:
        return JsonResponse({'error': 'No media file was uploaded.'}, status=400)

    if uploaded_file.size > MAX_MEDIA_UPLOAD_BYTES:
        return JsonResponse({'error': 'Files must be 16 MB or smaller.'}, status=400)

    upload_type, extension = _detect_upload(uploaded_file)
    if not extension:
        return JsonResponse({'error': 'Upload a valid PNG, JPEG, GIF, WebP, MP3, OGG, WAV, WebM audio, or PDF file.'}, status=400)

    stem = Path(uploaded_file.name).stem or f'blog-{upload_type}'
    filename = f'{get_valid_filename(stem)}-{uuid4().hex}{extension}'
    folder = 'downloads' if upload_type == 'document' else upload_type
    saved_path = default_storage.save(f'blog/editor/{folder}/{filename}', uploaded_file)
    response = {
        'location': default_storage.url(saved_path),
        'type': upload_type,
        'download': reverse('blog_editor_media_download', kwargs={'file_path': saved_path}),
    }
    return JsonResponse(response)


upload_editor_image = upload_editor_media


@require_GET
def download_editor_media(request, file_path):
    if (
        not file_path.startswith(('blog/editor/audio/', 'blog/editor/downloads/'))
        or '\\' in file_path
        or any(part in {'.', '..'} for part in file_path.split('/'))
    ):
        raise Http404
    try:
        file_handle = default_storage.open(file_path, 'rb')
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=Path(file_path).name,
        content_type='application/octet-stream',
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response
