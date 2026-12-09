# ================= CONTEKAN =================
# File ini: memotong gambar asli "De Arca Aurea" menjadi SPRITE game untuk
# website perjalanan (perjalanan/index.html). Dijalankan sekali saja.
# Hasil: perjalanan/aset/*.webp + perjalanan/aset/rig.json
#
# Sprite yang dibuat:
#   badan        : rombongan (tengkorak bagian atas, tongkat, peti) tanpa kaki/jubah/kepala/iblis
#   jubah_1..6   : kain tiap tengkorak (dikibarkan di browser)
#   kepala_*     : tengkorak kepala (mengangguk)
#   kaki_X_Y_*   : paha / betis / telapak tiap kaki (berjalan dengan IK)
#   iblis        : iblis di atas peti (memantul)
#   peti_topeng  : bentuk peti (untuk kilau emas)
#   kertas       : kertas tua bersih (latar)
#   dekor        : tulisan, matahari, bulan, segel, catatan (tinta di atas kertas)
#   panorama     : menara Babel + kota (pemandangan jauh)
#
# Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
# 1. Kualitas WebP -> cari  KUALITAS
#    Pilihan: 80 (kecil) | 90 <- dipakai sekarang | 100 (besar)
# 2. Titik sendi & kepala -> file rigdata.py
#
# Cara menjalankan (dari folder Azel-Project):
#   pip install opencv-python-headless numpy pillow
#   python3 perjalanan/alat/buat_sprite.py
# ============================================
import json
import os
import sys

import cv2
import numpy as np
from PIL import Image

DASAR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DASAR)
from rigdata import KAKI, KEPALA  # noqa: E402

SUMBER = os.path.join(DASAR, "..", "..", "foto-hidup", "media", "latar-asli.jpg")
CACHE = os.path.join(DASAR, "..", "..", "foto-hidup", "lapisan", "cache.npz")
ASET = os.path.join(DASAR, "..", "aset")
KUALITAS = 90          # GANTI: 80 | 90 <- sekarang | 100
S = 2                  # gambar asli 3840x2160 = 2x ukuran virtual 1920x1080


def naik(m):
    """Topeng 1920x1080 -> 3840x2160."""
    return cv2.resize(m.astype(np.uint8) * 255, (3840, 2160), interpolation=cv2.INTER_LINEAR) > 127


def kertas_bersih(img, tinta):
    """Perkiraan warna kertas tanpa tinta/gambar + butiran kertas asli."""
    f = img.astype(np.float32)
    w = (~tinta).astype(np.float32)
    small = cv2.resize(f * w[..., None], (480, 270), interpolation=cv2.INTER_AREA)
    ws = cv2.resize(w, (480, 270), interpolation=cv2.INTER_AREA)
    est = cv2.GaussianBlur(small, (0, 0), 6) / (cv2.GaussianBlur(ws, (0, 0), 6)[..., None] + 1e-4)
    return cv2.resize(est, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_CUBIC)


def simpan(nama, img, alpha, meta, kotak=None):
    ys, xs = np.nonzero(alpha > 0)
    if kotak is None:
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        x0, y0 = x0 - x0 % 2, y0 - y0 % 2
        x1, y1 = x1 + x1 % 2, y1 + y1 % 2
    else:
        x0, y0, x1, y1 = kotak
    rgba = np.dstack([img[y0:y1, x0:x1], alpha[y0:y1, x0:x1]]).astype(np.uint8)
    Image.fromarray(rgba, "RGBA").save(os.path.join(ASET, nama + ".webp"), quality=KUALITAS, method=6)
    meta[nama] = dict(x=x0 / S, y=y0 / S, w=(x1 - x0) / S, h=(y1 - y0) / S)


def main():
    os.makedirs(ASET, exist_ok=True)
    img = np.asarray(Image.open(SUMBER).convert("RGB"))
    H, W = img.shape[:2]
    f = img.astype(np.float32)
    lum = f.mean(2)
    est_l = cv2.GaussianBlur(lum, (0, 0), 40)
    tinta = lum < est_l - 16
    C = np.load(CACHE)
    meta = {}

    # ---------- 1. potong rombongan dari kertas (flood fill dari kertas) ----------
    X0, Y0, X1, Y1 = 55 * S, 330 * S, 1120 * S, 1012 * S
    ink = tinta[Y0:Y1, X0:X1]
    ff = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8))
    lind = naik(C["jubah"].any(0))
    pk = cv2.morphologyEx(C["peti"].astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    cnt, _ = cv2.findContours(pk, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    petiF = np.zeros_like(pk)
    cv2.drawContours(petiF, [max(cnt, key=cv2.contourArea)], -1, 1, -1)
    petiF = naik(petiF)
    lind |= petiF
    kepala_m = {}
    for k, ((hx, hy), (rx, ry), (nx, ny)) in KEPALA.items():
        e = np.zeros((H, W), np.uint8)
        cv2.ellipse(e, (hx * S, hy * S), (rx * S, ry * S), 0, 0, 360, 1, -1)
        e[(ny - 1) * S:] = 0
        kepala_m[k] = e > 0
        lind |= e > 0
    lind_r = cv2.erode(lind[Y0:Y1, X0:X1].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    ff[lind_r] = 3
    h, w = ff.shape
    msk = np.zeros((h + 2, w + 2), np.uint8)
    for (x, y) in [(x, 0) for x in range(0, w, 20)] + [(0, y) for y in range(0, h, 20)] + [(w - 1, y) for y in range(0, h, 20)]:
        if ff[y, x] == 0:
            cv2.floodFill(ff, msk, (x, y), 2)
    dist = cv2.distanceTransform((ff == 0).astype(np.uint8), cv2.DIST_L2, 5)
    ys, xs = np.nonzero(dist > 7)
    for (y, x) in zip(ys[::400], xs[::400]):
        if ff[y, x] == 0:
            cv2.floodFill(ff, msk, (int(x), int(y)), 2)
    bg = ff == 2
    fg = ~bg
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(bg.astype(np.uint8), connectivity=4)
    fg |= np.isin(lab2, 1 + np.nonzero(st2[1:, cv2.CC_STAT_AREA] < 2500)[0])
    fg = cv2.morphologyEx(fg.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8))
    fg = lab == (1 + np.argmax(st[1:, cv2.CC_STAT_AREA]))       # hanya rombongan (tanpa pohon & simbol)
    FG = np.zeros((H, W), bool)
    FG[Y0:Y1, X0:X1] = fg

    # ---------- 2. kaki (paha, betis, telapak) ----------
    jubah_all = naik(C["jubah"].any(0))
    kaki_m = np.zeros((H, W), bool)
    rig = dict(kaki={}, kepala={}, jubah=[], skala=1)
    bagian_kaki = []
    for k, legs in KAKI.items():
        rig["kaki"][k] = []
        for i, L in enumerate(legs):
            P, K, T = [tuple(int(v * S) for v in L[n]) for n in "PKT"]
            paha = np.zeros((H, W), np.uint8)
            cv2.line(paha, P, K, 1, 26)
            betis = np.zeros((H, W), np.uint8)
            cv2.line(betis, K, T, 1, 24)
            tel = np.zeros((H, W), np.uint8)
            poly = (np.array(L["F"]) * S).astype(np.int32)
            cv2.fillPoly(tel, [poly], 1)
            cv2.polylines(tel, [poly], True, 1, 7)
            paha = (paha > 0) & ~jubah_all
            betis = (betis > 0) & ~(paha) & ~jubah_all
            tel = (tel > 0) & ~paha & ~betis & ~jubah_all
            for nama, m in (("paha", paha), ("betis", betis), ("telapak", tel)):
                bagian_kaki.append((f"kaki_{k}_{i}_{nama}", m))
                kaki_m |= m
            jari = max(L["F"], key=lambda q: q[0])          # ujung jari = titik paling depan
            rig["kaki"][k].append(dict(P=L["P"], K=L["K"], T=L["T"], J=jari))
    # bawah garis kaki: hanya kaki & ujung jubah (buang goresan tanah)
    bawah = np.zeros((H, W), bool)
    bawah[925 * S:] = True
    boleh = cv2.dilate((kaki_m | jubah_all).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    FG &= ~(bawah & ~boleh)

    # ---------- 3. jubah, kepala, iblis, peti ----------
    alpha_tepi = lambda m: np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.7) * 255 * 1.2, 0, 255)
    jubah_m = []
    for i in range(6):
        m = naik(C["jubah"][i]) & FG
        jubah_m.append(m)
        ys_, xs_ = np.nonzero(m)
        rig["jubah"].append(dict(nama=f"jubah_{i + 1}", atas=float(ys_.min() / S), bawah=float(ys_.max() / S),
                                 bahu_x=float(np.percentile(xs_[ys_ < ys_.min() + 30], 90) / S)))
    for k, m in kepala_m.items():
        kepala_m[k] = m & FG
        rig["kepala"][k] = dict(leher=KEPALA[k][2])
    ib = np.zeros((H, W), bool)
    bx0, by0, bx1, by1 = 440 * S, 340 * S, 660 * S, 514 * S
    ib[by0:by1, bx0:bx1] = lum[by0:by1, bx0:bx1] < 110
    ib = cv2.morphologyEx(ib.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(ib)
    ib = lab == (1 + np.argmax(st[1:, cv2.CC_STAT_AREA]))
    n, lab, st, _ = cv2.connectedComponentsWithStats((~ib).astype(np.uint8), connectivity=4)
    ib |= np.isin(lab, 1 + np.nonzero(st[1:, cv2.CC_STAT_AREA] < 3000)[0])      # mata ikut
    ib &= FG
    rig["iblis"] = dict(pivot=(545, 508), mata=[(612.6, 411.2), (626.7, 412.4)])

    # ---------- 4. badan (sisa rombongan) + isi lubang di depan peti ----------
    badan = FG & ~kaki_m & ~np.any(jubah_m, 0) & ~ib
    for m in kepala_m.values():
        badan &= ~m
    # sisa pinggiran tulang kaki di badan → masukkan ke potongan kaki terdekat
    idx = np.zeros((H, W), np.int32)
    for j, (_, m) in enumerate(bagian_kaki):
        idx[m] = j + 1
    jarak, lab = cv2.distanceTransformWithLabels((idx == 0).astype(np.uint8), cv2.DIST_L2, 5,
                                                 labelType=cv2.DIST_LABEL_PIXEL)
    peta = np.zeros(lab.max() + 1, np.int32)
    peta[lab[idx > 0]] = idx[idx > 0]
    terdekat = peta[lab]
    baris = np.arange(H)[:, None]
    sisa = badan & (baris >= 828 * S) & (jarak < 18 * S)
    for j, (nama, m) in enumerate(bagian_kaki):
        bagian_kaki[j] = (nama, m | (sisa & (terdekat == j + 1)))
    badan &= ~sisa
    for j, (nama, m) in enumerate(bagian_kaki):              # buang benang tipis (tepi jubah) dari kaki
        inti = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        n_, lb, st_, _ = cv2.connectedComponentsWithStats(inti)
        if n_ > 1:
            inti = (lb == 1 + np.argmax(st_[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
        if inti.any():
            dekat = cv2.dilate(inti, np.ones((9, 9), np.uint8)) > 0
            bagian_kaki[j] = (nama, m & dekat)
    badan &= baris < 850 * S                                  # di bawah pinggul hanya kaki & jubah
    lubang_peti = (ib | kepala_m[3]) & petiF
    rgb = img.copy()
    rgb = cv2.inpaint(rgb, (lubang_peti.astype(np.uint8)) * 255, 9, cv2.INPAINT_TELEA)
    badan |= lubang_peti

    simpan("badan", rgb, alpha_tepi(badan), meta)
    for i, m in enumerate(jubah_m):
        simpan(f"jubah_{i + 1}", img, alpha_tepi(m), meta)
    for k, m in kepala_m.items():
        simpan(f"kepala_{k}", img, alpha_tepi(m), meta)
    for nama, m in bagian_kaki:
        simpan(nama, img, alpha_tepi(m & FG), meta)
    simpan("iblis", img, alpha_tepi(ib), meta)
    pm = naik(C["peti"]) & FG & ~ib
    pm[672 * S:] = False
    pm &= ~cv2.dilate(kepala_m[3].astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)   # tengkorak 3 jangan berkilau
    simpan("peti_topeng", np.full_like(img, 255), alpha_tepi(pm), meta)

    # ---------- 5. kertas bersih + dekor (tinta di atas kertas) ----------
    isi_semua = tinta | cv2.dilate(FG.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)
    est = kertas_bersih(img, isi_semua)
    # warna kertas dihaluskan besar (tanpa bayangan gambar) + butiran buatan
    warna = np.median(f[~isi_semua], axis=0)                      # warna kertas asli (median)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    jarak = np.sqrt(((xx / W - 0.5) * 1.6) ** 2 + ((yy / H - 0.5) * 1.9) ** 2)
    vinyet = 1.0 - 0.16 * np.clip(jarak - 0.35, 0, 1) ** 1.5      # GANTI: gelap tepi 0.16 | 0 (tanpa) | 0.3
    halus = warna[None, None, :] * vinyet[..., None]
    rng = np.random.default_rng(7)
    butir = np.zeros((H, W), np.float32)
    for sk, amp in ((1, 3.0), (4, 3.5), (16, 4.0), (60, 4.0)):      # GANTI: kekasaran kertas (amp)
        n = rng.standard_normal((H // sk + 2, W // sk + 2)).astype(np.float32)
        n = cv2.resize(n, (W, H), interpolation=cv2.INTER_CUBIC if sk > 1 else cv2.INTER_NEAREST)
        butir += n * amp
    serat = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), sigmaX=9, sigmaY=0.8) * 22
    butir += serat
    kertas = np.clip(halus + butir[..., None] * np.array([1.0, 0.95, 0.85]), 0, 255).astype(np.uint8)
    k_small = cv2.resize(kertas, (1920, 1080), interpolation=cv2.INTER_AREA)
    Image.fromarray(k_small).save(os.path.join(ASET, "kertas.jpg"), quality=90)

    rasio = np.clip(f / (est + 1e-3), 0, 1) * 255          # tinta saja; kertas = putih
    dekor = np.full_like(img, 255)
    zona = [(15, 10, 290, 80), (180, 15, 450, 255), (385, 25, 600, 215), (75, 405, 135, 665),
            (1440, 0, 1920, 310), (1690, 880, 1920, 1080)]
    for (a, b, c, d) in zona:
        dekor[b * S:d * S, a * S:c * S] = rasio[b * S:d * S, a * S:c * S]
    Image.fromarray(cv2.resize(dekor, (1920, 1080), interpolation=cv2.INTER_AREA)).save(
        os.path.join(ASET, "dekor.webp"), quality=KUALITAS)
    # matahari terpisah (berdenyut)
    a, b, c, d = 190, 20, 435, 250
    Image.fromarray(cv2.resize(rasio[b * S:d * S, a * S:c * S].astype(np.uint8), ((c - a), (d - b)),
                               interpolation=cv2.INTER_AREA)).save(os.path.join(ASET, "matahari.webp"), quality=KUALITAS)
    meta["matahari"] = dict(x=a, y=b, w=c - a, h=d - b)
    # panorama menara Babel (pemandangan jauh)
    a, b, c, d = 1280, 470, 1920, 880
    pano = rasio[b * S:d * S, a * S:c * S].copy()
    tepi = np.ones(pano.shape[:2], np.float32)
    gx = np.linspace(0, 1, pano.shape[1])
    tepi *= np.clip(gx / 0.15, 0, 1)[None, :] * np.clip((1 - gx) / 0.08, 0, 1)[None, :]
    gy = np.linspace(0, 1, pano.shape[0])
    tepi *= np.clip((1 - gy) / 0.2, 0, 1)[:, None]
    pano = 255 - (255 - pano) * tepi[..., None]
    # siluet menara (alpha) supaya bisa menutupi gunung di belakangnya
    tin = (pano.mean(2) < 215).astype(np.uint8)
    sil = cv2.morphologyEx(tin, cv2.MORPH_CLOSE, np.ones((31, 31), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats((1 - sil).astype(np.uint8), connectivity=4)
    luar = np.zeros_like(sil, bool)
    for j in range(1, n):
        x_, y_, w_, h_, _ = st[j]
        if x_ == 0 or y_ == 0 or x_ + w_ == sil.shape[1]:          # menyentuh tepi = langit/luar
            luar |= lab == j
    sil = (~luar).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(sil, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8)))
    sil = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]))
    sil = np.maximum.accumulate(sil, axis=0).astype(np.float32)          # isi ke bawah (tanah penuh)
    sil = cv2.GaussianBlur(cv2.erode(sil, np.ones((3, 3), np.uint8)), (0, 0), 2) * tepi
    rgba = np.dstack([pano, np.clip(sil * 255, 0, 255)]).astype(np.uint8)
    Image.fromarray(cv2.resize(rgba, (c - a, d - b), interpolation=cv2.INTER_AREA), "RGBA").save(
        os.path.join(ASET, "panorama.webp"), quality=KUALITAS)
    meta["panorama"] = dict(x=a, y=b, w=c - a, h=d - b)

    # titik kilau peti: piksel emas paling terang di dalam topeng peti
    pk = np.asarray(Image.open(os.path.join(ASET, "peti_topeng.webp")).convert("RGBA"))[..., 3] > 200
    m = meta["peti_topeng"]
    x0, y0 = int(m["x"] * S), int(m["y"] * S)
    lum_p = lum[y0:y0 + pk.shape[0], x0:x0 + pk.shape[1]]
    calon = np.argwhere(pk & (lum_p > np.percentile(lum_p[pk], 90)))
    pilih = calon[np.random.default_rng(3).choice(len(calon), 60, replace=False)]
    rig["kilau"] = [(round(x0 / S + q[1] / S, 1), round(y0 / S + q[0] / S, 1)) for q in pilih]

    rig["sprite"] = meta
    with open(os.path.join(ASET, "rig.json"), "w") as fh:
        json.dump(rig, fh, indent=1)
    with open(os.path.join(ASET, "rig.js"), "w") as fh:     # dibaca index.html (jalan juga lewat file://)
        fh.write("window.RIG = " + json.dumps(rig) + ";\n")
    print("sprite selesai:", len(meta), "file")


if __name__ == "__main__":
    main()
