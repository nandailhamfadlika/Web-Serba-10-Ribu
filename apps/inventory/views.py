import hmac
import os
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.db.models import Sum, Count
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods
from .models import DailyStock
from .forms import DailyStockIntakeForm
from .services import purge_h7_proof_batch
from apps.branches.models import Branch
from apps.partners.forms import QuickPartnerForm
from apps.products.models import Product


def _require_staff_json(request):
    if not (request.user.is_authenticated and request.user.is_staff):
        return JsonResponse(
            {'status': 'error', 'message': 'Akses ditolak. Silakan masuk sebagai staf.'},
            status=403
        )
    return None


@staff_member_required(login_url='admin:login')
def pos_intake_view(request):
    """
    Halaman Utama Fast In-Take POS Kasir Pagi (Subuh - 08:00 WIB).
    Mendukung input serah terima, upload bukti kamera foto fisik,
    dan modal tambah mitra baru on-the-fly.
    """
    branches = Branch.objects.filter(is_active=True).order_by('name')
    selected_slug = request.GET.get('branch', 'ciomas')
    selected_branch = branches.filter(slug=selected_slug).first()
    if not selected_branch and branches.exists():
        selected_branch = branches.first()

    today = timezone.localdate()

    if request.method == 'POST':
        form = DailyStockIntakeForm(request.POST, request.FILES, branch=selected_branch)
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
                messages.error(request, "Harap pilih menu yang ada atau isi nama menu baru.")
                return redirect(f"{request.path}?branch={selected_branch.slug}")

            daily_stock, created = DailyStock.objects.get_or_create(
                date=today,
                branch=selected_branch,
                partner=partner,
                product=product,
                defaults={
                    'stock_in': stock_in,
                    'stock_left': stock_in,
                    'proof_photo': proof_photo,
                }
            )

            if not created:
                daily_stock.stock_in += stock_in
                daily_stock.stock_left += stock_in
                if proof_photo:
                    daily_stock.proof_photo = proof_photo
                daily_stock.save()
                messages.success(
                    request,
                    f"Berhasil menambahkan {stock_in} pcs ke menu [{product.name}] ({partner.name}). Total masuk: {daily_stock.stock_in} pcs."
                )
            else:
                messages.success(
                    request,
                    f"In-Take tersimpan: {stock_in} pcs [{product.name}] ({partner.name}) berhasil dicatat."
                )

            return redirect(f"{request.path}?branch={selected_branch.slug}")
        else:
            err_list = []
            for errs in form.errors.values():
                err_list.extend(errs)
            detail = " ".join(str(e) for e in err_list) if err_list else "Silakan periksa kembali isian form."
            messages.error(request, f"Gagal menyimpan data in-take. {detail}")
    else:
        form = DailyStockIntakeForm(branch=selected_branch)

    quick_partner_form = QuickPartnerForm()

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
        'form': form,
        'quick_partner_form': quick_partner_form,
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

    branch_slug = request.GET.get('branch')
    products_qs = Product.objects.filter(partner_id=partner_id, is_active=True)

    if branch_slug:
        products_qs = products_qs.filter(branch__slug=branch_slug)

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
