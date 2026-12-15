# Design System: Warm Indonesian Morning Market

## Design Read & Dials
Membaca ini sebagai: **Hyperlocal Web-GIS Storefront & Live Morning Consignment Market** untuk pencari sarapan Bogor, dalam bahasa visual **Warm Indonesian Morning Market**, dial **ENERGY 2 / RHYTHM 2 / MOTION 2**.

- **Mode Permukaan Publik (`/`):** Hybrid *Operate + Persuade* (alat pencari cabang & pemindai stok langsung dengan kehangatan pasar sarapan lokal).
- **Mode Permukaan Staf (`/admin/pos/`, `/admin/mitra/`, `/admin/laporan/`):** *Operate* murni (kecepatan pemindaian tabel tinggi, kontras tegas, tanpa distraksi).

## Color Tokens & One-Line Reasons

| Token | Hex | Peran & Alasan Keputusan |
| :--- | :--- | :--- |
| `--bg-paper` | `#FAF8F5` | Latar halaman putih-beras hangat agar tidak terasa dingin seperti template dashboard SaaS abu-abu. |
| `--bg-subtle` | `#F3EFEA` | Permukaan sekunder untuk pengelompokan bilah filter, tab pasif, dan kanvas tiket menu tanpa foto. |
| `--surface-card` | `#FFFFFF` | Permukaan kartu utama dan panel kontrol yang bersih agar foto kuliner serta angka stok langsung menonjol. |
| `--border-warm` | `#E6E0D6` | Garis batas struktural tegas pengganti bayangan lembut berlebih (satu sistem elevasi bersih). |
| `--border-strong` | `#D5CCC0` | Garis batas aktif saat elemen di-hover atau pembatas tiket harga. |
| `--ink-primary` | `#181512` | Warna teks utama coklat-espresso gelap dengan rasio kontras >14:1 di atas kertas hangat dan putih. |
| `--ink-secondary` | `#5C554E` | Warna teks pendukung dan keterangan mitra dengan rasio kontras >6.8:1 (lulus ketat WCAG AA). |
| `--brand-red` | `#E52329` | Merah sinyal asli dari logo resmi Serba 10 Ribu Ciomas & Dramaga untuk aksi utama, pin aktif, dan stempel harga. |
| `--brand-red-dark` | `#C4191F` | Status hover/tekan pada tombol aksi utama merah dengan kontras putih tetap tajam. |
| `--brand-red-Tint` | `#FEF2F2` | Sorotan latar lembut khusus indikator cabang terpilih. |
| `--stock-green` | `#15803D` | Hijau daun pandan yang dikunci khusus untuk arti fungsional stok makanan tersedia (Ready) dan status gerai buka. |
| `--stock-green-bg` | `#ECFDF3` | Latar lencana ketersediaan stok aktif agar cepat dipindai mata dalam 1 detik. |
| `--warn-amber` | `#B45309` | Penanda stok menipis (sisa <= 5 porsi) agar pembeli segera bergegas. |

## Typography

1. **Display & Nominal Harga (`--font-display`):** `Bricolage Grotesque` (`600, 700, 800`)
   - *Alasan:* Karakter huruf yang tegas, hangat, dan khas papan pasar modern untuk judul utama, nama gerai, serta angka nominal `Rp10.000` (`font-variant-numeric: tabular-nums`).
2. **UI, Bacaan & Tabel (`--font-sans`):** `Plus Jakarta Sans` (`400, 500, 600, 700`)
   - *Alasan:* Keterbacaan tinggi pada ukuran kecil hingga sedang untuk daftar menu, nama mitra UMKM, pencarian, dan tabel operasional 78+ baris.
3. **Aturan Tipografi Ketat:**
   - Tanpa label eyebrow/kicker huruf kapital kecil di atas setiap judul (`craft-floor` ban).
   - Tanpa tanda pisah em-dash di seluruh salinan antarmuka (`antislop R-02`).
   - Panjang baris bacaan dibatasi maksimal `68ch`, `letter-spacing` judul tidak lebih rapat dari `-0.03em`.

## Layout & Signature Motifs

1. **Interactive Split Web-GIS Hub:**
   - Desktop menempatkan kolom pemilih gerai & deteksi GPS (5 kolom) berdampingan langsung dengan kanvas peta Leaflet interaktif (7 kolom) dalam satu bingkai terpadu.
   - Pergantian Ciomas ke Dramaga berjalan instan via JSON (`fetch` + `history.pushState` + `map.flyTo`) tanpa me-reload halaman.
2. **Motif Tiket Harga Seragam (`Rp10.000`):**
   - Setiap kartu menu menampilkan penanda tiket harga `Rp10.000` dan tombol taktil `+ Incar` yang masuk ke drawer **Daftar Incaran ke Gerai** (tersimpan per cabang di `localStorage`).
3. **Kanvas SVG Kuliner Terkurasi (`4:3`):**
   - Bila foto asli produk tersedia, tampilkan penuh (`object-cover`).
   - Bila produk belum memiliki foto (input cepat kasir subuh), tampilkan kanvas tiket kuliner berilustrasi garis geometris SVG kustom sesuai 4 kategori (`makanan_berat`, `snack`, `minuman`, `lainnya`) ditambah inisial mitra UMKM, tanpa emoji Unicode.
4. **Elevasi Tunggal:**
   - Kartu menggunakan garis batas tegas `1px solid var(--border-warm)` dengan radius konsisten `14px` (tanpa menumpuk border tipis di atas bayangan kabur lebar). Bayangan hanya dipakai pada elemen melayang (modal, drawer Daftar Incaran, dan popup peta).

## Motion & Interaction Engineering (`emil-design-eng`)

- **Kurva Easing Kustom:**
  - `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)` untuk respons UI instan.
  - `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` untuk bukaan sheet/drawer Daftar Incaran dan Detail Menu.
- **Durasi & Properti:**
  - Umpan balik tekan tombol: `transform: scale(0.97)` dalam `140ms var(--ease-out)`.
  - Pergantian filter/tab: `180ms var(--ease-out)` hanya pada `transform` dan `opacity`.
  - Bukaan drawer/modal: masuk `260ms var(--ease-drawer)` dari `scale(0.96)` atau `translateX(100%)` / `translateY(100%)` (tidak pernah dari `scale(0)`), keluar lebih cepat `190ms var(--ease-out)`.
- **Penjaga Perangkat & Aksesibilitas:**
  - Efek hover kartu dibungkus `@media (hover: hover) and (pointer: fine)` agar tidak lengket di layar sentuh.
  - `@media (prefers-reduced-motion: reduce)` mematikan pergerakan posisi dan menggantinya dengan transisi opasitas halus.
