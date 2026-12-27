"""Create or refresh the local, unpublished rich article authoring demo."""

from io import BytesIO
import math
import struct
import wave

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import default_storage
from django.urls import reverse

from blog.content import clean_article_html
from blog.models import Post


def make_metronome_wav(bpm=80, measures=4, sample_rate=22050):
    """Make a small original click track for the article's rhythm exercise."""
    beat_count = measures * 4
    beat_length = 60 / bpm
    total_samples = round(beat_count * beat_length * sample_rate)
    samples = [0] * total_samples
    click_length = round(0.045 * sample_rate)
    for beat in range(beat_count):
        start = round(beat * beat_length * sample_rate)
        frequency = 1050 if beat % 4 == 0 else 760
        amplitude = 0.62 if beat % 4 == 0 else 0.35
        for offset in range(click_length):
            envelope = math.exp(-offset / (sample_rate * 0.010))
            value = amplitude * envelope * math.sin(2 * math.pi * frequency * offset / sample_rate)
            samples[start + offset] = max(-32767, min(32767, round(value * 32767)))

    buffer = BytesIO()
    with wave.open(buffer, 'wb') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b''.join(struct.pack('<h', value) for value in samples))
    return buffer.getvalue()


def make_practice_pdf():
    lines = [
        'Original rhythm practice',
        '1. Set a metronome to 80 BPM.',
        '2. Count four even quarter-note pulses.',
        '3. Play C, D, E, G; then A, G, E, D.',
        '4. Repeat at a comfortable tempo and listen for even spacing.',
        'Example: 1  2  3  4 | 1  2  3  4',
    ]

    def pdf_string(value):
        return value.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')

    commands = [
        'BT', '/F1 18 Tf', '48 744 Td', f'({pdf_string(lines[0])}) Tj',
        '/F1 12 Tf',
    ]
    for line in lines[1:]:
        commands.extend(['0 -30 Td', f'({pdf_string(line)}) Tj'])
    commands.append('ET')
    stream = '\n'.join(commands).encode('ascii')
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Length ' + str(len(stream)).encode('ascii') + b' >>\nstream\n' + stream + b'\nendstream',
    ]
    output = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f'{index} 0 obj\n'.encode('ascii') + body + b'\nendobj\n')
    xref_offset = len(output)
    output.extend(f'xref\n0 {len(offsets)}\n'.encode('ascii'))
    output.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        output.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))
    output.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n'.encode('ascii')
    )
    return bytes(output)


class Command(BaseCommand):
    help = 'Create or refresh an unpublished rich article component demo.'

    def handle(self, *args, **options):
        User = get_user_model()
        author = User.objects.filter(is_staff=True).order_by('pk').first() or User.objects.order_by('pk').first()
        if not author:
            author = User.objects.create_user(
                username='rich-content-demo',
                first_name='Demo',
                last_name='Author',
                is_active=False,
            )
            author.set_unusable_password()
            author.save(update_fields=['password'])

        slug = 'rich-content-component-demo'
        existing = Post.objects.filter(slug=slug).first()
        if existing and existing.published:
            raise CommandError(f'The article at /blog/{slug}/ is already published. Refusing to change its status.')

        audio_path = 'blog/editor/audio/rhythm-practice-demo.wav'
        if not default_storage.exists(audio_path):
            default_storage.save(audio_path, ContentFile(make_metronome_wav()))
        exercise_path = 'blog/editor/downloads/original-rhythm-practice.pdf'
        if not default_storage.exists(exercise_path):
            default_storage.save(exercise_path, ContentFile(make_practice_pdf()))

        audio_url = default_storage.url(audio_path)
        audio_download = reverse('blog_editor_media_download', kwargs={'file_path': audio_path})
        exercise_download = reverse('blog_editor_media_download', kwargs={'file_path': exercise_path})
        body = rf'''<p>This <strong>local draft</strong> demonstrates the rich music lesson components. It is not published and will not appear in public lesson lists.</p>
<h2>Standard notation with playback</h2>
<figure class="llk-music-example"><div class="llk-score-player" data-notation-mode="score"><div class="llk-alpha-tab-score" role="img" aria-label="Original C major note pattern"></div><details class="llk-score-source"><summary>Show notation source</summary><pre class="llk-alpha-tex">\title "Original C major note pattern" \tempo 80 \track "Piano" \staff{{score}} \tuning piano :4 C4 D4 E4 G4 | A4 G4 E4 D4 |</pre></details><p class="llk-score-status" role="status">Notation and playback initialize in the browser.</p></div><figcaption><strong>Original C major note pattern</strong><p>Play the eight-note pattern evenly, then use the playback speed and loop controls to practice it slowly.</p></figcaption></figure>
<h2>Guitar tablature</h2>
<figure class="llk-music-example"><div class="llk-score-player" data-notation-mode="tab"><div class="llk-alpha-tab-score" role="img" aria-label="Original guitar fretting exercise"></div><details class="llk-score-source"><summary>Show tablature source</summary><pre class="llk-alpha-tex">\title "Original guitar fretting exercise" \tempo 80 \track "Guitar" \staff{{score tabs}} \tuning (E2 A2 D3 G3 B3 E4) :4 0.6 3.5 2.4 0.5 | 3.5 2.4 0.5 0.6 |</pre></details><p class="llk-score-status" role="status">Notation and playback initialize in the browser.</p></div><figcaption><strong>Open-position guitar exercise</strong><p>Read from the sixth string to the first string and keep the quarter-note pulse steady.</p></figcaption></figure>
<h2>Chord and fretboard diagrams</h2>
<figure class="guitar-chord" data-chord="C" data-fingering="x32010"><figcaption>C major chord</figcaption><p class="diagram-fallback">String positions from low E to high E: x32010</p></figure>
<figure class="guitar-fretboard" data-markers="6:3:G|5:3:C|4:2:E|3:0:G|2:1:C|1:0:E"><figcaption>C major chord tones on the guitar fretboard</figcaption><p class="diagram-fallback">Fret markers: 6:3:G|5:3:C|4:2:E|3:0:G|2:1:C|1:0:E</p></figure>
<h2>Audio, exercise download, and video embed</h2>
<figure class="llk-audio-example"><audio controls preload="none" src="{audio_url}"></audio><figcaption>80 BPM four-bar metronome practice backing</figcaption><p><a href="{audio_download}" download>Download the backing track (WAV)</a></p></figure>
<div class="practice-download"><a href="{exercise_download}" download>Download the original rhythm practice exercise (PDF)</a></div>
<figure class="media-embed media-size-large"><iframe src="https://www.youtube-nocookie.com/embed/aqz-KE-bpKQ?rel=0" title="YouTube embed demonstration" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" sandbox="allow-scripts allow-same-origin allow-presentation" allowfullscreen></iframe><figcaption>YouTube embed example block. Replace this draft URL with a lesson video when authoring a real article.</figcaption></figure>
<aside class="practice-callout"><h3>Practice instructions</h3><p>Count four steady beats before playing. Repeat the note pattern at a relaxed speed, then raise the tempo in small steps without losing even timing.</p></aside>
<aside class="theory-callout"><h3>Musical term: pulse</h3><p>The pulse is the regular underlying beat that helps musicians coordinate rhythm and tempo.</p></aside>
<h2>Responsive rhythm table and formula</h2>
<div class="responsive-table"><table><caption>Quarter-note timing at common tempos</caption><thead><tr><th scope="col">Tempo</th><th scope="col">Quarter-note duration</th><th scope="col">Practice focus</th></tr></thead><tbody><tr><td>60 BPM</td><td>1 second</td><td>Relaxed counting</td></tr><tr><td>80 BPM</td><td>0.75 seconds</td><td>Even picking</td></tr><tr><td>100 BPM</td><td>0.6 seconds</td><td>Maintain clarity</td></tr></tbody></table></div>
<p>The length of one quarter note in seconds is \(t = \frac{{60}}{{\text{{BPM}}}}\).</p>'''

        values = {
            'title': 'DRAFT: Rich Music Article Component Demo',
            'author': author,
            'body': clean_article_html(body),
            'difficulty': Post.DIFFICULTY_BEGINNER,
            'estimated_reading_minutes': 6,
            'estimated_practice_minutes': 10,
            'learning_objectives': 'Read a short score and guitar tab exercise.\nUse chord and fretboard diagrams.\nPractice with adjustable playback and a backing pulse.',
            'published': False,
        }
        if existing:
            for field, value in values.items():
                setattr(existing, field, value)
            existing.save()
            post = existing
            action = 'Updated'
        else:
            post = Post.objects.create(slug=slug, **values)
            action = 'Created'

        self.stdout.write(self.style.SUCCESS(
            f'{action} unpublished demo article {post.get_absolute_url()} (published={post.published}).'
        ))
