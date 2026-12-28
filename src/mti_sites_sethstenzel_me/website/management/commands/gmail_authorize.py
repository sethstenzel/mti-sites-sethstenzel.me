from django.conf import settings
from django.core.management.base import BaseCommand

from ...mailer import SCOPES


class Command(BaseCommand):
    help = "Sign in to Gmail in a browser and save the token the contact form uses. Run on a desktop."

    def handle(self, **options):
        from google_auth_oauthlib.flow import InstalledAppFlow

        flow = InstalledAppFlow.from_client_secrets_file(str(settings.GMAIL_CREDENTIALS_FILE), SCOPES)
        settings.GMAIL_TOKEN_FILE.write_text(flow.run_local_server(port=0).to_json())
        self.stdout.write(self.style.SUCCESS(f"Saved {settings.GMAIL_TOKEN_FILE}"))
