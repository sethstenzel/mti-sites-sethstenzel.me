from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from .website import views

urlpatterns = [
    path("healthz", views.healthz),
    path("robots.txt", views.robots_txt),
    path("sitemap.xml", sitemap),
    path("blog/feed/", views.BlogFeed(), name="blog_feed"),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),  # DEBUG only; nginx in production
    path("", include(wagtail_urls)),
]
