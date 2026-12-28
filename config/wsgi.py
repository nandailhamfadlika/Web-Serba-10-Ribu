import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
application = get_wsgi_application()
app = application

if os.environ.get('VERCEL'):
    try:
        from apps.core.provisioning import ensure_staff_accounts
        ensure_staff_accounts(force_reset=False)
    except Exception:
        pass
