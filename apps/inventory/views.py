import hmac
import os
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.db.models import Sum, Count
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from .models import DailyStock
from .forms import DailyStockIntakeForm
from .services import purge_h7_proof_batch
from apps.core.access import (
    get_allowed_branches,
    get_branch_partners_queryset,
    is_branch_restricted,
    resolve_branch_for_user,
    user_has_feature,
)
from apps.partners.forms import QuickPartnerForm
from apps.partners.models import DailyAttendance, Partner
from apps.products.models import Product


def _require_staff_json(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Silakan masuk sebagai staf.'},
            status=403
        )
    return None


def _is_ajax_request(request) -> bool:
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def _build_pos_payload(selected_branch, today, is_branch_locked):
    """
    Serializes the complete POS Pagi grid dataset, partner filter list, H-1 status,
    today's intake history values, and live KPIs for the selected branch.
    """
    if not selected_branch:
        return {
            'branch': {'id': None, 'name': '', 'slug': ''},
            'is_branch_locked': is_branch_locked,
            'items': [],
            'partners': [],
            'kpis': {
                'total_porsi': 0,
                'total_mitra': 0,
                'total_nominal_rp': 0,
            },
        }

    h1_partner_ids = set(
        DailyAttendance.objects.filter(
            branch=selected_branch,
            date=today,
            status='hadir',
        ).values_list('partner_id', flat=True)
    )

    stocks_by_product = {
        ds.product_id: ds
        for ds in DailyStock.objects.filter(
            branch=selected_branch,
            date=today,
        ).select_related('partner', 'product')
    }

    products = list(
        Product.objects.filter(
            branch=selected_branch,
            is_active=True,
        ).select_related('partner').order_by('name')
    )

    menu_counts_by_partner = {}
    items = []
    for p in products:
        menu_counts_by_partner[p.partner_id] = menu_counts_by_partner.get(p.partner_id, 0) + 1
        ds = stocks_by_product.get(p.id)
        items.append({
            'id': p.id,
            'name': p.name,
            'category': p.category,
            'category_label': p.get_category_display(),
            'partner_id': p.partner_id,
            'partner_name': p.partner.name,
            'photo_url': p.photo.url if p.photo else '',
            'h1_scheduled': p.partner_id in h1_partner_ids,
            'stock_in': ds.stock_in if ds else 0,
            'stock_left': ds.stock_left if ds else 0,
            'proof_photo_url': ds.proof_photo.url if (ds and ds.proof_photo) else '',
            'updated_at': timezone.localtime(ds.updated_at).strftime('%H:%M') if ds else '',
            'updated_ts': ds.updated_at.isoformat() if ds else '',
        })

    partners_qs = get_branch_partners_queryset(selected_branch)
    partners = [
        {
            'id': pr.id,
            'name': pr.name,
            'h1_scheduled': pr.id in h1_partner_ids,
            'menu_count': menu_counts_by_partner.get(pr.id, 0),
        }
        for pr in partners_qs
    ]

    dropped_stocks = list(stocks_by_product.values())
    total_porsi = sum(ds.stock_in for ds in dropped_stocks)
    total_mitra = len({ds.partner_id for ds in dropped_stocks if ds.stock_in > 0})
    total_nominal_rp = total_porsi * 10000

    return {
        'branch': {
            'id': selected_branch.id,
            'name': selected_branch.name,
            'slug': selected_branch.slug,
        },
        'is_branch_locked': is_branch_locked,
        'items': items,
        'partners': partners,
        'kpis': {
            'total_porsi': total_porsi,
            'total_mitra': total_mitra,
            'total_nominal_rp': total_nominal_rp,
        },
    }


@staff_member_required(login_url='admin:login')
def pos_intake_view(request):
    """
    Halaman Utama Fast In-Take POS Kasir Pagi (Subuh - 08:00 WIB) — Grid Revamp.
    Mendukung filter & search samping, input cepat via slide-over drawer (AJAX/POST),
    upload bukti foto fisik H+7, serta modal tambah mitra & menu baru on-the-fly.
    """
    if not user_has_feature(request.user, 'pos_intake'):
        if _is_ajax_request(request):
            return JsonResponse({'status': 'error', 'message': 'Anda tidak memiliki izin akses POS Pagi.'}, status=403)
        messages.error(request, 'Anda tidak memiliki izin membuka menu Kasir POS Pagi.')
        return redirect('admin:index')

    branches, selected_branch, is_branch_locked = resolve_branch_for_user(
        request,
        request.GET.get('branch'),
    )
    if not selected_branch:
        if _is_ajax_request(request):
            return JsonResponse({'status': 'error', 'message': 'Akun Anda belum ditugaskan ke cabang aktif.'}, status=403)
        messages.error(request, 'Akun Anda belum ditugaskan ke cabang aktif mana pun.')
        return redirect('admin:index')
    today = timezone.localdate()

    if request.method == 'POST':
        post_data = request.POST.copy()
        # Allow drawer/caller to omit partner when product is already provided
        if not post_data.get('partner') and post_data.get('product'):
            prod_obj = Product.objects.filter(
                pk=post_data.get('product'),
                branch=selected_branch,
            ).first()
            if prod_obj:
                post_data['partner'] = str(prod_obj.partner_id)

        form = DailyStockIntakeForm(post_data, request.FILES, branch=selected_branch)
        if form.is_valid():
            partner = form.cleaned_data['partner']
            product = form.cleaned_data['product']
            stock_in = form.cleaned_data['stock_in']
            proof_photo = form.cleaned_data.get('proof_photo')
            new_prod_name = form.cleaned_data.get('new_product_name')
            new_prod_cat = form.cleaned_data.get('new_product_category')

            if not product and new_prod_name:
                product, _ = Product.objects.get_or_create(
                    name=new_prod_name.strip(),
                    partner=partner,
                    branch=selected_branch,
                    defaults={
                        'category': new_prod_cat or 'snack',
                        'price_customer': 10000,
                        'price_partner': 9000,
                        'is_active': True,
                    }
                )
            elif not product:
                err_msg = "Harap pilih menu yang ada atau isi nama menu baru."
                if _is_ajax_request(request):
                    return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
                messages.error(request, err_msg)
                return redirect(f"{request.path}?branch={selected_branch.slug}")

            daily_stock, created = DailyStock.objects.get_or_create(
                date=today,
                branch=selected_branch,
                product=product,
                defaults={
                    'partner': partner,
                    'stock_in': stock_in,
                    'stock_left': stock_in,
                    'proof_photo': proof_photo,
                }
            )

            if not created:
                daily_stock.partner = partner
                daily_stock.stock_in += stock_in
                daily_stock.stock_left += stock_in
                if proof_photo:
                    daily_stock.proof_photo = proof_photo
                daily_stock.save()
                msg = (
                    f"Berhasil menambahkan {stock_in} pcs ke menu [{product.name}] "
                    f"({partner.name}). Total masuk: {daily_stock.stock_in} pcs."
                )
            else:
                msg = (
                    f"In-Take tersimpan: {stock_in} pcs [{product.name}] "
                    f"({partner.name}) berhasil dicatat."
                )

            if _is_ajax_request(request):
                return JsonResponse({
                    'status': 'success',
                    'message': msg,
                    'product_id': product.id,
                    'payload': _build_pos_payload(selected_branch, today, is_branch_locked),
                })

            messages.success(request, msg)
            return redirect(f"{request.path}?branch={selected_branch.slug}")
        else:
            err_list = []
            for errs in form.errors.values():
                err_list.extend(errs)
            detail = " ".join(str(e) for e in err_list) if err_list else "Silakan periksa kembali isian form."
            err_msg = f"Gagal menyimpan data in-take. {detail}"
            if _is_ajax_request(request):
                return JsonResponse({'status': 'error', 'message': err_msg}, status=400)
            messages.error(request, err_msg)
    else:
        form = DailyStockIntakeForm(branch=selected_branch)

    quick_partner_form = QuickPartnerForm()
    pos_data = _build_pos_payload(selected_branch, today, is_branch_locked)

    today_intakes = (
        DailyStock.objects
        .filter(branch=selected_branch, date=today)
        .select_related('partner', 'product')
        .order_by('-updated_at')
    )

    summary_stats = today_intakes.aggregate(
        total_porsi=Sum('stock_in'),
        total_mitra=Count('partner', distinct=True)
    )
    total_porsi = summary_stats['total_porsi'] or 0
    total_mitra = summary_stats['total_mitra'] or 0
    total_nominal_rp = total_porsi * 10000

    context = {
        'branches': branches,
        'selected_branch': selected_branch,
        'is_branch_locked': is_branch_locked,
        'form': form,
        'quick_partner_form': quick_partner_form,
        'category_choices': Product.CATEGORY_CHOICES,
        'pos_data': pos_data,
        'today_intakes': today_intakes,
        'total_porsi': total_porsi,
        'total_mitra': total_mitra,
        'total_nominal_rp': total_nominal_rp,
        'today': today,
    }
    return render(request, 'pos/intake.html', context)


@require_GET
def api_partner_products(request, partner_id):
    """
    API JSON terproteksi staf untuk mengambil daftar menu produk mitra tertentu.
    """
    denied = _require_staff_json(request)
    if denied:
        return denied

    requested_slug = request.GET.get('branch')
    products_qs = Product.objects.filter(partner_id=partner_id, is_active=True)

    if is_branch_restricted(request.user):
        allowed = get_allowed_branches(request.user)
        if requested_slug:
            products_qs = products_qs.filter(branch__in=allowed.filter(slug=requested_slug))
        else:
            products_qs = products_qs.filter(branch__in=allowed)
    elif requested_slug:
        products_qs = products_qs.filter(branch__slug=requested_slug)

    products_data = [
        {
            'id': p.id,
            'name': p.name,
            'category_code': p.category,
            'category': p.get_category_display(),
        }
        for p in products_qs
    ]
    return JsonResponse({'status': 'success', 'products': products_data})


@require_POST
def api_quick_create_product(request):
    """
    API AJAX terproteksi staf untuk menambah menu baru on-the-fly dari POS Pagi Grid.
    Opsional langsung mencatat stok masuk awal (initial_stock_in > 0).
    """
    denied = _require_staff_json(request)
    if denied:
        return denied

    if not user_has_feature(request.user, 'pos_intake'):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Anda tidak memiliki izin POS Pagi.'},
            status=403
        )

    requested_slug = (request.POST.get('branch') or '').strip()
    allowed_branches = get_allowed_branches(request.user)
    if requested_slug and not allowed_branches.filter(slug=requested_slug).exists():
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Tidak dapat menambah menu ke cabang lain.'},
            status=403
        )

    _, selected_branch, is_branch_locked = resolve_branch_for_user(request, requested_slug)
    if not selected_branch:
        return JsonResponse({'status': 'error', 'message': 'Cabang tidak ditemukan.'}, status=400)

    partner_id = request.POST.get('partner_id')
    name = (request.POST.get('name') or '').strip()
    category = (request.POST.get('category') or 'snack').strip()
    raw_qty = (request.POST.get('initial_stock_in') or '0').strip()

    if not name:
        return JsonResponse({'status': 'error', 'message': 'Nama menu wajib diisi.'}, status=400)

    partner = Partner.objects.filter(pk=partner_id, is_active=True).first()
    if not partner:
        return JsonResponse({'status': 'error', 'message': 'Mitra UMKM tidak valid.'}, status=400)

    valid_categories = {c[0] for c in Product.CATEGORY_CHOICES}
    if category not in valid_categories:
        category = 'snack'

    try:
        initial_stock_in = max(0, int(raw_qty or 0))
    except (TypeError, ValueError):
        return JsonResponse({'status': 'error', 'message': 'Jumlah masuk awal tidak valid.'}, status=400)

    product, _ = Product.objects.get_or_create(
        name=name,
        partner=partner,
        branch=selected_branch,
        defaults={
            'category': category,
            'price_customer': 10000,
            'price_partner': 9000,
            'is_active': True,
        }
    )
    partner.branches.add(selected_branch)

    today = timezone.localdate()
    if initial_stock_in > 0:
        daily_stock, created = DailyStock.objects.get_or_create(
            date=today,
            branch=selected_branch,
            product=product,
            defaults={
                'partner': partner,
                'stock_in': initial_stock_in,
                'stock_left': initial_stock_in,
            }
        )
        if not created:
            daily_stock.partner = partner
            daily_stock.stock_in += initial_stock_in
            daily_stock.stock_left += initial_stock_in
            daily_stock.save()
        msg = f'Menu "{product.name}" berhasil ditambahkan (+{initial_stock_in} pcs masuk).'
    else:
        msg = f'Menu "{product.name}" berhasil ditambahkan ke grid.'

    return JsonResponse({
        'status': 'success',
        'message': msg,
        'product_id': product.id,
        'payload': _build_pos_payload(selected_branch, today, is_branch_locked),
    })


@require_http_methods(["GET", "POST"])
def cron_purge_expired_proofs(request):
    """
    Endpoint otomatis pembersihan batch foto bukti H+7 setiap pukul 23:59 WIB (16:59 UTC).
    Otorisasi:
    - Vercel Cron (GET): wajib menyertakan header `Authorization: Bearer <CRON_SECRET>`.
    - Manual Staf/Admin (POST): sesi staf terautentikasi beserta CSRF token.
    """
    expected_secret = os.environ.get('CRON_SECRET', '').strip()
    auth_header = request.headers.get('Authorization', '').strip()

    is_valid_cron = False
    if expected_secret and auth_header.startswith('Bearer '):
        provided_token = auth_header[7:].strip()
        is_valid_cron = hmac.compare_digest(provided_token, expected_secret)

    is_manual_staff = (
        request.method == 'POST'
        and request.user.is_authenticated
        and request.user.is_staff
    )

    if not (is_valid_cron or is_manual_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Otorisasi cron tidak valid.'},
            status=401
        )

    result = purge_h7_proof_batch(days=7, dry_run=False)
    return JsonResponse({
        'status': 'success',
        **result,
    })
