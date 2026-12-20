// ================= CONTEKAN (script.js) =================
// File ini: semua gerakan & tombol halaman "Kunang-Kunang Harapan".
// Dipanggil dari index.html lewat <script src="script.js">.
//
// Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
//
// 1. Jumlah bintang      → cari  JUMLAH_BINTANG
//    Pilihan: 40 | 80 ← dipakai sekarang | 150
// 2. Kecepatan terbang   → cari  KECEPATAN
//    Pilihan: 0.3 pelan | 0.6 ← dipakai sekarang | 1.2 cepat
// 3. Lama kartu tampil   → cari  LAMA_KARTU
//    Pilihan: 2000 (2 detik) | 3000 ← dipakai sekarang | 5000 (5 detik)
// 4. Seberapa sering belok → cari  BELOK
//    Pilihan: 0.1 lurus | 0.3 ← dipakai sekarang | 0.8 zig-zag
//
// Urutan kode: 1 bintang → 2 buat kunang → 3 kartu → 4 terbang
//              → 5 simpan/muat → 6 tombol.
// Kalau tidak jalan: tekan F12 → tab Console untuk lihat baris yang salah.
// =========================================================

const JUMLAH_BINTANG = 80; // GANTI: jumlah bintang → 40 | 80 | 150
const KECEPATAN = 0.6;     // GANTI: kecepatan terbang → 0.3 | 0.6 | 1.2
const LAMA_KARTU = 3000;   // GANTI: lama kartu tampil (milidetik) → 2000 | 3000 | 5000
const BELOK = 0.3;         // GANTI: seberapa sering belok → 0.1 | 0.3 | 0.8

const input = document.getElementById('teks');
const kartu = document.getElementById('kartu');
let daftarKunang = [];

// 1. Buat bintang di latar
for (let i = 0; i < JUMLAH_BINTANG; i++) {
  const b = document.createElement('div');
  b.className = 'bintang';
  b.style.left = Math.random() * 100 + 'vw';
  b.style.top = Math.random() * 70 + 'vh';
  b.style.animationDelay = Math.random() * 3 + 's';
  document.body.appendChild(b);
}

// 2. Membuat satu kunang-kunang dari sebuah harapan
function buatKunang(harapan) {
  const el = document.createElement('div');
  el.className = 'kunang';
  document.body.appendChild(el);

  const k = {
    el: el,
    teks: harapan,
    x: window.innerWidth / 2,
    y: window.innerHeight - 160,
    arah: Math.random() * Math.PI * 2
  };
  el.addEventListener('click', () => tampilkanKartu(k.teks));
  daftarKunang.push(k);
}

// 3. Tampilkan kartu harapan (pakai textContent supaya aman)
let timer;
function tampilkanKartu(teks) {
  kartu.textContent = '“' + teks + '”';
  kartu.classList.add('tampil');
  clearTimeout(timer);
  timer = setTimeout(() => kartu.classList.remove('tampil'), LAMA_KARTU);
}

// 4. Gerakkan semua kunang-kunang terus-menerus
function terbang() {
  const lebar = window.innerWidth;
  const tinggi = window.innerHeight - 200;

  daftarKunang.forEach(k => {
    k.arah += (Math.random() - 0.5) * BELOK; // belok sedikit secara acak
    k.x += Math.cos(k.arah) * KECEPATAN;
    k.y += Math.sin(k.arah) * KECEPATAN;

    // pantul kalau kena tepi layar
    if (k.x < 10 || k.x > lebar - 20) k.arah = Math.PI - k.arah;
    if (k.y < 10 || k.y > tinggi) k.arah = -k.arah;
    k.x = Math.min(Math.max(k.x, 10), lebar - 20);
    k.y = Math.min(Math.max(k.y, 10), tinggi);

    k.el.style.left = k.x + 'px';
    k.el.style.top = k.y + 'px';
  });
  requestAnimationFrame(terbang);
}

// 5. Simpan & muat harapan dari browser
function simpan() {
  localStorage.setItem('harapan', JSON.stringify(daftarKunang.map(k => k.teks)));
}
JSON.parse(localStorage.getItem('harapan') || '[]').forEach(buatKunang);

// 6. Tombol-tombol
function lepaskan() {
  const harapan = input.value.trim();
  if (!harapan) return;
  buatKunang(harapan);
  simpan();
  tampilkanKartu(harapan);
  input.value = '';
}
document.getElementById('lepas').addEventListener('click', lepaskan);
input.addEventListener('keydown', e => { if (e.key === 'Enter') lepaskan(); });

document.getElementById('hapus').addEventListener('click', () => {
  daftarKunang.forEach(k => k.el.remove());
  daftarKunang = [];
  simpan();
});

terbang();
