# CONTEKAN data peta

File di folder ini adalah biner (gzip), jadi contekannya ditulis di sini.
Semua dibuat oleh `tools/build.py` + `tools/patch_base.py`; jangan diedit manual.
Bangun ulang: `bash tools/jalankan_semua.sh`. Validasi: `python3 tools/decode.py`.

| File | Ukuran | Isi |
|---|---|---|
| `base.dat` | ±2,6 MB | JSON (gzip) seluruh pulau: indeks chunk, garis pantai, provinsi, kabupaten, sungai, danau, jalan utama + graf rute, tempat, puncak, bandara, fasilitas, populasi, nama jalan |
| `dem.dat` | ±2,3 MB | DEM pulau 2048 × 1151, Int16 little-endian (meter), baris utara → selatan |
| `p/00.dat … p/27.dat` | ±1,3 MB/paket | 5.300 chunk detail (bangunan, jalan, sungai, area, fasilitas, populasi, DEM kota) |

## Proyeksi (harus sama di `index.html` dan `tools/build.py`)
Web Mercator terskala, pusat 140° BT, 4° LS, satuan meter adegan:
```
K  = cos(4°)
x  = (R·lon_rad − R·140°_rad) · K
y  = (R·ln(tan(π/4 + lat/2)) − R·ln(tan(π/4 − 2°))) · K       R = 6378137
jarak sebenarnya = jarak adegan × cos(lat) / K
```
Koordinat di `base.dat` dalam satuan 5 m (QB), di chunk dalam satuan 0,25 m (Q).

## Chunk (`p/NN.dat`)
Satu chunk = satu tile web-mercator zoom 12 (±9,8 km). Baris indeks di `base.chunks`:
`[tx, ty, paket, offset, panjang, jmlBangunan, jmlJalan, panjangJalan_m, jmlPOI, populasi, ukuranDEM, ox, oy]`.
Blob = gzip dari: `PPC2` · tabel string · DEM (0/33/65/129 sel, selisih zigzag) ·
bangunan (jumlah titik, tipe, tinggi×2, flag, [nama], titik selisih) ·
jalan (kelas, flag, nama, ref, titik) · sungai · area · garis lain · fasilitas · populasi.

### Kode kelas
- **Bangunan**: 0 umum · 1 rumah · 2 pondok · 3 komersial · 4 kantor/publik · 5 pendidikan · 6 kesehatan · 7 gereja · 8 masjid · 9 ibadah lain · 10 industri · 11 apartemen/hotel · 12 transportasi · 13 olahraga · 14 militer · 15 atap/garasi · 16 konstruksi
- **Jalan**: 0 tol · 1 trunk · 2 primer · 3 sekunder · 4 tersier · 5 desa · 6 permukiman · 7 lingkungan · 8 servis · 9 track · 10 setapak · 11 pembangunan; flag 1 jembatan · 2 terowongan · 4 satu arah · 8 tak beraspal · 16 penghubung · 32 bundaran
- **Fasilitas**: lihat `base.cats` (1 Rumah sakit … 32 Listrik & utilitas)
