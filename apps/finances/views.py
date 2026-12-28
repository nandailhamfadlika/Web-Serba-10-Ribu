import calendar
import csv
import json
from datetime import date, timedelta
from django.shortcuts import render, redirect
from django.http import HttpResponse, JsonResponse
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Sum, F, Value
from django.db.models.functions import Greatest
from django.utils import timezone
from django.views.decorators.http import require_GET
from apps.branches.models import Branch
from apps.core.access import (
    get_allowed_branches,
    get_branch_partners_queryset,
    resolve_branch_for_user,
    user_has_feature,
)
from apps.partners.models import Partner
from apps.inventory.models import DailyStock
from .models import DailyCashflow


def _require_staff_json(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Silakan masuk sebagai staf.'},
            status=403
        )
    return None


@staff_member_required(login_url='admin:login')
def monthly_matrix_view(request):
    """
    Laporan 1: Matriks Summary Bulanan Mitra UMKM (1 s.d. 31 hari).
    """
    if not user_has_feature(request.user, 'monthly_matrix'):
        messages.error(request, "Anda tidak memiliki izin membuka Matriks Penjualan Bulanan.")
        return redirect('admin:index')

    branches, selected_branch, is_branch_locked = resolve_branch_for_user(
        request,
        request.GET.get('branch'),
    )
    if not selected_branch:
        messages.error(request, "Akun Anda belum ditugaskan ke cabang aktif mana pun.")
        return redirect('admin:index')

    today = timezone.localdate()
    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
        if not (1 <= month <= 12):
            month = today.month
    except ValueError:
        year = today.year
        month = today.month

    _, num_days = calendar.monthrange(year, month)
    days_range = list(range(1, num_days + 1))

    # Agregasi langsung di level database per partner & tanggal
    month_agg = (
        DailyStock.objects
        .filter(branch=selected_branch, date__year=year, date__month=month)
        .annotate(sold_row=Greatest(F('stock_in') - F('stock_left'), Value(0)))
        .values('partner_id', 'date__day')
        .annotate(day_sold=Sum('sold_row'))
    )

    sales_map = {}
    for item in month_agg:
        pid = item['partner_id']
        day = item['date__day']
        sales_map.setdefault(pid, {})[day] = item['day_sold'] or 0

    partners = list(get_branch_partners_queryset(selected_branch))
    rows = []
    grand_totals_by_day = {d: 0 for d in days_range}
    grand_total_pcs = 0

    for p in partners:
        p_sales = sales_map.get(p.id, {})
        day_values = []
        total_p_pcs = 0

        for d in days_range:
            sold = p_sales.get(d, 0)
            day_values.append(sold)
            total_p_pcs += sold
            grand_totals_by_day[d] += sold

        grand_total_pcs += total_p_pcs
        payout = total_p_pcs * 9000
        margin = total_p_pcs * 1000

        rows.append({
            'partner': p,
            'day_values': day_values,
            'total_pcs': total_p_pcs,
            'payout': payout,
            'margin': margin,
        })

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="Matriks_{selected_branch.slug}_{year}_{month:02d}.csv"'
        writer = csv.writer(response)

        header = ['Nama Mitra', 'Rekening Bank', 'No Rekening'] + [f"Tgl {d}" for d in days_range] + ['Total Pcs', 'Bagi Hasil (Rp9k)', 'Margin (Rp1k)']
        writer.writerow(header)

        for r in rows:
            p = r['partner']
            writer.writerow([
                p.name, p.bank_name, p.bank_account_number,
                *r['day_values'],
                r['total_pcs'], r['payout'], r['margin']
            ])

        writer.writerow([
            'TOTAL KESELURUHAN', '', '',
            *[grand_totals_by_day[d] for d in days_range],
            grand_total_pcs, grand_total_pcs * 9000, grand_total_pcs * 1000
        ])
        return response

    chart_categories = [f"Tgl {d}" for d in days_range]
    chart_series_pcs = [grand_totals_by_day[d] for d in days_range]
    chart_series_omzet = [grand_totals_by_day[d] * 10000 for d in days_range]

    best_day = None
    best_pcs = 0
    if grand_total_pcs > 0:
        best_day = max(days_range, key=lambda d: grand_totals_by_day[d])
        best_pcs = grand_totals_by_day[best_day]

    context = {
        'branches': branches,
        'selected_branch': selected_branch,
        'is_branch_locked': is_branch_locked,
        'year': year,
        'month': month,
        'month_name': calendar.month_name[month],
        'days_range': days_range,
        'rows': rows,
        'grand_totals_by_day': [grand_totals_by_day[d] for d in days_range],
        'grand_total_pcs': grand_total_pcs,
        'grand_payout': grand_total_pcs * 9000,
        'grand_margin': grand_total_pcs * 1000,
        'months_list': [(i, calendar.month_name[i]) for i in range(1, 13)],
        'years_list': [today.year - 1, today.year, today.year + 1],
        'chart_categories_json': json.dumps(chart_categories),
        'chart_series_pcs_json': json.dumps(chart_series_pcs),
        'chart_series_omzet_json': json.dumps(chart_series_omzet),
        'best_day': best_day,
        'best_pcs': best_pcs,
    }
    return render(request, 'reports/monthly_matrix.html', context)


@staff_member_required(login_url='admin:login')
def cashier_closure_view(request):
    """
    Laporan 2: Daily Cashier Closure (Resume Kas Kasir Harian) dengan bulk_update atomik.
    """
    if not user_has_feature(request.user, 'cashier_closure'):
        messages.error(request, "Anda tidak memiliki izin membuka Tutup Kasir & Rekonsiliasi.")
        return redirect('admin:index')

    branches, selected_branch, is_branch_locked = resolve_branch_for_user(
        request,
        request.GET.get('branch'),
    )
    if not selected_branch:
        messages.error(request, "Akun Anda belum ditugaskan ke cabang aktif mana pun.")
        return redirect('admin:index')

    today = timezone.localdate()
    date_str = request.GET.get('date')
    if date_str:
        try:
            target_date = date.fromisoformat(date_str)
        except ValueError:
            target_date = today
    else:
        target_date = today

    cashflow, _ = DailyCashflow.objects.get_or_create(
        branch=selected_branch,
        date=target_date,
    )

    today_stocks = list(
        DailyStock.objects
        .filter(branch=selected_branch, date=target_date)
        .select_related('partner', 'product')
        .order_by('partner__name', 'product__name')
    )
    total_sold_pcs = sum(s.stock_sold for s in today_stocks)
    theoretical_revenue = total_sold_pcs * 10000

    if request.method == 'POST':
        try:
            now_ts = timezone.now()
            stocks_to_update = []

            for stock in today_stocks:
                sisa_key = f"stock_left_{stock.id}"
                if sisa_key in request.POST:
                    try:
                        sisa_val = int(request.POST.get(sisa_key) or 0)
                        clamped = max(0, min(stock.stock_in, sisa_val))
                        new_pay_status = stock.payment_status or 'pending'
                        if stock.stock_left != clamped or stock.payment_status != new_pay_status:
                            stock.stock_left = clamped
                            stock.payment_status = new_pay_status
                            stock.updated_at = now_ts
                            stocks_to_update.append(stock)
                    except (ValueError, TypeError):
                        pass

            total_sold_pcs = sum(s.stock_sold for s in today_stocks)
            theoretical_revenue = total_sold_pcs * 10000

            cashflow.cash_uang_besar = int(request.POST.get('cash_uang_besar') or 0)
            cashflow.cash_uang_receh = int(request.POST.get('cash_uang_receh') or 0)
            cashflow.cash_setor = int(request.POST.get('cash_setor') or 0)
            cashflow.gopay_merchant = int(request.POST.get('gopay_merchant') or 0)
            cashflow.cash_terpakai_gaji = int(request.POST.get('cash_terpakai_gaji') or 0)
            cashflow.cash_terpakai_makan = int(request.POST.get('cash_terpakai_makan') or 0)
            cashflow.cash_terpakai_operasional = int(request.POST.get('cash_terpakai_operasional') or 0)
            cashflow.notes = request.POST.get('notes', '').strip()

            total_realized = (
                cashflow.cash_setor
                + cashflow.gopay_merchant
                + cashflow.total_operational_expenses
            )
            cashflow.selisih = total_realized - theoretical_revenue

            with transaction.atomic():
                if stocks_to_update:
                    DailyStock.objects.bulk_update(
                        stocks_to_update,
                        ['stock_left', 'payment_status', 'updated_at']
                    )
                cashflow.save()

            messages.success(
                request,
                f"Tutup kasir & rekonsiliasi {selected_branch.name} tanggal {target_date.strftime('%d %B %Y')} berhasil disimpan."
            )
            return redirect(f"{request.path}?branch={selected_branch.slug}&date={target_date.isoformat()}")
        except ValueError:
            messages.error(request, "Format angka kas tidak valid.")

    total_partner_payout = sum(s.partner_payout for s in today_stocks)
    total_platform_margin = sum(s.platform_margin for s in today_stocks)
    total_stock_in = sum(s.stock_in for s in today_stocks)
    total_stock_left = sum(s.stock_left for s in today_stocks)

    context = {
        'branches': branches,
        'selected_branch': selected_branch,
        'is_branch_locked': is_branch_locked,
        'target_date': target_date,
        'today': today,
        'cashflow': cashflow,
        'today_stocks': today_stocks,
        'total_sold_pcs': total_sold_pcs,
        'total_stock_in': total_stock_in,
        'total_stock_left': total_stock_left,
        'theoretical_revenue': theoretical_revenue,
        'total_partner_payout': total_partner_payout,
        'total_platform_margin': total_platform_margin,
    }
    return render(request, 'reports/cashier_closure.html', context)


@staff_member_required(login_url='admin:login')
def branch_comparison_view(request):
    """
    Laporan 3: Head-to-Head Branch Comparison (Dinamis lintas cabang yang diizinkan).
    """
    if not user_has_feature(request.user, 'branch_comparison'):
        messages.error(request, "Anda tidak memiliki izin membuka Komparasi Cabang.")
        return redirect('admin:index')

    allowed_branches = list(get_allowed_branches(request.user))
    return render(request, 'reports/branch_comparison.html', {
        'allowed_branches': allowed_branches,
    })


@require_GET
def branch_comparison_api(request):
    """
    Endpoint JSON terproteksi staf untuk data grafik komparasi dinamis lintas cabang
    yang diizinkan untuk akun saat ini.
    """
    denied = _require_staff_json(request)
    if denied:
        return denied

    if not user_has_feature(request.user, 'branch_comparison'):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Anda tidak memiliki izin Komparasi Cabang.'},
            status=403
        )

    range_param = request.GET.get('range', '1W').upper()
    today = timezone.localdate()

    days_lookup = {'1W': 7, '2W': 14, '3W': 21, '1M': 30, '1Y': 365}
    days = days_lookup.get(range_param, 7)
    start_date = today - timedelta(days=days - 1)

    date_list = [start_date + timedelta(days=i) for i in range(days)]
    date_labels = [d.strftime('%d/%m') for d in date_list]

    allowed_branches = list(get_allowed_branches(request.user))
    branch_ids = [b.id for b in allowed_branches]

    omzet_map = {b.id: {d: 0 for d in date_list} for b in allowed_branches}
    pcs_map = {b.id: {d: 0 for d in date_list} for b in allowed_branches}

    if branch_ids:
        aggregated = (
            DailyStock.objects
            .filter(date__gte=start_date, date__lte=today, branch_id__in=branch_ids)
            .annotate(sold_row=Greatest(F('stock_in') - F('stock_left'), Value(0)))
            .values('date', 'branch_id')
            .annotate(total_sold=Sum('sold_row'))
        )
        for row in aggregated:
            d = row['date']
            bid = row['branch_id']
            if bid not in pcs_map or d not in pcs_map[bid]:
                continue
            sold = row['total_sold'] or 0
            pcs_map[bid][d] = sold
            omzet_map[bid][d] = sold * 10000

    series_omzet = []
    series_pcs = []
    branches_summary = []
    legacy_summary = {}

    for b in allowed_branches:
        short_name = b.name.replace('Serba 10 Ribu ', '').strip() or b.slug.title()
        b_omzet = sum(omzet_map[b.id].values())
        b_pcs = sum(pcs_map[b.id].values())
        series_omzet.append({
            'name': f'{short_name} (Rp)',
            'data': [omzet_map[b.id][d] for d in date_list],
        })
        series_pcs.append({
            'name': f'{short_name} (Pcs)',
            'data': [pcs_map[b.id][d] for d in date_list],
        })
        branches_summary.append({
            'id': b.id,
            'slug': b.slug,
            'name': b.name,
            'short_name': short_name,
            'ownership_type': b.ownership_type,
            'ownership_label': b.get_ownership_type_display(),
            'total_omzet': b_omzet,
            'total_pcs': b_pcs,
        })
        legacy_summary[b.slug] = {
            'total_omzet': b_omzet,
            'total_pcs': b_pcs,
        }

    winner_entry = max(branches_summary, key=lambda x: x['total_omzet'], default=None)
    winner_name = winner_entry['short_name'] if winner_entry else '-'

    legacy_summary['winner'] = winner_name

    return JsonResponse({
        'status': 'success',
        'range': range_param,
        'date_labels': date_labels,
        'series_omzet': series_omzet,
        'series_pcs': series_pcs,
        'branches_summary': branches_summary,
        'summary': legacy_summary,
    })
