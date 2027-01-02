import logging

from django import forms
from django.core.paginator import Paginator
from django.db import models
from django.shortcuts import render
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.text import Truncator
from modelcluster.contrib.taggit import ClusterTaggableManager
from modelcluster.fields import ParentalKey
from taggit.models import Tag, TaggedItemBase
from wagtail.admin.panels import FieldPanel, FieldRowPanel, InlinePanel, MultiFieldPanel
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Orderable, Page
from wagtail.search import index
from wagtail.snippets.models import register_snippet

from .blocks import PostBodyBlock, ResumeBodyBlock, StatBlock
from .mailer import send_contact_email
from .throttle import over_limit

logger = logging.getLogger(__name__)


class HomePage(Page):
    intro = models.TextField(help_text="Opening paragraph, shown large.")
    story = models.TextField(blank=True, help_text="Shown near the bottom of the page.")
    stats = StreamField(
        [("stat", StatBlock())],
        blank=True,
        max_num=4,
        help_text="Four tiles for the 2 by 2 board. Only shown when there are no published resumes.",
    )

    parent_page_types = ["wagtailcore.Page"]
    max_count = 1
    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        FieldPanel("story"),
        FieldPanel("stats"),
    ]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        portfolio = PortfolioPage.objects.live().child_of(self).first()
        context.update(
            posts=BlogPostPage.objects.live().newest_first()[:3],
            blog=BlogIndexPage.objects.live().child_of(self).first(),
            portfolio=portfolio,
            projects=portfolio.projects.select_related("image")[:3] if portfolio else [],
            resumes=ResumePage.objects.live().order_by("path")[:4],
            contact=ContactPage.objects.live().child_of(self).first(),
        )
        return context


class PortfolioPage(Page):
    intro = models.CharField(max_length=255, blank=True)

    parent_page_types = ["website.HomePage"]
    subpage_types = []
    max_count = 1
    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        InlinePanel("projects", heading="Projects", label="Project"),
    ]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["projects"] = self.projects.select_related("image")
        return context


class Project(Orderable):
    page = ParentalKey(PortfolioPage, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=100)
    image = models.ForeignKey(
        "wagtailimages.Image", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    description = RichTextField(features=["bold", "italic", "link", "ul", "ol", "code"])
    tech = models.CharField(
        "technologies", max_length=200, blank=True, help_text="Separated by commas, e.g. Python, Vue"
    )
    website_url = models.URLField("website", blank=True)
    github_url = models.URLField("GitHub", blank=True)
    youtube_url = models.URLField("YouTube", blank=True)
    download_url = models.URLField("download", blank=True)

    panels = [
        FieldPanel("name"),
        FieldPanel("image"),
        FieldPanel("description"),
        FieldPanel("tech"),
        FieldRowPanel([FieldPanel("website_url"), FieldPanel("github_url")]),
        FieldRowPanel([FieldPanel("youtube_url"), FieldPanel("download_url")]),
    ]

    def __str__(self):
        return self.name

    @property
    def main_url(self):
        return self.website_url or self.github_url

    @property
    def tech_list(self):
        return [name.strip() for name in self.tech.split(",") if name.strip()]


class ResumeIndexPage(Page):
    intro = models.CharField(max_length=255, blank=True)
    location = models.CharField(max_length=100, blank=True, help_text="Shown on every resume.")
    email = models.EmailField(blank=True, help_text="Shown publicly on every resume.")
    phone = models.CharField(max_length=30, blank=True, help_text="Shown publicly on every resume.")

    parent_page_types = ["website.HomePage"]
    subpage_types = ["website.ResumePage"]
    max_count = 1
    content_panels = Page.content_panels + [
        FieldPanel("intro"),
        MultiFieldPanel(
            [FieldPanel("location"), FieldPanel("email"), FieldPanel("phone")], "Contact details"
        ),
    ]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["resumes"] = ResumePage.objects.live().child_of(self).order_by("path").select_related("pdf")
        return context


class ResumePage(Page):
    """One resume per role. The page title is the role."""

    summary = models.TextField()
    body = StreamField(ResumeBodyBlock())
    pdf = models.ForeignKey(
        "wagtaildocs.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="PDF",
        help_text="After editing, print the published page to PDF and replace this file.",
    )

    parent_page_types = ["website.ResumeIndexPage"]
    subpage_types = []
    search_fields = Page.search_fields + [index.SearchField("summary"), index.SearchField("body")]
    content_panels = Page.content_panels + [FieldPanel("summary"), FieldPanel("body"), FieldPanel("pdf")]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["section"] = self.get_parent().specific
        return context


@register_snippet
class Series(models.Model):
    """A named run of posts, e.g. a multi-part write-up."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)

    panels = [FieldPanel("name"), FieldPanel("slug")]

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "series"

    def __str__(self):
        return self.name


class BlogPostTag(TaggedItemBase):
    content_object = ParentalKey("BlogPostPage", on_delete=models.CASCADE, related_name="tagged_items")


class BlogIndexPage(Page):
    intro = models.CharField(max_length=255, blank=True)

    POSTS_PER_PAGE = 10

    parent_page_types = ["website.HomePage"]
    subpage_types = ["website.BlogPostPage"]
    max_count = 1
    content_panels = Page.content_panels + [FieldPanel("intro")]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        live = BlogPostPage.objects.live().child_of(self)
        posts = live.newest_first().select_related("image", "series").prefetch_related("tags")

        # A tag or series that does not exist shows an empty, clearable list rather than a 404.
        tag = request.GET.get("tag", "")
        series = request.GET.get("series", "")
        if tag:
            posts = posts.filter(tags__slug=tag)
        if series:
            posts = posts.filter(series__slug=series)

        context.update(
            posts=Paginator(posts, self.POSTS_PER_PAGE).get_page(request.GET.get("page")),
            tags=Tag.objects.filter(website_blogposttag_items__content_object__in=live)
            .distinct()
            .order_by("name"),
            all_series=Series.objects.filter(posts__in=live).distinct(),
            active_tag=tag,
            active_series=series,
        )
        return context


class BlogPostQuerySet(Page.objects.get_queryset().__class__):
    def newest_first(self):
        return self.order_by("-date", "-pk")


BlogPostManager = type(Page.objects).from_queryset(BlogPostQuerySet, class_name="BlogPostManager")


class BlogPostPage(Page):
    date = models.DateField("post date", default=timezone.localdate)
    summary = models.TextField(
        blank=True, max_length=300, help_text="Shown in lists. Left blank, the start of the post is used."
    )
    image = models.ForeignKey(
        "wagtailimages.Image",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="header image",
    )
    body = StreamField(PostBodyBlock())
    series = models.ForeignKey(Series, null=True, blank=True, on_delete=models.SET_NULL, related_name="posts")
    series_part = models.PositiveSmallIntegerField("part", null=True, blank=True)
    tags = ClusterTaggableManager(through=BlogPostTag, blank=True)

    objects = BlogPostManager()

    parent_page_types = ["website.BlogIndexPage"]
    subpage_types = []
    search_fields = Page.search_fields + [index.SearchField("summary"), index.SearchField("body")]
    content_panels = Page.content_panels + [
        FieldPanel("date"),
        FieldPanel("image"),
        FieldPanel("summary", widget=forms.Textarea(attrs={"rows": 2})),
        FieldPanel("body"),
        FieldPanel("tags"),
        MultiFieldPanel([FieldRowPanel([FieldPanel("series"), FieldPanel("series_part")])], heading="Series"),
    ]

    @property
    def excerpt(self):
        if self.summary:
            return self.summary
        for block in self.body:
            if block.block_type in ("markdown", "rich_text"):
                return Truncator(" ".join(strip_tags(str(block)).split())).words(35)
        return ""

    def _first(self, posts, *order):
        return posts.exclude(pk=self.pk).order_by(*order).first()

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        posts = BlogPostPage.objects.live().sibling_of(self)
        pk = self.pk or 0
        context.update(
            blog=self.get_parent(),
            older=self._first(
                posts.filter(models.Q(date__lt=self.date) | models.Q(date=self.date, pk__lt=pk)),
                "-date",
                "-pk",
            ),
            newer=self._first(
                posts.filter(models.Q(date__gt=self.date) | models.Q(date=self.date, pk__gt=pk)),
                "date",
                "pk",
            ),
        )
        if self.series and self.series_part is not None:
            in_series = posts.filter(series=self.series)
            context.update(
                series_previous=self._first(
                    in_series.filter(series_part__lt=self.series_part), "-series_part"
                ),
                series_next=self._first(in_series.filter(series_part__gt=self.series_part), "series_part"),
            )
        return context


class ContactMessage(models.Model):
    """Every contact form submission, kept whether or not the notification email goes out."""

    name = models.CharField(max_length=100)
    email = models.EmailField()
    message = models.TextField(max_length=5000)
    created_at = models.DateTimeField("received", auto_now_add=True)
    emailed = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} <{self.email}>"


class ContactForm(forms.ModelForm):
    # Hidden from people; bots fill it in.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1"}))

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "message": forms.Textarea(attrs={"rows": 7}),
        }


class ContactPage(Page):
    intro = models.CharField(max_length=255, blank=True)
    thank_you = models.CharField(max_length=255, default="Message sent. I'll get back to you soon.")

    parent_page_types = ["website.HomePage"]
    subpage_types = []
    max_count = 1
    content_panels = Page.content_panels + [FieldPanel("intro"), FieldPanel("thank_you")]

    def serve(self, request, *args, **kwargs):
        sent = False
        status = 200
        form = ContactForm(request.POST or None, label_suffix="")
        if request.method == "POST" and form.is_valid():
            if form.cleaned_data["website"]:
                sent = True  # Let the bot think it worked
            elif over_limit(request, "contact", limit=5, seconds=60 * 60):
                form.add_error(None, "That's a lot of messages in one hour. Please try again later.")
                status = 429
            else:
                message = form.save()
                message.emailed = send_contact_email(message)
                message.save(update_fields=["emailed"])
                sent = True
        context = self.get_context(request, *args, **kwargs) | {"form": form, "sent": sent}
        return render(request, self.get_template(request), context, status=status)
