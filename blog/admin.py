from django import forms
from django.contrib import admin
from django.db.models import Count, Q

from .models import LearningPath, LearningPathLesson, Post, Subject


class PostAdminForm(forms.ModelForm):
    body = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'rich-blog-editor'}),
        help_text=(
            'Use the editor toolbar to add images, embedded videos, audio, '
            'links, tables, and formatted sections.'
        ),
    )

    class Meta:
        model = Post
        fields = '__all__'

    class Media:
        css = {'all': ('css/blog-editor.css',)}
        js = ('js/blog-editor.js',)


class LearningPathLessonForPathInline(admin.TabularInline):
    model = LearningPathLesson
    fk_name = 'learning_path'
    fields = ('post', 'position')
    autocomplete_fields = ('post',)
    ordering = ('position', 'pk')
    extra = 0


class LearningPathLessonForPostInline(admin.TabularInline):
    model = LearningPathLesson
    fk_name = 'post'
    fields = ('learning_path', 'position')
    autocomplete_fields = ('learning_path',)
    ordering = ('learning_path', 'position')
    extra = 0


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    form = PostAdminForm
    list_display = ('title', 'subject', 'difficulty', 'display_author', 'published', 'created_at')
    list_filter = ('published', 'subject', 'difficulty', 'created_at', 'author')
    search_fields = ('title', 'body', 'learning_objectives')
    prepopulated_fields = {'slug': ('title',)}
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)
    filter_horizontal = ('prerequisites', 'related_lessons')
    exclude = ('learning_paths',)
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        (None, {'fields': ('title', 'slug', 'author', 'body', 'featured_image', 'published')}),
        ('Learning metadata', {
            'fields': (
                'subject', 'difficulty', 'estimated_reading_minutes',
                'estimated_practice_minutes', 'learning_objectives',
                'prerequisites', 'related_lessons',
            ),
        }),
        ('Dates', {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )
    inlines = (LearningPathLessonForPostInline,)

    @admin.display(description='Author')
    def display_author(self, obj):
        return obj.get_author_display_name()


@admin.register(LearningPath)
class LearningPathAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'published', 'display_order', 'published_lesson_count')
    list_filter = ('published', 'subject')
    search_fields = ('title', 'summary', 'description', 'subject__name')
    prepopulated_fields = {'slug': ('title',)}
    ordering = ('display_order', 'title')
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        (None, {'fields': ('title', 'slug', 'subject', 'summary', 'description', 'published', 'display_order')}),
        ('Dates', {'fields': ('created_at', 'updated_at'), 'classes': ('collapse',)}),
    )
    inlines = (LearningPathLessonForPathInline,)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            _published_lesson_count=Count('lessons', filter=Q(lessons__published=True), distinct=True),
        )

    @admin.display(description='Published lessons', ordering='_published_lesson_count')
    def published_lesson_count(self, obj):
        return obj._published_lesson_count


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'is_active', 'display_order')
    list_filter = ('is_active',)
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('display_order', 'name')
