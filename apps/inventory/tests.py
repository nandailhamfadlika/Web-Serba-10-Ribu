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


class PosGridRbacAndAuthTests(TestCase):
    def setUp(self):
        from django.core.management import call_command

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
        )
        self.prod_ciomas = Product.objects.create(
            partner=self.partner,
            branch=self.ciomas,
            name='Brownies Ciomas Spesial',
            category='snack',
            price_customer=10000,
            price_partner=9000,
        )
        self.prod_dramaga = Product.objects.create(
            partner=self.partner,
            branch=self.dramaga,
            name='Nasi Bakar Dramaga Spesial',
            category='makanan_berat',
            price_customer=10000,
            price_partner=9000,
        )
        call_command('setup_staff_accounts')
        # Verify idempotency by running twice
        call_command('setup_staff_accounts')

    def test_staff_accounts_can_authenticate(self):
        self.assertTrue(self.client.login(username='adminmaster', password='serba10ribu123'))
        self.client.logout()
        self.assertTrue(self.client.login(username='adminciomas', password='serba10ribuciomas'))
        self.client.logout()
        self.assertTrue(self.client.login(username='admindramaga', password='serba10ribudramaga'))

    def test_session_settings_and_fresh_login_flag_and_logout_post(self):
        from django.conf import settings
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        self.assertEqual(settings.LOGOUT_REDIRECT_URL, '/admin/login/')

        # Login page should use separated icon group without overlapping !pl-10
        login_res = self.client.get('/admin/login/')
        self.assertEqual(login_res.status_code, 200)
        self.assertNotContains(login_res, '!pl-10')
        self.assertContains(login_res, 'login-input-group')

        # Logging in sets staff_fresh_login which is consumed once on first GET /admin/
        res = self.client.post(
            '/admin/login/',
            {'username': 'adminmaster', 'password': 'serba10ribu123', 'next': '/admin/'},
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "sessionStorage.setItem(KEY, '1')")

        # Subsequent GET should NOT re-set fresh login marker
        res2 = self.client.get('/admin/pos/intake/')
        self.assertEqual(res2.status_code, 200)
        self.assertNotContains(res2, "sessionStorage.setItem(KEY, '1')")
        self.assertContains(res2, "sessionStorage.getItem(KEY)")

        # POST logout clears auth and redirects to /admin/login/
        logout_res = self.client.post('/admin/logout/', {'next': '/admin/login/'})
        self.assertEqual(logout_res.status_code, 302)
        self.assertIn('/admin/login/', logout_res['Location'])
        after_logout = self.client.get('/admin/pos/intake/')
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn('/admin/login/', after_logout['Location'])

    def test_pos_grid_branch_locking_and_h1_payload(self):
        import json
        import re

        today = timezone.localdate()
        DailyAttendance.objects.create(
            date=today,
            branch=self.ciomas,
            partner=self.partner,
            status='hadir',
        )

        # Master sees both branches
        self.client.login(username='adminmaster', password='serba10ribu123')
        res_master = self.client.get('/admin/pos/intake/?branch=ciomas')
        self.assertEqual(res_master.status_code, 200)
        self.assertContains(res_master, 'pos-initial-data')
        self.assertContains(res_master, '?branch=ciomas')
        self.assertContains(res_master, '?branch=dramaga')
        m = re.search(
            r'<script id="pos-initial-data" type="application/json">(.*?)</script>',
            res_master.content.decode('utf-8'),
            re.S,
        )
        self.assertIsNotNone(m)
        master_data = json.loads(m.group(1))
        self.assertFalse(master_data['is_branch_locked'])
        self.assertEqual(master_data['items'][0]['h1_scheduled'], True)
        self.client.logout()

        # Ciomas admin is locked to Ciomas even if ?branch=dramaga is requested
        self.client.login(username='adminciomas', password='serba10ribuciomas')
        res_ciomas = self.client.get('/admin/pos/intake/?branch=dramaga')
        self.assertEqual(res_ciomas.status_code, 200)
        self.assertContains(res_ciomas, 'Serba 10 Ribu Ciomas')
        self.assertNotContains(res_ciomas, '?branch=dramaga')
        self.assertNotContains(res_ciomas, 'Nasi Bakar Dramaga Spesial')
        mc = re.search(
            r'<script id="pos-initial-data" type="application/json">(.*?)</script>',
            res_ciomas.content.decode('utf-8'),
            re.S,
        )
        ciomas_data = json.loads(mc.group(1))
        self.assertTrue(ciomas_data['is_branch_locked'])
        self.assertEqual(ciomas_data['branch']['slug'], 'ciomas')
        self.assertEqual([i['name'] for i in ciomas_data['items']], ['Brownies Ciomas Spesial'])
        self.client.logout()

        # Dramaga admin is locked to Dramaga even if ?branch=ciomas is requested
        self.client.login(username='admindramaga', password='serba10ribudramaga')
        res_dramaga = self.client.get('/admin/pos/intake/?branch=ciomas')
        self.assertEqual(res_dramaga.status_code, 200)
        self.assertContains(res_dramaga, 'Serba 10 Ribu Dramaga')
        self.assertNotContains(res_dramaga, '?branch=ciomas')
        self.assertNotContains(res_dramaga, 'Brownies Ciomas Spesial')
        md = re.search(
            r'<script id="pos-initial-data" type="application/json">(.*?)</script>',
            res_dramaga.content.decode('utf-8'),
            re.S,
        )
        dramaga_data = json.loads(md.group(1))
        self.assertTrue(dramaga_data['is_branch_locked'])
        self.assertEqual(dramaga_data['branch']['slug'], 'dramaga')

    def test_pos_ajax_intake_and_quick_create_product(self):
        self.client.login(username='adminciomas', password='serba10ribuciomas')

        # Cross-branch quick-create product must be rejected with 403
        deny_res = self.client.post(
            '/admin/pos/api/products/quick-create/',
            {
                'branch': 'dramaga',
                'partner_id': self.partner.id,
                'name': 'Menu Ilegal',
                'category': 'snack',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(deny_res.status_code, 403)

        # Valid quick-create product with initial stock on own branch
        qc_res = self.client.post(
            '/admin/pos/api/products/quick-create/',
            {
                'branch': 'ciomas',
                'partner_id': self.partner.id,
                'name': 'Lemper Ayam Ciomas',
                'category': 'snack',
                'initial_stock_in': '15',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(qc_res.status_code, 200)
        qc_data = qc_res.json()
        self.assertEqual(qc_data['status'], 'success')
        self.assertEqual(qc_data['payload']['kpis']['total_porsi'], 15)

        # AJAX intake increment on existing product
        intake_res = self.client.post(
            '/admin/pos/intake/?branch=ciomas',
            {
                'product': self.prod_ciomas.id,
                'stock_in': '20',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(intake_res.status_code, 200)
        in_data = intake_res.json()
        self.assertEqual(in_data['status'], 'success')
        self.assertEqual(in_data['payload']['kpis']['total_porsi'], 35)

    def test_branch_admin_rbac_menus_and_endpoints(self):
        today = timezone.localdate()
        DailyStock.objects.create(
            date=today,
            branch=self.ciomas,
            partner=self.partner,
            product=self.prod_ciomas,
            stock_in=10,
            stock_left=4,
        )
        DailyStock.objects.create(
            date=today,
            branch=self.dramaga,
            partner=self.partner,
            product=self.prod_dramaga,
            stock_in=12,
            stock_left=2,
        )

        self.client.login(username='adminciomas', password='serba10ribuciomas')

        # Allowed operational views return 200 and hide master links
        for url in ['/admin/', '/admin/pos/intake/', '/admin/mitra/absensi/', '/admin/laporan/kasir/']:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200, url)
            self.assertNotContains(res, '/admin/auth/user/')
            self.assertNotContains(res, '/admin/branches/branch/')
            self.assertNotContains(res, '/admin/partners/partner/')
            self.assertNotContains(res, '/admin/products/product/')
            self.assertNotContains(res, '/admin/finances/dailycashflow/')
            self.assertNotContains(res, '/admin/laporan/matriks/')
            self.assertNotContains(res, '/admin/laporan/komparasi/')

        # DailyStock changelist shows ONLY Ciomas rows
        ds_res = self.client.get('/admin/inventory/dailystock/')
        self.assertEqual(ds_res.status_code, 200)
        self.assertContains(ds_res, 'Brownies Ciomas Spesial')
        self.assertNotContains(ds_res, 'Nasi Bakar Dramaga Spesial')

        # Master admin tables return 403
        for forbidden_url in [
            '/admin/auth/user/',
            '/admin/branches/branch/',
            '/admin/partners/partner/',
            '/admin/products/product/',
            '/admin/finances/dailycashflow/',
        ]:
            self.assertEqual(self.client.get(forbidden_url).status_code, 403, forbidden_url)

        # Master reports redirect back to /admin/
        for report_url in ['/admin/laporan/matriks/', '/admin/laporan/komparasi/']:
            r = self.client.get(report_url)
            self.assertEqual(r.status_code, 302, report_url)
            self.assertEqual(r['Location'], '/admin/')

        # Comparison API returns 403 for branch admin
        self.assertEqual(self.client.get('/laporan/api/komparasi/?range=1W').status_code, 403)

        # Cross-branch attendance toggle returns 403
        att_deny = self.client.post(
            '/mitra/api/absensi/toggle/',
            {
                'partner_id': self.partner.id,
                'branch_id': self.dramaga.id,
                'date': today.isoformat(),
                'status': 'hadir',
            },
        )
        self.assertEqual(att_deny.status_code, 403)

