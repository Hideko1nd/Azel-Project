# ================= CONTEKAN =================
# File ini: semua efek "hidup" selain daun, dipakai oleh buat_animasi.py.
#   - Peti emas & matahari : cahaya keemasan, sinar berputar, kilauan (glint)
#   - Iblis & bulan        : aura gelap + asap hitam mengalir ke belakang (kiri)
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
#    Pilihan: 15 | 30 <- dipakai sekarang | 50
# 3. Tebal asap hitam          -> cari  KUAT_ASAP
#    Pilihan: 0.6 (tipis) | 1.0 <- dipakai sekarang | 1.6 (pekat)
# 4. Warna asap                -> cari  WARNA_ASAP
#    Pilihan: (26,18,22) hitam-ungu <- sekarang | (10,10,10) hitam pekat | (40,10,10) merah darah
# 5. Arah asap (px/detik)      -> cari  ARAH_ASAP
#    Pilihan: (-60,-22) ke kiri-atas/belakang <- sekarang | (0,-50) lurus naik | (-90,0) datar
# 6. Berapa kali segel berputar per loop -> cari  PUTARAN_SEGEL
#    Pilihan: 6 <- sekarang (tiap 4 detik) | 3 (searah 120 derajat, tiap 8 detik)
# 7. Lama gerak berputar (detik)  -> cari  LAMA_PUTAR
#    Pilihan: 0.9 (cepat) | 1.4 <- sekarang | 2.0 (pelan)
# ============================================
import math, random
import numpy as np
from PIL import Image, ImageDraw

TAU = 2 * math.pi
KUAT_EMAS = 1.0             # GANTI: 0.6 | 1.0 <- sekarang | 1.5
JUMLAH_KILAU = 30           # GANTI: 15 | 30 <- sekarang | 50
KUAT_ASAP = 1.0             # GANTI: 0.6 | 1.0 <- sekarang | 1.6
WARNA_ASAP = (26, 18, 22)   # GANTI: (26,18,22) | (10,10,10) | (40,10,10)
ARAH_ASAP = (-60.0, -22.0)  # GANTI: (-60,-22) | (0,-50) | (-90,0)
PUTARAN_SEGEL = 6           # GANTI: 6 <- sekarang | 3
LAMA_PUTAR = 1.4            # GANTI: 0.9 | 1.4 <- sekarang | 2.0
EMAS = np.array([255, 188, 70], np.float32) / 255
TINTA = (62, 44, 28)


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
        rnd = random.Random(21)
        H, W = asli.shape[:2]

        # tekstur butiran kertas (dari area langit yang kosong)
        kos = asli[180:440, 1120:1380]
        self.butir = kos - blur(kos, 5)

        self._siapkan_segel(rnd)
        self._siapkan_alkimia()
        self._siapkan_emas(rnd)
        self._siapkan_gelap(rnd)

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
        # hapus isi segel, sisakan matahari di tengah
        k_ = np.hypot((xx - ecx) / (rx + 7), (yy - ecy) / (ry + 7))
        hapus = np.clip((1.0 - k_) / 0.03, 0, 1)
        rpus = np.hypot(xx - self.c[0], yy - self.c[1])
        hapus *= np.clip((rpus - 31) / 3, 0, 1)
        gh, gw = y1 - y0, x1 - x0
        isi = est[y0:y1, x0:x1] + self.butir[:gh, :gw]
        self.base[y0:y1, x0:x1] = reg * (1 - hapus[..., None]) + isi * hapus[..., None]
        # gambar ulang lingkaran (statis)
        L = self._garis_lingkaran()
        self.base[y0:y1, x0:x1] *= 1 - L[..., None] * (1 - np.array(TINTA, np.float32) / 255)

    def _kanvas_segel(self):
        x0, y0, x1, y1 = self.sg
        s = 4
        return Image.new("L", ((x1 - x0) * s, (y1 - y0) * s), 0), s

    def _garis_lingkaran(self):
        x0, y0, x1, y1 = self.sg
        im, s = self._kanvas_segel()
        d = ImageDraw.Draw(im)
        cx, cy, rx, ry = self.el
        d.ellipse([(cx - rx - x0) * s, (cy - ry - y0) * s, (cx + rx - x0) * s, (cy + ry - y0) * s],
                  outline=235, width=8)
        return np.asarray(im.resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32) / 255

    def _garis_bintang(self, phi):
        x0, y0, x1, y1 = self.sg
        im, s = self._kanvas_segel()
        d = ImageDraw.Draw(im)
        cx, cy = self.c
        R = 70.5
        for mulai in (-90, 90):
            pts = []
            for k in range(3):
                a = math.radians(mulai + 120 * k) + phi
                pts.append(((cx + R * math.cos(a) - x0) * s, (cy + R * math.sin(a) - y0) * s))
            d.line(pts + [pts[0]], fill=235, width=7, joint="curve")
        return np.asarray(im.resize((x1 - x0, y1 - y0), Image.LANCZOS)).astype(np.float32) / 255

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
        L = self._garis_bintang(phi)
        reg = frame[y0:y1, x0:x1]
        reg *= 1 - L[..., None] * (1 - np.array(TINTA, np.float32) / 255)
        # cahaya emas saat berputar + denyut halus saat diam
        cah = 0.10 + 0.55 * gerak
        screen(reg, EMAS, np.clip(blur(L, 3) * 2.2 * cah, 0, 1))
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
            Dr = putar_D(D, sudut, sx) if (sudut % 360 or sx != 1.0) else D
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
        self.peti_box = (X0, Y0, X1, Y1)
        self.peti = np.clip(blur(m, 2) * 1.6, 0, 1)
        # kilauan: titik-titik paling terang di peti
        terang = (m > 0) & (lum > np.percentile(lum[m > 0], 80))
        ys, xs = np.nonzero(terang)
        self.kilau = []
        for i in range(JUMLAH_KILAU):
            j = rnd.randrange(len(xs))
            n = rnd.choice([2, 3, 4, 6])
            self.kilau.append((X0 + xs[j], Y0 + ys[j], self.D / n, rnd.uniform(0, self.D / n),
                               rnd.uniform(0.7, 1.3), rnd.uniform(9, 20)))
        # bintang langit yang berkelip
        self.bintang = [(406, 50, 3), (431, 109, 4), (422, 192, 2), (517, 192, 3), (556, 92, 4)]
        # area sinar: di sekitar peti
        self.sinar_box = (140, 60, 1040, 720)
        x0, y0, x1, y1 = self.sinar_box
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        cx, cy = 580, 545
        self.s_r = np.hypot(xx - cx, yy - cy)
        self.s_th = np.arctan2(yy - cy, xx - cx)
        atas = np.clip(-(yy - cy) / (self.s_r + 1) + 0.35, 0, 1) ** 1.3
        self.s_fall = (np.clip((self.s_r - 70) / 60, 0, 1) * np.exp(-(self.s_r - 90) / 230) * atas)
        pm = np.zeros((y1 - y0, x1 - x0), np.float32)
        pm[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] = self.peti
        self.s_fall *= 1 - np.clip(blur(pm, 4) * 1.5, 0, 1)
        self.bloom = np.clip(blur(pm, 14) * 1.2, 0, 1)
        self.luar = 1 - 0.8 * np.clip(blur(pm, 2) * 1.3, 0, 1)   # cahaya di sekeliling, bukan menutupi peti
        # matahari di langit
        self.sun = (311.0, 135.0)
        self.sun_box = (60, 0, 640, 420)
        x0, y0, x1, y1 = self.sun_box
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        self.m_r = np.hypot(xx - self.sun[0], yy - self.sun[1])
        self.m_th = np.arctan2(yy - self.sun[1], xx - self.sun[0])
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
        # matahari kecil di peti
        self.sun2 = (615.0, 536.0)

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
        # sinar dari peti (berputar pelan, berkedip)
        x0, y0, x1, y1 = self.sinar_box
        pola = (np.clip(np.cos(18 * self.s_th + 2 * ph), 0, 1) ** 5 * 0.6
                + np.clip(np.cos(11 * self.s_th - 3 * ph + 1.3), 0, 1) ** 7 * 0.5)
        a = pola * self.s_fall * 0.85 * denyut + self.bloom * 0.65 * denyut * self.luar
        screen(frame[y0:y1, x0:x1], EMAS, np.clip(a * k, 0, 1))
        # kilap menyapu peti (2 kali per loop)
        X0, Y0, X1, Y1 = self.peti_box
        yy, xx = np.mgrid[0:Y1 - Y0, 0:X1 - X0].astype(np.float32)
        posisi = ((t / self.D * 2) % 1) * 1.8 - 0.4
        band = np.exp(-(((xx + 0.5 * yy) / (X1 - X0) - posisi) / 0.05) ** 2)
        screen(frame[Y0:Y1, X0:X1], np.array([1, 0.93, 0.7], np.float32), np.clip(band * self.peti * 0.45 * k, 0, 1))
        # matahari di peti: cahaya kecil berdenyut
        sx, sy = self.sun2
        bx0, by0 = int(sx - 60), int(sy - 60)
        yy, xx = np.mgrid[by0:by0 + 120, bx0:bx0 + 120].astype(np.float32)
        r = np.hypot(xx - sx, yy - sy)
        th = np.arctan2(yy - sy, xx - sx)
        a = (np.exp(-(r / 22) ** 2) * 0.35 + np.clip(np.cos(12 * th + 3 * ph), 0, 1) ** 4
             * np.exp(-r / 26) * np.clip((r - 10) / 6, 0, 1) * 0.5) * denyut
        screen(frame[by0:by0 + 120, bx0:bx0 + 120], EMAS, np.clip(a * k, 0, 1))
        # matahari di langit: lingkaran cahaya + sinar berputar + lidah api
        self._warp_matahari(frame, t)
        x0, y0, x1, y1 = self.sun_box
        dn = 0.8 + 0.2 * math.sin(3 * ph + 0.4)
        r = self.m_r
        a = np.exp(-(r / 150) ** 2) * 0.30 * dn
        a += (np.clip(np.cos(16 * self.m_th - 2 * ph), 0, 1) ** 6 * 0.22
              + np.clip(np.cos(9 * self.m_th + 3 * ph + 0.7), 0, 1) ** 8 * 0.16) \
            * np.clip((r - 85) / 30, 0, 1) * np.exp(-(r - 100) / 120) * dn
        screen(frame[y0:y1, x0:x1], EMAS, np.clip(a * k, 0, 1))

    def gambar_kilau(self, frame, t):
        for x, y, per, off, kuat, uk in self.kilau:
            u = ((t + off) % per) / min(1.1, per * 0.5)
            if u >= 1:
                continue
            s = math.sin(math.pi * u) ** 2 * kuat
            self._bintang4(frame, x, y, uk * (0.6 + 0.4 * s), s * KUAT_EMAS, u * 40)
        ph = TAU * t / self.D
        for i, (x, y, n) in enumerate(self.bintang):
            s = max(0.0, math.sin(n * ph + i * 1.7)) ** 3
            if s > 0.02:
                self._bintang4(frame, x, y, 16 * (0.5 + 0.5 * s), s * 0.8, 0)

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
        screen(reg, np.array([1, 0.95, 0.78], np.float32), np.clip(a * kuat, 0, 1))

    # ================= AURA GELAP: iblis & bulan =================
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
        # topeng bulan (abu-abu kebiruan)
        # bulan sabit = di dalam lingkaran luar, di luar lingkaran dalam
        yy, xx = np.mgrid[gy0:gy1, gx0:gx1].astype(np.float32)
        bulan = ((np.hypot(xx - 470, yy - 123) < 59) & (np.hypot(xx - 425.5, yy - 123) > 55)).astype(np.float32)
        self.topeng_tubuh = np.clip(blur(np.maximum(iblis, bulan * 0.9), 1), 0, 1)
        # aura: lingkaran gelap lembut di sekeliling tubuh
        self.aura_i = blur(iblis, 9)[::2, ::2] * 1.0
        self.aura_b = blur(bulan, 8)[::2, ::2] * 0.7
        # titik keluar asap: tepi tubuh
        def tepi(mm, n, bobot_kiri):
            e = mm - (blur(mm, 2) > 0.95)
            ys, xs = np.nonzero(e > 0.5)
            w = np.exp(-(xs - xs.mean()) / (xs.std() + 1) * bobot_kiri)
            w /= w.sum()
            idx = np.random.default_rng(5).choice(len(xs), n, p=w)
            return [(xs[i] / 2, ys[i] / 2) for i in idx]
        self.partikel = []
        for (titik, skala) in ((tepi(iblis, 1600, 0.6), 1.0), (tepi(bulan, 900, 0.4), 0.6)):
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
        dens += (self.aura_i * 0.40 + self.aura_b * 0.30) * denyut
        alpha = 1 - np.exp(-dens * 2.2 * KUAT_ASAP)
        al = np.asarray(Image.fromarray(alpha.astype(np.float32), "F").resize((gx1 - gx0, gy1 - gy0), Image.BILINEAR))
        al = np.clip(al, 0, 0.9)[..., None]
        reg = frame[gy0:gy1, gx0:gx1]
        reg[...] = reg * (1 - al) + np.array(WARNA_ASAP, np.float32) * al
        # tubuh iblis & bulan tetap utuh di depan asap
        tm = self.topeng_tubuh[..., None]
        reg[...] = reg * (1 - tm) + bersih[gy0:gy1, gx0:gx1] * tm
        # mata iblis menyala
        for ex, ey in ((613, 407), (628, 405)):
            nn = 9
            yy, xx = np.mgrid[-nn:nn + 1, -nn:nn + 1].astype(np.float32)
            a = np.exp(-(xx * xx + yy * yy) / 10) * (0.55 + 0.35 * math.sin(5 * ph + ex))
            screen(frame[ey - nn:ey + nn + 1, ex - nn:ex + nn + 1], np.array([1, 0.85, 0.35], np.float32), np.clip(a, 0, 1))
