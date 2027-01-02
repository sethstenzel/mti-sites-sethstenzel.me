"""Update the projects on resumes already in the database, and replace their PDFs to match."""

import hashlib
import json
import uuid
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import migrations

SEED_DIR = Path(__file__).resolve().parents[1] / "seed"


def seed_projects():
    """Projects for each resume, by slug. Resumes list theirs by name, in order."""
    data = json.loads((SEED_DIR / "resumes.json").read_text(encoding="utf-8"))
    projects = {project["name"]: project for project in data["projects"]}
    return {
        resume["slug"]: [projects[name] for name in block["projects"]]
        for resume in data["resumes"]
        for block in resume["body"]
        if block["type"] == "projects"
    }


def replace_projects(body, projects):
    for block in body:
        if block["type"] == "projects":
            block["value"]["projects"] = [
                {"type": "item", "value": project, "id": str(uuid.uuid4())} for project in projects
            ]
    return json.dumps(body)


def replace_pdf(document, path):
    content = path.read_bytes()
    # Deleting first keeps the file name, and so the download link, the same.
    document.file.delete(save=False)
    document.file.save(path.name, ContentFile(content), save=False)
    document.file_size = len(content)
    document.file_hash = hashlib.sha1(content).hexdigest()
    document.save()


def forwards(apps, schema_editor):
    ResumePage = apps.get_model("website", "ResumePage")
    Revision = apps.get_model("wagtailcore", "Revision")
    resumes = ResumePage.objects.select_related("pdf")
    if not resumes.exists():
        return
    seed = seed_projects()
    for resume in resumes:
        if resume.slug not in seed:
            continue
        projects = seed[resume.slug]
        body = replace_projects(list(resume.body.raw_data), projects)
        ResumePage.objects.filter(pk=resume.pk).update(body=json.loads(body))

        # The admin edits the latest revision, so it must match the page.
        revision = Revision.objects.filter(pk=resume.latest_revision_id).first()
        if revision:
            revision.content["body"] = replace_projects(json.loads(revision.content["body"]), projects)
            revision.save(update_fields=["content"])

        path = SEED_DIR / "resumes" / f"seth-stenzel-{resume.slug}.pdf"
        if resume.pdf and path.is_file():
            replace_pdf(resume.pdf, path)


class Migration(migrations.Migration):
    dependencies = [("website", "0003_unaccented_resume")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
