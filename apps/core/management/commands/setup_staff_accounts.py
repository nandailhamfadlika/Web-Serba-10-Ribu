from django.core.management.base import BaseCommand

from apps.core.provisioning import ensure_staff_accounts


class Command(BaseCommand):
    help = 'Idempotently provision owner/master and branch admin accounts & RBAC groups.'

    def handle(self, *args, **options):
        result = ensure_staff_accounts(force_reset=True)

        if result.get('missing_perms'):
            self.stdout.write(
                self.style.WARNING(
                    f'Permissions not found (run migrate first?): {", ".join(result["missing_perms"])}'
                )
            )

        for username in result.get('created', []):
            self.stdout.write(self.style.SUCCESS(f'Created staff account: {username}'))
        for username in result.get('updated', []):
            self.stdout.write(self.style.SUCCESS(f'Updated staff account: {username}'))
