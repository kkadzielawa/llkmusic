import uuid
import re
from urllib.parse import parse_qs, urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.urls import reverse


MAX_PERFORMANCE_AUDIO_BYTES = 32 * 1024 * 1024
MAX_PERFORMANCE_IMAGE_BYTES = 8 * 1024 * 1024


def validate_performance_audio(upload):
    """Accept a small set of common audio formats and reject oversized uploads."""
    if upload.size > MAX_PERFORMANCE_AUDIO_BYTES:
        raise ValidationError('Audio files must be 32 MB or smaller.')

    extension = upload.name.rsplit('.', 1)[-1].lower() if '.' in upload.name else ''
    allowed_extensions = {'mp3', 'wav', 'ogg', 'webm'}
    if extension not in allowed_extensions:
        raise ValidationError('Choose an MP3, WAV, OGG, or WebM audio file.')
    position = upload.tell()
    header = upload.read(16)
    upload.seek(position)
    if extension == 'mp3':
        valid_signature = header.startswith(b'ID3') or (
            len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0
        )
    elif extension == 'wav':
        valid_signature = header.startswith(b'RIFF') and header[8:12] == b'WAVE'
    elif extension == 'ogg':
        valid_signature = header.startswith(b'OggS')
    else:
        valid_signature = header.startswith(b'\x1aE\xdf\xa3')
    if not valid_signature:
        raise ValidationError('The uploaded audio does not match its file extension.')


def validate_performance_image_size(upload):
    if upload.size > MAX_PERFORMANCE_IMAGE_BYTES:
        raise ValidationError('Performance images must be 8 MB or smaller.')


def youtube_video_id(url):
    """Return an ID only for a canonical HTTPS YouTube video URL."""
    if not url:
        return ''
    try:
        parsed = urlsplit(url.strip())
        if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port:
            return ''
    except (ValueError, AttributeError):
        return ''

    hostname = (parsed.hostname or '').lower()
    video_id = ''
    if hostname in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'}:
        path_parts = [part for part in parsed.path.split('/') if part]
        if parsed.path.rstrip('/') == '/watch':
            video_id = parse_qs(parsed.query).get('v', [''])[0]
        elif len(path_parts) == 2 and path_parts[0] in {'embed', 'shorts', 'live'}:
            video_id = path_parts[1]
    elif hostname == 'youtu.be':
        path_parts = [part for part in parsed.path.split('/') if part]
        if len(path_parts) == 1:
            video_id = path_parts[0]
    return video_id if re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) else ''


class AboutProfile(models.Model):
    """Editable profile copy, seeded from the existing public homepage text."""

    name = models.CharField(max_length=120, default='Konrad Kadzielawa')
    biography = models.TextField(
        blank=True,
        default='I’m Konrad Kadzielawa, a Chicago-based blues and jazz musician.',
    )
    musical_background = models.TextField(
        blank=True,
        default='I started playing guitar at 14 and have been involved in a variety of ways with the Chicago blues scene.',
    )
    influences = models.TextField(blank=True, help_text='Add only verified influences.')
    educational_philosophy = models.TextField(
        blank=True,
        default='My approach starts with understanding why music works. We connect theory to listening and practical playing, then use that understanding to build musicianship, explore blues and jazz, improvise, and perform with more intention.',
    )
    instruments = models.TextField(blank=True, default='Guitar\nPiano', help_text='One instrument per line.')
    genres = models.TextField(blank=True, default='Blues\nJazz', help_text='One genre per line.')
    performance_experience = models.TextField(blank=True, help_text='Add only verified performance history.')
    youtube_profile_url = models.URLField(blank=True)
    instagram_profile_url = models.URLField(blank=True)
    linkedin_profile_url = models.URLField(blank=True)
    other_profile_url = models.URLField(blank=True)
    other_profile_label = models.CharField(max_length=80, blank=True)
    portrait = models.ImageField(
        upload_to='profiles/', blank=True, null=True, validators=[validate_performance_image_size],
        help_text='Optional replacement portrait. The existing site portrait is shown when blank.',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'About page profile'
        verbose_name_plural = 'About page profile'

    def __str__(self):
        return f'{self.name} profile'

    @property
    def profile_links(self):
        links = [
            ('YouTube', self.youtube_profile_url),
            ('Instagram', self.instagram_profile_url),
            ('LinkedIn', self.linkedin_profile_url),
        ]
        if self.other_profile_url and self.other_profile_label:
            links.append((self.other_profile_label, self.other_profile_url))
        return [(label, url) for label, url in links if url]

    @property
    def instrument_list(self):
        return [line.strip() for line in self.instruments.splitlines() if line.strip()]

    @property
    def genre_list(self):
        return [line.strip() for line in self.genres.splitlines() if line.strip()]


class Performance(models.Model):
    TYPE_SOLO = 'solo'
    TYPE_ACOUSTIC = 'acoustic'
    TYPE_IMPROVISATION = 'improvisation'
    TYPE_SINGER_GUITARIST = 'singer_guitarist'
    TYPE_BAND = 'band'
    TYPE_ORIGINAL = 'original'
    TYPE_OTHER = 'other'
    PERFORMANCE_TYPE_CHOICES = [
        (TYPE_SOLO, 'Solo performance'),
        (TYPE_ACOUSTIC, 'Acoustic arrangement'),
        (TYPE_IMPROVISATION, 'Improvisation'),
        (TYPE_SINGER_GUITARIST, 'Singer-guitarist performance'),
        (TYPE_BAND, 'Band performance'),
        (TYPE_ORIGINAL, 'Original composition'),
        (TYPE_OTHER, 'Other'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    genre = models.CharField(max_length=100, blank=True, db_index=True)
    instruments = models.CharField(max_length=200, blank=True, help_text='Separate instruments with commas.')
    performance_type = models.CharField(max_length=24, choices=PERFORMANCE_TYPE_CHOICES, blank=True, db_index=True)
    recorded_on = models.DateField(null=True, blank=True)
    youtube_video_url = models.URLField(blank=True, help_text='Use a full HTTPS YouTube video URL.')
    audio_file = models.FileField(
        upload_to='performances/audio/', blank=True, validators=[validate_performance_audio],
        help_text='MP3, WAV, OGG, or WebM audio, up to 32 MB.',
    )
    thumbnail = models.ImageField(
        upload_to='performances/images/', blank=True, null=True,
        validators=[validate_performance_image_size],
    )
    repertoire_title = models.CharField(max_length=200, blank=True, help_text='Song or composition title, if known.')
    repertoire_credit = models.CharField(max_length=200, blank=True, help_text='Composer or artist credit, if known.')
    educational_articles = models.ManyToManyField(
        'blog.Post', blank=True, related_name='performances',
        help_text='Only published articles are shown on the public page.',
    )
    published = models.BooleanField(default=False, db_index=True)
    featured = models.BooleanField(default=False, db_index=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', '-recorded_on', '-created_at']

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.youtube_video_url and not youtube_video_id(self.youtube_video_url):
            raise ValidationError({'youtube_video_url': 'Enter a secure YouTube video URL with a valid video ID.'})

    @property
    def youtube_embed_url(self):
        video_id = youtube_video_id(self.youtube_video_url)
        return f'https://www.youtube-nocookie.com/embed/{video_id}?rel=0' if video_id else ''

    def get_absolute_url(self):
        return reverse('performance_detail', kwargs={'slug': self.slug})


class SubmissionGuard(models.Model):
    """Short-lived counters and claims shared by all application workers."""

    key = models.CharField(max_length=64, primary_key=True)
    hits = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class Course(models.Model):
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=80, default='Course')
    description = models.TextField()
    price = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    is_available = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


class Order(models.Model):
    STATUS_NEW = 'new'
    STATUS_PENDING = 'pending'
    STATUS_CONTACTED = 'contacted'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_CHOICES = [
        (STATUS_NEW, 'New'),
        (STATUS_PENDING, 'Pending payment'),
        (STATUS_CONTACTED, 'Contacted'),
        (STATUS_COMPLETED, 'Paid'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    order_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    customer_name = models.CharField(max_length=120)
    customer_email = models.EmailField()
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    checkout_fingerprint = models.CharField(max_length=64, blank=True, db_index=True)
    stripe_session_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    stripe_payment_intent_id = models.CharField(max_length=255, blank=True)
    owner_notified_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['checkout_fingerprint'],
                condition=Q(status='pending') & ~Q(checkout_fingerprint=''),
                name='unique_pending_checkout_fingerprint',
            ),
        ]

    def __str__(self):
        return f'Order {self.order_number} from {self.customer_name}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product_id = models.CharField(max_length=80)
    product_name = models.CharField(max_length=160)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'
