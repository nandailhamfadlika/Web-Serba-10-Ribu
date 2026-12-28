from apps.branches.models import Branch
from .access import (
    get_user_branch_slug,
    is_branch_admin,
    is_master_admin,
)


def staff_access_context(request):
    """
    Exposes role & branch scoping flags and pops the one-time fresh-login flag
    on normal authenticated HTML GET requests (never on AJAX or login/logout).
    """
    user = getattr(request, 'user', None)
    master = is_master_admin(user)
    branch_admin = is_branch_admin(user)
    branch_slug = get_user_branch_slug(user)
    branch_name = ''

    if branch_slug:
        branch_name = (
            Branch.objects.filter(slug=branch_slug)
            .values_list('name', flat=True)
            .first()
            or branch_slug.title()
        )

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

    return {
        'is_master_admin': master,
        'is_branch_admin': branch_admin,
        'user_branch_slug': branch_slug,
        'user_branch_name': branch_name,
        'staff_fresh_login': fresh_login,
    }
