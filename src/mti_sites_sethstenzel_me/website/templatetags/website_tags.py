from django import template
from wagtail.models import Page, Site

register = template.Library()


@register.simple_tag(takes_context=True)
def main_menu(context):
    """Home plus its "Show in menus" children, with the current section marked."""
    request = context.get("request")
    site = Site.find_for_request(request) if request else None
    if not site:
        return []
    home = site.root_page
    path = request.path
    menu = [{"title": "Home", "url": "/", "active": path == "/"}]
    for page in Page.objects.child_of(home).live().in_menu():
        url = page.get_url(request)
        menu.append({"title": page.title, "url": url, "active": path.startswith(url)})
    return menu
