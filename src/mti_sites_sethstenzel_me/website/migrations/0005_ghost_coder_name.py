"""Load the resume projects and PDFs again, now that Ghost Coder has its right name."""

from importlib import import_module

from django.db import migrations

resume_projects = import_module(f"{__package__}.0004_resume_projects")


class Migration(migrations.Migration):
    dependencies = [("website", "0004_resume_projects")]

    operations = [migrations.RunPython(resume_projects.forwards, migrations.RunPython.noop)]
