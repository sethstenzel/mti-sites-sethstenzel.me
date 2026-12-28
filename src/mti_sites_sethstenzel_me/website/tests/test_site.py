import datetime
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings

from ..mailer import build_email
from ..models import BlogIndexPage, BlogPostPage, ContactMessage, HomePage, PortfolioPage, Series


class SiteTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        # A folder per class: parallel test processes must not delete each other's images.
        media = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, media, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=media))
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        call_command("import_content", stdout=mock.Mock())
        cls.blog = BlogIndexPage.objects.get()

    def setUp(self):
        cache.clear()

    def add_post(self, title, day, live=True, tags=(), **fields):
        post = BlogPostPage(
            title=title,
            date=datetime.date(2026, 1, day),
            body=fields.pop("body", [("markdown", f"Body of {title}")]),
            live=live,
            **fields,
        )
        self.blog.add_child(instance=post)
        post.tags.add(*tags)
        post.save()
        return post


class ImportTests(SiteTestCase):
    def test_everything_was_imported(self):
        projects = PortfolioPage.objects.get().projects.all()
        self.assertEqual(
            [project.name for project in projects],
            [
                "SethStenzel.me",
                "Sparklets.im",
                "KitBash KVM Controller",
                "Ghost Coder",
                "TinyRedirect",
                "SpecialChars",
            ],
        )
        self.assertTrue(all(project.image for project in projects))
        self.assertEqual(len(HomePage.objects.get().stats), 4)
        self.assertEqual(BlogPostPage.objects.live().count(), 1)

    def test_running_again_changes_nothing(self):
        call_command("import_content", stdout=mock.Mock())
        self.assertEqual(HomePage.objects.count(), 1)
        self.assertEqual(BlogPostPage.objects.count(), 1)

    def test_draft_posts(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "old-post.md").write_text(
                "---\ntitle: Old post\ndate: 2026-02-18\ntags: [python]\n---\n\nHello\n", encoding="utf-8"
            )
            call_command("import_content", posts=Path(folder), draft=True, stdout=mock.Mock())
        post = BlogPostPage.objects.get(slug="old-post")
        self.assertFalse(post.live)
        self.assertEqual(self.client.get("/blog/old-post/").status_code, 404)


class PageTests(SiteTestCase):
    def test_pages_load(self):
        for path in ["/", "/portfolio/", "/blog/", "/contact/", "/blog/geospatial-software-engineering/"]:
            with self.subTest(path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "In search of the fantastic, hidden in the everyday.")
                self.assertNotContains(response, "NiceGUI")

    def test_old_urls_without_a_trailing_slash_redirect(self):
        for path in ["/portfolio", "/blog", "/contact", "/blog/geospatial-software-engineering"]:
            with self.subTest(path):
                self.assertRedirects(self.client.get(path), path + "/", status_code=301)

    def test_menu_marks_the_current_section(self):
        self.assertContains(
            self.client.get("/blog/geospatial-software-engineering/"),
            'href="/blog/" aria-current="page"',
        )

    def test_missing_page(self):
        response = self.client.get("/nope/")
        self.assertContains(response, "Page not found", status_code=404)

    def test_utility_urls(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /admin/")
        self.assertContains(self.client.get("/sitemap.xml"), "/blog/geospatial-software-engineering/")


class BlogTests(SiteTestCase):
    def test_body_blocks_render(self):
        post = self.add_post(
            "Blocks",
            1,
            body=[
                ("markdown", "Intro:\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```python\nimport os\n```"),
                ("code", {"language": "not-a-language", "code": "a < b"}),
                ("quote", "Quoted"),
            ],
        )
        response = self.client.get(post.url)
        self.assertContains(response, "<td>1</td>")
        self.assertContains(response, '<span class="kn">import</span>')
        self.assertContains(response, "a &lt; b")
        self.assertContains(response, "<blockquote>Quoted</blockquote>")

    def test_drafts_are_hidden_everywhere(self):
        self.add_post("Secret plans", 1, live=False)
        for path in ["/", "/blog/", "/blog/feed/", "/sitemap.xml"]:
            with self.subTest(path):
                self.assertNotContains(self.client.get(path), "ecret")

    def test_filters(self):
        series = Series.objects.create(name="Maps", slug="maps")
        self.add_post("Alpha", 1, tags=["python"])
        self.add_post("Beta", 2, series=series, series_part=1)

        def titles(query):
            response = self.client.get(f"/blog/{query}")
            self.assertEqual(response.status_code, 200)
            return [post.title for post in response.context["posts"]]

        self.assertEqual(titles(""), ["Geospatial Software Engineering", "Beta", "Alpha"])
        self.assertEqual(titles("?tag=python"), ["Alpha"])
        self.assertEqual(titles("?series=maps"), ["Beta"])
        self.assertEqual(titles("?tag=unknown"), [])

    def test_pagination(self):
        for day in range(1, 12):
            self.add_post(f"Post {day}", day)
        self.assertContains(self.client.get("/blog/"), "Page 1 of 2")
        self.assertEqual(len(self.client.get("/blog/?page=2").context["posts"]), 2)

    def test_neighbors(self):
        series = Series.objects.create(name="Maps", slug="maps")
        first = self.add_post("First", 1, series=series, series_part=1)
        same_day_a = self.add_post("Same day A", 2)
        same_day_b = self.add_post("Same day B", 2)
        last = self.add_post("Last", 3, series=series, series_part=2)

        context = self.client.get(same_day_a.url).context
        self.assertEqual((context["older"], context["newer"]), (first, same_day_b))
        context = self.client.get(last.url).context
        self.assertEqual((context["older"], context["series_previous"]), (same_day_b, first))
        self.assertIsNone(context["series_next"])

    def test_feed(self):
        response = self.client.get("/blog/feed/")
        self.assertContains(response, "Geospatial Software Engineering")
        self.assertIn("application/atom+xml", response["Content-Type"])


class ContactTests(SiteTestCase):
    data = {"name": "Ada", "email": "ada@example.com", "message": "Hi <b>there</b>"}

    def test_message_is_saved_even_when_email_is_unavailable(self):
        response = self.client.post("/contact/", self.data)
        self.assertContains(response, "Message sent.")
        message = ContactMessage.objects.get()
        self.assertEqual((message.name, message.emailed), ("Ada", False))

    def test_invalid_form_keeps_what_was_typed(self):
        response = self.client.post("/contact/", self.data | {"email": "nope"})
        self.assertContains(response, "Enter a valid email address.")
        self.assertContains(response, 'value="Ada"')
        self.assertFalse(ContactMessage.objects.exists())

    def test_honeypot(self):
        self.client.post("/contact/", self.data | {"website": "http://spam.example"})
        self.assertFalse(ContactMessage.objects.exists())

    def test_rate_limit_is_per_visitor(self):
        for _ in range(5):
            self.assertEqual(self.client.post("/contact/", self.data).status_code, 200)
        self.assertEqual(self.client.post("/contact/", self.data).status_code, 429)
        other = self.client.post("/contact/", self.data, headers={"X-Real-IP": "203.0.113.9"})
        self.assertEqual(other.status_code, 200)

    @override_settings(CONTACT_RECIPIENT_EMAIL="owner@example.com")
    def test_email_headers_cannot_be_injected(self):
        contact = ContactMessage(name="Ada\r\nBcc: x@example.com", email="ada@example.com", message="Hi")
        email = build_email(contact)
        self.assertIsNone(email["Bcc"])
        self.assertEqual(email["Reply-To"], "ada@example.com")


class AdminTests(SiteTestCase):
    def test_login_is_rate_limited(self):
        data = {"username": "seth", "password": "wrong"}
        for _ in range(10):
            self.assertEqual(self.client.post("/admin/login/", data).status_code, 200)
        self.assertEqual(self.client.post("/admin/login/", data).status_code, 429)

    def test_editor_screens_load(self):
        self.client.force_login(get_user_model().objects.create_superuser("seth", password="x"))
        ContactMessage.objects.create(name="Ada", email="ada@example.com", message="Hi")
        post = BlogPostPage.objects.get()
        for path in [
            "/admin/",
            f"/admin/pages/{post.pk}/edit/",
            f"/admin/pages/add/website/blogpostpage/{self.blog.pk}/",
            f"/admin/pages/{PortfolioPage.objects.get().pk}/edit/",
            f"/admin/pages/{HomePage.objects.get().pk}/edit/",
            "/admin/snippets/website/contactmessage/",
            f"/admin/snippets/website/contactmessage/edit/{ContactMessage.objects.get().pk}/",
            "/admin/snippets/website/series/",
        ]:
            with self.subTest(path):
                self.assertEqual(self.client.get(path).status_code, 200)

        preview = self.client.get(f"/admin/pages/{post.pk}/view_draft/")
        self.assertContains(preview, post.title)
