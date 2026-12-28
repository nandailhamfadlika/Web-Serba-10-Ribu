from datetime import date, timedelta
from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.utils import timezone
from apps.branches.models import Branch
from apps.core.access import (
    get_allowed_branches,
    get_branch_partners_queryset,
    resolve_branch_for_user,
    user_has_feature,
)
from .models import Partner, DailyAttendance
from .forms import QuickPartnerForm


def _require_staff_json(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Silakan masuk sebagai staf.'},
            status=403
        )
    return None


@staff_member_required(login_url='admin:login')
def attendance_h1_view(request):
    """
    Modul Operator-Assisted Absensi H-1.
    Admin/operator menginput kesiapan antar mitra untuk jadwal besok pagi
    berdasarkan konfirmasi WhatsApp mitra.
    """
    if not user_has_feature(request.user, 'attendance_h1'):
        messages.error(request, 'Anda tidak memiliki izin membuka menu Absensi H-1.')
        return redirect('admin:index')

    branches, selected_branch, is_branch_locked = resolve_branch_for_user(
        request,
        request.GET.get('branch'),
    )
    if not selected_branch:
        messages.error(request, 'Akun Anda belum ditugaskan ke cabang aktif mana pun.')
        return redirect('admin:index')

    today = timezone.localdate()

    target_date_str = request.GET.get('date')
    if target_date_str:
        try:
            target_date = date.fromisoformat(target_date_str)
        except ValueError:
            target_date = today + timedelta(days=1)
    else:
        target_date = today + timedelta(days=1)

    if request.method == 'POST':
        raw_partner_ids = request.POST.getlist('partner_id')
        valid_pids = []
        for pid in raw_partner_ids:
            try:
                valid_pids.append(int(pid))
            except (TypeError, ValueError):
                continue

        partners_by_id = get_branch_partners_queryset(selected_branch).filter(id__in=valid_pids).in_bulk()
        existing_map = {
            att.partner_id: att
            for att in DailyAttendance.objects.filter(
                branch=selected_branch,
                date=target_date,
                partner_id__in=partners_by_id.keys()
            )
        }

        to_create = []
        to_update = []

        for pid, partner in partners_by_id.items():
            status = request.POST.get(f'status_{pid}')
            notes = request.POST.get(f'notes_{pid}', '').strip()

            resolved_status = None
            if status in ('hadir', 'libur'):
                resolved_status = status
            elif notes:
                resolved_status = 'hadir'

            if not resolved_status:
                continue

            existing = existing_map.get(pid)
            if existing:
                if existing.status != resolved_status or existing.notes != notes:
                    existing.status = resolved_status
                    existing.notes = notes
                    to_update.append(existing)
            else:
                to_create.append(
                    DailyAttendance(
                        date=target_date,
                        partner=partner,
                        branch=selected_branch,
                        status=resolved_status,
                        notes=notes,
                    )
                )

        with transaction.atomic():
            if to_create:
                DailyAttendance.objects.bulk_create(to_create)
            if to_update:
                DailyAttendance.objects.bulk_update(to_update, ['status', 'notes'])

        processed_count = len(to_create) + len(to_update)
        messages.success(
            request,
            f"Rekap absensi ({processed_count} perubahan tersimpan) untuk jadwal {target_date.strftime('%d %B %Y')} berhasil diperbarui."
        )
        return redirect(f"{request.path}?branch={selected_branch.slug}&date={target_date.isoformat()}")

    partners = list(get_branch_partners_queryset(selected_branch))

    attendances_map = {
        att.partner_id: att
        for att in DailyAttendance.objects.filter(branch=selected_branch, date=target_date)
    }

    partner_attendances = []
    hadir_count = 0
    libur_count = 0
    belum_absen_count = 0

    for p in partners:
        att = attendances_map.get(p.id)
        if att:
            current_status = att.status
            current_time = att.estimated_arrival_time
            current_notes = att.notes
            if current_status == 'hadir':
                hadir_count += 1
            else:
                libur_count += 1
        else:
            current_status = 'belum'
            current_time = '05:30:00'
            current_notes = ''
            belum_absen_count += 1

        partner_attendances.append({
            'partner': p,
            'status': current_status,
            'time': current_time,
            'notes': current_notes,
            'attendance_id': att.id if att else None,
        })

    context = {
        'branches': branches,
        'selected_branch': selected_branch,
        'is_branch_locked': is_branch_locked,
        'target_date': target_date,
        'today': today,
        'tomorrow': today + timedelta(days=1),
        'partner_attendances': partner_attendances,
        'hadir_count': hadir_count,
        'libur_count': libur_count,
        'belum_absen_count': belum_absen_count,
        'total_partners': len(partners),
    }
    return render(request, 'partners/attendance.html', context)


@require_POST
def api_toggle_attendance(request):
    """
    Endpoint AJAX terproteksi staf untuk toggle status absensi instan tanpa refresh.
    """
    denied = _require_staff_json(request)
    if denied:
        return denied

    if not user_has_feature(request.user, 'attendance_h1'):
        return JsonResponse({'status': 'error', 'message': 'Anda tidak memiliki izin Absensi H-1.'}, status=403)

    partner_id = request.POST.get('partner_id')
    branch_id = request.POST.get('branch_id')
    date_str = request.POST.get('date')
    status = request.POST.get('status')
    notes = request.POST.get('notes', '')

    if not partner_id or not branch_id or not date_str:
        return JsonResponse({'status': 'error', 'message': 'Data tidak lengkap.'}, status=400)

    try:
        att_date = date.fromisoformat(date_str)
        partner = Partner.objects.get(id=partner_id)
        branch = Branch.objects.get(id=branch_id)
    except (ValueError, Partner.DoesNotExist, Branch.DoesNotExist):
        return JsonResponse({'status': 'error', 'message': 'Mitra, cabang, atau tanggal tidak valid.'}, status=400)

    if not get_allowed_branches(request.user).filter(id=branch.id).exists():
        return JsonResponse({'status': 'error', 'message': 'Akses cabang ditolak.'}, status=403)

    if status in ('belum', 'reset'):
        DailyAttendance.objects.filter(date=att_date, partner=partner, branch=branch).delete()
        new_status = 'belum'
        msg = f"Absensi {partner.name} direset ke Belum Konfirmasi"
    elif status in ('hadir', 'libur'):
        att, _ = DailyAttendance.objects.update_or_create(
            date=att_date,
            partner=partner,
            branch=branch,
            defaults={
                'status': status,
                'notes': notes,
            }
        )
        new_status = att.status
        msg = f"Absensi {partner.name} diset ke {status.upper()}"
    else:
        att = DailyAttendance.objects.filter(date=att_date, partner=partner, branch=branch).first()
        if att:
            att.notes = notes
            att.save(update_fields=['notes'])
            new_status = att.status
        else:
            new_status = 'belum'
        msg = f"Catatan {partner.name} tersimpan"

    total_partners = get_branch_partners_queryset(branch).count()
    hadir_count = DailyAttendance.objects.filter(branch=branch, date=att_date, status='hadir').count()
    libur_count = DailyAttendance.objects.filter(branch=branch, date=att_date, status='libur').count()
    belum_absen_count = max(0, total_partners - (hadir_count + libur_count))

    return JsonResponse({
        'status': 'success',
        'message': msg,
        'partner_id': partner.id,
        'new_status': new_status,
        'counts': {
            'total': total_partners,
            'hadir': hadir_count,
            'libur': libur_count,
            'belum': belum_absen_count,
        }
    })


@require_POST
def api_create_partner_quick(request):
    """
    Endpoint AJAX terproteksi staf untuk mendaftarkan mitra baru dari modal kasir POS.
    """
    denied = _require_staff_json(request)
    if denied:
        return denied

    if not (user_has_feature(request.user, 'pos_intake') or user_has_feature(request.user, 'manage_partners')):
        return JsonResponse({'status': 'error', 'message': 'Akses ditolak.'}, status=403)

    requested_slug = (request.POST.get('branch') or '').strip()
    _, selected_branch, _ = resolve_branch_for_user(request, requested_slug)

    form = QuickPartnerForm(request.POST)
    if form.is_valid():
        partner = form.save()
        if selected_branch:
            partner.branches.add(selected_branch)
        return JsonResponse({
            'status': 'success',
            'message': f"Mitra [{partner.name}] berhasil didaftarkan.",
            'partner': {
                'id': partner.id,
                'name': partner.name,
                'phone': partner.phone_number,
                'bank': partner.bank_name,
            }
        })
    errors = {field: errs[0] for field, errs in form.errors.items()}
    return JsonResponse({
        'status': 'error',
        'errors': errors
    }, status=400)
