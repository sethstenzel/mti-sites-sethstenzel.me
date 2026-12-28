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


class StatBlock(blocks.StructBlock):
    value = blocks.CharBlock(max_length=6, help_text="e.g. 10+")
    label = blocks.CharBlock(max_length=60)

    class Meta:
        icon = "order"
