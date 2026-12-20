# Kantor Mahasiswa · Asisten Serbaguna

Website kantor 3D bergaya game sandbox: 27 asisten AI untuk mahasiswa, upload file,
lantai B2 (ruang server), lantai B3 (ruang developer + Dev Console Rachel),
mode malam dengan UFO, mode jalan (avatar) dan mode bangun.

## Cara membuka di VS Code
1. Buka VS Code → **File → Open Folder…** → pilih folder `kantor-mahasiswa` ini.
2. Pasang ekstensi **Live Server** (VS Code akan menyarankannya otomatis).
3. Klik kanan `index.html` → **Open with Live Server**.

## Penting
- **Fitur AI** (asisten menjawab, Rachel, Kernel Kantor) hanya aktif saat halaman
  dibuka sebagai artifact di claude.ai. Di Live Server, tampilan kantor, mode jalan,
  mode bangun, mode malam, dan B2/B3 tetap jalan, tapi asisten tidak bisa menjawab.
- Di Live Server, file & dunia disimpan di browser (IndexedDB/localStorage).
- Butuh internet untuk font Google dan pembaca file (pdf.js, mammoth, SheetJS, JSZip).

## Mengubah tampilan & perilaku
Semua bagian yang bisa diganti ada di blok **CONTEKAN** paling atas `index.html`.
Tekan **Ctrl+F** lalu cari `GANTI:` untuk melompat ke tiap bagian.

## Dashboard Resnarkoba (`dashboard-resnarkoba/`)
Dashboard animasi "RESNARKOBA / RANTAI": 3 cincin data + 8 panel statistik yang
bergerak sendiri dalam putaran 10 detik (TENANG → NAIK → BERUNTUN → GANGGUAN → SURUT),
meniru tampilan video contoh. Satu file saja, tanpa server.

- **Buka:** klik dua kali `dashboard-resnarkoba/index.html`, atau di VS Code klik kanan →
  **Open with Live Server**.
- **Label persis video:** buka `index.html?preset=asli` (bawaan: `narkoba`, label Bahasa Indonesia).
- **Tombol:** Spasi = jeda · 1–5 = lompat fase · + / - = besar/kecil · 0 = ukuran awal · F = layar penuh.
- **Semua angka adalah simulasi.** Jangan memasukkan data perkara asli ke file ini
  kalau file akan dibagikan atau diunggah.
- Bagian yang bisa diganti ada di blok **CONTEKAN** paling atas file itu
  (Ctrl+F → `GANTI:`).
