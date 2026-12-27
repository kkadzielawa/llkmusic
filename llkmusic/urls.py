"""llkmusic URL Configuration

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.urls import path, include
from django.views.generic import TemplateView

from blog import admin_views as blog_admin_views
from blog.views import LearningLandingView, LearningPathDetailView, PostPreviewView

from .sitemaps import BlogPostSitemap, LearningPathSitemap, PerformanceSitemap, StaticViewSitemap
from .views import canonical_sitemap


sitemaps = {
    'pages': StaticViewSitemap,
    'blog_posts': BlogPostSitemap,
    'learning_paths': LearningPathSitemap,
    'performances': PerformanceSitemap,
}

urlpatterns = [
    path('admin/blog/media-upload/', blog_admin_views.upload_editor_media, name='blog_editor_media_upload'),
    path('admin/blog/image-upload/', blog_admin_views.upload_editor_image, name='blog_editor_image_upload'),
    path('blog/media-download/<path:file_path>', blog_admin_views.download_editor_media, name='blog_editor_media_download'),
    path('blog/preview/<slug:slug>/', staff_member_required(PostPreviewView.as_view()), name='blog_post_preview'),
    path('admin/', admin.site.urls),
    path(
        'robots.txt',
        TemplateView.as_view(template_name='robots.txt', content_type='text/plain'),
        name='robots_txt',
    ),
    path('sitemap.xml', canonical_sitemap, {'sitemaps': sitemaps}, name='sitemap_xml'),
    path('learn/', LearningLandingView.as_view(), name='learn'),
    path('learn/<slug:slug>/', LearningPathDetailView.as_view(), name='learning_path'),
    path('', include('pages.urls')),
    path('blog/', include('blog.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
