import markdown
from django.utils.safestring import mark_safe
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound


def render_markdown(text):
    """Render markdown from the admin. Authors are trusted, so inline HTML is allowed."""
    html = markdown.markdown(
        text or "",
        extensions=["fenced_code", "codehilite", "tables", "sane_lists", "toc", "footnotes"],
        extension_configs={"codehilite": {"guess_lang": False, "css_class": "code"}},
        output_format="html",
    )
    return mark_safe(html)


def render_code(code, language=""):
    try:
        lexer = get_lexer_by_name(language) if language else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    return mark_safe(highlight(code, lexer, HtmlFormatter(cssclass="code")))
