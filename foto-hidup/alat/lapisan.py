# ================= CONTEKAN =================
# File ini: memisahkan gambar asli menjadi LAYER (seperti di Photoshop),
# lalu mengisi (inpaint) latar yang tertutup. Hasil disimpan ke:
#   foto-hidup/lapisan/*.png   -> tiap layer (PNG transparan, 1920x1080)
#   foto-hidup/lapisan/cache.npz -> topeng (mask) untuk buat_animasi.py
#
# Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
#
# 1. Kotak & titik inti tiap jubah -> cari  JUBAH =
#    Kalau ada bagian kain yang tak terambil: tambah titik (x, y) di daftar ke-2;
#    kalau ada tulang/kertas yang ikut terambil: tambah titik di daftar ke-3.
# 2. Deteksi tulang (agar tulang tidak ikut bergerak) -> cari  def topeng_tulang
#    Pilihan ambang terang: 150 (lebih banyak dianggap tulang) | 160 <- sekarang | 175
# 3. Kekuatan inpaint -> cari  INPAINT_RADIUS
#    Pilihan: 3 | 6 <- sekarang | 10
#
# Cara menjalankan (dari folder Azel-Project):
#   pip install opencv-python-headless numpy pillow
#   python3 foto-hidup/alat/lapisan.py
# ============================================
import os
import cv2
import numpy as np

DASAR = os.path.dirname(os.path.abspath(__file__))
SUMBER = os.path.join(DASAR, "..", "media", "latar-asli.jpg")
KELUAR = os.path.join(DASAR, "..", "lapisan")
W, H = 1920, 1080
INPAINT_RADIUS = 6          # GANTI: 3 | 6 <- sekarang | 10

# (kotak x0,y0,x1,y1), [titik pasti kain], [titik pasti BUKAN kain]
JUBAH = [  # GANTI: kotak & titik bantu tiap jubah (urut dari kiri)
    ((60, 693, 215, 915), [(110, 780), (130, 830), (95, 860)], []),
    ((230, 693, 400, 935), [(300, 760), (290, 840), (270, 890)], []),
    ((400, 693, 570, 930), [(470, 770), (470, 840), (450, 880)], []),
    ((575, 705, 712, 885), [(620, 800), (640, 770), (600, 850), (655, 745)],
     [(590, 720), (597, 745), (690, 745), (675, 805)]),
    ((655, 693, 862, 915), [(745, 770), (720, 840), (770, 800)], []),
    ((845, 693, 1035, 945), [(915, 790), (900, 860), (940, 830), (885, 900), (880, 880), (888, 925), (895, 935), (985, 722), (978, 750)], []),
]
# kotak tiap tengkorak (untuk ekspor layer saja)
TENGKORAK = [(70, 640, 290, 1000), (240, 630, 470, 1010), (420, 640, 650, 1010),
             (560, 640, 760, 1000), (640, 640, 900, 1010), (850, 620, 1110, 1010)]


def muat():
    # sama persis dengan cara buat_animasi.py membaca gambar (agar piksel identik)
    from PIL import Image
    im = Image.open(SUMBER).convert("RGB").resize((W, H), Image.LANCZOS)
    return np.ascontiguousarray(np.asarray(im)[..., ::-1])   # BGR


def topeng_tulang(img):
    b, g, r = [img[..., i].astype(int) for i in range(3)]
    lum = (r + g + b) / 3
    return ((r - b) > 8) & ((r - b) < 72) & (r >= g) & (g >= b) & (lum > 160)   # GANTI: ambang 160


def grabcut(img, kotak, kain, bukan, prior=None, iterasi=6):
    x0, y0, x1, y1 = kotak
    m = np.full(img.shape[:2], cv2.GC_BGD, np.uint8)
    sub = np.zeros_like(m, bool)
    sub[y0:y1, x0:x1] = True
    m[sub] = cv2.GC_PR_FGD
    if prior is not None:
        m[sub & prior] = cv2.GC_BGD
    for (x, y) in kain:
        cv2.circle(m, (x, y), 9, cv2.GC_FGD, -1)
    for (x, y) in bukan:
        cv2.circle(m, (x, y), 12, cv2.GC_BGD, -1)
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(img, m, None, bgd, fgd, iterasi, cv2.GC_INIT_WITH_MASK)
    fm = ((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD)).astype(np.uint8)
    fm = cv2.morphologyEx(fm, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(fm)
    if n <= 1:
        return fm.astype(bool)
    k = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    return isi_lubang(lab == k)


def isi_lubang(m, maks=150):
    """Tutup lubang KECIL di dalam topeng (bintang, bercak); lubang besar (tulang) dibiarkan."""
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
    n, lab, st, _ = cv2.connectedComponentsWithStats((~m).astype(np.uint8), connectivity=4)
    kecil = 1 + np.nonzero(st[1:, cv2.CC_STAT_AREA] <= maks)[0]
    return m | np.isin(lab, kecil)


def simpan_layer(nama, img, mask):
    rgba = np.dstack([img * mask[..., None], mask.astype(np.uint8) * 255])   # bagian kosong = 0 (file kecil)
    cv2.imwrite(os.path.join(KELUAR, nama + ".png"), rgba)


def main():
    os.makedirs(KELUAR, exist_ok=True)
    img = muat()
    tulang = topeng_tulang(img)
    k3 = np.ones((3, 3), np.uint8)

    # ---- 1. jubah (6) ----
    jubah = []
    for i, (kotak, kain, bukan) in enumerate(JUBAH):
        mk = grabcut(img, kotak, kain, bukan, prior=tulang)
        jubah.append(mk)
        simpan_layer(f"jubah_{i + 1}", img, mk)
    semua_jubah = np.any(jubah, 0)

    # ---- 2. tulang yang berada DI DEPAN / menempel pada jubah (diam total) ----
    dekat = cv2.dilate(semua_jubah.astype(np.uint8), np.ones((21, 21), np.uint8)) > 0   # tulang s/d 10 px dari kain dikunci
    tulang_depan = (cv2.dilate((tulang & dekat & ~semua_jubah).astype(np.uint8), k3, iterations=2) > 0) & ~semua_jubah

    # ---- 3. latar bersih: isi bagian di balik jubah ----
    lubang = cv2.dilate(semua_jubah.astype(np.uint8), k3, iterations=2) > 0
    lubang &= ~tulang_depan
    # warna kertas di balik jubah: rata-rata kertas sekitar (tinta & jubah tidak dihitung)
    f = img.astype(np.float32)
    lumf = f.mean(2)
    jauh = cv2.dilate(lubang.astype(np.uint8), np.ones((25, 25), np.uint8)) == 0
    kertas = jauh & (lumf > cv2.GaussianBlur(lumf, (0, 0), 8) - 10) & ~tulang
    wgt = kertas.astype(np.float32)
    est = cv2.GaussianBlur(f * wgt[..., None], (0, 0), 40) / (cv2.GaussianBlur(wgt, (0, 0), 40)[..., None] + 1e-4)
    # butiran kertas dari langit kosong
    kos = f[180:180 + H // 2, 1120:1120 + W // 2]
    butir = kos - cv2.GaussianBlur(kos, (0, 0), 3)
    butir = np.tile(butir, (3, 3, 1))[:H, :W]
    tepi = cv2.inpaint(img, lubang.astype(np.uint8) * 255, INPAINT_RADIUS, cv2.INPAINT_TELEA).astype(np.float32)
    jarak = cv2.distanceTransform(lubang.astype(np.uint8), cv2.DIST_L2, 3)
    w_tepi = np.clip(1 - jarak / 4, 0, 1)[..., None]     # 4 px pertama: sambung garis dari luar
    pf = tepi * w_tepi + (est + butir) * (1 - w_tepi)
    plate = np.clip(pf, 0, 255).astype(np.uint8)
    plate[~lubang] = img[~lubang]                    # di luar lubang: identik dengan asli
    cv2.imwrite(os.path.join(KELUAR, "latar_bersih.png"), plate)

    # ---- 4. layer lain (untuk dipakai / diedit di aplikasi lain) ----
    b, g, r = [img[..., i].astype(int) for i in range(3)]
    lum = (r + g + b) / 3
    yy, xx = np.mgrid[0:H, 0:W]
    # peti emas
    peti = np.zeros((H, W), bool)
    X0, Y0, X1, Y1 = 375, 462, 785, 690
    peti[Y0:Y1, X0:X1] = ((r > 150) & (g > 110) & (b < 125) & (r - b > 70))[Y0:Y1, X0:X1]
    peti = cv2.morphologyEx(peti.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
    peti[672:] = False                             # tongkat bukan bagian peti
    simpan_layer("peti", img, peti)
    # iblis
    iblis = np.zeros((H, W), bool)
    X0, Y0, X1, Y1 = 440, 340, 660, 514
    iblis[Y0:Y1, X0:X1] = (lum < 105)[Y0:Y1, X0:X1]
    iblis = cv2.morphologyEx(iblis.astype(np.uint8), cv2.MORPH_CLOSE, k3) > 0
    simpan_layer("iblis", img, iblis)
    # matahari (sinar keemasan di sekitar pusat)
    rs = np.hypot(xx - 311, yy - 135)
    kertas_b = cv2.GaussianBlur(img, (0, 0), 25)[..., 0].astype(int)
    matahari = (rs < 112) & ((b < kertas_b - 18) | (rs < 48))
    matahari = cv2.morphologyEx(matahari.astype(np.uint8), cv2.MORPH_CLOSE, k3) > 0
    simpan_layer("matahari", img, matahari)
    # bulan sabit (geometri)
    bulan = (np.hypot(xx - 470, yy - 123) < 60) & (np.hypot(xx - 425.5, yy - 123) > 54)
    simpan_layer("bulan", img, bulan)
    # segel heksagram & simbol alkimia
    segel = np.hypot((xx - 1780.6) / 101, (yy - 144) / 104) < 1
    simpan_layer("segel_heksagram", img, segel)
    alk = np.zeros((H, W), bool)
    alk[410:660, 80:128] = True
    simpan_layer("simbol_alkimia", img, alk & (lum < 175))
    # pohon
    larang = semua_jubah | tulang
    larang[560:, 95:] = True
    pohon = grabcut(img, (0, 70, 430, 1000), [(20, 600), (30, 800), (60, 380), (150, 360)],
                    [(250, 120), (110, 560), (300, 700), (200, 900)], prior=larang, iterasi=5)
    lum_kertas = cv2.GaussianBlur(lumf * wgt, (0, 0), 30) / (cv2.GaussianBlur(wgt, (0, 0), 30) + 1e-4)
    daun = ((lumf < lum_kertas - 16) & (yy < 500) & (xx < 420) & (np.hypot(xx - 311, yy - 135) > 118)
            & ~((xx > 78) & (xx < 130) & (yy > 405)))
    daun = cv2.morphologyEx(daun.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(daun.astype(np.uint8))
    daun = np.isin(lab, 1 + np.nonzero(st[1:, cv2.CC_STAT_AREA] > 40)[0])
    pohon = isi_lubang(pohon | daun, 400)
    simpan_layer("pohon", img, pohon)
    # tengkorak (tulang tanpa jubah)
    # tengkorak = tinta + tulang di kotaknya, bukan jubah/peti/kertas
    estl = cv2.GaussianBlur(lumf * wgt, (0, 0), 30) / (cv2.GaussianBlur(wgt, (0, 0), 30) + 1e-4)
    tinta = lumf < estl - 22
    for i, kotak in enumerate(TENGKORAK):
        x0, y0, x1, y1 = kotak
        sub = np.zeros((H, W), bool)
        sub[y0:y1, x0:x1] = True
        isi = sub & (tinta | tulang) & ~semua_jubah & ~peti
        isi = cv2.morphologyEx(isi.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
        n, lab, st, _ = cv2.connectedComponentsWithStats(isi.astype(np.uint8))
        nb = np.bincount(lab[tulang & isi], minlength=n)        # komponen harus mengandung tulang
        besar = np.isin(lab, 1 + np.nonzero((st[1:, cv2.CC_STAT_AREA] > 150) & (nb[1:] > 40))[0])
        simpan_layer(f"tengkorak_{i + 1}", img, isi_lubang(besar) & ~semua_jubah)

    np.savez_compressed(os.path.join(KELUAR, "cache.npz"), jubah=np.array(jubah),
                        tulang_depan=tulang_depan, lubang=lubang, plate=plate[..., ::-1],
                        peti=peti, iblis=iblis, matahari=matahari, bulan=bulan)
    print("layer tersimpan di", os.path.abspath(KELUAR))


if __name__ == "__main__":
    main()
