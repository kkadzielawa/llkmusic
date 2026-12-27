from django.contrib import admin

from .models import AboutProfile, Course, Order, OrderItem, Performance


@admin.register(AboutProfile)
class AboutProfileAdmin(admin.ModelAdmin):
    fieldsets = (
        ('Biography', {'fields': ('name', 'biography', 'musical_background', 'portrait')}),
        ('Music and teaching', {
            'fields': ('influences', 'educational_philosophy', 'instruments', 'genres', 'performance_experience'),
        }),
        ('Public profiles', {
            'fields': (
                'youtube_profile_url', 'instagram_profile_url', 'linkedin_profile_url',
                'other_profile_label', 'other_profile_url',
            ),
        }),
        ('Maintenance', {'fields': ('updated_at',)}),
    )
    readonly_fields = ('updated_at',)

    def has_add_permission(self, request):
        return not AboutProfile.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Performance)
class PerformanceAdmin(admin.ModelAdmin):
    list_display = (
        'title', 'genre', 'performance_type', 'recorded_on', 'published', 'featured', 'display_order',
    )
    list_filter = ('published', 'featured', 'genre', 'performance_type', 'recorded_on')
    list_editable = ('published', 'featured', 'display_order')
    search_fields = ('title', 'description', 'genre', 'instruments', 'repertoire_title', 'repertoire_credit')
    prepopulated_fields = {'slug': ('title',)}
    filter_horizontal = ('educational_articles',)
    fieldsets = (
        ('Performance', {'fields': ('title', 'slug', 'description', 'genre', 'instruments', 'performance_type', 'recorded_on')}),
        ('Media', {'fields': ('youtube_video_url', 'audio_file', 'thumbnail')}),
        ('Repertoire and learning', {'fields': ('repertoire_title', 'repertoire_credit', 'educational_articles')}),
        ('Publishing', {'fields': ('published', 'featured', 'display_order')}),
        ('Maintenance', {'fields': ('created_at', 'updated_at')}),
    )
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'is_available', 'display_order', 'updated_at')
    list_editable = ('price', 'is_available', 'display_order')
    list_filter = ('is_available', 'category')
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ('name', 'description', 'slug')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_id', 'product_name', 'unit_price', 'quantity', 'line_total')
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'customer_name', 'customer_email', 'subtotal', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('order_number', 'customer_name', 'customer_email', 'items__product_name')
    readonly_fields = ('order_number', 'subtotal', 'created_at')
    inlines = (OrderItemInline,)
