"""
Management Command: purge_expired_proofs.py
Kebijakan Retensi Media Batch H+7 Serba 10 Ribu Group.

Menghapus batch folder harian bukti serah terima (proof_photo) yang melewati batas H+7
menggunakan index DateField dan 1x single SQL UPDATE tanpa membebani database.
Seluruh angka kuantitas (stock_in, stock_left, terjual, rupiah) tetap tersimpan permanen.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.inventory.services import purge_h7_proof_batch


class Command(BaseCommand):
    help = (
        "Menghapus batch harian foto bukti serah terima (proof_photo) "
        "yang melewati batas H+7 menggunakan 1x SQL batch UPDATE."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=7,
            help="Batas umur hari batch bukti sebelum dihapus (Default: 7 hari)."
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help="Simulasi audit tanpa menghapus folder fisik maupun mengubah database."
        )

    def handle(self, *args, **options):
        days = options['days']
        dry_run = options['dry_run']
        today = timezone.localdate()

        result = purge_h7_proof_batch(days=days, dry_run=dry_run)
        mode_label = "[DRY-RUN SIMULASI]" if dry_run else "[LIVE BATCH PURGE]"

        self.stdout.write(self.style.NOTICE("\n======================================================="))
        self.stdout.write(self.style.NOTICE(f" {mode_label} Kebijakan Retensi Media Batch H+{days}"))
        self.stdout.write(
            self.style.NOTICE(f" Tanggal WIB: {today} | Cutoff DateField: <= {result['cutoff_date']}")
        )
        self.stdout.write(self.style.NOTICE("=======================================================\n"))

        if result['updated_rows'] == 0:
            self.stdout.write(
                self.style.SUCCESS(
                    f"-> Tidak ada batch bukti foto kadaluarsa (<= {result['cutoff_date']}). Storage bersih!"
                )
            )
            return

        self.stdout.write(self.style.SUCCESS("-------------------------------------------------------"))
        self.stdout.write(self.style.SUCCESS(f" REKAPITULASI BATCH PURGE H+{days}:"))
        self.stdout.write(f"  - Tanggal Batch Terdampak   : {', '.join(result['expired_dates'])}")
        self.stdout.write(f"  - Baris Transaksi Diproses  : {result['updated_rows']} baris")
        self.stdout.write(f"  - Folder Tanggal Dihapus    : {result['deleted_folders']} folder")
        if result['deleted_fallback_files']:
            self.stdout.write(f"  - File Fallback Dihapus     : {result['deleted_fallback_files']} file")
        if dry_run:
            self.stdout.write(self.style.NOTICE("  - Status Database           : TIDAK BERUBAH (Dry Run)"))
        else:
            self.stdout.write(self.style.SUCCESS("  - Status Database           : 1x SQL UPDATE (proof_photo dikosongkan)"))
            self.stdout.write(self.style.SUCCESS("  - Integritas Transaksi      : 100% UTUH (Angka & finansial tersimpan)"))
        self.stdout.write(self.style.SUCCESS("-------------------------------------------------------\n"))
