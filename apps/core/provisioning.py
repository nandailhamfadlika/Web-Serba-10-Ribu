"""
Idempotent staff account & RBAC group provisioning shared by the
setup_staff_accounts management command and Vercel serverless cold start.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from apps.core.access import GROUP_BRANCH_CIOMAS, GROUP_BRANCH_DRAMAGA

BRANCH_ADMIN_PERMISSIONS = [
    ('inventory', 'view_dailystock'),
    ('inventory', 'add_dailystock'),
    ('inventory', 'change_dailystock'),
    ('partners', 'view_dailyattendance'),
    ('partners', 'add_dailyattendance'),
    ('partners', 'change_dailyattendance'),
]

STAFF_ACCOUNTS = [
    ('adminmaster', 'serba10ribu123', True, None),
    ('adminciomas', 'serba10ribuciomas', False, GROUP_BRANCH_CIOMAS),
    ('admindramaga', 'serba10ribudramaga', False, GROUP_BRANCH_DRAMAGA),
]


def ensure_staff_accounts(force_reset: bool = False) -> dict:
    """
    Ensures the owner/master account, branch admin groups with strictly scoped
    permissions, and branch admin accounts exist in the active database.

    When force_reset=False (cold-start mode), returns quickly if all accounts,
    groups, memberships, and permissions are already configured, and never
    overwrites existing user passwords.
    """
    User = get_user_model()
    expected_perm_keys = {f'{app}.{code}' for app, code in BRANCH_ADMIN_PERMISSIONS}

    if not force_reset:
        users_by_name = {
            u.username: u
            for u in User.objects.filter(
                username__in=[spec[0] for spec in STAFF_ACCOUNTS]
            ).prefetch_related('groups')
        }
        groups_by_name = {
            g.name: g
            for g in Group.objects.filter(
                name__in=[GROUP_BRANCH_CIOMAS, GROUP_BRANCH_DRAMAGA]
            ).prefetch_related('permissions__content_type')
        }

        all_ready = (
            len(users_by_name) == len(STAFF_ACCOUNTS)
            and len(groups_by_name) == 2
        )
        if all_ready:
            for g in groups_by_name.values():
                g_perms = {
                    f'{p.content_type.app_label}.{p.codename}'
                    for p in g.permissions.all()
                }
                if g_perms != expected_perm_keys:
                    all_ready = False
                    break

        if all_ready:
            for username, _pw, is_super, group_name in STAFF_ACCOUNTS:
                u = users_by_name[username]
                if u.is_superuser != is_super or not u.is_staff or not u.is_active:
                    all_ready = False
                    break
                if group_name and group_name not in {g.name for g in u.groups.all()}:
                    all_ready = False
                    break

        if all_ready:
            return {'skipped': True, 'created': [], 'updated': [], 'missing_perms': []}

    # Resolve allowed branch-admin permissions strictly
    branch_perms = []
    missing_perms = []
    for app_label, codename in BRANCH_ADMIN_PERMISSIONS:
        perm = Permission.objects.filter(
            content_type__app_label=app_label,
            codename=codename,
        ).first()
        if perm:
            branch_perms.append(perm)
        else:
            missing_perms.append(f'{app_label}.{codename}')

    # Create/update branch admin groups
    groups = {}
    for g_name in (GROUP_BRANCH_CIOMAS, GROUP_BRANCH_DRAMAGA):
        group, _ = Group.objects.get_or_create(name=g_name)
        group.permissions.set(branch_perms)
        groups[g_name] = group

    created_users = []
    updated_users = []

    for username, password, is_super, group_name in STAFF_ACCOUNTS:
        user, u_created = User.objects.get_or_create(
            username=username,
            defaults={
                'is_superuser': is_super,
                'is_staff': True,
                'is_active': True,
            },
        )
        changed = False
        if u_created or force_reset:
            user.set_password(password)
            changed = True
        if user.is_superuser != is_super:
            user.is_superuser = is_super
            changed = True
        if not user.is_staff:
            user.is_staff = True
            changed = True
        if not user.is_active:
            user.is_active = True
            changed = True

        if changed or u_created:
            user.save()

        if group_name:
            target_group = groups[group_name]
            if list(user.groups.values_list('name', flat=True)) != [group_name]:
                user.groups.set([target_group])

        if u_created:
            created_users.append(username)
        else:
            updated_users.append(username)

    return {
        'skipped': False,
        'created': created_users,
        'updated': updated_users,
        'missing_perms': missing_perms,
    }
