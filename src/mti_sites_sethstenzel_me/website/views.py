from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db import connection
from django.http import HttpResponse
from django.utils import timezone
from django.utils.feedgenerator import Atom1Feed

from .models import BlogPostPage


def healthz(request):
    """Names the running release once the database answers. deploy.sh waits for this."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM website_homepage")
    return HttpResponse(settings.RELEASE, content_type="text/plain")


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


class BlogFeed(Feed):
    feed_type = Atom1Feed
    title = "Seth Stenzel's blog"
    link = "/blog/"
    description = subtitle = "Software, hardware and geospatial engineering."

    def items(self):
        return BlogPostPage.objects.live().newest_first()[:20]

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return item.excerpt

    def item_link(self, item):
        return item.url

    def item_pubdate(self, item):
        return timezone.make_aware(timezone.datetime.combine(item.date, timezone.datetime.min.time()))

    def item_updateddate(self, item):
        return item.last_published_at
