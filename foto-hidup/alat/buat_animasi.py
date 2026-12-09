# ================= CONTEKAN =================
# File ini: "studio" pembuat foto hidup (cinemagraph). Efek peti emas, matahari,
# asap iblis/bulan & simbol berputar ada di efek.py (punya CONTEKAN sendiri). Website TIDAK menjalankan
# file ini. Skrip ini dipakai sekali saja untuk "memanggang" gambar diam jadi
# video loop (daun jatuh tertiup angin, menumpuk di tanah, ranting bergoyang).
# Hasilnya: foto-hidup/media/latar.mp4, latar.webm, latar-poster.jpg
#
# Cari "GANTI:" (Ctrl+F) untuk melompat ke tiap bagian.
#
# 1. Lama satu putaran loop  -> cari  DETIK
#    Pilihan: 12 (cepat) | 24 <- dipakai sekarang | 48 (harus kelipatan 4)
# 2. Kehalusan gerak (fps)   -> cari  FPS
#    Pilihan: 24 <- dipakai sekarang (sinematik) | 30 | 60 (file 2x lebih besar)
# 3. Jumlah daun jatuh       -> cari  JUMLAH_DAUN_JATUH
#    Pilihan: 35 (sepi) | 65 <- dipakai sekarang | 100 (ramai) | 150 (badai)
# 4. Tebal tumpukan daun     -> cari  JUMLAH_DAUN_TANAH
#    Pilihan: 60 (tipis) | 130 <- dipakai sekarang | 220 (tebal)
# 5. Kekuatan angin          -> cari  ANGIN
#    Pilihan: 0.6 (sepoi) | 1.0 <- dipakai sekarang | 1.6 (kencang)
# 6. Pohon: DIAM (sesuai permintaan: hanya elemen yang disebut yang bergerak)
# 7. Warna daun              -> cari  WARNA_DAUN
#    Pilihan: tambah/hapus kode warna sesuka hati (hijau zaitun, oker, karat ...)
#
# Cara menjalankan (Terminal VS Code, dari folder Azel-Project):
#   pip install pillow numpy opencv-python-headless   (sekali saja)
#   python3 foto-hidup/alat/lapisan.py       (sekali: pisahkan layer)
#   python3 foto-hidup/alat/buat_animasi.py  (render video penuh)
# Mode lain (variabel lingkungan):
#   PRATINJAU=0,100,200  -> simpan frame tertentu jadi PNG saja
#   KLIP=2.0-5.0         -> render potongan detik 2 s/d 5 ke media/klip.mp4
#   CEK=1                -> cek piksel: area di luar zona efek harus identik dengan asli
# Butuh program ffmpeg terpasang. Lama render: +-5 menit.
# ============================================
import math, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from efek import Efek

DASAR = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(DASAR, "..", "media")
SUMBER = os.path.join(MEDIA, "latar-asli.jpg")

W, H = 1920, 1080
FPS = 24                  # GANTI: kehalusan -> 24 <- sekarang | 30 | 60
DETIK = 24                # GANTI: panjang loop (detik) -> 12 | 24 <- sekarang | 48 (harus kelipatan 4)
N = FPS * DETIK
JUMLAH_DAUN_JATUH = 65    # GANTI: 35 | 65 <- sekarang | 100 | 150
JUMLAH_DAUN_TANAH = 130   # GANTI: 60 | 130 <- sekarang | 220
ANGIN = 1.0               # GANTI: 0.6 | 1.0 <- sekarang | 1.6
CRF_MP4 = "24"            # GANTI: kualitas mp4 -> "21" (bagus, besar) | "24" <- sekarang | "27" (kecil)
CRF_WEBM = "38"           # GANTI: kualitas webm -> "34" | "38" <- sekarang | "42"
WARNA_DAUN = [            # GANTI: daftar warna daun (cat air pudar ala gambar)
    (138, 150, 88), (118, 128, 70), (156, 160, 96),   # hijau zaitun
    (196, 160, 74), (178, 140, 60),                   # oker / kuning tua
    (176, 104, 56), (150, 92, 50),                    # karat / cokelat
]
GARIS = (74, 54, 30)
random.seed(7)
TAU = 2 * math.pi

# Titik-titik gerombolan daun di pohon (koordinat 1920x1080)
KANOPI = [(40, 110), (80, 150), (130, 120), (160, 150), (110, 230), (160, 230),
          (200, 260), (230, 240), (60, 270), (200, 320), (260, 300), (330, 290),
          (370, 320), (170, 400), (200, 430), (250, 440), (220, 470), (320, 340),
          (25, 140), (290, 310)]


def gelombang(t, k, fase):
    """Sinus yang selalu kembali ke awal di akhir loop (k = bilangan bulat)."""
    return math.sin(TAU * k * t / DETIK + fase)


def tiupan(t):
    """Kekuatan angin 0..~1.6, periodik, dengan hembusan sesekali."""
    g = 0.55 + 0.25 * gelombang(t, 1, 0.3) + 0.15 * gelombang(t, 3, 1.1)
    g += 0.45 * max(0.0, gelombang(t, 2, -1.2)) ** 6       # hembusan
    return g * ANGIN


# ---------- sprite daun (gaya gores pena + cat air) ----------
def buat_sprite(warna, panjang, lobus, seed):
    rnd = random.Random(seed)
    s = 6
    L, Wd = panjang * s, panjang * s * rnd.uniform(0.5, 0.68)
    img = Image.new("RGBA", (int(L + 8 * s), int(Wd + 8 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = img.width / 2, img.height / 2
    pts = []
    for i in range(64):
        a = TAU * i / 64
        x = math.cos(a)
        prof = math.sin(a)
        lebar = (1 - x * x) ** 0.6 * (1 + 0.25 * x)
        r = 1 + 0.10 * lobus * abs(math.sin(a * (lobus + 2)))
        pts.append((cx + x * L / 2, cy + prof * lebar * Wd / 2 * r))
    kertas = (226, 186, 132)                              # dibaurkan ke warna kertas
    isi = tuple(int((c * rnd.uniform(0.9, 1.06)) * 0.78 + k * 0.22) for c, k in zip(warna, kertas))
    d.polygon(pts, fill=isi + (215,), outline=GARIS + (190,), width=int(1.0 * s))
    d.line([(cx - L / 2 - 2.2 * s, cy), (cx + L / 2 - s, cy)], fill=GARIS + (200,), width=int(0.9 * s))
    for j in range(3):                                   # urat daun
        px = cx - L / 4 + j * L / 5
        d.line([(px, cy), (px + L / 9, cy - Wd / 3)], fill=GARIS + (120,), width=int(0.6 * s))
        d.line([(px, cy), (px + L / 9, cy + Wd / 3)], fill=GARIS + (120,), width=int(0.6 * s))
    return img.resize((img.width // s, img.height // s), Image.LANCZOS)


SPRITE = [buat_sprite(random.choice(WARNA_DAUN), random.uniform(13, 19), random.choice([0, 1, 2]), i)
          for i in range(28)]


def tempel(kanvas, spr, x, y, sudut, flip, alpha, pipih=1.0):
    sx = max(0.12, abs(flip))
    w = max(1, int(spr.width * sx))
    sp = spr.resize((w, spr.height), Image.BILINEAR)
    if flip < 0:
        sp = sp.transpose(Image.FLIP_LEFT_RIGHT)
    sp = sp.rotate(sudut, resample=Image.BICUBIC, expand=True)
    if pipih < 0.999:                                   # daun rebah di tanah (perspektif)
        sp = sp.resize((sp.width, max(1, int(sp.height * pipih))), Image.BILINEAR)
    if alpha < 0.999:
        a = sp.getchannel("A").point(lambda v: int(v * alpha))
        sp.putalpha(a)
    kanvas.alpha_composite(sp, (int(x - sp.width / 2), int(y - sp.height / 2)))


# ---------- titik jatuh di tanah: berkumpul di sekitar akar pohon ----------
def titik_tanah(rnd):
    x = min(6 + abs(rnd.gauss(0, 1)) * 105, 400)
    sebar = 14 + x * 0.16                                # makin jauh dari akar makin tersebar
    y = 958 + x * 0.06 + rnd.gauss(0, 1) * sebar
    return x, max(930, min(y, 1068))


rnd = random.Random(11)
TANAH = []
for i in range(JUMLAH_DAUN_TANAH):
    x, y = titik_tanah(rnd)
    TANAH.append(dict(x=x, y=y, a=rnd.uniform(0, 360), s=rnd.randrange(len(SPRITE)),
                      f=rnd.choice([1, 1, 1, -0.6, 0.5]), ph=rnd.uniform(0, TAU), k=rnd.choice([2, 3, 4])))
TANAH.sort(key=lambda d: d["y"])

JATUH = []
for i in range(JUMLAH_DAUN_JATUH):
    kx, ky = rnd.choice(KANOPI)
    tx, ty = titik_tanah(rnd)
    JATUH.append(dict(
        sx=kx + rnd.uniform(-22, 22), sy=ky + rnd.uniform(-18, 18), tx=tx, ty=ty,
        off=DETIK * i / JUMLAH_DAUN_JATUH + rnd.uniform(0, 0.3),
        dur=rnd.uniform(4.5, 7.5), amp=rnd.uniform(25, 70), kel=rnd.uniform(1.6, 3.2),
        putar=rnd.uniform(-160, 160), a0=rnd.uniform(0, 360), s=rnd.randrange(len(SPRITE)),
        ph=rnd.uniform(0, TAU), naik=rnd.uniform(40, 110)))


def posisi_jatuh(d, t):
    """Kembalikan (x, y, sudut, flip, alpha, di_tanah, pipih) — siklus = DETIK."""
    tau = (t + d["off"]) % DETIK
    if tau < d["dur"]:
        u = tau / d["dur"]
        e = u * u * (3 - 2 * u) * 0.35 + u * 0.65
        w = tiupan(t)
        x = d["sx"] + (d["tx"] - d["sx"]) * e
        x += math.sin(u * TAU * d["kel"] + d["ph"]) * d["amp"] * (1 - u * 0.7)
        x -= d["naik"] * math.sin(math.pi * u) * w            # didorong angin ke kiri (searah jubah & asap)
        y = d["sy"] + (d["ty"] - d["sy"]) * (u ** 1.25)
        y -= abs(math.cos(u * TAU * d["kel"] + d["ph"])) * 10 * (1 - u)
        sudut = d["a0"] + d["putar"] * u * d["dur"] + 25 * math.sin(u * TAU * d["kel"])
        flip = math.cos(u * TAU * d["kel"] * 1.3 + d["ph"])
        alpha = min(1.0, tau / 0.4)                           # muncul halus dari kanopi
        pipih = 1 - 0.45 * max(0.0, (u - 0.9) / 0.1)          # rebah saat mendarat
        flip = flip * (1 - max(0.0, (u - 0.85) / 0.15)) + max(0.0, (u - 0.85) / 0.15)
        return x, y, sudut, flip, alpha, False, pipih
    # sudah mendarat: diam di tumpukan, lalu perlahan larut ke tumpukan
    sisa = DETIK - tau
    alpha = min(1.0, sisa / 2.5)
    sudut = d["a0"] + d["putar"] * d["dur"]
    return d["tx"], d["ty"], sudut, 1.0, alpha, True, 0.55


def render_frame(efek, latar_np, gelap, t):
    """Satu frame: kembalikan (gambar uint8 RGB, cakupan daun bool)."""
    efek.izin_dinamis[:] = False
    frame = latar_np.copy()
    efek.gambar_jubah(frame, t, tiupan(t))
    efek.gambar_segel(frame, t)
    efek.gambar_alkimia(frame, t)
    bersih = frame.copy()
    efek.gambar_emas(frame, t)
    efek.gambar_gelap(frame, t, bersih)
    efek.gambar_kilau(frame, t)
    lapis = Image.new("RGBA", (W, H), (0, 0, 0, 0))     # layer daun (transparan)
    lapis.alpha_composite(gelap)
    w = tiupan(t)
    for d in TANAH:     # daun di tanah sedikit bergetar saat angin
        goy = math.sin(TAU * d["k"] * t / DETIK + d["ph"]) * 5 * w
        tempel(lapis, SPRITE[d["s"]], d["x"], d["y"], d["a"] + goy, d["f"], 1.0, 0.55)
    terbang = []
    for d in JATUH:
        p = posisi_jatuh(d, t)
        if p[5]:
            tempel(lapis, SPRITE[d["s"]], *p[:5], p[6])
        else:
            terbang.append((d, p))
    for d, p in terbang:
        tempel(lapis, SPRITE[d["s"]], *p[:5], p[6])
    kanvas = Image.fromarray(np.round(frame).clip(0, 255).astype(np.uint8)).convert("RGBA")
    kanvas.alpha_composite(lapis)
    return np.asarray(kanvas.convert("RGB")), np.asarray(lapis)[..., 3] > 0


def main():
    latar = Image.open(SUMBER).convert("RGB").resize((W, H), Image.LANCZOS)
    asli_u8 = np.asarray(latar)
    latar_np = asli_u8.astype(np.float32)
    efek = Efek(latar_np, DETIK, FPS)
    latar_np = efek.base            # latar dengan simbol-simbol sudah "diangkat"
    hanya = os.environ.get("PRATINJAU")
    klip = os.environ.get("KLIP")
    cek = os.environ.get("CEK")
    keluar = os.environ.get("PRATINJAU_DIR", MEDIA)

    # bayangan lembut di bawah tumpukan daun
    bayang = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(bayang)
    for d in TANAH:
        bd.ellipse([d["x"] - 10, d["y"] - 1, d["x"] + 12, d["y"] + 6], fill=55)
    bayang = bayang.filter(ImageFilter.GaussianBlur(4))
    gelap = Image.new("RGBA", (W, H), (70, 45, 20, 0))
    gelap.putalpha(bayang)

    if hanya:
        daftar = [int(x) for x in hanya.split(",")]
    elif klip:
        a, b = [float(x) for x in klip.split("-")]
        daftar = range(int(a * FPS), int(b * FPS))
    else:
        daftar = range(N)
    tujuan = os.path.join(keluar, "klip.mp4") if klip else os.path.join(MEDIA, "latar.mp4")
    ff = None if hanya else subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", CRF_MP4, "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", tujuan], stdin=subprocess.PIPE)
    terburuk = 0
    for f in daftar:
        t = f / FPS
        img, daun = render_frame(efek, latar_np, gelap, t)
        if cek:
            izin = efek.izin_statis | efek.izin_dinamis | daun
            beda = np.abs(img.astype(int) - asli_u8).max(2)
            luar = beda[~izin]
            terburuk = max(terburuk, int(luar.max()) if luar.size else 0)
            print(f"frame {f}: piksel berubah di luar zona = {int((luar > 0).sum())}, beda maks = {int(luar.max())}")
        if hanya:
            Image.fromarray(img).save(os.path.join(keluar, f"pratinjau-{f}.png"))
            continue
        ff.stdin.write(img.tobytes())
        if f == 0 and not klip:
            Image.fromarray(img).save(os.path.join(MEDIA, "latar-poster.jpg"), quality=88)
        if f % 48 == 0:
            print(f"frame {f}/{N}", flush=True)
    if cek:
        print("HASIL CEK:", "LULUS (di luar zona efek identik 100%)" if terburuk == 0 else f"GAGAL, beda maks {terburuk}")
    if hanya:
        return
    ff.stdin.close()
    ff.wait()
    if klip:
        print("klip ->", tujuan)
        return
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(MEDIA, "latar.mp4"),
                    "-c:v", "libvpx-vp9", "-b:v", "0", "-crf", CRF_WEBM, "-row-mt", "1", "-an",
                    os.path.join(MEDIA, "latar.webm")], check=True)
    print("selesai ->", os.path.abspath(MEDIA))


if __name__ == "__main__":
    main()
