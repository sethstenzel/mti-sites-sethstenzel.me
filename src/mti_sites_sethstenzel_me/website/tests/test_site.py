import datetime
import importlib
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from ..mailer import build_email
from ..models import (
    BlogIndexPage,
    BlogPostPage,
    ContactMessage,
    HomePage,
    PortfolioPage,
    ResumeIndexPage,
    ResumePage,
    Series,
)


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

    @classmethod
    def add_post(cls, title, day, live=True, tags=(), **fields):
        post = BlogPostPage(
            title=title,
            date=datetime.date(2026, 1, day),
            body=fields.pop("body", [("markdown", f"Body of {title}")]),
            live=live,
            **fields,
        )
        cls.blog.add_child(instance=post)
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
        self.assertEqual(
            [(page.slug, bool(page.pdf)) for page in ResumePage.objects.live().order_by("path")],
            [
                ("devops-engineer", True),
                ("python-full-stack-developer", True),
                ("iot-developer", True),
                ("technical-support-specialist", True),
            ],
        )

    def test_running_again_changes_nothing(self):
        call_command("import_content", stdout=mock.Mock())
        call_command("import_content", resumes=True, stdout=mock.Mock())
        self.assertEqual(HomePage.objects.count(), 1)
        self.assertEqual(ResumePage.objects.count(), 4)

    def test_resumes_can_be_added_to_an_existing_site(self):
        ResumeIndexPage.objects.get().delete()
        call_command("import_content", resumes=True, stdout=mock.Mock())
        self.assertEqual(self.client.get("/resumes/iot-developer/").status_code, 200)
        menu = [page.title for page in HomePage.objects.get().get_children().in_menu()]
        self.assertEqual(menu, ["Portfolio", "Resumes", "Blog", "Contact"])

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
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.add_post("Hello", 1)

    def test_pages_load(self):
        for path in ["/", "/portfolio/", "/resumes/", "/blog/", "/contact/", "/blog/hello/"]:
            with self.subTest(path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "In search of the fantastic, hidden in the everyday.")
                self.assertNotContains(response, "NiceGUI")

    def test_old_urls_without_a_trailing_slash_redirect(self):
        for path in ["/portfolio", "/blog", "/contact", "/blog/hello"]:
            with self.subTest(path):
                self.assertRedirects(self.client.get(path), path + "/", status_code=301)

    def test_menu_marks_the_current_section(self):
        self.assertContains(
            self.client.get("/blog/hello/"),
            'href="/blog/" aria-current="page"',
        )

    def test_missing_page(self):
        response = self.client.get("/nope/")
        self.assertContains(response, "Page not found", status_code=404)

    def test_utility_urls(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        self.assertContains(self.client.get("/robots.txt"), "Disallow: /admin/")
        self.assertContains(self.client.get("/sitemap.xml"), "/blog/hello/")


class ResumeTests(SiteTestCase):
    def test_home_and_index_link_to_every_resume(self):
        for path in ["/", "/resumes/"]:
            response = self.client.get(path)
            for resume in ResumePage.objects.all():
                with self.subTest(path=path, resume=resume.title):
                    self.assertContains(response, f'href="{resume.url}"')

    def test_resume_shows_its_sections_and_pdf(self):
        resume = ResumePage.objects.get(slug="iot-developer")
        response = self.client.get(resume.url)
        for text in ["KORE Wireless", "NB-IoT", "Skills", "Projects", "mailto:", resume.pdf.url]:
            self.assertContains(response, text)
        pdf = self.client.get(resume.pdf.url)
        self.assertEqual((pdf.status_code, pdf["Content-Type"]), (200, "application/pdf"))
        pdf.close()

    def test_phone_is_shown_only_when_filled_in(self):
        section = ResumeIndexPage.objects.get()
        url = ResumePage.objects.first().url
        self.assertNotContains(self.client.get(url), "555 0100")
        section.phone = "555 0100"
        section.save()
        self.assertContains(self.client.get(url), "555 0100")

    def assert_projects(self, resume):
        names = [
            project["name"]
            for block in resume.body
            if block.block_type == "projects"
            for project in block.value["projects"]
        ]
        shared = ["HumbleViewer.com", "Sparklets.im", "KitBashKVM.com", "SethStenzel.me", "Ghost Typer"]
        expected = {
            "iot-developer": ["ESP32-S3 Rust course", "Handheld game emulator", *shared],
            "technical-support-specialist": [*shared, "Ping Board"],
        }
        self.assertEqual(names, expected.get(resume.slug, shared))

    def test_every_resume_has_the_right_projects(self):
        for resume in ResumePage.objects.all():
            with self.subTest(resume.title):
                self.assert_projects(resume)

    def test_migration_replaces_projects_and_pdfs(self):
        resume = ResumePage.objects.get(slug="iot-developer")
        seed_pdf = resume.pdf.file.read()
        resume.pdf.file.close()
        sections = [block.block_type for block in resume.body]
        for block in resume.body:
            if block.block_type == "projects":
                block.value["projects"] = [{"name": "ezmemory", "tech": "", "url": "", "description": "Old"}]
        resume.save_revision().publish()
        resume.pdf.file.save("old.pdf", ContentFile(b"old"))

        migration = importlib.import_module(
            "mti_sites_sethstenzel_me.website.migrations.0004_resume_projects"
        )
        migration.forwards(apps, None)

        resume = ResumePage.objects.get(slug="iot-developer")
        self.assertEqual([block.block_type for block in resume.body], sections)
        self.assert_projects(resume)
        self.assert_projects(resume.get_latest_revision_as_object())
        with resume.pdf.file.open() as file:
            self.assertEqual(file.read(), seed_pdf)
        self.assertEqual(resume.pdf.file_size, len(seed_pdf))
        self.assertNotContains(self.client.get(resume.url), "ezmemory")

    def test_migration_removes_accents_from_stored_content(self):
        accented = "R\u00e9sum\u00e9s"
        section = ResumeIndexPage.objects.get()
        section.title = section.seo_title = accented
        section.save_revision().publish()
        resume = ResumePage.objects.first()
        resume.search_description = f"Seth's {accented.lower()}"
        resume.save_revision().publish()
        resume.pdf.title = accented
        resume.pdf.save()

        migration = importlib.import_module(
            "mti_sites_sethstenzel_me.website.migrations.0003_unaccented_resume"
        )
        migration.forwards(apps, None)

        section.refresh_from_db()
        self.assertEqual((section.title, section.draft_title, section.seo_title), ("Resumes",) * 3)
        self.assertEqual(section.get_latest_revision_as_object().title, "Resumes")
        resume.refresh_from_db()
        self.assertEqual(resume.search_description, "Seth's resumes")
        self.assertEqual(resume.pdf.title, "Resumes")
        for path in ["/", "/resumes/", resume.url]:
            self.assertNotContains(self.client.get(path), "\u00e9")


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

        self.assertEqual(titles(""), ["Beta", "Alpha"])
        self.assertEqual(titles("?tag=python"), ["Alpha"])
        self.assertEqual(titles("?series=maps"), ["Beta"])
        self.assertEqual(titles("?tag=unknown"), [])

    def test_pagination(self):
        for day in range(1, 12):
            self.add_post(f"Post {day}", day)
        self.assertContains(self.client.get("/blog/"), "Page 1 of 2")
        self.assertEqual(len(self.client.get("/blog/?page=2").context["posts"]), 1)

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
        self.add_post("Hello", 1)
        response = self.client.get("/blog/feed/")
        self.assertContains(response, "Hello")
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
        post = self.add_post("Hello", 1)
        resume = ResumePage.objects.first()
        for path in [
            "/admin/",
            f"/admin/pages/{post.pk}/edit/",
            f"/admin/pages/add/website/blogpostpage/{self.blog.pk}/",
            f"/admin/pages/{PortfolioPage.objects.get().pk}/edit/",
            f"/admin/pages/{HomePage.objects.get().pk}/edit/",
            f"/admin/pages/{ResumeIndexPage.objects.get().pk}/edit/",
            f"/admin/pages/{resume.pk}/edit/",
            "/admin/snippets/website/contactmessage/",
            f"/admin/snippets/website/contactmessage/edit/{ContactMessage.objects.get().pk}/",
            "/admin/snippets/website/series/",
        ]:
            with self.subTest(path):
                self.assertEqual(self.client.get(path).status_code, 200)

        preview = self.client.get(f"/admin/pages/{post.pk}/view_draft/")
        self.assertContains(preview, post.title)
