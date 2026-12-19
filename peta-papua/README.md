# Peta Taktis Papua

Peta 3D interaktif Pulau Papua (Indonesia + Papua Nugini) bergaya layar misi intelijen:
terrain bergaris kontur, ±1,06 juta bangunan wireframe 3D, ±144 ribu ruas jalan beserta
namanya, batas provinsi & kabupaten, populasi, dan **detektor multifungsi**.

## Cara membuka di VS Code
1. Buka folder `peta-papua` di VS Code (**File → Open Folder…**).
2. Pasang ekstensi **Live Server**.
3. Klik kanan `index.html` → **Open with Live Server**.

Membuka `index.html` dengan dobel-klik **tidak bisa**, karena data di folder `data/`
dimuat lewat `fetch`. Internet hanya dibutuhkan untuk Three.js (cdnjs) dan font Google.

## Fitur
| Alat | Fungsi |
|---|---|
| **Info** | Klik bangunan → dosier: fungsi, tinggi, luas tapak, ± lantai, jalan terdekat, koordinat (desimal, DMS, UTM). Klik label provinsi/kabupaten/kota → profil wilayah (radar fasilitas, populasi). |
| **Pindai** | Detektor radius 250 m – 10 km: jumlah bangunan per fungsi, panjang jalan per kelas, semua nama jalan, fasilitas, populasi (Kontur), elevasi, fasilitas penting terdekat. |
| **Sapu** | Sorot satu kategori (sekolah, gereja, RS, SPBU, …) se-pulau dengan pilar cahaya + peringkat kabupaten & provinsi. |
| **Rute** | Rute lewat jaringan jalan OSM (jalan kaki / kendaraan, jalan satu arah), daftar jalan yang dilewati, perkiraan waktu, penampang elevasi. |
| **Ukur** | Jarak (haversine) dan luas poligon. |
| **Profil** | Penampang elevasi A → B. |
| **Mode** | Standar, Termal, Malam, Sonar (batimetri laut). |
| **Misi** | Tur briefing otomatis dengan narasi RX. |

Juga: pencarian kota/kampung/jalan/gedung/fasilitas, tombol kota cepat, simulasi keramaian,
hujan data, peta panas, dan tautan langsung `#nama-kota` (mis. `index.html#jayapura`).

Kontrol: seret = geser · klik kanan/Ctrl + seret = putar & miring · scroll = zoom ·
keyboard WASD/QE/RF/±, V = ganti mode, Esc = bersihkan.

## Mengubah tampilan
Blok **CONTEKAN** ada di paling atas `index.html`. Tekan **Ctrl+F** → cari `GANTI:`.

## Data
| Sumber | Isi | Lisensi |
|---|---|---|
| © kontributor OpenStreetMap (ekstrak download.openstreetmap.fr, Des 2026) | bangunan, jalan, nama, fasilitas, batas wilayah, sungai | ODbL |
| Mapzen Terrain Tiles di AWS (SRTM, GMTED, ETOPO1) | elevasi darat & kedalaman laut | lihat atribusi Terrain Tiles |
| Kontur Population (2026-12-01) | populasi heksagon H3 ±400 m | CC BY 4.0 |

Data disimpan sebagai teks base64 (`data/*.b64.txt`, ±52 MB) agar bisa dibuka dari hosting
apa pun; halaman hanya mengunduh bagian yang sedang dilihat (±6,7 MB saat mulai, ±1,7 MB per
paket kota). Format lengkapnya di `data/CONTEKAN.md`. Untuk membangun ulang data dari sumber
terbaru: `bash tools/jalankan_semua.sh` (lihat contekan di dalamnya).

## Catatan kejujuran data
- Tinggi bangunan tanpa tag OSM **diperkirakan** dari fungsi & luas tapak (ditandai "perkiraan").
- Populasi ditampilkan dari dua sumber: tag OSM (biasanya angka BPS) dan model Kontur.
  Keduanya bisa berbeda jauh, terutama di pegunungan.
- Jumlah fasilitas mengikuti apa yang sudah dipetakan relawan OSM; daerah yang belum
  banyak dipetakan akan tampak lebih sedikit.
- Simulasi keramaian adalah animasi, **bukan** data pergerakan orang sungguhan.
- Waktu tempuh rute hanya perkiraan kasar dari kecepatan rata-rata.
