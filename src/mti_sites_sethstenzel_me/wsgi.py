import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mti_sites_sethstenzel_me.settings")
application = get_wsgi_application()
