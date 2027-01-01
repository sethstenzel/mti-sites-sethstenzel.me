from wagtail import blocks
from wagtail.embeds.blocks import EmbedBlock
from wagtail.images.blocks import ImageBlock

from .rendering import render_code, render_markdown


class MarkdownBlock(blocks.TextBlock):
    def __init__(self, **kwargs):
        kwargs.setdefault("rows", 16)
        super().__init__(**kwargs)

    def render_basic(self, value, context=None):
        return render_markdown(value)

    class Meta:
        icon = "edit"
        help_text = "Headings, lists, links, tables and ``` code fences all work."


class CodeBlock(blocks.StructBlock):
    language = blocks.CharBlock(required=False, help_text="For highlighting, e.g. python, sql, bash")
    code = blocks.TextBlock(rows=10)

    def render_basic(self, value, context=None):
        return render_code(value["code"], value["language"])

    class Meta:
        icon = "code"


class FigureBlock(blocks.StructBlock):
    image = ImageBlock()
    caption = blocks.CharBlock(required=False)

    class Meta:
        icon = "image"
        template = "website/blocks/figure.html"


class PostBodyBlock(blocks.StreamBlock):
    markdown = MarkdownBlock()
    rich_text = blocks.RichTextBlock(
        icon="pilcrow", features=["h2", "h3", "h4", "bold", "italic", "ol", "ul", "link", "code", "hr"]
    )
    image = FigureBlock()
    code = CodeBlock()
    quote = blocks.BlockQuoteBlock()
    embed = EmbedBlock(icon="media", help_text="Paste a YouTube (or similar) link", max_width=1200)


class SkillGroupBlock(blocks.StructBlock):
    label = blocks.CharBlock(max_length=40, help_text="e.g. Networking")
    items = blocks.CharBlock(help_text="Separated by commas")


class JobBlock(blocks.StructBlock):
    company = blocks.CharBlock(max_length=80)
    role = blocks.CharBlock(max_length=100)
    dates = blocks.CharBlock(max_length=40, help_text="e.g. Jan 2024 – Feb 2025")
    points = blocks.ListBlock(blocks.CharBlock())


class ResumeProjectBlock(blocks.StructBlock):
    name = blocks.CharBlock(max_length=80)
    tech = blocks.CharBlock(required=False, max_length=120)
    url = blocks.URLBlock(required=False)
    description = blocks.TextBlock(rows=2)


class ResumeBodyBlock(blocks.StreamBlock):
    """Sections in the order the role calls for."""

    skills = blocks.StructBlock(
        [("heading", blocks.CharBlock(default="Skills")), ("groups", blocks.ListBlock(SkillGroupBlock()))],
        icon="list-ul",
        template="website/blocks/resume_skills.html",
    )
    experience = blocks.StructBlock(
        [("heading", blocks.CharBlock(default="Experience")), ("jobs", blocks.ListBlock(JobBlock()))],
        icon="history",
        template="website/blocks/resume_experience.html",
    )
    projects = blocks.StructBlock(
        [
            ("heading", blocks.CharBlock(default="Projects")),
            ("projects", blocks.ListBlock(ResumeProjectBlock())),
        ],
        icon="code",
        template="website/blocks/resume_projects.html",
    )


class StatBlock(blocks.StructBlock):
    value = blocks.CharBlock(max_length=6, help_text="e.g. 10+")
    label = blocks.CharBlock(max_length=60)

    class Meta:
        icon = "order"
