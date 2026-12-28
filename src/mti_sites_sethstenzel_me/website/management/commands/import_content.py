"""Load the content exported from the previous version of the site."""

import json
from pathlib import Path

import yaml
from django.core.files.images import ImageFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify
from wagtail.images.models import Image
from wagtail.models import Page, Site

from ...models import BlogIndexPage, BlogPostPage, ContactPage, HomePage, PortfolioPage, Project, Series

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"


class Command(BaseCommand):
    help = "Create the site's pages, projects and posts. With --posts, only import a folder of posts."

    def add_arguments(self, parser):
        parser.add_argument("--posts", type=Path, help="Import only the markdown posts in this folder")
        parser.add_argument("--draft", action="store_true", help="Import posts unpublished")

    @transaction.atomic
    def handle(self, posts=None, draft=False, **options):
        if posts:
            blog = BlogIndexPage.objects.first()
            if not blog:
                raise CommandError("Run import_content without --posts first.")
            self.import_posts(blog, posts, draft)
            return
        if HomePage.objects.exists():
            self.stdout.write("Content is already loaded; nothing to do.")
            return
        self.import_posts(self.create_pages(), SEED_DIR / "posts", draft)
        self.stdout.write(self.style.SUCCESS("Content loaded."))

    def create_pages(self):
        root = Page.get_first_root_node()
        # Wagtail's own "Welcome" page, which also removes its placeholder Site.
        root.get_children().filter(slug="home").delete()
        root.refresh_from_db()

        data = json.loads((SEED_DIR / "home.json").read_text(encoding="utf-8"))
        home = root.add_child(
            instance=HomePage(
                title="Home",
                slug="home",
                seo_title="Seth Stenzel",
                search_description=data["search_description"],
                intro=data["intro"],
                story=data["story"],
                stats=[("stat", stat) for stat in data["stats"]],
            )
        )
        Site.objects.create(
            hostname="sethstenzel.me",
            port=443,
            site_name="Seth Stenzel",
            root_page=home,
            is_default_site=True,
        )

        portfolio = home.add_child(
            instance=PortfolioPage(title="Portfolio", slug="portfolio", show_in_menus=True)
        )
        projects = json.loads((SEED_DIR / "projects.json").read_text(encoding="utf-8"))
        for order, project in enumerate(projects):
            image = self.get_image(project.pop("image"), f"{project['name']} screenshot")
            Project.objects.create(page=portfolio, sort_order=order, image=image, **project)

        blog = home.add_child(
            instance=BlogIndexPage(
                title="Blog",
                slug="blog",
                show_in_menus=True,
                intro="Build logs, teardowns, and the occasional opinion about tooling.",
            )
        )
        home.add_child(
            instance=ContactPage(
                title="Contact",
                slug="contact",
                show_in_menus=True,
                intro="Send me a message and I'll get back to you as soon as I can.",
            )
        )
        # Give every page a first revision, so edits in the admin have history to compare against.
        for page in Page.objects.descendant_of(home, inclusive=True).specific():
            page.save_revision().publish()
        return blog

    def import_posts(self, blog, folder, draft):
        for path in sorted(folder.glob("*.md")):
            if BlogPostPage.objects.filter(slug=path.stem).exists():
                self.stdout.write(f"{path.stem}: already exists, skipped")
                continue
            _, frontmatter, body = path.read_text(encoding="utf-8").split("---\n", 2)
            meta = yaml.safe_load(frontmatter)
            series = None
            if meta.get("series"):
                series, _ = Series.objects.get_or_create(
                    name=meta["series"], defaults={"slug": slugify(meta["series"])}
                )
            live = not (draft or meta.get("draft"))
            post = BlogPostPage(
                title=meta["title"],
                slug=path.stem,
                date=meta["date"],
                image=self.get_image(meta.get("image"), meta["title"]),
                series=series,
                series_part=meta.get("series_part"),
                body=[("markdown", body.strip())],
                live=live,
            )
            blog.add_child(instance=post)
            post.tags.add(*(meta.get("tags") or []))
            post.save()
            revision = post.save_revision()
            if live:
                revision.publish()
            self.stdout.write(f"{path.stem}: imported{'' if live else ' as a draft'}")

    def get_image(self, reference, title):
        path = SEED_DIR / "images" / Path(reference or "").name
        if not path.is_file():
            return None
        with path.open("rb") as file:
            return Image.objects.create(title=title, file=ImageFile(file, name=path.name))
