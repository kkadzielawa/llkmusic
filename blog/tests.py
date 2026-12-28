import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Post

class BlogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            password='testpassword'
        )
        self.post = Post.objects.create(
            title='My Blues Improvisation',
            slug='my-blues-improvisation',
            author=self.user,
            body='Some body text about blues guitar techniques.',
            published=True
        )
        self.draft_post = Post.objects.create(
            title='Draft Post',
            slug='draft-post',
            author=self.user,
            body='Draft body text.',
            published=False
        )

    def test_post_model_str(self):
        self.assertEqual(str(self.post), 'My Blues Improvisation')

    def test_post_title_cannot_close_json_ld_script(self):
        self.post.title = '</script><script>alert("xss")</script>'
        self.post.save()
        response = self.client.get(self.post.get_absolute_url())
        self.assertNotContains(response, '</script><script>alert("xss")</script>')
        self.assertEqual(json.loads(response.context['json_ld'])['headline'], self.post.title)

    def test_kkadzielawa_author_displays_full_name(self):
        konrad = User.objects.create_user(username='kkadzielawa', password='testpassword')
        post = Post.objects.create(
            title='Chicago Blues Notes',
            slug='chicago-blues-notes',
            author=konrad,
            body='A note about blues phrasing.',
            published=True,
        )

        response = self.client.get(reverse('blog:post_detail', args=[post.slug]))
        self.assertContains(response, 'By Konrad Kadzielawa')
        self.assertNotContains(response, 'By kkadzielawa')

    def test_post_list_view(self):
        response = self.client.get(reverse('blog:post_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My Blues Improvisation')
        self.assertNotContains(response, 'Draft Post')
        self.assertTemplateUsed(response, 'blog/post_list.html')

    @patch('blog.views.connection.introspection.table_names', return_value=[])
    def test_post_list_view_handles_missing_table(self, mocked_table_names):
        response = self.client.get(reverse('blog:post_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No lessons published yet')

    def test_post_detail_view(self):
        response = self.client.get(reverse('blog:post_detail', args=[self.post.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'My Blues Improvisation')
        self.assertContains(response, 'Some body text about blues guitar techniques.')
        self.assertContains(response, '<title>My Blues Improvisation | LLKMusic Blog</title>', html=False)
        self.assertContains(response, 'property="og:type" content="article"', html=False)
        self.assertContains(response, 'application/ld+json')
        self.assertContains(response, '"@type": "Article"')
        self.assertNotContains(response, 'alphaTab.min.js')
        self.assertTemplateUsed(response, 'blog/post_detail.html')

    def test_rich_article_loads_notation_and_math_renderers(self):
        self.post.body = (
            '<figure><div class="llk-score-player" data-notation-mode="score">'
            '<pre class="llk-alpha-tex">\\title "Scale" C4 D4 E4</pre></div></figure>'
            '<p>Formula: \\(t = \\frac{60}{\\text{BPM}}\\)</p>'
        )
        self.post.save()

        response = self.client.get(self.post.get_absolute_url())

        self.assertContains(response, '@coderline/alphatab@1.9.0/dist/alphaTab.min.js', html=False)
        self.assertRegex(
            response.content.decode(),
            r'/static/js/music-content(?:\.[0-9a-f]+)?\.js',
        )
        self.assertContains(response, 'mathjax@3.2.2/es5/tex-chtml.js', html=False)

    def test_article_table_survives_sanitization_and_renders_accessibly(self):
        self.post.body = (
            '<div class="responsive-table"><table><caption>Beat count</caption>'
            '<thead><tr><th scope="col">Beat</th><th scope="col">Count</th></tr></thead>'
            '<tbody><tr><td>1</td><td>Downbeat</td></tr></tbody></table></div>'
        )
        self.post.save()

        response = self.client.get(self.post.get_absolute_url())

        self.assertContains(response, '<div class="responsive-table">', html=False)
        self.assertContains(response, '<caption>Beat count</caption>', html=False)
        self.assertContains(response, '<th scope="col">Beat</th>', html=False)
        self.assertContains(response, '<td>Downbeat</td>', html=False)

    def test_post_detail_renders_rich_body_html(self):
        self.post.body = (
            '<p>Listen closely.</p>'
            '<figure class="media-size-medium"><img src="/media/blog/editor/blues.jpg" alt="Blues guitar"></figure>'
            '<figure class="media-embed media-size-large"><iframe src="https://www.youtube.com/embed/example?rel=0" title="Lesson" referrerpolicy="strict-origin-when-cross-origin"></iframe></figure>'
            '<figure class="media-size-small"><audio controls src="/media/blog/editor/track.mp3"></audio></figure>'
        )
        self.post.save()

        response = self.client.get(reverse('blog:post_detail', args=[self.post.slug]))
        self.assertContains(response, '<div class="blog-entry-content" id="lesson-content">', html=False)
        self.assertContains(response, '<figure class="media-size-medium"><img src="/media/blog/editor/blues.jpg" alt="Blues guitar"></figure>', html=False)
        self.assertContains(response, 'referrerpolicy="strict-origin-when-cross-origin"', html=False)
        self.assertContains(response, '<figure class="media-size-small"><audio controls src="/media/blog/editor/track.mp3"></audio></figure>', html=False)

    def test_article_body_removes_scripts_event_handlers_and_untrusted_iframes(self):
        self.post.body = (
            '<p onclick="alert(1)">Safe text<script>alert(2)</script></p>'
            '<img src="/media/lesson.png" alt="A scale" onerror="alert(3)">'
            '<iframe src="https://attacker.example/embed/abcdefg" title="Unsafe"></iframe>'
            '<iframe src="https://www.youtube-nocookie.com/embed/aqz-KE-bpKQ?rel=0"></iframe>'
            '<a href="javascript:alert(4)">Unsafe link</a>'
        )
        self.post.save()

        response = self.client.get(self.post.get_absolute_url())

        self.assertContains(response, 'Safe text')
        self.assertNotContains(response, '<script>', html=False)
        self.assertNotContains(response, 'onclick=', html=False)
        self.assertNotContains(response, 'onerror=', html=False)
        self.assertNotContains(response, 'attacker.example', html=False)
        self.assertNotContains(response, 'javascript:', html=False)
        self.assertContains(response, 'sandbox="allow-presentation allow-same-origin allow-scripts"', html=False)
        self.assertContains(response, 'referrerpolicy="strict-origin-when-cross-origin"', html=False)

    def test_editor_admin_exposes_rich_music_components(self):
        source = Path(__file__).resolve().parents[1] / 'static' / 'js' / 'blog-editor.js'
        editor_script = source.read_text(encoding='utf-8')
        for label in ('Score', 'Tablature', 'Chord', 'Fretboard', 'YouTube', 'Practice', 'Theory', 'Table', 'Math'):
            self.assertIn(f"createButton('{label}'", editor_script)
        self.assertIn('Enter row ${rowNumber}', editor_script)
        self.assertIn(r'\\staff{tabs}', editor_script)

    def test_rich_article_demo_command_creates_an_unpublished_post(self):
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                call_command('create_rich_article_demo', stdout=StringIO())
                demo = Post.objects.get(slug='rich-content-component-demo')
                self.assertFalse(demo.published)
                for marker in (
                    'llk-score-player', 'guitar-chord', 'guitar-fretboard',
                    'llk-audio-example', 'youtube-nocookie.com',
                    'practice-download', 'practice-callout', 'theory-callout',
                    'responsive-table', r'\frac{60}', r'\staff{tabs}',
                ):
                    self.assertIn(marker, demo.body)
                self.assertTrue(Path(media_root, 'blog/editor/audio/rhythm-practice-demo.wav').exists())
                self.assertTrue(Path(media_root, 'blog/editor/downloads/original-rhythm-practice.pdf').exists())
                audio_response = self.client.get(reverse(
                    'blog_editor_media_download',
                    kwargs={'file_path': 'blog/editor/audio/rhythm-practice-demo.wav'},
                ))
                self.assertEqual(audio_response.status_code, 200)
                self.assertIn('attachment;', audio_response['Content-Disposition'])
                self.assertTrue(b''.join(audio_response.streaming_content).startswith(b'RIFF'))
                self.assertEqual(self.client.get(demo.get_absolute_url()).status_code, 404)

    def test_staff_can_upload_editor_image(self):
        staff_user = User.objects.create_user(
            username='editor',
            password='testpassword',
            is_staff=True,
        )
        upload = SimpleUploadedFile(
            'lesson.gif',
            b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;',
            content_type='image/gif',
        )

        self.client.force_login(staff_user)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse('blog_editor_image_upload'), {'file': upload})

        self.assertEqual(response.status_code, 200)
        self.assertIn('/media/blog/editor/image/lesson-', response.json()['location'])

    def test_staff_can_upload_editor_audio(self):
        staff_user = User.objects.create_user(
            username='audioeditor',
            password='testpassword',
            is_staff=True,
        )
        upload = SimpleUploadedFile(
            'track.mp3',
            b'ID3\x03\x00\x00\x00\x00\x00\x21',
            content_type='audio/mpeg',
        )

        self.client.force_login(staff_user)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse('blog_editor_media_upload'), {'file': upload})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['type'], 'audio')
        self.assertIn('/media/blog/editor/audio/track-', response.json()['location'])

    def test_upload_validates_file_content_instead_of_declared_mime(self):
        staff_user = User.objects.create_user(
            username='spoofingeditor', password='testpassword', is_staff=True,
        )
        upload = SimpleUploadedFile('not-an-image.png', b'<script>alert(1)</script>', content_type='image/png')
        self.client.force_login(staff_user)

        response = self.client.post(reverse('blog_editor_media_upload'), {'file': upload})

        self.assertEqual(response.status_code, 400)

    def test_staff_can_upload_and_download_pdf_as_attachment(self):
        staff_user = User.objects.create_user(
            username='pdfeditor', password='testpassword', is_staff=True,
        )
        pdf = SimpleUploadedFile(
            'exercise.pdf', b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n', content_type='application/pdf',
        )
        self.client.force_login(staff_user)
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(reverse('blog_editor_media_upload'), {'file': pdf})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['type'], 'document')
                downloaded = self.client.get(response.json()['download'])

        self.assertEqual(downloaded.status_code, 200)
        self.assertIn('attachment;', downloaded['Content-Disposition'])
        self.assertEqual(downloaded['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(b''.join(downloaded.streaming_content), b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n')

    def test_media_download_route_rejects_paths_outside_editor_storage(self):
        response = self.client.get('/blog/media-download/private/file.pdf')
        self.assertEqual(response.status_code, 404)

    @patch('blog.views.connection.introspection.table_names', return_value=[])
    def test_post_detail_view_handles_missing_table(self, mocked_table_names):
        response = self.client.get(reverse('blog:post_detail', args=[self.post.slug]))
        self.assertEqual(response.status_code, 404)

    def test_draft_post_detail_view_not_found(self):
        response = self.client.get(reverse('blog:post_detail', args=[self.draft_post.slug]))
        self.assertEqual(response.status_code, 404)

    def test_staff_preview_renders_draft_without_publishing(self):
        self.draft_post.body = '<p>Draft preview content.</p>'
        self.draft_post.save()
        staff_user = User.objects.create_user(
            username='preview-editor', password='testpassword', is_staff=True,
        )
        preview_url = reverse('blog_post_preview', args=[self.draft_post.slug])

        self.assertEqual(self.client.get(preview_url).status_code, 302)
        self.client.force_login(staff_user)
        response = self.client.get(preview_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Draft preview content.')
        self.assertContains(response, 'name="robots" content="noindex, nofollow"', html=False)
        self.draft_post.refresh_from_db()
        self.assertFalse(self.draft_post.published)

    def test_admin_post_form_has_staff_preview_link(self):
        staff_user = User.objects.create_superuser(
            username='adminpreview', password='testpassword', email='adminpreview@example.com',
        )
        self.client.force_login(staff_user)
        response = self.client.get(reverse('admin:blog_post_change', args=[self.draft_post.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Open staff preview')
