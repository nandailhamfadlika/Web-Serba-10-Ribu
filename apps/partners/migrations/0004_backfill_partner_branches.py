from django.db import migrations


def backfill_partner_branches(apps, schema_editor):
    Partner = apps.get_model('partners', 'Partner')
    Branch = apps.get_model('branches', 'Branch')

    active_branches = list(Branch.objects.filter(is_active=True))
    if not active_branches:
        return

    for partner in Partner.objects.all():
        if not partner.branches.exists():
            partner.branches.add(*active_branches)


class Migration(migrations.Migration):

    dependencies = [
        ('partners', '0003_partner_branches'),
        ('branches', '0002_branch_logo_branch_owner_name_branch_ownership_type_and_more'),
    ]

    operations = [
        migrations.RunPython(backfill_partner_branches, migrations.RunPython.noop),
    ]
