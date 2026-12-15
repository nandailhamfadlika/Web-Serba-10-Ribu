import io
import os
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.branches.models import Branch
from apps.inventory.forms import DailyStockIntakeForm
from apps.inventory.models import DailyStock
from apps.inventory.services import purge_h7_proof_batch
from apps.partners.models import Partner, DailyAttendance
from apps.products.models import Product

User = get_user_model()


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new('RGB', (32, 32), color=(229, 35, 41))
    img.save(buf, format='PNG')
    return buf.getvalue()


class RevampAndBatchPurgeTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username='kasir_subuh',
            password='PasswordAman123!',
            is_staff=True,
        )
        self.ciomas = Branch.objects.create(
            name='Serba 10 Ribu Ciomas',
            slug='ciomas',
            address='Jl. Raya Ciomas No. 320, Bogor',
            latitude='-6.602780',
            longitude='106.764420',
            gmaps_url='https://maps.app.goo.gl/2FwwUpYJcVNjBRNd8',
            opening_hours='06:00 - 10:00 WIB',
        )
        self.dramaga = Branch.objects.create(
            name='Serba 10 Ribu Dramaga',
            slug='dramaga',
            address='Jl. Raya Dramaga, Ruko Margajaya, Bogor',
            latitude='-6.574670',
            longitude='106.745670',
            gmaps_url='https://maps.app.goo.gl/U9r7WdR4peRTAcyD7',
            opening_hours='06:00 - 10:00 WIB',
        )
        self.partner = Partner.objects.create(
            name='Ani Brownies',
            phone_number='081234567890',
            bank_name='BCA',
            bank_account_name='Ani',
            bank_account_number='12345678',
        )
        self.product = Product.objects.create(
            partner=self.partner,
            branch=self.ciomas,
            name='Nasi Uduk Ayam Suwir',
            category='makanan_berat',
            price_customer=10000,
            price_partner=9000,
        )

    def test_public_home_and_zero_reload_catalog_api(self):
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        DailyStock.objects.create(
            date=today,
            branch=self.ciomas,
            partner=self.partner,
            product=self.product,
            stock_in=25,
            stock_left=12,
        )
        DailyAttendance.objects.create(
            date=tomorrow,
            branch=self.ciomas,
            partner=self.partner,
            status='hadir',
            notes='Bawa 30 porsi hangat',
        )

        home_res = self.client.get('/')
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, 'Daftar Incaran ke Gerai')

        api_res = self.client.get('/api/branches/ciomas/catalog/')
        self.assertEqual(api_res.status_code, 200)
        payload = api_res.json()
        self.assertEqual(payload['status'], 'success')
        self.assertEqual(len(payload['catalog']['live_items']), 1)
        self.assertEqual(payload['catalog']['live_items'][0]['stock_left'], 12)
        self.assertEqual(len(payload['catalog']['tomorrow_menus']), 1)
        self.assertEqual(len(payload['catalog']['tomorrow_partners']), 1)

    def test_staff_apis_reject_anonymous_requests(self):
        self.assertEqual(
            self.client.get(f'/pos/api/partner/{self.partner.id}/products/').status_code,
            403,
        )
        self.assertEqual(
            self.client.post('/mitra/api/absensi/toggle/', {}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post('/mitra/api/quick-create/', {'name': 'Penyusup'}).status_code,
            403,
        )
        self.assertEqual(
            self.client.get('/laporan/api/komparasi/?range=1W').status_code,
            403,
        )

        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.get(f'/pos/api/partner/{self.partner.id}/products/').status_code,
            200,
        )
        comp_res = self.client.get('/laporan/api/komparasi/?range=1W')
        self.assertEqual(comp_res.status_code, 200)
        self.assertEqual(comp_res.json()['status'], 'success')

    def test_proof_photo_upload_validation(self):
        bad_file = SimpleUploadedFile('evil.jpg', b'not-an-actual-image', content_type='image/jpeg')
        form_bad = DailyStockIntakeForm(
            data={'partner': self.partner.id, 'product': self.product.id, 'stock_in': 15},
            files={'proof_photo': bad_file},
            branch=self.ciomas,
        )
        self.assertFalse(form_bad.is_valid())
        self.assertIn('proof_photo', form_bad.errors)

        good_file = SimpleUploadedFile('bukti.png', _make_png_bytes(), content_type='image/png')
        form_good = DailyStockIntakeForm(
            data={'partner': self.partner.id, 'product': self.product.id, 'stock_in': 15},
            files={'proof_photo': good_file},
            branch=self.ciomas,
        )
        self.assertTrue(form_good.is_valid(), form_good.errors)

    def test_h7_single_query_batch_purge_and_cron_endpoint(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                today = timezone.localdate()
                expired_date = today - timedelta(days=8)
                fresh_date = today - timedelta(days=2)

                exp_dir = Path(tmp_media) / 'proof_photos' / f'{expired_date:%Y}' / f'{expired_date:%m}' / f'{expired_date:%d}'
                fresh_dir = Path(tmp_media) / 'proof_photos' / f'{fresh_date:%Y}' / f'{fresh_date:%m}' / f'{fresh_date:%d}'
                exp_dir.mkdir(parents=True, exist_ok=True)
                fresh_dir.mkdir(parents=True, exist_ok=True)

                exp_rel = f'proof_photos/{expired_date:%Y}/{expired_date:%m}/{expired_date:%d}/old.png'
                fresh_rel = f'proof_photos/{fresh_date:%Y}/{fresh_date:%m}/{fresh_date:%d}/recent.png'
                (Path(tmp_media) / exp_rel).write_bytes(_make_png_bytes())
                (Path(tmp_media) / fresh_rel).write_bytes(_make_png_bytes())

                old_stock = DailyStock.objects.create(
                    date=expired_date,
                    branch=self.ciomas,
                    partner=self.partner,
                    product=self.product,
                    stock_in=30,
                    stock_left=5,
                    proof_photo=exp_rel,
                    proof_uploaded_at=timezone.now() - timedelta(days=8),
                )
                fresh_stock = DailyStock.objects.create(
                    date=fresh_date,
                    branch=self.ciomas,
                    partner=self.partner,
                    product=self.product,
                    stock_in=20,
                    stock_left=2,
                    proof_photo=fresh_rel,
                    proof_uploaded_at=timezone.now() - timedelta(days=2),
                )

                # Unauthorized cron GET must be rejected
                unauth_res = self.client.get('/api/internal/cron/purge-proofs/')
                self.assertEqual(unauth_res.status_code, 401)

                # Authorized cron GET executes batch purge cleanly
                with patch.dict(os.environ, {'CRON_SECRET': 'rahasia-cron-2026'}):
                    cron_res = self.client.get(
                        '/api/internal/cron/purge-proofs/',
                        HTTP_AUTHORIZATION='Bearer rahasia-cron-2026',
                    )
                self.assertEqual(cron_res.status_code, 200)
                body = cron_res.json()
                self.assertEqual(body['updated_rows'], 1)
                self.assertEqual(body['deleted_folders'], 1)
                self.assertFalse(exp_dir.exists())
                self.assertTrue(fresh_dir.exists())

                old_stock.refresh_from_db()
                fresh_stock.refresh_from_db()
                self.assertEqual(old_stock.proof_photo.name, '')
                self.assertIsNone(old_stock.proof_uploaded_at)
                # Financial & quantity records stay 100% intact!
                self.assertEqual(old_stock.stock_in, 30)
                self.assertEqual(old_stock.stock_sold, 25)
                self.assertEqual(fresh_stock.proof_photo.name, fresh_rel)

    def test_bulk_attendance_and_closure_posts(self):
        self.client.force_login(self.staff)
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)

        att_res = self.client.post(
            f'/admin/mitra/absensi/?branch=ciomas&date={tomorrow.isoformat()}',
            {
                'partner_id': [str(self.partner.id)],
                f'status_{self.partner.id}': 'hadir',
                f'notes_{self.partner.id}': 'Siap kirim 25 pcs',
            },
        )
        self.assertEqual(att_res.status_code, 302)
        self.assertTrue(
            DailyAttendance.objects.filter(
                branch=self.ciomas, partner=self.partner, date=tomorrow, status='hadir'
            ).exists()
        )

        st = DailyStock.objects.create(
            date=today,
            branch=self.ciomas,
            partner=self.partner,
            product=self.product,
            stock_in=20,
            stock_left=20,
        )
        close_res = self.client.post(
            f'/admin/laporan/kasir/?branch=ciomas&date={today.isoformat()}',
            {
                f'stock_left_{st.id}': '3',
                'cash_setor': '150000',
                'cash_uang_besar': '100000',
                'cash_uang_receh': '50000',
                'gopay_merchant': '20000',
                'cash_terpakai_gaji': '0',
                'cash_terpakai_makan': '0',
                'cash_terpakai_operasional': '0',
                'notes': 'Klop hari ini',
            },
        )
        self.assertEqual(close_res.status_code, 302)
        st.refresh_from_db()
        self.assertEqual(st.stock_left, 3)
        self.assertEqual(st.stock_sold, 17)
