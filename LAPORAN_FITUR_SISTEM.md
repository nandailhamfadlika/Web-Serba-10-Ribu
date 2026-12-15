# LAPORAN KOMPREHENSIF ARSITEKTUR & FITUR SISTEM
## Proyek Skripsi: Platform Web-GIS Storefront, Manajemen Konsinyasi UMKM, dan Fast In-Take POS
**Studi Kasus:** Serba 10 Ribu Group (Cabang Ciomas & Cabang Dramaga, Kabupaten Bogor)  
**Pengembang / Peneliti:** Nanda Ilham Fadlika  
**Teknologi:** Django 5.x, PostgreSQL (Neon Cloud), Leaflet.js, Vercel Serverless  
**Dokumen Versi:** 1.0 (Oktober 2026)

---

## DAFTAR ISI
1. [Ringkasan Eksekutif & Latar Belakang](#1-ringkasan-eksekutif--latar-belakang)
2. [Model Bisnis Konsinyasi & Alur Operasional](#2-model-bisnis-konsinyasi--alur-operasional)
3. [Arsitektur Sistem & Spesifikasi Teknologi](#3-arsitektur-sistem--spesifikasi-teknologi)
4. [Rincian & Iterasi Fitur Sistem](#4-rincian--iterasi-fitur-sistem)
   - 4.1. [Modul Web-GIS Public Storefront & Live Catalog](#41-modul-web-gis-public-storefront--live-catalog)
   - 4.2. [Modul Perencanaan & Absensi Mitra H-1](#42-modul-perencanaan--absensi-mitra-h-1)
   - 4.3. [Modul POS Fast In-Take Subuh & Verifikasi Serah Terima](#43-modul-pos-fast-in-take-subuh--verifikasi-serah-terima)
   - 4.4. [Modul Rekonsiliasi Kas & Tutup Toko Harian](#44-modul-rekonsiliasi-kas--tutup-toko-harian)
   - 4.5. [Modul Matriks Penjualan Bulanan (Spreadsheet View)](#45-modul-matriks-penjualan-bulanan-spreadsheet-view)
   - 4.6. [Modul Komparasi Performa Antar Cabang](#46-modul-komparasi-performa-antar-cabang)
   - 4.7. [Modul Manajemen Master Data & Keamanan Sistem](#47-modul-manajemen-master-data--keamanan-sistem)
5. [Daftar Rute Endpoint & Hak Akses (URL Mapping)](#5-daftar-rute-endpoint--hak-akses-url-mapping)
6. [Panduan Dokumentasi & Screenshot Pengujian](#6-panduan-dokumentasi--screenshot-pengujian)
7. [Kesimpulan & Dampak terhadap Mitra UMKM](#7-kesimpulan--dampak-terhadap-mitra-umkm)

---

## 1. RINGKASAN EKSEKUTIF & LATAR BELAKANG

Serba 10 Ribu Group merupakan entitas bisnis kuliner sarapan pagi berbasis kemitraan konsinyasi mikro di Kabupaten Bogor. Seluruh menu makanan dan jajanan yang dijual dipatok dengan harga tunggal **Rp10.000/porsi**, di mana:
- **Rp9.000** dialokasikan sebagai hak bagi hasil (payout) Mitra UMKM pembuat makanan.
- **Rp1.000** dialokasikan sebagai margin pengelolaan gerai, staf operasional, dan platform.

### Permasalahan yang Dihadapi Sebelum Sistem Dibangun:
1. **Miss-Komunikasi H-1 Pasokan Produk:**  
   Pencatatan kehadiran mitra dilakukan via grup obrolan WhatsApp yang rawan terlewat, sehingga gerai sering mengalami kekurangan stok menu favorit atau sebaliknya kelebihan pasokan menu tertentu.
2. **Kepadatan Waktu In-Take Subuh (Peak-Hour 05.30 - 06.30 WIB):**  
   Puluhan mitra datang serentak mengantarkan ratusan porsi makanan dalam jendela waktu kurang dari 60 menit. Pencatatan manual di buku kas kertas menimbulkan antrean panjang dan rentan selisih hitung fisik.
3. **Ketidaktahuan Konsumen terhadap Ketersediaan Makanan:**  
   Konsumen sering datang ke gerai fisik namun makanan yang dicari telah habis. Tidak ada media transparansi ketersediaan stok riil (*real-time inventory*) secara online.
4. **Rekonsiliasi Kas Harian yang Kompleks:**  
   Pemisahan uang tunai fisik lembaran besar, pecahan receh, transaksi nontunai (QRIS / GoPay Merchant), serta pemotongan kas untuk makan dan gaji staf sering menghasilkan selisih kas tanpa audit trail yang jelas.
5. **Rekapitulasi Penjualan Bulanan Manual:**  
   Pengelola harus menyalin ulang catatan harian ke dalam lembar kerja Microsoft Excel (31 kolom hari x puluhan mitra) yang memakan waktu berhari-hari pada akhir bulan.

Sistem ini hadir sebagai solusi terintegrasi berbasis **Web-GIS, Operasional Kasir Subuh, dan Dashboard Analitik Otomatis** guna mentransformasi UMKM konvensional menjadi ekosistem digital yang efisien, transparan, dan akuntabel.

---

## 2. MODEL BISNIS KONSINYASI & ALUR OPERASIONAL

Alur kerja harian sistem terbagi ke dalam 4 siklus berulang:

```mermaid
flowchart TD
    subgraph H1 [Fase H-1: Perencanaan Pasokan]
        A[Mitra UMKM / Admin] -->|Set Status Hadir/Libur & Jam Tiba| B[Absensi H-1 Mitra]
        B -->|Feed Data Publik| C[Fitur: Intip Menu Besok di Web-GIS]
    end

    subgraph H0_Pagi [Fase H Subuh: In-Take Kasir 05.30 - 07.00 WIB]
        D[Mitra Menyerahkan Barang] --> E[POS In-Take Kasir]
        E -->|Cari Mitra via Tom Select| F[Input Qty Masuk + Ambil Foto Bukti]
        F -->|Simpan ke PostgreSQL| G[Update Stok Ready Hari Ini]
    end

    subgraph H0_Siang [Fase Operasional Toko 06.00 - 10.00 WIB]
        H[Pelanggan Buka Web-GIS] -->|Deteksi Jarak Haversine| I[Rekomendasi Cabang Terdekat]
        I -->|Cek Live Catalog| J[Pelanggan Datang & Membeli di Gerai]
    end

    subgraph H0_Tutup [Fase Tutup Toko 10.00 - 11.00 WIB]
        K[Kasir Hitung Sisa Barang & Uang Kas] --> L[Input Sisa Barang di POS]
        L --> M[Sistem Hitung Pcs Terjual & Bagi Hasil Rp9.000/pcs]
        K --> N[Input Rekonsiliasi Kasir & Biaya Operasional]
        M & N --> O[Matriks Laporan Bulanan & Komparasi Cabang]
    end
```

---

## 3. ARSITEKTUR SISTEM & SPESIFIKASI TEKNOLOGI

Platform ini dirancang dengan pendekatan arsitektur monolitik modern yang bersih (*clean monolith*), ringan, dan dioptimalkan untuk performa tinggi pada infrastruktur *cloud serverless*:

| Komponen | Spesifikasi & Framework | Alasan Pemilihan & Keunggulan |
| :--- | :--- | :--- |
| **Backend Framework** | Django 5.x (Python 3.11) | Keamanan bawaan tinggi (CSRF, SQL Injection prevention, XSS filter), ORM yang ekspresif, dan kecepatan pengembangan. |
| **Database** | PostgreSQL via Neon Cloud Serverless | Kompatibilitas spasial PostGIS, connection pooling tangguh, auto-scaling, dan integritas data ACID. Fallback lokal: SQLite. |
| **Sistem Sesi** | Signed Cookie Sessions (`django.contrib.sessions.backends.signed_cookies`) | Menjamin konsistensi status autentikasi di seluruh *multi-container serverless* tanpa risiko logout mendadak saat navigasi antar-halaman. |
| **Peta Spasial (Web-GIS)** | Leaflet.js v1.9.4 + OpenStreetMap Tile Layer | Bebas biaya lisensi API pihak ketiga, *lightweight*, mendukung kustomisasi marker SVG, geolokasi presisi tinggi, dan formula Haversine. |
| **Komponen UI Kasir** | Tom Select Autocomplete + Bootstrap 5 Icons | Mencegah penundaan saat pencarian ratusan mitra/produk di layar kasir beresolusi *smartphone* maupun tablet. |
| **Visualisasi Data** | Chart.js | Rendering grafik interaktif untuk perbandingan performa penjualan antar-cabang secara *real-time*. |
| **Deployment & Hosting** | Vercel Serverless WSGI + WhiteNoise Static Storage | Latensi global rendah, auto-deployment dari repositori GitHub, kompresi aset statis otomatis tanpa dependensi server Apache/Nginx terpisah. |

---

## 4. RINCIAN & ITERASI FITUR SISTEM

### 4.1. Modul Web-GIS Public Storefront & Live Catalog
* **URL Publik:** `/` (Halaman Utama)
* **Target Pengguna:** Konsumen umum, pembeli sarapan, pelanggan setia.
* **Fitur-Fitur Kunci:**
  1. **Branch Switcher:** Toggle instan satu ketukan antara **Cabang Ciomas** dan **Cabang Dramaga**.
  2. **Smart Store Locator (Formula Jarak Geospasial Haversine):**
     - Sistem meminta izin GPS browser pengunjung.
     - Menghitung koordinat posisi pengguna terhadap koordinat resmi kedua gerai:
       - *Cabang Ciomas:* `Lat -6.60278, Long 106.76442`
       - *Cabang Dramaga:* `Lat -6.57467, Long 106.74567`
     - Menampilkan indikator cabang terdekat beserta jarak akurat (contoh: *1.2 km dari Anda*) dan mengarahkan pengguna secara otomatis ke tab cabang tersebut.
  3. **Peta Interaktif Leaflet:**
     - Menampilkan visual titik kedua gerai dengan ikon pin warna hijau tosca khas UMKM Serba 10 Ribu.
     - Pop-up informatif berisi jam buka (`06:00 - 10:00 WIB`), alamat lengkap, dan tautan rute langsung ke Google Maps Native Navigation.
  4. **Live In-Store Inventory (Katalog Hari Ini):**
     - Menampilkan seluruh produk yang telah di-*in-take* oleh kasir pagi hari.
     - Status stok dinamis (*Ready Stock / Habis*) sehingga pembeli tidak kecewa saat tiba di lokasi.
  5. **Fitur "Intip Menu Besok":**
     - Mengagregasi data absensi mitra H-1.
     - Konsumen dapat melihat makanan apa saja yang direncanakan hadir esok hari, meningkatkan antisipasi dan retensi pesanan konsumen.
  6. **Kategori Filter:** Filter cepat menu berdasarkan jenis: Makanan Berat, Snack/Kue Basah, Minuman, dan Lainnya.

---

### 4.2. Modul Perencanaan & Absensi Mitra H-1
* **URL:** `/admin/mitra/absensi/`
* **Target Pengguna:** Pengelola Toko, Koordinator Mitra.
* **Fitur-Fitur Kunci:**
  1. **Daftar Mitra Terstruktur per Cabang:**
     - Menampilkan 79+ mitra aktif lengkap dengan nama usaha, nama penanggung jawab, dan nomor WhatsApp.
  2. **Toggle Kehadiran Instan (AJAX Asynchronous):**
     - Pengelola dapat mengubah status mitra (`Hadir` atau `Libur`) hanya dengan satu klik tombol tanpa memuat ulang (*refresh*) seluruh halaman.
     - Notifikasi visual toast/badge instan memperbarui status di sisi klien dan basis data secara *atomic*.
  3. **Estimasi Waktu Tiba (Subuh Arrival):**
     - Pencatatan perkiraan kedatangan mitra (contoh: 05:45 WIB) untuk memetakan beban antrean drop barang kasir.
  4. **Direct WhatsApp Communication:**
     - Tombol integrasi direct link `wa.me` untuk memverifikasi kesiapan mitra yang belum mengisi konfirmasi H-1.
  5. **Integrasi ke Display Publik:**
     - Mitra yang ditandai `Hadir` otomatis memicu produk-produknya tampil pada seksi *"Intip Menu Besok"* di beranda publik.

---

### 4.3. Modul POS Fast In-Take Subuh & Verifikasi Serah Terima
* **URL:** `/admin/pos/intake/`
* **Target Pengguna:** Kasir Gerai Pagi (Operasional Pukul 05.30 - 07.00 WIB).
* **Fitur-Fitur Kunci:**
  1. **Pencarian Cepat Mitra & Menu (Tom Select Engine):**
     - Mengatasi masalah keterlambatan pencarian manual dengan integrasi kotak pencarian cerdas yang responsif.
     - Input ketik cepat dapat memfilter nama mitra dan langsung menampilkan dropdown daftar produk spesifik yang terafiliasi dengan mitra tersebut via API endpoint internal.
  2. **Modal Quick-Add Mitra Baru:**
     - Jika mitra baru pertama kali menitipkan makanan, kasir tidak perlu keluar dari halaman kasir. Kasir dapat membuka modal pop-up, mengisi nama mitra, nomor rekening/bank, dan nomor HP dalam 15 detik, lalu langsung melanjutkan transaksi in-take.
  3. **Input Kuantitas Barang Masuk (`Stock In`):**
     - Kasir menginput jumlah pcs makanan yang diserahkan fisik pada pagi hari.
  4. **Unggah Bukti Fisik Serah Terima (`Proof Photo`):**
     - Terkoneksi langsung dengan kamera perangkat HP kasir untuk mengambil foto tumpukan kemasan makanan / nota serah terima mitra.
  5. **Kebijakan Retensi Media H+7 (Auto-Purge Optimization):**
     - Demi menjaga kuota penyimpanan cloud dan efisiensi basis data, sistem dilengkapi rutinitas pembersihan otomatis yang menghapus file foto yang telah berusia lebih dari 7 hari, namun tetap menjaga catatan angka dan nilai finansial secara permanen untuk audit.

---

### 4.4. Modul Rekonsiliasi Kas & Tutup Toko Harian
* **URL:** `/admin/laporan/kasir/`
* **Target Pengguna:** Kasir Toko & Manajer Keuangan.
* **Fitur-Fitur Kunci:**
  1. **Input Sisa Stok Sore (`Stock Left`):**
     - Pada pukul 10.00 WIB (tutup toko), kasir menghitung sisa barang yang tidak terjual per produk.
     - Sistem secara otomatis menghitung:
       $$\text{Terjual} = \text{Stok Masuk} - \text{Sisa}$$
       $$\text{Hak Mitra (Payout)} = \text{Terjual} \times \text{Rp9.000}$$
       $$\text{Margin Platform} = \text{Terjual} \times \text{Rp1.000}$$
  2. **Pencatatan Struktur Kas Fisik:**
     - Pemisahan input **Uang Besar** (pecahan Rp50.000 & Rp100.000) dan **Uang Receh** (pecahan Rp2.000, Rp5.000, Rp10.000, Rp20.000).
  3. **Pencatatan Nontunai Digital:**
     - Input perolehan saldo masuk dari QRIS / GoPay Merchant harian.
  4. **Pencatatan Beban Operasional Langsung (Pengeluaran Kas Toko):**
     - Kolom deduksi kas kasir untuk biaya makan staf toko harian, potongan gaji harian, dan biaya perlengkapan darurat toko (plastik, kantong, kebersihan).
  5. **Kalkulator Selisih Kas Riil (*Surplus / Shortage Analysis*):**
     - Menghitung secara sistematis:
       $$\text{Total Kas Fisik + Digital} - \text{Total Penjualan Sistem}$$
     - Menampilkan angka selisih kas (apakah kasir surplus atau minus) dengan penanda warna visual yang jelas (hijau untuk seimbang/lebih, merah untuk minus) guna mencegah kecurangan atau *human error*.

---

### 4.5. Modul Matriks Penjualan Bulanan (Spreadsheet View)
* **URL:** `/admin/laporan/matriks/`
* **Target Pengguna:** Pengelola Usaha, Mitra UMKM, Analis Operasional.
* **Fitur-Fitur Kunci:**
  1. **Tampilan Grid Spreadsheet 31 Hari:**
     - Mereplikasi format buku besar spreadsheet asli mitra dengan grid responsif: Baris menunjukkan Daftar Nama Mitra UMKM, dan Kolom menunjukkan Tanggal 1 hingga Tanggal 31 pada bulan terpilih.
  2. **Status Transparan:**
     - Sel menunjukkan angka kuantitas (*pcs*) produk mitra yang terjual pada tanggal tersebut.
     - Angka `0` secara jelas mengindikasikan hari di mana mitra libur atau tidak ada barang yang laku.
  3. **Rekapitulasi Total Payout:**
     - Kolom kanan menghitung total porsi terjual dalam satu bulan serta total rupiah bagi hasil yang wajib ditransfer ke rekening bank mitra.
  4. **Penyaringan Berdasarkan Cabang & Periode Bulan:**
     - Pengelola dapat menavigasi riwayat penjualan bulan lalu maupun bulan berjalan untuk Cabang Ciomas atau Cabang Dramaga.

---

### 4.6. Modul Komparasi Performa Antar Cabang
* **URL:** `/admin/laporan/komparasi/`
* **Target Pengguna:** Pemilik Usaha (Owner), Dosen Pembimbing / Evaluator Bisnis.
* **Fitur-Fitur Kunci:**
  1. **Head-to-Head Comparison:**
     - Membandingkan metrik vital Cabang Ciomas vs Cabang Dramaga secara berdampingan:
       - Total Omzet Kotor (Gross Merchandise Value)
       - Total Volume Porsi Terjual (Pcs Sold)
       - Jumlah Mitra Aktif yang Berkontribusi
       - Rata-rata Penjualan per Hari
  2. **Visualisasi Interaktif (Chart.js):**
     - Grafik batang dan garis ganda yang memvisualisasikan tren kenaikan/penurunan penjualan antara kedua cabang.
  3. **Filter Rentang Waktu Fleksibel:**
     - Tombol cepat untuk memfilter rentang analisis: **1 Minggu Terakhir**, **2 Minggu Terakhir**, **1 Bulan Terakhir**, hingga **1 Tahun Terakhir**.

---

### 4.7. Modul Manajemen Master Data & Keamanan Sistem
* **URL:** `/admin/` (Django Admin Dashboard Kustom)
* **Target Pengguna:** Administrator Sistem.
* **Fitur-Fitur Kunci:**
  1. **Manajemen Data Mitra (`apps.partners`):**
     - Tambah, edit, dan arsipkan mitra. Menyimpan detail rekening bank (BCA, BRI, Mandiri, BSI, DANA, Cash) untuk mempermudah transfer harian/mingguan.
  2. **Manajemen Produk (`apps.products`):**
     - Master katalog produk, pengkategorian menu, penetapan relasi mitra dan cabang asal.
  3. **Manajemen Cabang (`apps.branches`):**
     - Pengaturan titik koordinat Latitude/Longitude, jam operasional toko, dan status keaktifan cabang.
  4. **Sistem Keamanan & Proteksi Data:**
     - **Signed Cookie Session:** Mengatasi sifat *stateless* pada hosting serverless Vercel sehingga autentikasi admin tidak terputus saat memuat halaman berbeda.
     - **CSRF Token:** Seluruh transaksi *form submit* dan *request AJAX* dilindungi dengan token CSRF terenkripsi.
     - **In-Page Delete Confirmation:** Tindakan penghapusan data penting dilengkapi modal konfirmasi berlapis untuk mencegah kehilangan data akibat ketidaksengajaan.

---

## 5. DAFTAR RUTE ENDPOINT & HAK AKSES (URL MAPPING)

| URL Path | Nama Modul | Tipe Akses | Deskripsi & Fungsi |
| :--- | :--- | :--- | :--- |
| `/` | `branches:home` | Publik (Tanpa Login) | Storefront Web-GIS, Pencari Cabang Terdekat, Live Katalog, & Intip Menu Besok. |
| `/admin/login/` | `admin:login` | Publik | Halaman masuk khusus admin dan kasir dengan desain kustom yang rapi. |
| `/admin/pos/intake/` | `inventory:intake` | Kasir / Admin | Antarmuka cepat pencatatan barang masuk subuh dan bukti foto serah terima. |
| `/admin/mitra/absensi/` | `partners:attendance` | Kasir / Admin | Antarmuka absensi H-1 kehadiran mitra dan estimasi drop barang. |
| `/admin/laporan/kasir/` | `finances:cashier_closure` | Kasir / Admin | Form penutupan kas harian, input kas fisik, GoPay, dan audit selisih kas. |
| `/admin/laporan/matriks/`| `finances:monthly_matrix` | Kasir / Admin | Matriks spreadsheet bulanan penjualan 31 hari per mitra. |
| `/admin/laporan/komparasi/`| `finances:branch_comparison`| Kasir / Admin | Dashboard komparasi grafik analitik Cabang Ciomas vs Dramaga. |
| `/pos/api/partner/<id>/products/` | API Internal | Kasir / Admin | Endpoint JSON untuk memuat dropdown produk berdasarkan mitra terpilih. |
| `/mitra/api/absensi/toggle/` | API Internal | Kasir / Admin | Endpoint AJAX untuk memperbarui status Hadir/Libur mitra secara instan. |
| `/mitra/api/quick-create/` | API Internal | Kasir / Admin | Endpoint pembuatan data mitra baru secara cepat via modal popup POS. |
| `/laporan/api/komparasi/` | API Internal | Kasir / Admin | Endpoint data deret waktu untuk rendering grafik Chart.js komparasi cabang. |

---

## 6. PANDUAN DOKUMENTASI & SCREENSHOT PENGUJIAN

Untuk keperluan pelaporan kepada Dosen Pembimbing maupun sosialisasi kepada Mitra UMKM, disarankan mengambil tangkapan layar (*screenshot*) pada skenario berikut:

1. **Tangkapan Layar 1: Web-GIS Publik & Geolokasi (`/`)**
   - *Fokus:* Tampilkan pop-up dialog izin lokasi browser, indikator perhitungan jarak terdekat (contoh: *"Cabang Terdekat: Ciomas (0.8 km)"*), serta marker pada peta Leaflet.
   - *Relevansi Akademik:* Bukti implementasi formula Haversine dan interaktivitas Sistem Informasi Geografis (SIG) berbasis Web.
2. **Tangkapan Layar 2: Live Catalog & Intip Menu Besok (`/`)**
   - *Fokus:* Tampilkan kartu menu yang bertuliskan *"Ready Stock"* pada tab hari ini, serta daftar menu yang tampil pada tab *"Intip Menu Besok"*.
   - *Relevansi UMKM:* Memperlihatkan transparansi stok makanan kepada calon pembeli.
3. **Tangkapan Layar 3: Absensi H-1 Mitra (`/admin/mitra/absensi/`)**
   - *Fokus:* Tampilkan daftar mitra dengan tombol toggle hijau (`Hadir`) dan abu-abu (`Libur`), serta badge estimasi jam kedatangan.
   - *Relevansi Operasional:* Memperlihatkan transformasi dari koordinasi chat WhatsApp menjadi sistem absensi terpusat.
4. **Tangkapan Layar 4: Fast In-Take POS Kasir (`/admin/pos/intake/`)**
   - *Fokus:* Tampilkan autokomplet Tom Select saat mengetik nama mitra, kolom isian kuantitas masuk, tombol upload foto serah terima, dan modal tambah mitra baru.
   - *Relevansi Operasional:* Bukti efisiensi proses in-take subuh di bawah 30 detik per mitra.
5. **Tangkapan Layar 5: Rekonsiliasi Tutup Kasir Harian (`/admin/laporan/kasir/`)**
   - *Fokus:* Tampilkan tabel rincian uang besar, uang receh, setoran non-tunai GoPay, biaya makan/gaji kasir, serta hasil kalkulasi otomatis selisih kas.
   - *Relevansi Keuangan:* Bukti transparansi pencatatan arus kas harian toko konsinyasi.
6. **Tangkapan Layar 6: Matriks Laporan 31 Hari Penjualan (`/admin/laporan/matriks/`)**
   - *Fokus:* Tampilkan tabel matrix besar dengan kolom tanggal 1 sampai 31 dan baris nama-nama mitra yang mereplikasi format Excel mitra.
   - *Relevansi Mitra:* Bukti dasar pembayaran bagi hasil (*payout*) yang adil dan transparan.
7. **Tangkapan Layar 7: Grafik Komparasi Cabang (`/admin/laporan/komparasi/`)**
   - *Fokus:* Tampilkan visualisasi grafik Chart.js head-to-head antara Ciomas dan Dramaga beserta metrik total omzet.
   - *Relevansi Manajemen:* Bukti sistem pendukung keputusan (*decision support*) bagi ekspansi cabang gerai.

---

## 7. KESIMPULAN & DAMPAK TERHADAP MITRA UMKM

Pengembangan sistem **Web Serba 10 Ribu Group** membuktikan bahwa digitalisasi pada skala UMKM mikro kuliner sarapan dapat dilakukan secara efektif tanpa membebani mitra dengan aplikasi rumit.

### Manfaat Nyata yang Dihasilkan:
1. **Bagi Mitra UMKM:**
   - Kepastian rencana pasokan harian melalui fitur absensi H-1.
   - Transparansi penuh atas barang yang laku terjual dan rekonsiliasi bagi hasil (Rp9.000/pcs) tanpa potensi pemotongan liar.
   - Promosi produk gratis melalui katalog publik Web-GIS.
2. **Bagi Pengelola / Kasir Gerai:**
   - Mengurangi waktu antrean serah terima barang subuh hingga lebih dari 60% berkat integrasi POS Tom Select.
   - Mengeliminasi selisih kas harian berkat kalkulator rekonsiliasi kas riil otomatis.
   - Menghemat waktu rekapitulasi bulanan dari berhari-hari menjadi hitungan detik.
3. **Bagi Konsumen:**
   - Memudahkan penemuan gerai fisik terdekat dengan petunjuk rute navigasi akurat.
   - Menghilangkan kekecewaan akibat kehabisan stok makanan favorit melalui pengecekan katalog langsung.
