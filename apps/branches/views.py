from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.db.models import Count, Sum, Q
from django.utils import timezone
from django.views.decorators.http import require_GET
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import Branch
from .serializers import BranchSerializer
from apps.inventory.models import DailyStock
from apps.partners.models import DailyAttendance
from apps.products.models import Product


CATEGORY_DISPLAY_SHORT = {
    'makanan_berat': 'Makanan Berat',
    'snack': 'Snack & Kue Basah',
    'minuman': 'Minuman',
    'lainnya': 'Menu Lainnya',
}


def _short_branch_name(branch) -> str:
    return (branch.name or '').replace('Serba 10 Ribu ', '').strip() or branch.slug.title()


def _partner_initials(name: str) -> str:
    parts = [w for w in (name or '').strip().split() if w]
    if not parts:
        return 'UM'
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


def _store_open_state() -> dict:
    now_wib = timezone.localtime()
    minutes = now_wib.hour * 60 + now_wib.minute
    if 360 <= minutes < 600:
        return {
            'state': 'open',
            'label': 'Sedang Buka Pagi Ini',
            'detail': f'Pukul {now_wib.strftime("%H:%M")} WIB (Tutup 10:00 WIB)',
        }
    if 300 <= minutes < 360:
        return {
            'state': 'prep',
            'label': 'Persiapan Drop Subuh',
            'detail': f'Pukul {now_wib.strftime("%H:%M")} WIB (Buka 06:00 WIB)',
        }
    return {
        'state': 'closed',
        'label': 'Gerai Tutup (Buka 06:00 WIB)',
        'detail': f'Waktu lokal {now_wib.strftime("%H:%M")} WIB',
    }


def _build_branch_summary_map(today):
    stats_qs = (
        DailyStock.objects
        .filter(date=today, stock_in__gt=0)
        .values('branch_id')
        .annotate(
            total_menus=Count('id'),
            ready_menus=Count('id', filter=Q(stock_left__gt=0)),
            ready_pcs=Sum('stock_left', filter=Q(stock_left__gt=0)),
        )
    )
    return {
        row['branch_id']: {
            'total_menus': row['total_menus'] or 0,
            'ready_menus': row['ready_menus'] or 0,
            'ready_pcs': row['ready_pcs'] or 0,
        }
        for row in stats_qs
    }


def _branch_meta(branch) -> dict:
    return {
        'branch_id': branch.id,
        'branch_slug': branch.slug,
        'branch_name': branch.name,
        'branch_short': _short_branch_name(branch),
        'branch_ownership': branch.ownership_type,
        'branch_ownership_label': branch.get_ownership_type_display(),
        'branch_gmaps_url': branch.gmaps_url,
    }


def _serialize_branch_catalog(selected_branch, today, tomorrow):
    """Per-branch catalog serializer (kept for /api/branches/<slug>/catalog/)."""
    live_stocks_qs = (
        DailyStock.objects
        .filter(branch=selected_branch, date=today, stock_in__gt=0)
        .select_related('branch', 'partner', 'product')
        .order_by('-stock_left', 'product__category', 'product__name')
    )
    attendances_qs = list(
        DailyAttendance.objects
        .filter(branch=selected_branch, date=tomorrow, status='hadir')
        .select_related('branch', 'partner')
        .order_by('estimated_arrival_time', 'partner__name')
    )
    attendance_notes_by_partner = {
        att.partner_id: (att.notes or '').strip()
        for att in attendances_qs
    }
    tomorrow_products_qs = (
        Product.objects
        .filter(branch=selected_branch, partner_id__in=list(attendance_notes_by_partner.keys()), is_active=True)
        .select_related('branch', 'partner')
        .order_by('category', 'name')
    )

    live_items = []
    ready_menu_count = 0
    ready_total_pcs = 0
    for st in live_stocks_qs:
        prod = st.product
        photo_url = ''
        if prod.photo:
            try:
                photo_url = prod.photo.url
            except ValueError:
                photo_url = ''
        is_ready = st.stock_left > 0
        if is_ready:
            ready_menu_count += 1
            ready_total_pcs += st.stock_left
        live_items.append({
            'stock_id': st.id,
            'product_id': prod.id,
            'name': prod.name,
            'category': prod.category,
            'category_label': CATEGORY_DISPLAY_SHORT.get(prod.category, prod.get_category_display()),
            'photo_url': photo_url,
            'partner_name': st.partner.name,
            'partner_initials': _partner_initials(st.partner.name),
            'price': prod.price_customer or 10000,
            'stock_in': st.stock_in,
            'stock_left': st.stock_left,
            'stock_sold': st.stock_sold,
            'is_ready': is_ready,
            'is_low_stock': 0 < st.stock_left <= 5,
            'updated_time': timezone.localtime(st.updated_at).strftime('%H:%M') if st.updated_at else '',
            **_branch_meta(st.branch),
        })

    tomorrow_menus = []
    for prod in tomorrow_products_qs:
        photo_url = ''
        if prod.photo:
            try:
                photo_url = prod.photo.url
            except ValueError:
                photo_url = ''
        tomorrow_menus.append({
            'product_id': prod.id,
            'name': prod.name,
            'category': prod.category,
            'category_label': CATEGORY_DISPLAY_SHORT.get(prod.category, prod.get_category_display()),
            'photo_url': photo_url,
            'partner_name': prod.partner.name,
            'partner_initials': _partner_initials(prod.partner.name),
            'price': prod.price_customer or 10000,
            'partner_note': attendance_notes_by_partner.get(prod.partner_id, ''),
            **_branch_meta(prod.branch),
        })

    tomorrow_partners = [
        {
            'partner_id': att.partner_id,
            'partner_name': att.partner.name,
            'partner_initials': _partner_initials(att.partner.name),
            'notes': (att.notes or '').strip(),
            'arrival_time': att.estimated_arrival_time.strftime('%H:%M') if att.estimated_arrival_time else '05:30',
            **_branch_meta(att.branch),
        }
        for att in attendances_qs
    ]

    return {
        'live_items': live_items,
        'tomorrow_menus': tomorrow_menus,
        'tomorrow_partners': tomorrow_partners,
        'stats': {
            'total_menus': len(live_items),
            'ready_menus': ready_menu_count,
            'ready_pcs': ready_total_pcs,
            'tomorrow_partner_count': len(tomorrow_partners),
            'tomorrow_menu_count': len(tomorrow_menus),
        },
    }


def _serialize_unified_catalog(branches, today, tomorrow):
    """
    Loads the unified storefront catalog across ALL active branches in 3 single queries
    so buyers can browse everything on 1 page and filter by branch instantaneously.
    """
    branch_ids = [b.id for b in branches]
    if not branch_ids:
        return {
            'live_items': [],
            'tomorrow_menus': [],
            'tomorrow_partners': [],
            'stats': {
                'total_menus': 0,
                'ready_menus': 0,
                'ready_pcs': 0,
                'tomorrow_partner_count': 0,
                'tomorrow_menu_count': 0,
            },
        }

    live_stocks_qs = (
        DailyStock.objects
        .filter(branch_id__in=branch_ids, date=today, stock_in__gt=0)
        .select_related('branch', 'partner', 'product')
        .order_by('-stock_left', 'product__category', 'product__name')
    )

    attendances_qs = list(
        DailyAttendance.objects
        .filter(branch_id__in=branch_ids, date=tomorrow, status='hadir')
        .select_related('branch', 'partner')
        .order_by('branch__name', 'estimated_arrival_time', 'partner__name')
    )

    # Map (branch_id, partner_id) -> notes so tomorrow menus only match the right branch
    att_notes_map = {
        (att.branch_id, att.partner_id): (att.notes or '').strip()
        for att in attendances_qs
    }
    tomorrow_partner_ids = {att.partner_id for att in attendances_qs}

    tomorrow_products_qs = []
    if tomorrow_partner_ids:
        tomorrow_products_qs = list(
            Product.objects
            .filter(branch_id__in=branch_ids, partner_id__in=tomorrow_partner_ids, is_active=True)
            .select_related('branch', 'partner')
            .order_by('branch__name', 'category', 'name')
        )

    live_items = []
    ready_menu_count = 0
    ready_total_pcs = 0
    for st in live_stocks_qs:
        prod = st.product
        photo_url = ''
        if prod.photo:
            try:
                photo_url = prod.photo.url
            except ValueError:
                photo_url = ''
        is_ready = st.stock_left > 0
        if is_ready:
            ready_menu_count += 1
            ready_total_pcs += st.stock_left
        live_items.append({
            'stock_id': st.id,
            'product_id': prod.id,
            'name': prod.name,
            'category': prod.category,
            'category_label': CATEGORY_DISPLAY_SHORT.get(prod.category, prod.get_category_display()),
            'photo_url': photo_url,
            'partner_name': st.partner.name,
            'partner_initials': _partner_initials(st.partner.name),
            'price': prod.price_customer or 10000,
            'stock_in': st.stock_in,
            'stock_left': st.stock_left,
            'stock_sold': st.stock_sold,
            'is_ready': is_ready,
            'is_low_stock': 0 < st.stock_left <= 5,
            'updated_time': timezone.localtime(st.updated_at).strftime('%H:%M') if st.updated_at else '',
            **_branch_meta(st.branch),
        })

    tomorrow_menus = []
    for prod in tomorrow_products_qs:
        key = (prod.branch_id, prod.partner_id)
        if key not in att_notes_map:
            continue
        photo_url = ''
        if prod.photo:
            try:
                photo_url = prod.photo.url
            except ValueError:
                photo_url = ''
        tomorrow_menus.append({
            'product_id': prod.id,
            'name': prod.name,
            'category': prod.category,
            'category_label': CATEGORY_DISPLAY_SHORT.get(prod.category, prod.get_category_display()),
            'photo_url': photo_url,
            'partner_name': prod.partner.name,
            'partner_initials': _partner_initials(prod.partner.name),
            'price': prod.price_customer or 10000,
            'partner_note': att_notes_map[key],
            **_branch_meta(prod.branch),
        })

    tomorrow_partners = [
        {
            'partner_id': att.partner_id,
            'partner_name': att.partner.name,
            'partner_initials': _partner_initials(att.partner.name),
            'notes': (att.notes or '').strip(),
            'arrival_time': att.estimated_arrival_time.strftime('%H:%M') if att.estimated_arrival_time else '05:30',
            **_branch_meta(att.branch),
        }
        for att in attendances_qs
    ]

    return {
        'live_items': live_items,
        'tomorrow_menus': tomorrow_menus,
        'tomorrow_partners': tomorrow_partners,
        'stats': {
            'total_menus': len(live_items),
            'ready_menus': ready_menu_count,
            'ready_pcs': ready_total_pcs,
            'tomorrow_partner_count': len(tomorrow_partners),
            'tomorrow_menu_count': len(tomorrow_menus),
        },
    }


def public_home_view(request):
    """
    Halaman Utama Publik Web-GIS Serba 10 Ribu Group (Terpadu Semua Cabang).
    Menampilkan seluruh gerai utama & mitra jaringan dalam 1 katalog dengan filter cabang instan.
    """
    branches = list(Branch.objects.filter(is_active=True).order_by('ownership_type', 'name'))
    valid_slugs = {b.slug for b in branches}
    requested_filter = (request.GET.get('branch') or 'all').strip()
    initial_branch_filter = requested_filter if requested_filter in valid_slugs else 'all'

    selected_branch = (
        next((b for b in branches if b.slug == initial_branch_filter), None)
        if initial_branch_filter != 'all'
        else (branches[0] if branches else None)
    )

    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    open_state = _store_open_state()
    branch_summary_map = _build_branch_summary_map(today)

    branches_json = []
    for b in branches:
        b_stats = branch_summary_map.get(b.id, {'total_menus': 0, 'ready_menus': 0, 'ready_pcs': 0})
        branches_json.append({
            'id': b.id,
            'name': b.name,
            'short_name': _short_branch_name(b),
            'slug': b.slug,
            'ownership_type': b.ownership_type,
            'ownership_label': b.get_ownership_type_display(),
            'owner_name': b.owner_name,
            'address': b.address,
            'lat': float(b.latitude),
            'lng': float(b.longitude),
            'gmaps_url': b.gmaps_url,
            'opening_hours': b.opening_hours,
            'logo_url': b.logo_url,
            'ready_menus': b_stats['ready_menus'],
            'total_menus': b_stats['total_menus'],
            'ready_pcs': b_stats['ready_pcs'],
        })

    initial_catalog = _serialize_unified_catalog(branches, today, tomorrow)

    storefront_payload = {
        'initial_branch_filter': initial_branch_filter,
        'selected_slug': initial_branch_filter,
        'today_display': today.strftime('%d %b %Y'),
        'tomorrow_display': tomorrow.strftime('%d %b %Y'),
        'open_state': open_state,
        'branches': branches_json,
        'catalog': initial_catalog,
    }

    context = {
        'branches': branches,
        'branches_meta': branches_json,
        'initial_branch_filter': initial_branch_filter,
        'selected_branch': selected_branch,
        'open_state': open_state,
        'initial_catalog': initial_catalog,
        'storefront_payload': storefront_payload,
        'branches_json': branches_json,
        'today': today,
        'tomorrow': tomorrow,
    }
    return render(request, 'public/home.html', context)


@require_GET
def branch_catalog_api(request, slug):
    """Endpoint JSON ringan per cabang (backward compatibility)."""
    branch = get_object_or_404(Branch, slug=slug, is_active=True)
    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)
    branch_summary_map = _build_branch_summary_map(today)
    catalog = _serialize_branch_catalog(branch, today, tomorrow)

    return JsonResponse({
        'status': 'success',
        'branch': {
            'id': branch.id,
            'name': branch.name,
            'slug': branch.slug,
            'ownership_type': branch.ownership_type,
            'ownership_label': branch.get_ownership_type_display(),
            'address': branch.address,
            'lat': float(branch.latitude),
            'lng': float(branch.longitude),
            'gmaps_url': branch.gmaps_url,
            'opening_hours': branch.opening_hours,
            'logo_url': branch.logo_url,
        },
        'branch_summaries': {
            str(bid): vals for bid, vals in branch_summary_map.items()
        },
        'open_state': _store_open_state(),
        'today_display': today.strftime('%d %b %Y'),
        'tomorrow_display': tomorrow.strftime('%d %b %Y'),
        'catalog': catalog,
    })


@api_view(['GET'])
def nearest_branch_api(request):
    """API Kalkulasi Jarak Geolocation Pengguna ke seluruh cabang aktif."""
    lat = request.GET.get('lat')
    lng = request.GET.get('lng')

    if not lat or not lng:
        return JsonResponse(
            {'error': 'Parameter lat dan lng wajib disertakan.'},
            status=400
        )

    try:
        user_lat = float(lat)
        user_lng = float(lng)
    except ValueError:
        return JsonResponse(
            {'error': 'Format koordinat lat dan lng tidak valid.'},
            status=400
        )

    branches = Branch.objects.filter(is_active=True)
    branch_distances = []
    for b in branches:
        dist = b.distance_to(user_lat, user_lng)
        branch_distances.append({
            'id': b.id,
            'name': b.name,
            'slug': b.slug,
            'ownership_type': b.ownership_type,
            'ownership_label': b.get_ownership_type_display(),
            'address': b.address,
            'latitude': float(b.latitude),
            'longitude': float(b.longitude),
            'gmaps_url': b.gmaps_url,
            'opening_hours': b.opening_hours,
            'distance_km': dist,
        })

    branch_distances.sort(key=lambda x: x['distance_km'])
    nearest = branch_distances[0] if branch_distances else None

    return Response({
        'status': 'success',
        'user_location': {'latitude': user_lat, 'longitude': user_lng},
        'nearest_branch': nearest,
        'branches': branch_distances,
    })


@api_view(['GET'])
def branch_list_api(request):
    """API Daftar Seluruh Cabang Fisik."""
    branches = Branch.objects.filter(is_active=True).order_by('ownership_type', 'name')
    serializer = BranchSerializer(branches, many=True)
    return Response(serializer.data)
