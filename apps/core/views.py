import json
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.branches.models import Branch
from .access import (
    ALL_PERMISSION_SET,
    NON_DELEGABLE_PERMISSIONS,
    PERMISSION_GROUPS,
    clear_access_cache,
    get_allowed_branch_ids,
    get_allowed_branches,
    get_delegable_permissions,
    get_effective_permissions,
    is_master_admin,
    sync_django_permissions_for_role,
    sync_django_permissions_for_user,
    user_has_feature,
)
from .models import StaffAccessProfile, StaffRole


def _parse_json_or_post(request):
    if request.content_type and 'application/json' in request.content_type:
        try:
            return json.loads(request.body.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            return {}
    return request.POST


def _require_staff_access_json(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Silakan masuk sebagai staf.'},
            status=403
        )
    if not (
        is_master_admin(request.user)
        or user_has_feature(request.user, 'manage_branch_staff')
        or user_has_feature(request.user, 'manage_roles')
    ):
        return JsonResponse(
            {'status': 'error', 'message': 'Anda tidak memiliki izin mengelola akses pengguna.'},
            status=403
        )
    return None


def _can_manage_roles(user) -> bool:
    return is_master_admin(user) or user_has_feature(user, 'manage_roles')


def _build_access_payload(actor):
    User = get_user_model()
    actor_is_master = is_master_admin(actor)
    can_roles = _can_manage_roles(actor)
    delegable = get_delegable_permissions(actor)
    allowed_branch_ids = get_allowed_branch_ids(actor)  # None = all branches
    can_assign_all_branches = actor_is_master or allowed_branch_ids is None

    allowed_branches = list(get_allowed_branches(actor))
    allowed_branch_id_set = {b.id for b in allowed_branches}

    branches_data = [
        {
            'id': b.id,
            'slug': b.slug,
            'name': b.name,
            'ownership_type': b.ownership_type,
            'ownership_label': b.get_ownership_type_display(),
        }
        for b in allowed_branches
    ]

    all_roles = list(
        StaffRole.objects.annotate(user_count=Count('profiles')).order_by('name')
    )
    roles_data = []
    for r in all_roles:
        r_perms = [p for p in (r.permissions or []) if p in ALL_PERMISSION_SET]
        if not can_roles:
            # Franchisee only sees roles without non-delegable permissions
            if set(r_perms) & NON_DELEGABLE_PERMISSIONS:
                continue
        roles_data.append({
            'id': r.id,
            'name': r.name,
            'slug': r.slug,
            'description': r.description,
            'permissions': r_perms,
            'is_system': r.is_system,
            'user_count': r.user_count,
        })

    staff_users = list(
        User.objects.filter(is_staff=True)
        .select_related('access_profile__role')
        .prefetch_related('access_profile__branches')
        .order_by('-is_superuser', 'username')
    )

    users_data = []
    for u in staff_users:
        prof = getattr(u, 'access_profile', None)
        u_branch_ids = (
            [b.id for b in prof.branches.all() if b.is_active]
            if prof is not None
            else []
        )
        u_all_branches = bool(u.is_superuser or (prof and prof.all_branches))

        if not actor_is_master:
            if u.is_superuser or u_all_branches:
                continue
            if not u_branch_ids:
                continue
            if not set(u_branch_ids).issubset(allowed_branch_id_set):
                continue

        eff_perms = sorted(get_effective_permissions(u))
        role_perms = set(prof.role.permissions or []) if (prof and prof.role) else set()
        extra_perms = [p for p in (prof.extra_permissions or []) if p in ALL_PERMISSION_SET] if prof else []
        revoked_perms = [p for p in (prof.revoked_permissions or []) if p in ALL_PERMISSION_SET] if prof else []

        users_data.append({
            'id': u.id,
            'username': u.username,
            'is_superuser': u.is_superuser,
            'is_active': u.is_active,
            'is_self': u.pk == actor.pk,
            'role_id': prof.role_id if prof else None,
            'role_name': 'Owner Utama' if u.is_superuser else (prof.role.name if (prof and prof.role) else 'Tanpa Role'),
            'all_branches': u_all_branches,
            'branch_ids': u_branch_ids,
            'effective_permissions': eff_perms,
            'extra_permissions': extra_perms,
            'revoked_permissions': revoked_perms,
            'role_permissions': sorted(role_perms),
        })

    return {
        'actor': {
            'id': actor.id,
            'username': actor.username,
            'is_master': actor_is_master,
            'can_manage_roles': can_roles,
            'can_manage_staff': actor_is_master or user_has_feature(actor, 'manage_branch_staff'),
            'can_assign_all_branches': can_assign_all_branches,
            'delegable_permissions': sorted(delegable),
            'allowed_branch_ids': allowed_branch_ids,
        },
        'permission_groups': PERMISSION_GROUPS,
        'branches': branches_data,
        'roles': roles_data,
        'users': users_data,
    }


@staff_member_required(login_url='admin:login')
def manage_access_view(request):
    if not (
        is_master_admin(request.user)
        or user_has_feature(request.user, 'manage_branch_staff')
        or user_has_feature(request.user, 'manage_roles')
    ):
        messages.error(request, 'Anda tidak memiliki izin membuka menu Kelola Pengguna & Role.')
        return redirect('admin:index')

    access_data = _build_access_payload(request.user)
    return render(request, 'admin/access_management.html', {
        'access_data': access_data,
    })


@require_POST
def api_save_user(request):
    denied = _require_staff_access_json(request)
    if denied:
        return denied

    actor = request.user
    actor_is_master = is_master_admin(actor)
    if not (actor_is_master or user_has_feature(actor, 'manage_branch_staff')):
        return JsonResponse(
            {'status': 'error', 'message': 'Anda tidak memiliki izin menambah atau mengubah akun staf.'},
            status=403
        )

    data = _parse_json_or_post(request)
    User = get_user_model()

    user_id = data.get('id')
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    is_active = bool(data.get('is_active', True))
    role_id = data.get('role_id')
    req_all_branches = bool(data.get('all_branches', False))
    raw_branch_ids = data.get('branch_ids') or []
    raw_effective_perms = data.get('effective_permissions') or []

    if not username:
        return JsonResponse({'status': 'error', 'message': 'Username wajib diisi.'}, status=400)

    if isinstance(raw_branch_ids, str):
        raw_branch_ids = [raw_branch_ids]
    try:
        branch_ids = [int(x) for x in raw_branch_ids if str(x).strip()]
    except (TypeError, ValueError):
        return JsonResponse({'status': 'error', 'message': 'Daftar cabang tidak valid.'}, status=400)

    if isinstance(raw_effective_perms, str):
        raw_effective_perms = [raw_effective_perms]
    requested_perms = {p for p in raw_effective_perms if p in ALL_PERMISSION_SET}

    actor_allowed_ids = get_allowed_branch_ids(actor)
    ceiling = get_delegable_permissions(actor)

    target_user = None
    if user_id:
        target_user = get_object_or_404(User, pk=user_id)
        if target_user.is_superuser:
            return JsonResponse(
                {'status': 'error', 'message': 'Akun Owner Utama terkunci dan tidak dapat diubah.'},
                status=403
            )
        if not actor_is_master:
            if target_user.pk == actor.pk:
                return JsonResponse(
                    {'status': 'error', 'message': 'Anda tidak dapat mengubah izin akun Anda sendiri.'},
                    status=403
                )
            t_prof = getattr(target_user, 'access_profile', None)
            if not t_prof or t_prof.all_branches:
                return JsonResponse({'status': 'error', 'message': 'Akses akun ditolak.'}, status=403)
            t_branch_ids = set(t_prof.branches.values_list('id', flat=True))
            if actor_allowed_ids is not None and (not t_branch_ids or not t_branch_ids.issubset(set(actor_allowed_ids))):
                return JsonResponse({'status': 'error', 'message': 'Tidak dapat mengubah staf cabang lain.'}, status=403)
    else:
        if not password:
            return JsonResponse({'status': 'error', 'message': 'Kata sandi wajib diisi untuk pengguna baru.'}, status=400)

    # Check username uniqueness
    dup_qs = User.objects.filter(username__iexact=username)
    if target_user:
        dup_qs = dup_qs.exclude(pk=target_user.pk)
    if dup_qs.exists():
        return JsonResponse({'status': 'error', 'message': f'Username "{username}" sudah dipakai.'}, status=400)

    # Validate branch scope
    if not actor_is_master and actor_allowed_ids is not None:
        if req_all_branches:
            return JsonResponse(
                {'status': 'error', 'message': 'Anda tidak dapat memberikan akses Semua Cabang.'},
                status=403
            )
        if not branch_ids:
            return JsonResponse({'status': 'error', 'message': 'Pilih minimal 1 cabang.'}, status=400)
        if not set(branch_ids).issubset(set(actor_allowed_ids)):
            return JsonResponse(
                {'status': 'error', 'message': 'Tidak dapat menugaskan cabang di luar akses Anda.'},
                status=403
            )
    else:
        if not req_all_branches and not branch_ids:
            return JsonResponse({'status': 'error', 'message': 'Pilih minimal 1 cabang atau centang Semua Cabang.'}, status=400)

    # Validate permission ceiling for delegated non-master actors
    if not actor_is_master:
        disallowed_perms = requested_perms - ceiling
        if disallowed_perms:
            return JsonResponse(
                {'status': 'error', 'message': 'Izin yang dipilih melebihi plafon izin akun Anda.'},
                status=403
            )

    # Resolve role
    role = None
    if role_id:
        role = StaffRole.objects.filter(pk=role_id).first()
        if not role:
            return JsonResponse({'status': 'error', 'message': 'Role tidak ditemukan.'}, status=400)
        if not actor_is_master and (set(role.permissions or []) & NON_DELEGABLE_PERMISSIONS):
            return JsonResponse(
                {'status': 'error', 'message': 'Role tersebut tidak boleh diberikan oleh akun delegasi.'},
                status=403
            )

    role_perms = set(role.permissions or []) & ALL_PERMISSION_SET if role else set()
    extra_permissions = sorted(requested_perms - role_perms)
    revoked_permissions = sorted(role_perms - requested_perms)

    selected_branches = (
        Branch.objects.none()
        if req_all_branches
        else Branch.objects.filter(id__in=branch_ids, is_active=True)
    )

    with transaction.atomic():
        if target_user is None:
            target_user = User.objects.create_user(
                username=username,
                password=password,
                is_staff=True,
                is_superuser=False,
                is_active=is_active,
            )
            action_msg = f'Pengguna "{username}" berhasil ditambahkan.'
        else:
            target_user.username = username
            target_user.is_active = is_active
            target_user.is_staff = True
            target_user.is_superuser = False
            if password:
                target_user.set_password(password)
            target_user.save()
            action_msg = f'Pengguna "{username}" berhasil diperbarui.'

        profile, p_created = StaffAccessProfile.objects.get_or_create(
            user=target_user,
            defaults={
                'role': role,
                'all_branches': req_all_branches,
                'extra_permissions': extra_permissions,
                'revoked_permissions': revoked_permissions,
                'created_by': actor,
            },
        )
        if not p_created:
            profile.role = role
            profile.all_branches = req_all_branches
            profile.extra_permissions = extra_permissions
            profile.revoked_permissions = revoked_permissions
            profile.save()

        if req_all_branches:
            profile.branches.clear()
        else:
            profile.branches.set(selected_branches)

        sync_django_permissions_for_user(target_user)
        clear_access_cache(actor)

    return JsonResponse({
        'status': 'success',
        'message': action_msg,
        'payload': _build_access_payload(actor),
    })


@require_POST
def api_delete_user(request, user_id):
    denied = _require_staff_access_json(request)
    if denied:
        return denied

    actor = request.user
    actor_is_master = is_master_admin(actor)
    if not (actor_is_master or user_has_feature(actor, 'manage_branch_staff')):
        return JsonResponse(
            {'status': 'error', 'message': 'Anda tidak memiliki izin menghapus akun staf.'},
            status=403
        )

    User = get_user_model()
    target_user = get_object_or_404(User, pk=user_id)

    if target_user.is_superuser:
        return JsonResponse({'status': 'error', 'message': 'Akun Owner Utama tidak dapat dihapus.'}, status=403)
    if target_user.pk == actor.pk:
        return JsonResponse({'status': 'error', 'message': 'Anda tidak dapat menghapus akun Anda sendiri.'}, status=403)

    if not actor_is_master:
        actor_allowed_ids = get_allowed_branch_ids(actor) or []
        t_prof = getattr(target_user, 'access_profile', None)
        if not t_prof or t_prof.all_branches:
            return JsonResponse({'status': 'error', 'message': 'Akses akun ditolak.'}, status=403)
        t_branch_ids = set(t_prof.branches.values_list('id', flat=True))
        if not t_branch_ids or not t_branch_ids.issubset(set(actor_allowed_ids)):
            return JsonResponse({'status': 'error', 'message': 'Tidak dapat menghapus staf cabang lain.'}, status=403)

    deleted_name = target_user.username
    target_user.delete()

    return JsonResponse({
        'status': 'success',
        'message': f'Pengguna "{deleted_name}" berhasil dihapus.',
        'payload': _build_access_payload(actor),
    })


@require_POST
def api_save_role(request):
    denied = _require_staff_access_json(request)
    if denied:
        return denied

    if not _can_manage_roles(request.user):
        return JsonResponse(
            {'status': 'error', 'message': 'Hanya Owner Utama / pemegang izin Kelola Role yang dapat mengubah Role.'},
            status=403
        )

    data = _parse_json_or_post(request)
    role_id = data.get('id')
    name = (data.get('name') or '').strip()
    description = (data.get('description') or '').strip()
    raw_perms = data.get('permissions') or []

    if not name:
        return JsonResponse({'status': 'error', 'message': 'Nama Role wajib diisi.'}, status=400)

    if isinstance(raw_perms, str):
        raw_perms = [raw_perms]
    clean_perms = sorted({p for p in raw_perms if p in ALL_PERMISSION_SET})

    dup_qs = StaffRole.objects.filter(name__iexact=name)
    if role_id:
        dup_qs = dup_qs.exclude(pk=role_id)
    if dup_qs.exists():
        return JsonResponse({'status': 'error', 'message': f'Role "{name}" sudah ada.'}, status=400)

    with transaction.atomic():
        if role_id:
            role = get_object_or_404(StaffRole, pk=role_id)
            role.name = name
            role.description = description
            role.permissions = clean_perms
            role.save()
            sync_django_permissions_for_role(role)
            affected = role.profiles.count()
            msg = f'Role "{name}" diperbarui ({affected} akun langsung menyesuaikan).'
        else:
            base_slug = slugify(name) or 'role'
            slug = base_slug
            counter = 2
            while StaffRole.objects.filter(slug=slug).exists():
                slug = f'{base_slug}-{counter}'
                counter += 1
            StaffRole.objects.create(
                name=name,
                slug=slug,
                description=description,
                permissions=clean_perms,
                is_system=False,
            )
            msg = f'Role "{name}" berhasil dibuat.'

    return JsonResponse({
        'status': 'success',
        'message': msg,
        'payload': _build_access_payload(request.user),
    })


@require_POST
def api_delete_role(request, role_id):
    denied = _require_staff_access_json(request)
    if denied:
        return denied

    if not _can_manage_roles(request.user):
        return JsonResponse(
            {'status': 'error', 'message': 'Hanya Owner Utama / pemegang izin Kelola Role yang dapat menghapus Role.'},
            status=403
        )

    role = get_object_or_404(StaffRole, pk=role_id)
    in_use = role.profiles.count()
    if in_use > 0:
        return JsonResponse(
            {'status': 'error', 'message': f'Role "{role.name}" masih dipakai oleh {in_use} pengguna. Pindahkan dulu sebelum menghapus.'},
            status=400
        )

    name = role.name
    role.delete()

    return JsonResponse({
        'status': 'success',
        'message': f'Role "{name}" berhasil dihapus.',
        'payload': _build_access_payload(request.user),
    })
