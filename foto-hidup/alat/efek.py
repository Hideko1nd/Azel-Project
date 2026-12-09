# ================= CONTEKAN =================
# File ini: semua efek "hidup" selain daun, dipakai oleh buat_animasi.py.
#   - Peti emas            : berkilau seperti logam emas di tempat terang
#                            (pantulan cahaya menyapu, kerlip, glint)
#   - Matahari langit      : sinar berdenyut + lidah api (hanya di area matahari)
#   - Iblis                : aura gelap + asap hitam TIPIS mengalir ke belakang (kiri)
#   - Jubah 6 tengkorak    : HANYA kain yang berkibar (layer terpisah, tulang diam)
# PRINSIP: setiap efek hanya boleh mengubah piksel di zonanya sendiri.
# Zona itu dicatat (izin_statis + izin_dinamis) dan dicek oleh cek_piksel.py.
#   - Segel heksagram      : bintang berputar 60 derajat tiap beberapa detik,
#                            simbol planet bertukar posisi (tetap tegak)
#   - Simbol alkimia kiri  : segitiga berputar 180 derajat (bertukar tempat),
#                            simbol atas & bawah berputar seperti koin
#
# Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
#
# 1. Terang cahaya emas peti   -> cari  KUAT_EMAS
#    Pilihan: 0.6 (lembut) | 1.0 <- dipakai sekarang | 1.5 (menyilaukan)
# 2. Jumlah kilauan di peti    -> cari  JUMLAH_KILAU
#    Pilihan: 20 | 40 <- dipakai sekarang | 60
# 3. Tebal asap hitam          -> cari  KUAT_ASAP
#    Pilihan: 0.6 (tipis) <- dipakai sekarang | 1.0 (sedang) | 1.6 (pekat)
# 4. Warna asap                -> cari  WARNA_ASAP
#    Pilihan: (26,18,22) hitam-ungu <- sekarang | (10,10,10) hitam pekat | (40,10,10) merah darah
# 5. Arah asap (px/detik)      -> cari  ARAH_ASAP
#    Pilihan: (-60,-22) ke kiri-atas/belakang <- sekarang | (-40,-35) lebih naik | (-90,0) datar
# 6. Berapa kali segel berputar per loop -> cari  PUTARAN_SEGEL
#    Pilihan: 6 <- sekarang (tiap 4 detik) | 3 (searah 120 derajat, tiap 8 detik)
# 7. Lama gerak berputar (detik)  -> cari  LAMA_PUTAR
#    Pilihan: 0.9 (cepat) | 1.4 <- sekarang | 2.0 (pelan)
# 8. Kibaran jubah (px di ujung kain) -> cari  KIBAR_JUBAH
#    Pilihan: 0 (diam) | 2.5 (sepoi) | 4.5 <- sekarang (sedang) | 7 (kencang)
# ============================================
import math, os, random
import cv2
import numpy as np
from PIL import Image, ImageDraw

TAU = 2 * math.pi
KUAT_EMAS = 1.0             # GANTI: 0.6 | 1.0 <- sekarang | 1.5
JUMLAH_KILAU = 40           # GANTI: 20 | 40 <- sekarang | 60
KUAT_ASAP = 0.6             # GANTI: 0.6 <- sekarang | 1.0 | 1.6
WARNA_ASAP = (26, 18, 22)   # GANTI: (26,18,22) | (10,10,10) | (40,10,10)
ARAH_ASAP = (-60.0, -22.0)  # GANTI: (-60,-22) | (-40,-35) | (-90,0)
PUTARAN_SEGEL = 6           # GANTI: 6 <- sekarang | 3
LAMA_PUTAR = 1.4            # GANTI: 0.9 | 1.4 <- sekarang | 2.0
KIBAR_JUBAH = 4.5           # GANTI: 0 | 2.5 | 4.5 <- sekarang | 7
EMAS = np.array([255, 188, 70], np.float32) / 255
TINTA = (62, 44, 28)
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lapisan", "cache.npz")


# ---------------- alat bantu ----------------
def _box(a, r, ax):
    a = np.moveaxis(a, ax, 0)
    p = np.concatenate([np.repeat(a[:1], r + 1, 0), a, np.repeat(a[-1:], r, 0)], 0)
    c = np.cumsum(p, 0, dtype=np.float64)
    return np.moveaxis(((c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)).astype(np.float32), 0, ax)


def blur(a, s):
    """Blur mirip gaussian (3x box blur)."""
    r = max(1, int(round(s)))
    for _ in range(3):
        a = _box(_box(a, r, 0), r, 1)
    return a


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def screen(region, warna, a):
    """Campur cahaya (mode screen). region 0..255 float, a = HxW 0..1."""
    x = region / 255
    out = 1 - (1 - x) * (1 - warna[None, None, :] * a[..., None])
    region[...] = out * 255


def perkiraan_kertas(reg):
    """Tebak warna kertas di bawah tinta (tinta dihapus, sisanya diratakan)."""
    lum = reg.mean(2)
    w = (lum > blur(lum, 10) - 14).astype(np.float32)
    for _ in range(2):
        est = blur(reg * w[..., None], 9) / (blur(w, 9)[..., None] + 1e-4)
        w = (lum > est.mean(2) - 16).astype(np.float32)
    return blur(reg * w[..., None], 9) / (blur(w, 9)[..., None] + 1e-4)


def geser_sub(a, fx, fy):
    """Geser gambar kecil sejauh pecahan piksel (bilinear)."""
    p = np.pad(a, ((1, 1), (1, 1), (0, 0)))
    return (p[1:, 1:] * (1 - fx) * (1 - fy) + p[1:, :-1] * fx * (1 - fy)
            + p[:-1, 1:] * (1 - fx) * fy + p[:-1, :-1] * fx * fy)


def gelap_tempel(frame, D, cx, cy):
    """Tempel tinta (D = kegelapan 0..1 per kanal) berpusat di (cx, cy)."""
    h, w = D.shape[:2]
    x0f, y0f = cx - w / 2, cy - h / 2
    x0, y0 = int(math.floor(x0f)), int(math.floor(y0f))
    Ds = geser_sub(D, x0f - x0, y0f - y0)
    frame[y0:y0 + h + 1, x0:x0 + w + 1] *= (1 - Ds)


def tinta_dari(asli, est, x0, y0, x1, y1):
    reg = asli[y0:y1, x0:x1]
    D = np.clip(1 - reg / (est[y0:y1, x0:x1] + 1e-3), 0, 1)
    D[D < 0.07] = 0
    return D


def putar_D(D, sudut, skala_x=1.0):
    """Putar / pipihkan peta tinta; hasil diperbesar agar tak terpotong."""
    h, w = D.shape[:2]
    n = int(math.hypot(h, w)) + 4
    out = []
    for c in range(3):
        im = Image.fromarray(D[..., c].astype(np.float32), "F")
        can = Image.new("F", (n, n), 0.0)
        can.paste(im, ((n - w) // 2, (n - h) // 2))
        if abs(skala_x - 1) > 1e-3:
            sw = max(1, int(n * abs(skala_x)))
            can = can.resize((sw, n), Image.BILINEAR)
            c2 = Image.new("F", (n, n), 0.0)
            c2.paste(can, ((n - sw) // 2, 0))
            can = c2
        if abs(sudut) > 1e-3:
            can = can.rotate(sudut, resample=Image.BILINEAR)
        out.append(np.asarray(can))
    return np.clip(np.stack(out, 2), 0, 1)


def noise_tile(n, seed, pangkat=2.2):
    rng = np.random.default_rng(seed)
    fx = np.fft.fftfreq(n)[None, :]
    fy = np.fft.fftfreq(n)[:, None]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    spec = (rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))) / f ** (pangkat / 2 + 0.5)
    spec[0, 0] = 0
    z = np.real(np.fft.ifft2(spec))
    z = (z - z.mean()) / (z.std() + 1e-6)
    return z.astype(np.float32)


class Efek:
    def __init__(self, asli, detik, fps):
        """asli: latar 1920x1080 float32 (0..255)."""
        self.D = detik
        self.asli = asli
        self.base = asli.copy()
        self.lap = np.load(CACHE)            # hasil lapisan.py
        self.izin_statis = np.zeros(asli.shape[:2], bool)
        self.izin_dinamis = np.zeros(asli.shape[:2], bool)
        rnd = random.Random(21)
        H, W = asli.shape[:2]

        # tekstur butiran kertas (dari area langit yang kosong)
        kos = asli[180:440, 1120:1380]
        self.butir = kos - blur(kos, 5)

        self._siapkan_segel(rnd)
        self._siapkan_alkimia()
        self._siapkan_emas(rnd)
        self._siapkan_gelap(rnd)
        self._siapkan_jubah()

    # ================= SEGEL HEKSAGRAM (kanan atas) =================
    def _siapkan_segel(self, rnd):
        x0, y0, x1, y1 = 1660, 20, 1900, 262
        self.sg = (x0, y0, x1, y1)
        reg = self.asli[y0:y1, x0:x1]
        est = np.zeros_like(self.asli)
        est[y0:y1, x0:x1] = perkiraan_kertas(reg)
        self.c = (1780.8, 142.4)          # pusat bintang
        self.el = (1780.6, 144.0, 93.5, 96.5)  # lingkaran (cx, cy, rx, ry)
        # simbol planet: (cx, cy, setengah lebar, setengah tinggi)
        sim = [(1781, 60, 12, 14), (1846, 102, 14, 16), (1842, 190, 14, 16),
               (1782, 228, 11, 13), (1725, 199, 11, 17), (1711, 103, 12, 15)]
        # garis bintang & lingkaran asli -> dibuang dari potongan simbol
        V = [(1780, 71.2), (1725, 180.5), (1838.7, 178.2), (1723, 104.5), (1836.2, 102.5), (1782.5, 212.5)]
        seg = [(V[0], V[1]), (V[1], V[2]), (V[2], V[0]), (V[3], V[4]), (V[4], V[5]), (V[5], V[3])]
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dmin = np.full(xx.shape, 99.0, np.float32)
        for (ax, ay), (bx, by) in seg:
            vx, vy = bx - ax, by - ay
            u = np.clip(((xx - ax) * vx + (yy - ay) * vy) / (vx * vx + vy * vy), 0, 1)
            dmin = np.minimum(dmin, np.hypot(xx - ax - u * vx, yy - ay - u * vy))
        ecx, ecy, rx, ry = self.el
        rr = np.hypot((xx - ecx) / rx, (yy - ecy) / ry)
        dmin = np.minimum(dmin, np.abs(rr - 1) * (rx + ry) / 2)
        self.simbol = []
        for cx, cy, hw, hh in sim:
            a, b, c_, d = int(cx - hw), int(cy - hh), int(cx + hw), int(cy + hh)
            D = tinta_dari(self.asli, est, a, b, c_, d)
            D[dmin[b - y0:d - y0, a - x0:c_ - x0] < 2.3] = 0
            self.simbol.append(((a + c_) / 2, (b + d) / 2, D))
        # angkat simbol planet dari latar (garis bintang & lingkaran ASLI tetap)
        gh, gw = y1 - y0, x1 - x0
        isi = est[y0:y1, x0:x1] + self.butir[:gh, :gw]
        for sx, sy, D in self.simbol:
            h, w = D.shape[:2]
            a, b = int(round(sx - w / 2)), int(round(sy - h / 2))
            m = np.clip(blur((D.max(2) > 0).astype(np.float32), 1) * 2.5, 0, 1)[..., None]
            self.base[b:b + h, a:a + w] = self.base[b:b + h, a:a + w] * (1 - m) + isi[b - y0:b - y0 + h, a - x0:a - x0 + w] * m
        # layer bintang = tinta garis di dalam lingkaran (tanpa matahari tengah & lingkaran luar)
        rpus = np.hypot(xx - self.c[0], yy - self.c[1])
        zona = (rr < 0.9) & (rpus > 33)
        self.s_zona = np.clip(blur(zona.astype(np.float32), 1), 0, 1)[..., None]
        breg = self.base[y0:y1, x0:x1]
        self.s_D = np.clip(1 - breg / (est[y0:y1, x0:x1] + 1e-3), 0, 1) * self.s_zona
        self.s_D[self.s_D < 0.06] = 0
        self.s_polos = breg * (1 - self.s_zona) + isi * self.s_zona      # segel tanpa garis bintang
        self.s_pusat = (self.c[0] - x0, self.c[1] - y0)
        self.izin_statis[y0:y1, x0:x1] |= np.hypot((xx - ecx) / (rx + 14), (yy - ecy) / (ry + 14)) < 1

    def sudut_segel(self, t):
        """Sudut (radian) & kecepatan 0..1. Diam, lalu berputar 360/PUTARAN_SEGEL derajat."""
        P = self.D / PUTARAN_SEGEL
        k, sisa = divmod(t, P)
        mulai = P - LAMA_PUTAR
        u = smooth((sisa - mulai) / LAMA_PUTAR) if sisa > mulai else 0.0
        gerak = math.sin(math.pi * (sisa - mulai) / LAMA_PUTAR) if sisa > mulai else 0.0
        return TAU / PUTARAN_SEGEL * (k + u), gerak

    def gambar_segel(self, frame, t):
        x0, y0, x1, y1 = self.sg
        phi, gerak = self.sudut_segel(t)
        langkah = TAU / PUTARAN_SEGEL
        lokal = phi - langkah * math.floor(phi / langkah + 1e-9)
        reg = frame[y0:y1, x0:x1]
        if lokal > 1e-4:
            # bintang (tinta asli) diputar; mendekati akhir dibaurkan ke posisi asli
            M = cv2.getRotationMatrix2D(self.s_pusat, -math.degrees(lokal), 1.0)
            Dr = cv2.warpAffine(self.s_D, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
            baur = smooth((lokal / langkah - 0.86) / 0.14)
            Dm = Dr * (1 - baur) + self.s_D * baur
            reg[...] = reg * (1 - self.s_zona) + self.s_polos * self.s_zona * (1 - Dm)
            g = blur(Dm.mean(2), 3) * 2.0 * gerak
            screen(reg, EMAS, np.clip(g, 0, 1) * self.s_zona[..., 0])
        elif abs(phi % TAU) < 1e-6 or abs(phi % TAU - TAU) < 1e-6:
            # diam di posisi awal -> piksel asli 100%
            reg[...] = self.asli[y0:y1, x0:x1]
            return
        cx, cy = self.c
        for sx, sy, D in self.simbol:
            dx, dy = sx - cx, sy - cy
            nx = cx + dx * math.cos(phi) - dy * math.sin(phi)
            ny = cy + dx * math.sin(phi) + dy * math.cos(phi)
            gelap_tempel(frame, D, nx, ny)
            if gerak > 0.02:   # jejak cahaya pada simbol yang berpindah
                h, w = D.shape[:2]
                g = blur(D.mean(2), 2) * 1.6 * gerak
                gx, gy = int(nx - w / 2), int(ny - h / 2)
                screen(frame[gy:gy + h, gx:gx + w], EMAS, np.clip(g, 0, 1))

    # ================= SIMBOL ALKIMIA (kiri) =================
    def _siapkan_alkimia(self):
        x0, y0, x1, y1 = 60, 405, 160, 665
        reg = self.asli[y0:y1, x0:x1]
        est = np.zeros_like(self.asli)
        est[y0:y1, x0:x1] = perkiraan_kertas(reg)
        kotak = [(86, 418, 119, 490), (83, 506, 124, 596), (87, 611, 122, 653)]
        self.alk = []
        for a, b, c, d in kotak:
            D = tinta_dari(self.asli, est, a, b, c, d)
            self.alk.append(((a + c) / 2, (b + d) / 2, D))
            m = np.zeros((d - b, c - a), np.float32)
            m[2:-2, 2:-2] = 1
            m = blur(m, 1.5)[..., None]
            isi = est[b:d, a:c] + self.butir[:d - b, :c - a]
            self.base[b:d, a:c] = self.base[b:d, a:c] * (1 - m) + isi * m
        self.izin_statis[400:670, 50:160] = True

    def gambar_alkimia(self, frame, t):
        # 4 babak: segitiga putar 180 | atas koin | segitiga putar 180 | bawah koin
        P = self.D / 4
        k, sisa = divmod(t, P)
        k = int(k)
        mulai, lama = P - 2.0, 2.0
        u = smooth((sisa - mulai) / lama) if sisa > mulai else 0.0
        gerak = math.sin(math.pi * (sisa - mulai) / lama) if sisa > mulai else 0.0
        for i, (cx, cy, D) in enumerate(self.alk):
            sudut, sx = 0.0, 1.0
            if i == 1:
                putaran = (1 if k >= 1 else 0) + (1 if k >= 3 else 0)
                if k in (0, 2):
                    putaran += u
                sudut = 180 * putaran
                aktif = k in (0, 2)
            else:
                aktif = (i == 0 and k == 1) or (i == 2 and k == 3)
                if aktif:
                    sx = math.cos(TAU * u)
            if sudut % 360 == 0 and sx == 1.0:
                h, w = D.shape[:2]
                a, b = int(round(cx - w / 2)), int(round(cy - h / 2))
                frame[b:b + h, a:a + w] = self.asli[b:b + h, a:a + w]    # diam -> piksel asli
                continue
            Dr = putar_D(D, sudut, sx)
            gelap_tempel(frame, Dr, cx, cy)
            if aktif and gerak > 0.02:
                h, w = Dr.shape[:2]
                g = blur(Dr.mean(2), 3) * 1.8 * gerak
                gx, gy = int(cx - w / 2), int(cy - h / 2)
                screen(frame[gy:gy + h, gx:gx + w], EMAS, np.clip(g, 0, 1))

    # ================= CAHAYA EMAS: peti & matahari =================
    def _siapkan_emas(self, rnd):
        a = self.asli
        # topeng peti emas
        X0, Y0, X1, Y1 = 375, 462, 785, 690
        r, g, b = [a[Y0:Y1, X0:X1, i] for i in range(3)]
        lum = (r + g + b) / 3
        m = ((r > 150) & (g > 110) & (b < 125) & (r - b > 70)).astype(np.float32)
        m[672 - Y0:] = 0            # baris tongkat di bawah peti: bukan emas
        self.peti_box = (X0, Y0, X1, Y1)
        self.peti = np.clip(blur(m, 2) * 1.6, 0, 1)
        self.peti[673 - Y0:] = 0    # jangan merembes ke tongkat
        # kilauan: titik-titik paling terang di peti
        terang = (m > 0) & (lum > np.percentile(lum[m > 0], 80))
        ys, xs = np.nonzero(terang)
        self.kilau = []
        for i in range(JUMLAH_KILAU):
            j = rnd.randrange(len(xs))
            n = rnd.choice([2, 3, 4, 6])
            self.kilau.append((X0 + xs[j], Y0 + ys[j], self.D / n, rnd.uniform(0, self.D / n),
                               rnd.uniform(0.7, 1.3), rnd.uniform(7, 15)))
        pk = np.zeros(self.asli.shape[:2], np.float32)
        pk[Y0:Y1, X0:X1] = m
        self.izin_statis |= cv2.dilate((pk > 0).astype(np.uint8), np.ones((41, 41), np.uint8)) > 0
        # tongkat & tengkorak di sekitar peti tidak boleh ikut berkilau
        lum_all = self.asli.mean(2)
        bukan_emas = np.ones(self.asli.shape[:2], np.float32)
        bukan_emas[Y0 - 20:Y1 + 20, X0 - 20:X1 + 20] = 1 - (pk[Y0 - 20:Y1 + 20, X0 - 20:X1 + 20] > 0)
        self.peti_lindung = np.ones(self.asli.shape[:2], np.float32)
        tongkat = np.zeros_like(bukan_emas)
        tongkat[668:700, :] = 1
        lind = np.clip(blur((tongkat * bukan_emas).astype(np.float32), 1) * 3, 0, 1)
        skull = self.lap["tulang_depan"].astype(np.float32)
        self.peti_lindung = 1 - np.maximum(lind, skull)
        self.peti_lindung[Y0:Y1, X0:X1] = np.where(pk[Y0:Y1, X0:X1] > 0, 1, self.peti_lindung[Y0:Y1, X0:X1])
        # kilau logam: bagian timbul yang terang memantulkan cahaya paling kuat
        L = lum / 255
        self.timbul = np.clip((L - 0.55) / 0.3, 0, 1) * self.peti
        self.pinggir = np.clip(blur(self.peti, 5) * 1.3, 0, 1) * (1 - self.peti)   # pendar tipis di luar peti
        hh, ww = Y1 - Y0, X1 - X0
        yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        self.p_u1 = (xx + 0.55 * yy) / ww
        self.p_u2 = (xx - 0.35 * yy) / ww
        self.p_noise = noise_tile(256, 9, 0.8)
        # matahari di langit
        self.sun = (311.0, 135.0)
        self.sun_box = (60, 0, 640, 420)
        x0, y0, x1, y1 = self.sun_box
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        self.m_r = np.hypot(xx - self.sun[0], yy - self.sun[1])
        self.m_th = np.arctan2(yy - self.sun[1], xx - self.sun[0])
        mh = self.lap["matahari"][y0:y1, x0:x1].astype(np.float32)
        self.m_lapis = np.clip(blur(mh, 1), 0, 1) * np.clip((124 - self.m_r) / 6, 0, 1)
        self.m_halo = np.exp(-(self.m_r / 80) ** 2) * np.clip((124 - self.m_r) / 30, 0, 1)
        self.izin_statis[y0:y1, x0:x1] |= self.m_r < 126
        # warp lidah api untuk sinar matahari
        self.w_box = (190, 15, 432, 257)
        x0, y0, x1, y1 = self.w_box
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        self.w_xx, self.w_yy = xx - x0, yy - y0
        dx, dy = xx - self.sun[0], yy - self.sun[1]
        self.w_r = np.hypot(dx, dy) + 1e-3
        self.w_ux, self.w_uy = dx / self.w_r, dy / self.w_r
        self.w_th = np.arctan2(dy, dx)
        self.w_wt = np.clip((self.w_r - 50) / 12, 0, 1) * np.clip((118 - self.w_r) / 12, 0, 1)

    def _warp_matahari(self, frame, t):
        x0, y0, x1, y1 = self.w_box
        src = self.asli[y0:y1, x0:x1]
        ph = TAU * t / self.D
        tang = 1.8 * np.sin(self.w_r / 9 - 6 * ph + 3 * self.w_th) * self.w_wt
        rad = 1.4 * np.sin(self.w_r / 6 - 8 * ph + 5 * self.w_th) * self.w_wt
        sx = np.clip(self.w_xx - (rad * self.w_ux - tang * self.w_uy), 0, x1 - x0 - 1.001)
        sy = np.clip(self.w_yy - (rad * self.w_uy + tang * self.w_ux), 0, y1 - y0 - 1.001)
        xi, yi = sx.astype(np.int32), sy.astype(np.int32)
        fx, fy = (sx - xi)[..., None], (sy - yi)[..., None]
        m = np.clip((self.w_r - 44) / 6, 0, 1) * np.clip((124 - self.w_r) / 6, 0, 1)
        m = m[..., None]
        frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1 - m) + m * (src[yi, xi] * (1 - fx) * (1 - fy) + src[yi, xi + 1] * fx * (1 - fy)
                               + src[yi + 1, xi] * (1 - fx) * fy + src[yi + 1, xi + 1] * fx * fy)

    def gambar_emas(self, frame, t):
        ph = TAU * t / self.D
        k = KUAT_EMAS
        denyut = 0.75 + 0.15 * math.sin(4 * ph) + 0.10 * math.sin(7 * ph + 1)
        # PETI EMAS: seperti logam emas di tempat terang -> pantulan cahaya bergerak
        X0, Y0, X1, Y1 = self.peti_box
        reg = frame[Y0:Y1, X0:X1]
        pk, hl = self.peti, self.timbul
        # warna emas lebih kaya & sedikit berdenyut terang-redup
        tint = np.array([1.10, 1.00, 0.74], np.float32)
        kuat = (0.30 + 0.06 * math.sin(3 * ph)) * k
        reg[...] = reg * (1 - pk[..., None] * kuat) + np.minimum(reg * tint * 1.08, 255) * pk[..., None] * kuat
        # dua pantulan lebar yang menyapu permukaan (arah & kecepatan berbeda)
        pos1 = ((t / self.D * 3) % 1) * 1.9 - 0.45
        pos2 = 1.45 - ((t / self.D * 2 + 0.5) % 1) * 1.9
        b1 = np.exp(-((self.p_u1 - pos1) / 0.09) ** 2)
        b2 = np.exp(-((self.p_u2 - pos2) / 0.035) ** 2)
        # kerlip halus di bagian timbul (tekstur bergeser pelan)
        n = self.p_noise
        sx = int(256 * 2 * t / self.D) % 256
        nt = np.roll(n, -sx, 1)
        hh, ww = pk.shape
        nt = np.tile(nt, (hh // 256 + 1, ww // 256 + 1))[:hh, :ww]
        kerlip = np.clip(nt - 1.3, 0, 1) * 1.6
        a = (b1 * (0.18 * pk + 0.55 * hl) + b2 * (0.10 * pk + 0.65 * hl) + kerlip * hl * 0.5
             + hl * (0.10 + 0.05 * math.sin(5 * ph)))
        screen(reg, np.array([1.0, 0.92, 0.66], np.float32), np.clip(a * k, 0, 1))
        # pendar keemasan tipis di sekeliling peti (tidak mengenai tongkat/tengkorak)
        lin = self.peti_lindung[Y0:Y1, X0:X1]
        screen(reg, EMAS, np.clip(self.pinggir * lin * (0.30 + 0.08 * math.sin(4 * ph)) * k, 0, 1))
        # matahari di langit: sinar (tinta asli) berdenyut + lidah api, hanya di area matahari
        self._warp_matahari(frame, t)
        x0, y0, x1, y1 = self.sun_box
        dn = 0.5 + 0.5 * math.sin(3 * ph + 0.4)
        a = self.m_lapis * (0.10 + 0.22 * dn) + self.m_halo * (0.06 + 0.10 * dn)
        screen(frame[y0:y1, x0:x1], EMAS, np.clip(a * k, 0, 1))

    def gambar_kilau(self, frame, t):
        for x, y, per, off, kuat, uk in self.kilau:
            u = ((t + off) % per) / min(1.1, per * 0.5)
            if u >= 1:
                continue
            s = math.sin(math.pi * u) ** 2 * kuat
            self._bintang4(frame, x, y, uk * (0.6 + 0.4 * s), s * KUAT_EMAS, u * 40)

    def _bintang4(self, frame, x, y, ukuran, kuat, sudut):
        n = int(ukuran) + 2
        yy, xx = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float32)
        c, s_ = math.cos(math.radians(sudut)), math.sin(math.radians(sudut))
        u = xx * c + yy * s_
        v = -xx * s_ + yy * c
        a = (np.exp(-(u / 1.1) ** 2) * np.exp(-np.abs(v) / (ukuran * 0.35))
             + np.exp(-(v / 1.1) ** 2) * np.exp(-np.abs(u) / (ukuran * 0.35))
             + 0.5 * np.exp(-(u * u + v * v) / (ukuran * 0.12) ** 2))
        x, y = int(x), int(y)
        reg = frame[y - n:y + n + 1, x - n:x + n + 1]
        if reg.shape[:2] != a.shape:
            return
        a = a * self.peti_lindung[y - n:y + n + 1, x - n:x + n + 1]
        screen(reg, np.array([1, 0.95, 0.78], np.float32), np.clip(a * kuat, 0, 1))

    # ================= AURA GELAP: iblis =================
    def _siapkan_gelap(self, rnd):
        a = self.asli
        self.g_box = (120, 0, 720, 560)          # area asap (skala penuh)
        gx0, gy0, gx1, gy1 = self.g_box
        H2, W2 = (gy1 - gy0) // 2, (gx1 - gx0) // 2
        self.H2, self.W2 = H2, W2
        # topeng iblis (bulu hitam di atas peti)
        X0, Y0, X1, Y1 = 440, 340, 660, 514
        reg = a[Y0:Y1, X0:X1]
        lum = reg.mean(2)
        m = (lum < 105).astype(np.float32)
        m = (blur(m, 1) > 0.35).astype(np.float32)
        iblis = np.zeros((gy1 - gy0, gx1 - gx0), np.float32)
        iblis[Y0 - gy0:Y1 - gy0, X0 - gx0:X1 - gx0] = m
        self.topeng_tubuh = np.clip(blur(iblis, 1), 0, 1)
        # aura: lingkaran gelap lembut di sekeliling tubuh
        self.aura_i = blur(iblis, 9)[::2, ::2] * 1.0
        # titik keluar asap: tepi tubuh
        def tepi(mm, n, bobot_kiri):
            e = mm - (blur(mm, 2) > 0.95)
            ys, xs = np.nonzero(e > 0.5)
            w = np.exp(-(xs - xs.mean()) / (xs.std() + 1) * bobot_kiri)
            w /= w.sum()
            idx = np.random.default_rng(5).choice(len(xs), n, p=w)
            return [(xs[i] / 2, ys[i] / 2) for i in idx]
        self.partikel = []
        for (titik, skala) in ((tepi(iblis, 1600, 0.6), 1.0),):
            for (px, py) in titik:
                L = rnd.uniform(2.4, 4.4)
                self.partikel.append(dict(
                    x=px, y=py, b=rnd.uniform(0, self.D), L=L, sk=skala,
                    vx=ARAH_ASAP[0] / 2 * rnd.uniform(0.6, 1.4), vy=ARAH_ASAP[1] / 2 * rnd.uniform(0.6, 1.5),
                    f1=rnd.uniform(0.8, 2.0), f2=rnd.uniform(0, TAU), am=rnd.uniform(3, 9),
                    a=rnd.uniform(0.10, 0.22)))
        self.blob = {}
        for r in range(1, 40):
            yy, xx = np.mgrid[-2 * r:2 * r + 1, -2 * r:2 * r + 1].astype(np.float32)
            self.blob[r] = np.exp(-(xx * xx + yy * yy) / (r * r)).astype(np.float32)
        self.noise = noise_tile(256, 3, 1.5)

    def gambar_gelap(self, frame, t, bersih):
        gx0, gy0, gx1, gy1 = self.g_box
        H2, W2 = self.H2, self.W2
        ph = TAU * t / self.D
        dens = np.zeros((H2, W2), np.float32)
        for p in self.partikel:
            age = (t - p["b"]) % self.D
            if age > p["L"]:
                continue
            u = age / p["L"]
            x = p["x"] + p["vx"] * age + p["am"] * math.sin(age * p["f1"] + p["f2"]) * u
            y = p["y"] + p["vy"] * age + p["am"] * 0.6 * math.cos(age * p["f1"] * 1.3 + p["f2"]) * u
            y += 5 * math.sin(x / 9 + TAU * 3 * t / self.D) * u        # liukan asap
            r = int(min(39, 1.5 + age * 4.2 * p["sk"]))
            al = p["a"] * min(1.0, age / 0.35) * (1 - u) ** 1.4
            bl = self.blob[r]
            xi, yi = int(x), int(y)
            a0, b0 = xi - 2 * r, yi - 2 * r
            a1, b1 = a0 + bl.shape[1], b0 + bl.shape[0]
            ca, cb = max(0, a0), max(0, b0)
            cc, cd = min(W2, a1), min(H2, b1)
            if cc <= ca or cd <= cb:
                continue
            dens[cb:cd, ca:cc] += al * bl[cb - b0:cd - b0, ca - a0:cc - a0]
        # tekstur asap (bergerak ke kiri-atas, ikut loop)
        n = self.noise
        sx = int(256 * 3 * t / self.D) % 256
        sy = int(256 * 1 * t / self.D) % 256
        tile = np.roll(np.roll(n, -sy, 0), -sx, 1)
        rep = np.tile(tile, (H2 // 256 + 1, W2 // 256 + 1))[:H2, :W2]
        dens *= np.clip(0.55 + 0.75 * rep, 0.05, 2.0)
        denyut = 0.8 + 0.2 * math.sin(3 * ph)
        dens += self.aura_i * 0.40 * denyut
        alpha = 1 - np.exp(-dens * 2.2 * KUAT_ASAP)
        al = np.asarray(Image.fromarray(alpha.astype(np.float32), "F").resize((gx1 - gx0, gy1 - gy0), Image.BILINEAR))
        al = np.clip(al, 0, 0.9)
        al[al < 1.5 / 255] = 0
        self.izin_dinamis[gy0:gy1, gx0:gx1] |= al > 0
        al = al[..., None]
        reg = frame[gy0:gy1, gx0:gx1]
        reg[...] = reg * (1 - al) + np.array(WARNA_ASAP, np.float32) * al
        # tubuh iblis tetap utuh di depan asap
        tm = self.topeng_tubuh[..., None]
        reg[...] = reg * (1 - tm) + bersih[gy0:gy1, gx0:gx1] * tm
        # mata iblis menyala
        for ex, ey in ((613, 407), (628, 405)):
            nn = 9
            yy, xx = np.mgrid[-nn:nn + 1, -nn:nn + 1].astype(np.float32)
            a = np.exp(-(xx * xx + yy * yy) / 10) * (0.55 + 0.35 * math.sin(5 * ph + ex))
            screen(frame[ey - nn:ey + nn + 1, ex - nn:ex + nn + 1], np.array([1, 0.85, 0.35], np.float32), np.clip(a, 0, 1))
            self.izin_dinamis[ey - nn:ey + nn + 1, ex - nn:ex + nn + 1] = True


    # ================= JUBAH BERKIBAR (per layer) =================
    def _siapkan_jubah(self):
        L = self.lap
        self.j_plate = L["plate"].astype(np.float32)          # latar bersih (sudah di-inpaint)
        self.j_lubang = L["lubang"]
        self.j_tulang = L["tulang_depan"]
        H, W = self.j_lubang.shape
        self.jubah = []
        urutan = [3, 0, 1, 2, 4, 5]                            # jubah tengkorak paling belakang dulu
        for i in urutan:
            inti = L["jubah"][i].astype(bool)
            # layer kain ikut membawa garis tepinya (2 px), tanpa tulang di depannya
            m = (cv2.dilate(inti.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & self.j_lubang
            ys, xs = np.nonzero(inti)
            pad = 18
            x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
            x1, y1 = min(W, xs.max() + pad), min(H, ys.max() + pad)
            mc = m[y0:y1, x0:x1].astype(np.float32)
            rgb = self.asli[y0:y1, x0:x1] * mc[..., None]
            # jangkar = tulang di sekitar + garis bahu (kain tak bergerak di sana)
            ytop = ys.min()
            jangkar = self.j_tulang[y0:y1, x0:x1].copy()
            jangkar[: max(1, ytop - y0 + 10)] = True
            d = cv2.distanceTransform((~jangkar).astype(np.uint8), cv2.DIST_L2, 5)
            hh = ys.max() - ytop
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            w = smooth_arr((d - 3) / 34) * smooth_arr((yy - ytop) / (0.40 * hh))
            w = blur(w.astype(np.float32), 3)
            # titik bahu: tepi kanan atas kain
            atas = ys < ytop + 15
            bx, by = xs[atas].max() - 6, ytop
            ds = np.hypot(xx - bx, yy - by)
            self.jubah.append(dict(box=(x0, y0, x1, y1), rgb=rgb.astype(np.float32), a=mc, w=w.astype(np.float32),
                                   ds=ds.astype(np.float32), f=1.3 * i, gx=(xx - x0).astype(np.float32), gy=(yy - y0).astype(np.float32)))
            self.izin_statis[y0:y1, x0:x1] |= w > 0.001
            diam = np.zeros((H, W), bool)
            diam[y0:y1, x0:x1] = w < 0.06
            self.j_diam = (self.j_diam | (diam & m)) if hasattr(self, "j_diam") else (diam & m)
        self.izin_statis |= self.j_lubang

    def gambar_jubah(self, frame, t, angin):
        lub = self.j_lubang
        frame[lub] = self.j_plate[lub]                         # 1) latar bersih di balik kain
        if KIBAR_JUBAH <= 0:
            frame[lub] = self.asli[lub]
            return
        ph = TAU * t / self.D
        A = KIBAR_JUBAH * (0.6 + 0.4 * angin)
        for j in self.jubah:                                   # 2) tiap kain digerakkan sendiri
            x0, y0, x1, y1 = j["box"]
            w, ds, f = j["w"], j["ds"], j["f"]
            gel = (0.65 * np.sin(ds / 16 - 29 * ph + f) + 0.25 * np.sin(ds / 7 - 43 * ph + 2 * f)
                   + 0.20 * np.sin(j["gy"] / 10 - 19 * ph + f))
            dorong = 0.55 * (0.6 + 0.4 * math.sin(2 * ph + f))      # angin ke kiri (belakang)
            DX = A * w * (gel - dorong)
            DY = A * w * (0.35 * np.cos(ds / 12 - 29 * ph + 1.3 * f) - 0.15 * angin)
            mx, my = j["gx"] - DX, j["gy"] - DY
            rgb = cv2.remap(j["rgb"], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
            a = cv2.remap(j["a"], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[..., None]
            reg = frame[y0:y1, x0:x1]
            reg[...] = reg * (1 - a) + rgb
        tl = self.j_tulang | self.j_diam                       # 3) tulang & kain yang tak bergerak: piksel asli
        frame[tl] = self.asli[tl]


def smooth_arr(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)
