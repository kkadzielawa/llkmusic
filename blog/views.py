import re

from django.conf import settings
from django.db import OperationalError, connection
from django.db.models import Count, Prefetch, Q
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.safestring import mark_safe
from django.utils.text import Truncator
from django.views.generic import ListView, DetailView
from llkmusic.structured_data import serialize_json_ld
from .content import clean_article_html
from .models import LearningPath, LearningPathLesson, Post, Subject


def _safe_published_posts():
    """Return published posts, or an empty queryset if the table is missing."""
    try:
        if Post._meta.db_table not in connection.introspection.table_names():
            return Post.objects.none()
        return Post.objects.filter(published=True).select_related('author')
    except OperationalError:
        return Post.objects.none()


def _safe_subjects():
    try:
        if Subject._meta.db_table not in connection.introspection.table_names():
            return Subject.objects.none()
        return Subject.objects.filter(is_active=True)
    except OperationalError:
        return Subject.objects.none()


def _safe_published_paths():
    try:
        existing_tables = connection.introspection.table_names()
        required_tables = (
            LearningPath._meta.db_table,
            LearningPathLesson._meta.db_table,
            Subject._meta.db_table,
        )
        if any(table not in existing_tables for table in required_tables):
            return LearningPath.objects.none()
        return LearningPath.objects.filter(
            published=True, subject__is_active=True,
        ).select_related('subject').annotate(
            published_lesson_count=Count(
                'lessons', filter=Q(lessons__published=True), distinct=True,
            ),
        )
    except OperationalError:
        return LearningPath.objects.none()


class PublishedLessonFilterMixin:
    def get_queryset(self):
        queryset = _safe_published_posts()
        self.search_query = self.request.GET.get('q', '').strip()[:120]
        self.selected_subject = self.request.GET.get('subject', '').strip()
        requested_difficulty = self.request.GET.get('difficulty', '').strip()
        valid_difficulties = {value for value, _label in Post.DIFFICULTY_CHOICES}
        self.selected_difficulty = requested_difficulty if requested_difficulty in valid_difficulties else ''

        if self.selected_subject:
            queryset = queryset.filter(subject__slug=self.selected_subject, subject__is_active=True)
        if self.selected_difficulty:
            queryset = queryset.filter(difficulty=self.selected_difficulty)
        if self.search_query:
            queryset = queryset.filter(
                Q(title__icontains=self.search_query)
                | Q(body__icontains=self.search_query)
                | Q(learning_objectives__icontains=self.search_query)
                | Q(subject__name__icontains=self.search_query)
            ).distinct()
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['subjects'] = _safe_subjects()
        context['difficulty_choices'] = Post.DIFFICULTY_CHOICES
        context['selected_subject'] = getattr(self, 'selected_subject', '')
        context['selected_difficulty'] = getattr(self, 'selected_difficulty', '')
        context['search_query'] = getattr(self, 'search_query', '')
        context['filter_action'] = self.request.path
        context['has_lesson_filters'] = bool(
            context['selected_subject'] or context['selected_difficulty'] or context['search_query']
        )
        return context


class PostListView(PublishedLessonFilterMixin, ListView):
    model = Post
    template_name = 'blog/post_list.html'
    context_object_name = 'posts'
    paginate_by = 5

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Blues and Jazz Music Blog | LLKMusic'
        context['page_description'] = (
            'Read LLKMusic posts by Konrad Kadzielawa about blues guitar, jazz '
            'harmony, improvisation, ear training, Chicago blues, piano, and videos.'
        )
        context['page_keywords'] = (
            'LLKMusic blog, Konrad Kadzielawa, llkmusicvideos, blues guitar blog, '
            'jazz guitar blog, Chicago blues, improvisation lessons, ear training'
        )
        context['json_ld'] = serialize_json_ld(
            {
                '@context': 'https://schema.org',
                '@type': 'Blog',
                'name': 'LLKMusic Blog',
                'url': f'{settings.SITE_URL}{reverse("blog:post_list")}',
                'description': context['page_description'],
                'publisher': {
                    '@type': 'Organization',
                    'name': 'LLKMusic',
                    'alternateName': ['LLK Music', 'llkmusic', 'LLKMusicVideos', 'llkmusicvideos'],
                    'url': settings.SITE_URL,
                },
                'author': {
                    '@type': 'Person',
                    'name': 'Konrad Kadzielawa',
                    'url': settings.SITE_URL,
                },
            },
        )
        return context


class LearningLandingView(PublishedLessonFilterMixin, ListView):
    template_name = 'learn/index.html'
    context_object_name = 'lessons'
    paginate_by = 9

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paths = _safe_published_paths()
        if self.selected_subject:
            paths = paths.filter(subject__slug=self.selected_subject)
        if self.search_query:
            paths = paths.filter(
                Q(title__icontains=self.search_query)
                | Q(summary__icontains=self.search_query)
                | Q(subject__name__icontains=self.search_query)
            )
        context['learning_paths'] = paths.prefetch_related(
            Prefetch(
                'lesson_links',
                queryset=LearningPathLesson.objects.filter(post__published=True)
                .select_related('post', 'post__subject')
                .order_by('position', 'pk'),
            ),
        )
        context['page_title'] = 'Learn Music in Connected Paths | LLKMusic'
        context['page_description'] = (
            'Explore structured LLKMusic learning paths and published lessons in '
            'music theory, blues, jazz, improvisation, ear training, and musicianship.'
        )
        context['json_ld'] = serialize_json_ld({
            '@context': 'https://schema.org',
            '@type': 'CollectionPage',
            'name': 'Learn with LLKMusic',
            'url': f'{settings.SITE_URL}{reverse("learn")}',
            'description': context['page_description'],
            'hasPart': [
                {
                    '@type': 'LearningResource',
                    'name': path.title,
                    'url': f'{settings.SITE_URL}{path.get_absolute_url()}',
                    'learningResourceType': 'Learning path',
                }
                for path in context['learning_paths']
            ],
        })
        return context


class LearningPathDetailView(DetailView):
    model = LearningPath
    template_name = 'learn/path_detail.html'
    context_object_name = 'learning_path'

    def get_queryset(self):
        return _safe_published_paths()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        lesson_links = list(
            self.object.lesson_links.filter(post__published=True)
            .select_related('post', 'post__subject', 'post__author')
            .order_by('position', 'pk')
        )
        context['lesson_links'] = lesson_links
        context['page_title'] = f'{self.object.title} | LLKMusic Learning Path'
        context['page_description'] = self.object.summary or self.object.description or (
            f'Explore published lessons in the {self.object.subject.name} learning path.'
        )
        context['breadcrumbs'] = [
            {'title': 'Home', 'url': reverse('home')},
            {'title': 'Learn', 'url': reverse('learn')},
            {'title': self.object.title},
        ]
        context['json_ld'] = serialize_json_ld({
            '@context': 'https://schema.org',
            '@type': 'LearningResource',
            'name': self.object.title,
            'description': context['page_description'],
            'learningResourceType': 'Learning path',
            'educationalLevel': self.object.subject.name,
            'url': f'{settings.SITE_URL}{self.object.get_absolute_url()}',
            'hasPart': [
                {
                    '@type': 'Article',
                    'headline': lesson_link.post.title,
                    'url': f'{settings.SITE_URL}{lesson_link.post.get_absolute_url()}?path={self.object.slug}',
                    'position': lesson_link.position,
                }
                for lesson_link in lesson_links
            ],
        })
        return context


class PostDetailView(DetailView):
    model = Post
    template_name = 'blog/post_detail.html'
    context_object_name = 'post'

    def get_queryset(self):
        return _safe_published_posts()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        article_body_html = clean_article_html(self.object.body)
        context['article_body_html'] = mark_safe(article_body_html)
        context['has_music_notation'] = 'llk-score-player' in article_body_html
        context['has_music_components'] = any(
            component in article_body_html
            for component in ('llk-score-player', 'guitar-chord', 'guitar-fretboard')
        )
        context['has_math'] = bool(re.search(r'\\(?:\(|\[)', self.object.body or ''))
        body_text = ' '.join(strip_tags(self.object.body or '').split())
        description = Truncator(body_text).chars(160, truncate='...')
        if not description:
            description = f'{self.object.title} from the LLKMusic blues and jazz blog.'
        article_url = f'{settings.SITE_URL}{self.object.get_absolute_url()}'
        author_name = self.object.get_author_display_name()

        context['page_title'] = f'{self.object.title} | LLKMusic Blog'
        context['page_description'] = description
        context['page_keywords'] = (
            'blues guitar, jazz guitar, Chicago blues, music lessons, improvisation, '
            'LLKMusic, Konrad Kadzielawa, llkmusicvideos'
        )
        context['og_type'] = 'article'
        learning_paths = list(
            self.object.learning_paths.filter(
                published=True, subject__is_active=True,
            ).select_related('subject').order_by('display_order', 'title')
        )
        requested_path_slug = self.request.GET.get('path', '').strip()
        current_learning_path = next(
            (path for path in learning_paths if path.slug == requested_path_slug),
            learning_paths[0] if learning_paths else None,
        )
        previous_lesson = None
        next_lesson = None
        if current_learning_path:
            path_lessons = list(
                current_learning_path.lesson_links.filter(post__published=True)
                .select_related('post')
                .order_by('position', 'pk')
            )
            current_index = next(
                (index for index, link in enumerate(path_lessons) if link.post_id == self.object.pk),
                None,
            )
            if current_index is not None:
                if current_index > 0:
                    previous_lesson = path_lessons[current_index - 1].post
                if current_index + 1 < len(path_lessons):
                    next_lesson = path_lessons[current_index + 1].post

        related_lessons = list(
            self.object.related_lessons.filter(published=True).exclude(pk=self.object.pk)
            .select_related('subject')[:4]
        )
        if len(related_lessons) < 4:
            related_ids = {lesson.pk for lesson in related_lessons} | {self.object.pk}
            for path in learning_paths:
                for lesson_link in path.lesson_links.filter(post__published=True).select_related('post', 'post__subject').order_by('position', 'pk'):
                    if lesson_link.post_id not in related_ids:
                        related_lessons.append(lesson_link.post)
                        related_ids.add(lesson_link.post_id)
                    if len(related_lessons) == 4:
                        break
                if len(related_lessons) == 4:
                    break

        context['learning_paths'] = learning_paths
        context['current_learning_path'] = current_learning_path
        context['previous_lesson'] = previous_lesson
        context['next_lesson'] = next_lesson
        context['prerequisites'] = list(
            self.object.prerequisites.filter(published=True).select_related('subject')
        )
        context['related_lessons'] = related_lessons
        context['learning_objectives'] = self.object.learning_objective_list
        context['breadcrumbs'] = [
            {'title': 'Home', 'url': reverse('home')},
            {'title': 'Learn', 'url': reverse('learn')},
            *(
                [{'title': current_learning_path.title, 'url': current_learning_path.get_absolute_url()}]
                if current_learning_path else [{'title': 'All lessons', 'url': reverse('blog:post_list')}]
            ),
            {'title': self.object.title},
        ]
        if self.object.featured_image:
            context['og_image'] = f'{settings.SITE_URL}{self.object.featured_image.url}'
        article_json_ld = {
                '@context': 'https://schema.org',
                '@type': 'Article',
                'headline': self.object.title,
                'description': description,
                'datePublished': self.object.created_at.isoformat(),
                'dateModified': self.object.updated_at.isoformat(),
                'author': {
                    '@type': 'Person',
                    'name': author_name,
                    'url': settings.SITE_URL,
                },
                'publisher': {
                    '@type': 'Organization',
                    'name': 'LLKMusic',
                    'url': settings.SITE_URL,
                },
                'mainEntityOfPage': article_url,
                'url': article_url,
            }
        if self.object.subject_id:
            article_json_ld['articleSection'] = self.object.subject.name
        if self.object.difficulty:
            article_json_ld['educationalLevel'] = self.object.get_difficulty_display()
        if self.object.estimated_reading_minutes:
            article_json_ld['timeRequired'] = f'PT{self.object.estimated_reading_minutes}M'
        context['json_ld'] = serialize_json_ld(article_json_ld)
        return context


class PostPreviewView(PostDetailView):
    """Staff-only preview that renders drafts without changing publication state."""

    def get_queryset(self):
        return Post.objects.select_related('author', 'subject')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['robots_content'] = 'noindex, nofollow'
        context['page_title'] = f'Draft preview: {self.object.title} | LLKMusic'
        return context
