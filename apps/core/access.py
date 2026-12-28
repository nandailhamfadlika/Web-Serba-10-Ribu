"""
Single source-of-truth RBAC, role inheritance, override, permission-ceiling
delegation, and multi-branch scoping helpers for Serba 10 Ribu Group.
"""
from django.contrib.auth.models import Permission
from django.db.models import Q

from apps.branches.models import Branch
from apps.partners.models import Partner

GROUP_BRANCH_CIOMAS = 'Admin Cabang Ciomas'
GROUP_BRANCH_DRAMAGA = 'Admin Cabang Dramaga'

BRANCH_GROUP_TO_SLUG = {
    GROUP_BRANCH_CIOMAS: 'ciomas',
    GROUP_BRANCH_DRAMAGA: 'dramaga',
}

BRANCH_USERNAME_TO_SLUG = {
    'adminciomas': 'ciomas',
    'admindramaga': 'dramaga',
}

PERMISSION_GROUPS = [
    {
        'id': 'operasional',
        'title': 'Operasional Harian (Sesuai Cabang)',
        'perms': [
            {'code': 'pos_intake', 'label': 'Kasir POS Pagi (In-Take)'},
            {'code': 'attendance_h1', 'label': 'Absensi Drop Mitra (H-1)'},
            {'code': 'cashier_closure', 'label': 'Tutup Kasir & Rekonsiliasi'},
            {'code': 'daily_stock_records', 'label': 'Bukti Foto & Transaksi'},
        ],
    },
    {
        'id': 'keuangan',
        'title': 'Keuangan & Analitik (Sesuai Cabang)',
        'perms': [
            {'code': 'monthly_matrix', 'label': 'Matriks Penjualan Bulanan & CSV'},
            {'code': 'daily_cashflow', 'label': 'Buku Kasflow Harian'},
            {'code': 'branch_comparison', 'label': 'Komparasi Cabang'},
        ],
    },
    {
        'id': 'master',
        'title': 'Master Data (Sesuai Cabang)',
        'perms': [
            {'code': 'manage_partners', 'label': 'Master Mitra UMKM'},
            {'code': 'manage_products', 'label': 'Katalog Menu Makanan'},
        ],
    },
    {
        'id': 'admin',
        'title': 'Administrasi & Ekspansi',
        'perms': [
            {'code': 'manage_branch_staff', 'label': 'Kelola Staf Cabang (Delegasi Terbatas)'},
            {'code': 'manage_branches', 'label': 'Kelola Cabang & Titik GIS'},
            {'code': 'manage_roles', 'label': 'Kelola Role Global'},
        ],
    },
]

ALL_PERMISSION_CODES = [
    p['code']
    for group in PERMISSION_GROUPS
    for p in group['perms']
]

ALL_PERMISSION_SET = set(ALL_PERMISSION_CODES)

# Permissions that a delegated franchisee (non-superuser) can never assign
NON_DELEGABLE_PERMISSIONS = {
    'manage_branch_staff',
    'manage_branches',
    'manage_roles',
}

LEGACY_BRANCH_ADMIN_PERMS = {
    'pos_intake',
    'attendance_h1',
    'cashier_closure',
    'daily_stock_records',
}

FEATURE_TO_DJANGO_PERMS = {
    'daily_stock_records': [
        ('inventory', 'view_dailystock'),
        ('inventory', 'add_dailystock'),
        ('inventory', 'change_dailystock'),
    ],
    'attendance_h1': [
        ('partners', 'view_dailyattendance'),
        ('partners', 'add_dailyattendance'),
        ('partners', 'change_dailyattendance'),
    ],
    'daily_cashflow': [
        ('finances', 'view_dailycashflow'),
        ('finances', 'add_dailycashflow'),
        ('finances', 'change_dailycashflow'),
    ],
    'manage_partners': [
        ('partners', 'view_partner'),
        ('partners', 'add_partner'),
        ('partners', 'change_partner'),
        ('partners', 'delete_partner'),
    ],
    'manage_products': [
        ('products', 'view_product'),
        ('products', 'add_product'),
        ('products', 'change_product'),
        ('products', 'delete_product'),
    ],
    'manage_branches': [
        ('branches', 'view_branch'),
        ('branches', 'add_branch'),
        ('branches', 'change_branch'),
        ('branches', 'delete_branch'),
    ],
}


def get_access_profile(user):
    """Returns the user's StaffAccessProfile (with role/branches) or None."""
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    if hasattr(user, '_cached_access_profile'):
        return user._cached_access_profile
    try:
        from apps.core.models import StaffAccessProfile
        profile = (
            StaffAccessProfile.objects
            .select_related('role')
            .prefetch_related('branches')
            .filter(user_id=user.pk)
            .first()
        )
    except Exception:
        profile = None
    user._cached_access_profile = profile
    return profile


def clear_access_cache(user):
    if hasattr(user, '_cached_access_profile'):
        delattr(user, '_cached_access_profile')


def _get_legacy_branch_slug(user) -> str | None:
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    if getattr(user, 'is_superuser', False):
        return None
    try:
        group_names = user.groups.values_list('name', flat=True)
        for name in group_names:
            slug = BRANCH_GROUP_TO_SLUG.get(name)
            if slug:
                return slug
    except Exception:
        pass
    return BRANCH_USERNAME_TO_SLUG.get((getattr(user, 'username', '') or '').lower())


def is_master_admin(user) -> bool:
    """True only for authenticated owner/superuser accounts."""
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_superuser', False)
    )


def get_effective_permissions(user) -> set[str]:
    """
    Computes the effective set of feature permission codes for a user:
    - superuser -> all 12 permissions
    - StaffAccessProfile -> (role.permissions | extra_permissions) - revoked_permissions
    - legacy branch admin (without profile) -> 4 operational permissions
    - bare test is_staff user (without profile or branch group) -> operational + reports + master
    """
    if not user or not getattr(user, 'is_authenticated', False) or not getattr(user, 'is_staff', False):
        return set()
    if getattr(user, 'is_superuser', False):
        return set(ALL_PERMISSION_SET)

    profile = get_access_profile(user)
    if profile is not None:
        base = set(profile.role.permissions or []) if profile.role else set()
        extra = set(profile.extra_permissions or [])
        revoked = set(profile.revoked_permissions or [])
        return ((base | extra) - revoked) & ALL_PERMISSION_SET

    if _get_legacy_branch_slug(user):
        return set(LEGACY_BRANCH_ADMIN_PERMS)

    # Compatibility fallback for bare staff users created directly in tests
    return ALL_PERMISSION_SET - {'manage_roles', 'manage_branches', 'manage_branch_staff'}


def user_has_feature(user, perm_code: str) -> bool:
    return perm_code in get_effective_permissions(user)


def get_delegable_permissions(actor) -> set[str]:
    """
    Returns the permission ceiling that `actor` may assign when creating/editing
    accounts under /admin/akses/.
    """
    if is_master_admin(actor):
        return set(ALL_PERMISSION_SET)
    eff = get_effective_permissions(actor)
    if 'manage_branch_staff' not in eff:
        return set()
    return eff - NON_DELEGABLE_PERMISSIONS


def get_allowed_branches(user):
    """Returns a queryset of active Branch rows this user is permitted to access."""
    qs = Branch.objects.filter(is_active=True).order_by('ownership_type', 'name')
    if not user or not getattr(user, 'is_authenticated', False):
        return qs.none()
    if getattr(user, 'is_superuser', False):
        return qs

    profile = get_access_profile(user)
    if profile is not None:
        if profile.all_branches:
            return qs
        branch_ids = [b.id for b in profile.branches.all() if b.is_active]
        return qs.filter(id__in=branch_ids)

    legacy_slug = _get_legacy_branch_slug(user)
    if legacy_slug:
        return qs.filter(slug=legacy_slug)
    return qs


def get_allowed_branch_ids(user) -> list[int] | None:
    """
    Returns None if user has unrestricted access to all active branches,
    otherwise returns the list of permitted Branch IDs (possibly empty).
    """
    if not user or not getattr(user, 'is_authenticated', False):
        return []
    if getattr(user, 'is_superuser', False):
        return None

    profile = get_access_profile(user)
    if profile is not None:
        if profile.all_branches:
            return None
        return [b.id for b in profile.branches.all() if b.is_active]

    legacy_slug = _get_legacy_branch_slug(user)
    if legacy_slug:
        return list(Branch.objects.filter(slug=legacy_slug, is_active=True).values_list('id', flat=True))
    return None


def is_branch_restricted(user) -> bool:
    return get_allowed_branch_ids(user) is not None


def get_user_branch_slug(user) -> str | None:
    """
    Returns a single locked branch slug when the user is restricted to exactly
    1 active branch, or None if the user has multi-branch / global access.
    """
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    if getattr(user, 'is_superuser', False):
        return None

    allowed_ids = get_allowed_branch_ids(user)
    if allowed_ids is None:
        return None
    if len(allowed_ids) == 1:
        return Branch.objects.filter(id=allowed_ids[0]).values_list('slug', flat=True).first()
    return None


def is_branch_admin(user) -> bool:
    """True for non-superuser staff accounts with restricted branch access."""
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_staff', False)
        and not getattr(user, 'is_superuser', False)
        and is_branch_restricted(user)
    )


def resolve_branch_for_user(request, requested_slug=None):
    """
    Resolves (allowed_branches_qs, selected_branch, is_branch_locked) for the request user.
    Restricted users can only select branches within their allowed set.
    """
    allowed = get_allowed_branches(request.user)
    count = allowed.count()
    is_locked = count <= 1

    if count == 0:
        return allowed, None, True
    if count == 1:
        return allowed, allowed.first(), True

    slug = (requested_slug or '').strip()
    if slug:
        matched = allowed.filter(slug=slug).first()
        if matched:
            return allowed, matched, False

    default_branch = allowed.filter(slug='ciomas').first() or allowed.first()
    return allowed, default_branch, False


def get_branch_partners_queryset(branch):
    """
    Returns active UMKM partners scoped strictly to the given branch
    (linked directly via Partner.branches M2M or having products in that branch).
    """
    if not branch:
        return Partner.objects.none()
    return (
        Partner.objects
        .filter(is_active=True)
        .filter(Q(branches=branch) | Q(products__branch=branch))
        .distinct()
        .order_by('name')
    )


def _resolve_django_permissions(feature_codes: set[str]):
    perm_objects = []
    seen = set()
    for code in feature_codes:
        for app_label, codename in FEATURE_TO_DJANGO_PERMS.get(code, []):
            key = (app_label, codename)
            if key in seen:
                continue
            seen.add(key)
            perm = Permission.objects.filter(
                content_type__app_label=app_label,
                codename=codename,
            ).first()
            if perm:
                perm_objects.append(perm)
    return perm_objects


def sync_django_permissions_for_user(user):
    """Synchronizes Django's user_permissions table to match effective feature perms."""
    if not user or getattr(user, 'is_superuser', False):
        return
    clear_access_cache(user)
    eff = get_effective_permissions(user)
    perms = _resolve_django_permissions(eff)
    user.user_permissions.set(perms)


def sync_django_permissions_for_role(role):
    """Re-syncs Django Admin permissions for every user inheriting `role`."""
    profiles = role.profiles.select_related('user').all()
    for profile in profiles:
        sync_django_permissions_for_user(profile.user)
