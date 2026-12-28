from apps.branches.models import Branch
from .access import (
    ALL_PERMISSION_CODES,
    get_allowed_branch_ids,
    get_effective_permissions,
    get_user_branch_slug,
    is_branch_admin,
    is_master_admin,
)


def staff_access_context(request):
    """
    Exposes granular feature flags (`user_perms`), branch scoping metadata,
    one-time fresh-login flag, and active public branches (for dynamic footer).
    """
    user = getattr(request, 'user', None)
    master = is_master_admin(user)
    branch_admin = is_branch_admin(user)
    branch_slug = get_user_branch_slug(user)
    branch_name = ''

    if user and getattr(user, 'is_authenticated', False) and getattr(user, 'is_staff', False):
        eff = get_effective_permissions(user)
        user_perms = {code: (code in eff) for code in ALL_PERMISSION_CODES}
        if not master:
            allowed_ids = get_allowed_branch_ids(user)
            if allowed_ids is not None:
                names = list(
                    Branch.objects.filter(id__in=allowed_ids, is_active=True)
                    .order_by('name')
                    .values_list('name', flat=True)
                )
                if len(names) == 1:
                    branch_name = names[0]
                elif len(names) > 1:
                    branch_name = f'{len(names)} Cabang'
    else:
        user_perms = {code: False for code in ALL_PERMISSION_CODES}

    fresh_login = False
    path = getattr(request, 'path', '') or ''
    if (
        user
        and getattr(user, 'is_authenticated', False)
        and getattr(user, 'is_staff', False)
        and not path.startswith('/admin/login')
        and not path.startswith('/admin/logout')
        and request.headers.get('X-Requested-With') != 'XMLHttpRequest'
        and request.method == 'GET'
        and hasattr(request, 'session')
    ):
        fresh_login = bool(request.session.pop('staff_fresh_login', False))

    try:
        public_branches = list(
            Branch.objects.filter(is_active=True).order_by('ownership_type', 'name')
        )
    except Exception:
        public_branches = []

    return {
        'is_master_admin': master,
        'is_branch_admin': branch_admin,
        'user_branch_slug': branch_slug,
        'user_branch_name': branch_name,
        'staff_fresh_login': fresh_login,
        'user_perms': user_perms,
        'public_branches': public_branches,
    }
