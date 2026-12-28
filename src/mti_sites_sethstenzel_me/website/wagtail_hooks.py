from wagtail.admin.panels import FieldPanel
from wagtail.permission_policies import ModelPermissionPolicy
from wagtail.permissions import register_permission_policy
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from .models import ContactMessage


class NoAddPermissionPolicy(ModelPermissionPolicy):
    """Messages come from the contact form, never from the admin."""

    def user_has_permission(self, user, action):
        return action != "add" and super().user_has_permission(user, action)


class ContactMessageViewSet(SnippetViewSet):
    model = ContactMessage
    icon = "mail"
    menu_label = "Messages"
    menu_order = 250
    add_to_admin_menu = True
    list_display = ["name", "email", "created_at", "emailed"]
    list_filter = ["emailed", "created_at"]
    search_fields = ["name", "email", "message"]
    panels = [
        FieldPanel("name", read_only=True),
        FieldPanel("email", read_only=True),
        FieldPanel("message", read_only=True),
        FieldPanel("created_at", read_only=True),
    ]


register_permission_policy(ContactMessage, NoAddPermissionPolicy(ContactMessage))
register_snippet(ContactMessageViewSet)
