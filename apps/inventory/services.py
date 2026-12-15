"""
Service layer for DailyStock inventory operations and H+7 proof media batch retention.
"""
import shutil
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import DailyStock


def purge_h7_proof_batch(days: int = 7, dry_run: bool = False) -> dict:
    """
    Purge expired H+7 proof photos as daily batches using the indexed `date` column.
    - All photos uploaded on the same transaction date expire together after H+`days` (23:59 WIB).
    - Removes whole daily folders (`MEDIA_ROOT/proof_photos/YYYY/MM/DD`) instead of per-file stat loops.
    - Runs a single SQL UPDATE across all expired rows while preserving transaction numbers permanently.
    """
    cutoff_date = timezone.localdate() - timedelta(days=days)

    expired_qs = (
        DailyStock.objects
        .filter(date__lte=cutoff_date)
        .exclude(Q(proof_photo='') | Q(proof_photo__isnull=True))
    )

    expired_dates = list(expired_qs.order_by('date').values_list('date', flat=True).distinct())
    if not expired_dates:
        return {
            'cutoff_date': str(cutoff_date),
            'days': days,
            'dry_run': dry_run,
            'updated_rows': 0,
            'deleted_folders': 0,
            'deleted_fallback_files': 0,
            'expired_dates': [],
        }

    media_root = Path(settings.MEDIA_ROOT) if getattr(settings, 'MEDIA_ROOT', None) else None
    deleted_folders = 0
    deleted_fallback_files = 0

    if dry_run:
        candidate_rows = expired_qs.count()
        for d in expired_dates:
            if media_root:
                day_dir = media_root / 'proof_photos' / f'{d:%Y}' / f'{d:%m}' / f'{d:%d}'
                if day_dir.exists():
                    deleted_folders += 1
        return {
            'cutoff_date': str(cutoff_date),
            'days': days,
            'dry_run': True,
            'updated_rows': candidate_rows,
            'deleted_folders': deleted_folders,
            'deleted_fallback_files': 0,
            'expired_dates': [d.isoformat() for d in expired_dates],
        }

    # Collect any non-standard storage paths outside standard daily folders before clearing DB column
    standard_prefixes = tuple(
        f"proof_photos/{d:%Y}/{d:%m}/{d:%d}/" for d in expired_dates
    )
    photo_paths = list(expired_qs.values_list('proof_photo', flat=True))

    # 1. Fast batch folder removal for local filesystem storage
    if media_root:
        for d in expired_dates:
            day_dir = media_root / 'proof_photos' / f'{d:%Y}' / f'{d:%m}' / f'{d:%d}'
            if day_dir.exists():
                shutil.rmtree(day_dir, ignore_errors=True)
                deleted_folders += 1

    # 2. Fallback deletion for custom paths or remote storage backends without exists()/size() roundtrips
    for rel_path in photo_paths:
        if not rel_path:
            continue
        normalized = str(rel_path).replace('\\', '/')
        if not media_root or not normalized.startswith(standard_prefixes):
            try:
                default_storage.delete(rel_path)
                deleted_fallback_files += 1
            except Exception:
                pass

    # 3. Single atomic SQL UPDATE clearing photo references while keeping all financial quantities intact
    with transaction.atomic():
        updated_rows = expired_qs.update(proof_photo='', proof_uploaded_at=None)

    return {
        'cutoff_date': str(cutoff_date),
        'days': days,
        'dry_run': False,
        'updated_rows': updated_rows,
        'deleted_folders': deleted_folders,
        'deleted_fallback_files': deleted_fallback_files,
        'expired_dates': [d.isoformat() for d in expired_dates],
    }
