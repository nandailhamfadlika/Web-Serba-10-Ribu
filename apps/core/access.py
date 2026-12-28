"""
Single source-of-truth RBAC & branch-scoping helpers for Serba 10 Ribu Group.
"""
from apps.branches.models import Branch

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


def get_user_branch_slug(user) -> str | None:
    """
    Returns the locked branch slug ('ciomas' / 'dramaga') for a branch admin,
    or None for master/superuser or unauthenticated users.
    """
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    if getattr(user, 'is_superuser', False):
        return None

    group_names = user.groups.values_list('name', flat=True)
    for name in group_names:
        slug = BRANCH_GROUP_TO_SLUG.get(name)
        if slug:
            return slug

    return BRANCH_USERNAME_TO_SLUG.get((getattr(user, 'username', '') or '').lower())


def is_master_admin(user) -> bool:
    """True only for authenticated owner/superuser accounts."""
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_superuser', False)
    )


def is_branch_admin(user) -> bool:
    """True for staff accounts locked to a single branch (non-superuser)."""
    return bool(
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_staff', False)
        and not getattr(user, 'is_superuser', False)
        and get_user_branch_slug(user) is not None
    )


def get_allowed_branches(user):
    """Returns active branches the given user is allowed to access."""
    qs = Branch.objects.filter(is_active=True).order_by('name')
    slug = get_user_branch_slug(user)
    if slug:
        return qs.filter(slug=slug)
    return qs


def resolve_branch_for_user(request, requested_slug=None):
    """
    Resolves (allowed_branches_qs, selected_branch, is_branch_locked) for the request user.
    Branch admins are always locked to their assigned branch regardless of query params.
    """
    allowed = get_allowed_branches(request.user)
    locked_slug = get_user_branch_slug(request.user)

    if locked_slug:
        selected = allowed.first()
        return allowed, selected, True

    slug = (requested_slug or 'ciomas').strip()
    selected = allowed.filter(slug=slug).first() or allowed.first()
    return allowed, selected, False
