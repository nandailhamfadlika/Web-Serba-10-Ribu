import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
application = get_wsgi_application()
app = application

if os.environ.get('VERCEL'):
    try:
        from django.core.management import call_command
        from django.db import connection

        existing_tables = set(connection.introspection.table_names())
        needs_migrate = not {'staff_roles', 'staff_access_profiles', 'partners_branches'}.issubset(existing_tables)

        if not needs_migrate and 'branches' in existing_tables:
            with connection.cursor() as cursor:
                branch_cols = {
                    col.name for col in connection.introspection.get_table_description(cursor, 'branches')
                }
            if 'ownership_type' not in branch_cols:
                needs_migrate = True

        if needs_migrate:
            call_command('migrate', '--noinput', verbosity=0)

        from apps.core.provisioning import ensure_staff_accounts
        ensure_staff_accounts(force_reset=False)
    except Exception:
        pass
