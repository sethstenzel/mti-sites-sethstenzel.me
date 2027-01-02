"""Spell "resume" without accents in content that is already in the database."""

from django.db import migrations

ACCENTED = "r\u00e9sum\u00e9"


def unaccent(value):
    """Fix the word wherever it appears in a string, or in the strings of a revision's content."""
    if isinstance(value, str):
        return value.replace(ACCENTED, "resume").replace(ACCENTED.capitalize(), "Resume")
    if isinstance(value, list):
        return [unaccent(item) for item in value]
    if isinstance(value, dict):
        return {key: unaccent(item) for key, item in value.items()}
    return value


def fix_rows(rows, fields):
    for row in rows.values("pk", *fields).iterator():
        changed = {field: unaccent(row[field]) for field in fields if unaccent(row[field]) != row[field]}
        if changed:
            rows.filter(pk=row["pk"]).update(**changed)


def forwards(apps, schema_editor):
    Page = apps.get_model("wagtailcore", "Page")
    ResumeIndexPage = apps.get_model("website", "ResumeIndexPage")
    ResumePage = apps.get_model("website", "ResumePage")
    pages = [
        *ResumeIndexPage.objects.values_list("pk", flat=True),
        *ResumePage.objects.values_list("pk", flat=True),
    ]
    fix_rows(Page.objects.filter(pk__in=pages), ["title", "draft_title", "seo_title", "search_description"])
    fix_rows(ResumeIndexPage.objects.all(), ["intro"])
    fix_rows(ResumePage.objects.all(), ["summary"])
    fix_rows(apps.get_model("wagtaildocs", "Document").objects.all(), ["title"])

    # The admin edits the latest revision, so an old one would bring the accents back when published.
    revisions = apps.get_model("wagtailcore", "Revision").objects.filter(
        base_content_type__app_label="wagtailcore",
        base_content_type__model="page",
        object_id__in=[str(pk) for pk in pages],
    )
    fix_rows(revisions, ["object_str", "content"])


class Migration(migrations.Migration):
    dependencies = [("website", "0002_resumes")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
