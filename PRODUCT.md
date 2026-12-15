# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

1. **Pembeli Sarapan & Kudapan Bogor (Publik):** Warga sekitar, komuter pagi, dan mahasiswa IPB di koridor Ciomas dan Dramaga yang mengecek ketersediaan makanan pada pukul 05:30 s.d. 10:00 WIB sebelum berangkat membeli langsung ke gerai fisik terdekat.
2. **Kasir Gerai Subuh (Staf Operasional):** Operator di gerai fisik yang menerima titipan puluhan porsi makanan dari mitra UMKM pada jam padat subuh (05:30 s.d. 07:00 WIB) serta menghitung sisa barang dan rekonsiliasi uang kas saat tutup toko (10:00 WIB).
3. **Koordinator Mitra & Pemilik Usaha (Owner):** Pengelola yang merekap konfirmasi kehadiran mitra H-1, memantau matriks bagi hasil bulanan 31 hari, dan membandingkan performa cabang Ciomas serta Dramaga.

## Product Purpose

Platform Web-GIS pencari gerai fisik terdekat, pemantau stok makanan konsinyasi secara langsung, dan sistem kasir serah terima subuh untuk jaringan kuliner sarapan Serba 10 Ribu Group di Kabupaten Bogor. Keberhasilan diukur dari berkurangnya antrean pencatatan subuh di kasir, transparansi stok nyata bagi pelanggan sebelum datang ke toko, serta akurasi perhitungan bagi hasil harian dan bulanan tanpa rekap manual ulang.

## Positioning

Seluruh menu makanan berat, kue basah, roti, dan minuman titipan puluhan mitra UMKM lokal dijual dengan harga seragam Rp10.000 per porsi (Rp9.000 hak mitra UMKM, Rp1.000 margin operasional gerai), khusus pembelian langsung di gerai fisik dengan transparansi stok harian dan jadwal pasokan H-1 berbasis lokasi geospasial.

## Operating Context

- Gerai beroperasi setiap pagi pukul 06:00 s.d. 10:00 WIB (atau sampai habis).
- Dua titik gerai fisik aktif:
  - **Serba 10 Ribu Ciomas:** Jl. Raya Ciomas No. 320, Pagelaran, Kec. Ciomas, Kabupaten Bogor (`-6.60278, 106.76442`).
  - **Serba 10 Ribu Dramaga:** Jl. Raya Dramaga (Komplek Ruko Margajaya / Koridor Kampus IPB Dramaga), Kec. Dramaga, Kabupaten Bogor (`-6.57467, 106.74567`).
- Siklus operasional harian: Konfirmasi kehadiran mitra H-1 via koordinasi WhatsApp -> Serah terima barang masuk subuh beserta foto bukti fisik (retensi otomatis H+7) -> Penjualan langsung di toko -> Hitung sisa barang sore & rekonsiliasi kas fisik/QRIS.

## Capabilities and Constraints

- **Pembelian Murni Offline:** Sistem tidak melayani pengiriman (delivery order) maupun pembayaran daring; fitur daftar incaran di sisi pengunjung berfungsi murni sebagai catatan rencana belanja dan kalkulator estimasi porsi dikali Rp10.000 sebelum datang ke lokasi.
- **Arsitektur Teknis:** Django 5.x (Python), PostgreSQL (Neon Cloud) dengan fallback SQLite lokal, Leaflet.js + OpenStreetMap untuk peta Web-GIS dan kalkulasi jarak Haversine, Tom Select untuk input cepat kasir, ApexCharts untuk analitik cabang, serta deployment stateless di Vercel Serverless dengan sesi signed cookies.
- **Retensi Media Bukti Fisik H+7:** Foto bukti serah terima barang subuh dihapus otomatis secara batch per hari setelah melewati batas 7 hari pada pukul 23:59 WIB, sedangkan seluruh angka transaksi dan finansial tetap tersimpan permanen.
- **Stabilitas Portal Admin:** Seluruh fungsi CRUD Django Admin dan rute operasional internal di bawah `/admin/` wajib tetap utuh dan aman.

## Brand Commitments

- **Nama Resmi:** Serba 10 Ribu Group (Cabang Ciomas & Cabang Dramaga).
- **Aset Resmi Tersedia:**
  - `/media/Logo/Serba10ribuciomas.jpeg`
  - `/media/Logo/serba10ribudramaga.jpeg`
- **Suara Komunikasi:** Lugas, hangat, jujur khas pasar sarapan lokal Bogor, berbahasa Indonesia yang jelas tanpa istilah pemasaran berlebihan.

## Evidence on Hand

- Logo resmi Cabang Ciomas dan Cabang Dramaga di folder `media/Logo/`.
- Titik koordinat GPS resmi dan tautan Google Maps kedua gerai.
- Skema nyata bagi hasil konsinyasi (Rp10.000 harga pelanggan, Rp9.000 bagi hasil mitra, Rp1.000 margin gerai) dan struktur buku kas fisik harian (uang besar, uang receh, QRIS/GoPay, potongan gaji/makan/operasional).
- Tidak ada testimoni pelanggan tertulis maupun klaim angka pengguna fiktif; jangan pernah mengarang ulasan atau statistik pemasaran.

## Product Principles

1. **Kejujuran Stok di Atas Dekorasi:** Pelanggan membuka web di pagi hari untuk kepastian apakah makanan favoritnya masih tersedia di cabang terdekat dan apa yang akan hadir besok.
2. **Kecepatan Satu Tangan di Jam Sibuk:** Baik pembeli yang mengecek lewat ponsel maupun kasir yang menerima antrean mitra subuh harus dapat menyelesaikan tugasnya dalam hitungan detik.
3. **Bantu Rencana Kunjungan Fisik:** Setiap interaksi di halaman publik mengarahkan pengunjung menuju kunjungan nyata ke gerai fisik terdekat dengan rute dan estimasi belanja yang jelas.
4. **Transparansi Konsinyasi:** Perhitungan porsi masuk, sisa, terjual, dan hak mitra harus konsisten dan bebas selisih tersembunyi.

## Accessibility & Inclusion

- Target sentuh interaktif minimal `44x44px` untuk penggunaan ponsel satu tangan.
- Kontras warna minimal standar WCAG AA (`4.5:1` untuk teks bacaan normal, `3:1` untuk teks besar).
- Seluruh kontrol dapat dioperasikan penuh menggunakan papan ketik (`Tab`, `Enter`, `Escape`) dengan cincin fokus yang jelas, serta menghormati preferensi `prefers-reduced-motion`.
