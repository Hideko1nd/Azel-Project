# ================= CONTEKAN =================
# File ini: "rig" tengkorak ala game (cut-out + gerak lentur seperti ragdoll).
# Tiap tengkorak dipotong per bagian (kepala, paha, betis, telapak),
# lalu digerakkan di sendinya. Kaki memakai IK (inverse kinematics):
# telapak diangkat bergantian, lutut menekuk sendiri -> melangkah di tempat.
# Posisi & susunan gambar TIDAK berubah; hanya bagian tubuh yang bergerak.
#
# Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
#
# 1. Tinggi angkat kaki (px)   -> cari  ANGKAT_KAKI
#    Pilihan: 5 (pelan) | 8 <- dipakai sekarang | 12 (tegap)
# 2. Lama satu langkah (detik) -> cari  LANGKAH
#    Pilihan: 0.8 (cepat) | 1.0 <- dipakai sekarang | 1.5 (lambat)   (24 harus habis dibagi)
# 3. Anggukan kepala (derajat) -> cari  ANGGUK
#    Pilihan: 2 | 4 <- dipakai sekarang | 7 (lebay, lucu)
# 4. Kelenturan ragdoll        -> cari  LENTUR
#    Pilihan: 0 (kaku) | 1.0 <- dipakai sekarang | 2.0 (sangat goyang)
# 5. Titik sendi tiap tengkorak -> cari  TENGKORAK_RIG
# ============================================
import math
import cv2
import numpy as np

TAU = 2 * math.pi
ANGKAT_KAKI = 8.0    # GANTI: 5 | 8 <- sekarang | 12
LANGKAH = 1.0        # GANTI: 0.8 | 1.0 <- sekarang | 1.5
ANGGUK = 4.0         # GANTI: 2 | 4 <- sekarang | 7
LENTUR = 1.0         # GANTI: 0 | 1.0 <- sekarang | 2.0

# Titik sendi (koordinat gambar 1920x1080). kaki: pinggul, lutut, pergelangan, kotak telapak
TENGKORAK_RIG = [  # GANTI: titik sendi (diukur dari gambar asli, 1920x1080)
    dict(nama="tengkorak_1", leher=(195, 668), kepala=((192, 643), (35, 26)), fase=0.0,
         kaki=[dict(pinggul=(182, 810), lutut=(166, 887), tumit=(104, 955), r=(6, 6),
                    telapak=[(91, 954), (94, 966), (117, 981), (135, 981), (116, 962), (108, 951)]),
               dict(pinggul=(190, 812), lutut=(229, 884), tumit=(221, 972), r=(6, 6),
                    telapak=[(208, 978), (211, 991), (261, 989), (256, 978), (228, 970)])]),
]


def kapsul(shape, a, b, r):
    m = np.zeros(shape, np.uint8)
    cv2.line(m, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), 1, thickness=int(2 * r))
    return m > 0


def ik2(pinggul, target, L1, L2, tanda):
    """IK 2 tulang: posisi lutut untuk pinggul->target; tanda = arah tekuk lutut."""
    dx, dy = target[0] - pinggul[0], target[1] - pinggul[1]
    d = min(math.hypot(dx, dy), L1 + L2 - 1e-3)
    a = math.atan2(dy, dx)
    c = (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)
    b = math.acos(max(-1, min(1, c)))
    s = a + tanda * b
    return (pinggul[0] + L1 * math.cos(s), pinggul[1] + L1 * math.sin(s))


def sudut(p, q):
    return math.atan2(q[1] - p[1], q[0] - p[0])


def matriks(pivot_lama, pivot_baru, dsudut):
    """Affine: putar dsudut (radian) di pivot_lama lalu pindahkan ke pivot_baru."""
    c, s = math.cos(dsudut), math.sin(dsudut)
    px, py = pivot_lama
    nx, ny = pivot_baru
    return np.array([[c, -s, nx - c * px + s * py], [s, c, ny - s * px - c * py]], np.float32)


class Rig:
    def __init__(self, asli, plate_dasar, detik, jubah=None):
        """asli: float32 HxWx3 (gambar asli). Bagian tubuh dipotong mengikuti garis tulang."""
        self.D = detik
        H, W = asli.shape[:2]
        self.tk = []
        lubang = np.zeros((H, W), bool)
        bukan = np.zeros((H, W), bool) if jubah is None else jubah    # kain di depan tulang tidak ikut dipotong
        for cfg in TENGKORAK_RIG:
            bagian = []
            for k in cfg["kaki"]:
                P, K, T = k["pinggul"], k["lutut"], k["tumit"]
                paha = kapsul((H, W), P, K, k["r"][0])
                betis = kapsul((H, W), K, T, k["r"][1]) & ~paha
                tp = np.zeros((H, W), np.uint8)
                cv2.fillPoly(tp, [np.array(k["telapak"], np.int32)], 1)
                cv2.polylines(tp, [np.array(k["telapak"], np.int32)], True, 1, 3)
                telapak = (tp > 0) & ~paha & ~betis
                tanda = 1 if ((K[0] - P[0]) * (T[1] - P[1]) - (K[1] - P[1]) * (T[0] - P[0])) < 0 else -1
                paha, betis, telapak = paha & ~bukan, betis & ~bukan, telapak & ~bukan
                bagian.append(dict(P=P, K=K, T=T, L1=math.dist(P, K), L2=math.dist(K, T), tanda=tanda,
                                   paha=paha, betis=betis, telapak=telapak))
                lubang |= paha | betis | telapak
            (hx, hy), (rx, ry) = cfg["kepala"]
            kp = np.zeros((H, W), np.uint8)
            cv2.ellipse(kp, (hx, hy), (rx, ry), 0, 0, 360, 1, -1)
            kepala = (kp > 0)
            kepala[cfg["leher"][1] - 1:] = False
            lubang |= kepala
            self.tk.append(dict(cfg=cfg, kaki=bagian, kepala=kepala))
        # latar di balik bagian tubuh yang bergerak (inpaint)
        self.lubang = cv2.dilate(lubang.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        src = np.clip(plate_dasar, 0, 255).astype(np.uint8)
        self.plate = cv2.inpaint(src, self.lubang.astype(np.uint8) * 255, 7, cv2.INPAINT_TELEA).astype(np.float32)
        # butiran kertas agar bekas potongan tidak tampak licin
        kos = asli[180:180 + H // 2, 1120:1120 + W // 2]
        butir = np.tile(kos - cv2.GaussianBlur(kos, (0, 0), 3), (3, 3, 1))[:H, :W]
        self.plate[self.lubang] += butir[self.lubang]
        self.asli = asli
        self.zona = cv2.dilate(self.lubang.astype(np.uint8), np.ones((31, 31), np.uint8)) > 0

    def _tempel(self, frame, mask, M):
        """Ambil piksel bagian (mask) dari gambar asli, transformasi M, tempel ke frame."""
        H, W = mask.shape
        ys, xs = np.nonzero(mask)
        pad = 24
        x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
        x1, y1 = min(W, xs.max() + pad), min(H, ys.max() + pad)
        a = cv2.GaussianBlur(mask[y0:y1, x0:x1].astype(np.float32), (0, 0), 0.8)   # tepi lembut
        rgb = self.asli[y0:y1, x0:x1] * a[..., None]
        # matriks lokal: geser ke kotak potongan
        T1 = np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1]], np.float32)
        M3 = np.vstack([M, [0, 0, 1]]).astype(np.float32)
        L = (M3 @ T1)
        ML = L[:2]
        rgb_w = cv2.warpAffine(rgb, ML, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        a_w = cv2.warpAffine(a, ML, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)[..., None]
        frame[...] = frame * (1 - a_w) + rgb_w

    def gambar(self, frame, t):
        lub = self.lubang
        frame[lub] = self.plate[lub]
        for tk in self.tk:
            cfg = tk["cfg"]
            fase = TAU * (t / LANGKAH) + cfg["fase"]
            # kaki: kiri & kanan bergantian terangkat (setengah siklus masing-masing)
            for i, k in enumerate(tk["kaki"]):
                u = (fase / TAU + 0.5 * i) % 1.0
                angkat = ANGKAT_KAKI * math.sin(math.pi * u / 0.5) ** 2 if u < 0.5 else 0.0
                ayun = 2.5 * math.sin(math.pi * u / 0.5) if u < 0.5 else 0.0   # sedikit maju saat terangkat
                P, K, T = k["P"], k["K"], k["T"]
                target = (T[0] + ayun, T[1] - angkat)
                Kb = ik2(P, target, k["L1"], k["L2"], k["tanda"])
                d1 = sudut(P, Kb) - sudut(P, K)
                # lentur ragdoll: betis telat sedikit mengikuti -> goyang
                lentur = LENTUR * math.radians(3.5) * math.sin(math.pi * u / 0.5 - 0.9) if u < 0.5 else \
                    LENTUR * math.radians(1.2) * math.sin(TAU * (u - 0.5) * 2) * math.exp(-6 * (u - 0.5))
                Tb = (Kb[0] + k["L2"] * math.cos(sudut(Kb, target) + lentur),
                      Kb[1] + k["L2"] * math.sin(sudut(Kb, target) + lentur))
                d2 = sudut(Kb, Tb) - sudut(K, T)
                jinjit = -0.35 * angkat / max(1, ANGKAT_KAKI) * 0.4        # ujung telapak sedikit turun saat diangkat
                self._tempel(frame, k["paha"], matriks(P, P, d1))
                self._tempel(frame, k["betis"], matriks(K, Kb, d2))
                self._tempel(frame, k["telapak"], matriks(T, Tb, jinjit))
            # kepala: mengangguk tiap langkah, dengan pantulan pegas (ragdoll)
            n = math.sin(2 * fase - 0.6)
            pegas = 0.35 * LENTUR * math.sin(4 * fase - 1.4)
            dk = math.radians(ANGGUK) * (0.6 * n + pegas)
            lx, ly = cfg["leher"]
            self._tempel(frame, tk["kepala"], matriks((lx, ly), (lx, ly + 0.8 * abs(n)), dk))
