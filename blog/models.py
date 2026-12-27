from django.db import models
from django.core.validators import MinValueValidator
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.text import Truncator


class Subject(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name


class Post(models.Model):
    DIFFICULTY_BEGINNER = 'beginner'
    DIFFICULTY_INTERMEDIATE = 'intermediate'
    DIFFICULTY_ADVANCED = 'advanced'
    DIFFICULTY_CHOICES = [
        (DIFFICULTY_BEGINNER, 'Beginner'),
        (DIFFICULTY_INTERMEDIATE, 'Intermediate'),
        (DIFFICULTY_ADVANCED, 'Advanced'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='blog_posts')
    body = models.TextField()
    featured_image = models.ImageField(upload_to='blog/', blank=True, null=True)
    subject = models.ForeignKey(
        Subject, null=True, blank=True, on_delete=models.SET_NULL, related_name='lessons',
    )
    difficulty = models.CharField(
        max_length=20, choices=DIFFICULTY_CHOICES, blank=True, db_index=True,
    )
    estimated_reading_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)],
        help_text='Approximate time to read this lesson, in minutes.',
    )
    estimated_practice_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)],
        help_text='Suggested practice time, in minutes.',
    )
    learning_objectives = models.TextField(
        blank=True,
        help_text='Enter one learning objective per line.',
    )
    prerequisites = models.ManyToManyField(
        'self', blank=True, symmetrical=False, related_name='required_for',
    )
    related_lessons = models.ManyToManyField(
        'self', blank=True, symmetrical=False, related_name='related_from',
    )
    learning_paths = models.ManyToManyField(
        'LearningPath', through='LearningPathLesson', related_name='lessons', blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('blog:post_detail', kwargs={'slug': self.slug})

    def get_author_display_name(self):
        full_name = self.author.get_full_name()
        if full_name:
            return full_name
        if self.author.username == 'kkadzielawa':
            return 'Konrad Kadzielawa'
        return self.author.username

    def get_body_excerpt(self, words=35):
        text = ' '.join(strip_tags(self.body or '').split())
        return Truncator(text).words(words)

    @property
    def learning_objective_list(self):
        return [line.strip() for line in (self.learning_objectives or '').splitlines() if line.strip()]


class LearningPath(models.Model):
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160, unique=True)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='learning_paths')
    summary = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'title']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('learning_path', kwargs={'slug': self.slug})

    @property
    def published_lessons(self):
        return Post.objects.filter(
            published=True, path_links__learning_path=self,
        ).order_by('path_links__position', 'path_links__pk')


class LearningPathLesson(models.Model):
    learning_path = models.ForeignKey(
        LearningPath, on_delete=models.CASCADE, related_name='lesson_links',
    )
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='path_links')
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['learning_path', 'post'], name='unique_lesson_per_learning_path',
            ),
        ]

    def __str__(self):
        return f'{self.learning_path}: {self.post}'
