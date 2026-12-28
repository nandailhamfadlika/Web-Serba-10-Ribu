"""
Idempotent staff role, access profile, and account provisioning shared by the
setup_staff_accounts management command and Vercel serverless cold start.
"""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

from apps.branches.models import Branch
from apps.core.access import (
    GROUP_BRANCH_CIOMAS,
    GROUP_BRANCH_DRAMAGA,
    sync_django_permissions_for_user,
)
from apps.core.models import StaffAccessProfile, StaffRole

DEFAULT_ROLES = [
    {
        'slug': 'kasir-cabang',
        'name': 'Admin / Kasir Cabang',
        'description': 'Input POS pagi, absensi H-1, tutup kasir, dan bukti foto transaksi harian.',
        'permissions': ['pos_intake', 'attendance_h1', 'cashier_closure', 'daily_stock_records'],
    },
    {
        'slug': 'keuangan-cabang',
        'name': 'Admin Keuangan Cabang',
        'description': 'Fokus rekonsiliasi kas, buku kasflow harian, dan matriks bulanan per cabang.',
        'permissions': ['cashier_closure', 'daily_stock_records', 'monthly_matrix', 'daily_cashflow'],
    },
    {
        'slug': 'owner-mitra',
        'name': 'Owner Cabang (Mitra Jaringan)',
        'description': 'Akses penuh cabang sendiri termasuk keuangan, mitra UMKM, menu, dan kelola staf cabang.',
        'permissions': [
            'pos_intake',
            'attendance_h1',
            'cashier_closure',
            'daily_stock_records',
            'monthly_matrix',
            'daily_cashflow',
            'manage_partners',
            'manage_products',
            'manage_branch_staff',
        ],
    },
]

STAFF_ACCOUNTS = [
    ('adminmaster', 'serba10ribu123', True, None, None, True),
    ('adminciomas', 'serba10ribuciomas', False, GROUP_BRANCH_CIOMAS, 'ciomas', False),
    ('admindramaga', 'serba10ribudramaga', False, GROUP_BRANCH_DRAMAGA, 'dramaga', False),
]


def ensure_staff_accounts(force_reset: bool = False) -> dict:
    """
    Ensures default StaffRole templates, owner/master account, branch admin
    accounts, StaffAccessProfiles, and synced Django permissions exist.

    When force_reset=False (cold-start mode), skips quickly if everything is
    already provisioned and never overwrites existing user passwords.
    """
    User = get_user_model()

    if not force_reset:
        role_count = StaffRole.objects.filter(
            slug__in=[r['slug'] for r in DEFAULT_ROLES]
        ).count()
        users_qs = User.objects.filter(
            username__in=[spec[0] for spec in STAFF_ACCOUNTS]
        ).select_related('access_profile__role')
        users_by_name = {u.username: u for u in users_qs}

        if role_count == len(DEFAULT_ROLES) and len(users_by_name) == len(STAFF_ACCOUNTS):
            all_ready = True
            for username, _pw, is_super, _g, branch_slug, all_b in STAFF_ACCOUNTS:
                u = users_by_name[username]
                if u.is_superuser != is_super or not u.is_staff or not u.is_active:
                    all_ready = False
                    break
                prof = getattr(u, 'access_profile', None)
                if prof is None:
                    all_ready = False
                    break
                if all_b and not prof.all_branches:
                    all_ready = False
                    break
                if branch_slug and not prof.branches.filter(slug=branch_slug).exists():
                    all_ready = False
                    break
            if all_ready:
                return {'skipped': True, 'created': [], 'updated': [], 'missing_perms': []}

    # 1. Seed default system roles
    roles_by_slug = {}
    for spec in DEFAULT_ROLES:
        role, r_created = StaffRole.objects.get_or_create(
            slug=spec['slug'],
            defaults={
                'name': spec['name'],
                'description': spec['description'],
                'permissions': spec['permissions'],
                'is_system': True,
            },
        )
        if not r_created and force_reset:
            role.permissions = spec['permissions']
            role.description = spec['description']
            role.is_system = True
            role.save()
        roles_by_slug[spec['slug']] = role

    # 2. Ensure legacy groups exist (for backward compatibility)
    groups = {}
    for g_name in (GROUP_BRANCH_CIOMAS, GROUP_BRANCH_DRAMAGA):
        group, _ = Group.objects.get_or_create(name=g_name)
        group.permissions.clear()
        groups[g_name] = group

    created_users = []
    updated_users = []

    for username, password, is_super, group_name, branch_slug, all_b in STAFF_ACCOUNTS:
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

        # Keep legacy group cleared/attached minimally so perms live cleanly in user_permissions
        if group_name:
            user.groups.set([groups[group_name]])

        # Ensure StaffAccessProfile
        profile, p_created = StaffAccessProfile.objects.get_or_create(
            user=user,
            defaults={
                'role': None if is_super else roles_by_slug['kasir-cabang'],
                'all_branches': all_b,
            },
        )
        if not p_created and (force_reset or (not is_super and profile.role is None)):
            profile.role = None if is_super else roles_by_slug['kasir-cabang']
            profile.all_branches = all_b
            profile.save()

        if branch_slug:
            branch = Branch.objects.filter(slug=branch_slug).first()
            if branch and (p_created or force_reset or not profile.branches.exists()):
                profile.branches.set([branch])

        if not is_super:
            sync_django_permissions_for_user(user)

        if u_created:
            created_users.append(username)
        else:
            updated_users.append(username)

    return {
        'skipped': False,
        'created': created_users,
        'updated': updated_users,
        'missing_perms': [],
    }
