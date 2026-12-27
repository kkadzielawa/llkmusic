from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import LearningPath, LearningPathLesson, Post, Subject


class LearningPathTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user(username='path-author', password='unused')
        cls.theory = Subject.objects.get(slug='music-theory')
        cls.blues = Subject.objects.get(slug='blues-guitar')

    def make_post(self, title, *, slug=None, published=True, subject=None, difficulty=''):
        return Post.objects.create(
            title=title,
            slug=slug or title.lower().replace(' ', '-'),
            author=self.author,
            body=f'<p>{title} lesson content for learning music.</p>',
            published=published,
            subject=subject,
            difficulty=difficulty,
        )

    def make_path(self, *, title='Music Theory Foundations', slug='music-theory-foundations', published=True):
        return LearningPath.objects.create(
            title=title,
            slug=slug,
            subject=self.theory,
            summary='A path through published theory lessons.',
            published=published,
        )

    def test_learn_landing_shows_published_paths_and_subjects(self):
        visible_path = self.make_path()
        hidden_path = self.make_path(title='Draft Path', slug='draft-path', published=False)
        self.make_post('Published lesson')
        self.make_post('Draft lesson', published=False)

        response = self.client.get(reverse('learn'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, visible_path.title)
        self.assertNotContains(response, hidden_path.title)
        self.assertContains(response, 'Music Theory')
        self.assertContains(response, 'Blues Guitar')
        self.assertContains(response, 'Published lesson')
        self.assertNotContains(response, 'Draft lesson')

    def test_initial_subject_catalog_is_seeded(self):
        self.assertEqual(
            list(Subject.objects.order_by('display_order').values_list('name', flat=True)),
            [
                'Music Theory',
                'Guitar Fretboard',
                'Blues Guitar',
                'Jazz Guitar',
                'Improvisation',
                'Ear Training',
                'Rhythm and Timing',
                'Practical Musicianship',
                'Recording and Music Technology',
            ],
        )

    def test_empty_learning_path_is_published_with_clear_empty_state(self):
        path = self.make_path()

        response = self.client.get(path.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No published lessons in this path yet')
        self.assertContains(response, path.title)

    def test_path_detail_orders_only_published_lessons(self):
        path = self.make_path()
        later = self.make_post('Later lesson')
        first = self.make_post('First lesson')
        hidden = self.make_post('Draft lesson in path', published=False)
        LearningPathLesson.objects.create(learning_path=path, post=later, position=20)
        LearningPathLesson.objects.create(learning_path=path, post=first, position=10)
        LearningPathLesson.objects.create(learning_path=path, post=hidden, position=15)

        response = self.client.get(path.get_absolute_url())

        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertLess(body.index('First lesson'), body.index('Later lesson'))
        self.assertNotContains(response, 'Draft lesson in path')

    def test_lesson_detail_shows_metadata_breadcrumbs_and_previous_next(self):
        path = self.make_path()
        previous = self.make_post('Previous lesson', subject=self.theory, difficulty='beginner')
        current = self.make_post('Current lesson', subject=self.theory, difficulty='intermediate')
        following = self.make_post('Following lesson', subject=self.theory, difficulty='advanced')
        current.estimated_reading_minutes = 8
        current.estimated_practice_minutes = 15
        current.learning_objectives = 'Hear a ii-V-I\nConnect chords to a melody'
        current.save()
        current.prerequisites.add(previous)
        current.related_lessons.add(following)
        for position, post in enumerate((previous, current, following), start=1):
            LearningPathLesson.objects.create(learning_path=path, post=post, position=position * 10)

        response = self.client.get(f'{current.get_absolute_url()}?path={path.slug}')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Music Theory')
        self.assertContains(response, 'Intermediate')
        self.assertContains(response, '8 min read')
        self.assertContains(response, '15 min practice')
        self.assertContains(response, 'Hear a ii-V-I')
        self.assertContains(response, 'Before this lesson')
        self.assertContains(response, 'Related lessons')
        self.assertContains(response, 'Previous lesson')
        self.assertContains(response, 'Next lesson')
        self.assertContains(response, path.title)
        self.assertContains(response, reverse('learning_path', kwargs={'slug': path.slug}))

    def test_landing_filters_by_subject_difficulty_and_search(self):
        matching = self.make_post(
            'Chord sounds', subject=self.theory, difficulty=Post.DIFFICULTY_BEGINNER,
        )
        self.make_post('Blues phrase', subject=self.blues, difficulty=Post.DIFFICULTY_BEGINNER)
        self.make_post('Advanced chord sounds', subject=self.theory, difficulty=Post.DIFFICULTY_ADVANCED)
        self.make_post('Draft chord sounds', subject=self.theory, difficulty=Post.DIFFICULTY_BEGINNER, published=False)

        response = self.client.get(reverse('learn'), {
            'subject': self.theory.slug,
            'difficulty': Post.DIFFICULTY_BEGINNER,
            'q': 'Chord sounds',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, matching.title)
        self.assertNotContains(response, 'Blues phrase')
        self.assertNotContains(response, 'Advanced chord sounds')
        self.assertNotContains(response, 'Draft chord sounds')
        self.assertContains(response, 'Clear filters')

    def test_blog_pagination_keeps_subject_and_difficulty_filters(self):
        for index in range(6):
            self.make_post(
                f'Beginner theory lesson {index}',
                subject=self.theory,
                difficulty=Post.DIFFICULTY_BEGINNER,
            )

        response = self.client.get(reverse('blog:post_list'), {
            'subject': self.theory.slug,
            'difficulty': Post.DIFFICULTY_BEGINNER,
        })

        self.assertContains(response, 'Page 1 of 2')
        self.assertContains(
            response,
            '?q=&amp;subject=music-theory&amp;difficulty=beginner&amp;page=2',
            html=False,
        )

    def test_existing_blog_route_and_post_urls_remain_available(self):
        post = self.make_post('Existing article', slug='existing-article')
        self.assertEqual(self.client.get(reverse('blog:post_list')).status_code, 200)
        self.assertEqual(self.client.get('/blog/existing-article/').status_code, 200)
        self.assertEqual(post.get_absolute_url(), '/blog/existing-article/')

    def test_draft_path_and_article_are_not_public(self):
        path = self.make_path(published=False)
        post = self.make_post('Private article', published=False)
        self.assertEqual(self.client.get(path.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(post.get_absolute_url()).status_code, 404)


class LearningPathAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin_user = User.objects.create_superuser(
            username='learning-admin', email='admin@example.com', password='unused',
        )
        cls.subject = Subject.objects.get(slug='music-theory')
        cls.path = LearningPath.objects.create(
            title='Theory Path', slug='theory-path', subject=cls.subject,
        )
        cls.lesson = Post.objects.create(
            title='Theory Lesson', slug='theory-lesson', author=cls.admin_user, body='Lesson body.',
        )

    def setUp(self):
        self.client.force_login(self.admin_user)

    def test_subject_path_and_lesson_metadata_admin_pages_render(self):
        for url in (
            reverse('admin:blog_subject_changelist'),
            reverse('admin:blog_learningpath_changelist'),
            reverse('admin:blog_learningpath_change', args=[self.path.pk]),
            reverse('admin:blog_post_change', args=[self.lesson.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)

        path_form = self.client.get(reverse('admin:blog_learningpath_change', args=[self.path.pk]))
        self.assertContains(path_form, 'lesson_links-TOTAL_FORMS')
        lesson_form = self.client.get(reverse('admin:blog_post_change', args=[self.lesson.pk]))
        self.assertContains(lesson_form, 'path_links-TOTAL_FORMS')
        self.assertContains(lesson_form, 'Learning metadata')

    def test_admin_can_publish_path_and_order_existing_posts(self):
        second = Post.objects.create(
            title='Second lesson', slug='second-lesson', author=self.admin_user, body='Second body.',
        )
        response = self.client.post(
            reverse('admin:blog_learningpath_change', args=[self.path.pk]),
            {
                'title': self.path.title,
                'slug': self.path.slug,
                'subject': str(self.subject.pk),
                'summary': self.path.summary,
                'description': self.path.description,
                'display_order': '0',
                'published': 'on',
                'lesson_links-TOTAL_FORMS': '2',
                'lesson_links-INITIAL_FORMS': '0',
                'lesson_links-MIN_NUM_FORMS': '0',
                'lesson_links-MAX_NUM_FORMS': '1000',
                'lesson_links-0-post': str(second.pk),
                'lesson_links-0-position': '20',
                'lesson_links-1-post': str(self.lesson.pk),
                'lesson_links-1-position': '10',
                '_save': 'Save',
            },
        )

        self.assertEqual(response.status_code, 302)
        self.path.refresh_from_db()
        self.assertTrue(self.path.published)
        self.assertEqual(
            list(self.path.lesson_links.order_by('position').values_list('post__title', flat=True)),
            ['Theory Lesson', 'Second lesson'],
        )
