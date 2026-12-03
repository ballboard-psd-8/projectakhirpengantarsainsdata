"""Halaman Team Styles: kategori gaya bermain klub hasil clustering K-Means (unsupervised).

Tiga bagian, dari gambaran besar ke rincian:
1. Peta gaya bermain: setiap klub diletakkan menurut indeks serangan (sumbu datar) dan indeks
   pertahanan (sumbu tegak). Garis tengah adalah rata-rata liga musim itu.
2. Kategori: lima klaster K-Means beserta artinya dan klub yang masuk.
3. Peringkat: 20 daftar lima besar, dikelompokkan per tema supaya halaman tidak memanjang.

Semua gerak memakai @keyframes yang sudah ada di tema.css dan ikut mati bila pengguna memilih
mengurangi gerakan (prefers-reduced-motion).
"""
from html import escape

import pandas as pd
import streamlit as st

from gaya.komponen import logo_kecil
from inti.sesi import AKAR

JALUR = AKAR / "data" / "klaster_gaya.csv"

# Warna kategori diselaraskan dengan palet dashboard; semuanya kontras >= 4,5:1 di atas putih,
# jadi aman dipakai untuk teks maupun titik.
WARNA = {"Title Contenders": "#157D7B", "Well-Balanced": "#2F6F8A", "Attack-Minded": "#B4470D",
         "Defence-First": "#6B4E9B", "Struggling": "#5F7883"}
ARTI = {"Title Contenders": "Strong at both ends",
        "Well-Balanced": "Above average at both ends",
        "Attack-Minded": "Score plenty, concede plenty",
        "Defence-First": "Hard to beat, few goals",
        "Struggling": "Below average at both ends"}

# Batas sumbu peta tetap untuk semua musim (data 2000/01-2026/27 berkisar -2,3 sampai 2,7),
# supaya posisi klub bisa dibandingkan antarmusim.
BATAS = 2.8


@st.cache_data
def muat() -> pd.DataFrame:
    return pd.read_csv(JALUR)


# (judul, kolom, kecil lebih baik?, format nilai, satuan singkat)
PERINGKAT = {
    "Attack": [
        ("Best attack", "indeks_serangan", False, "{:+.2f}", "score"),
        ("Most goals", "gol", False, "{:.2f}", "goals per game"),
        ("Most shots", "tembakan", False, "{:.1f}", "shots per game"),
        ("Most corners", "sepak_pojok", False, "{:.1f}", "per game"),
    ],
    "Defence": [
        ("Best defence", "indeks_pertahanan", False, "{:+.2f}", "score"),
        ("Fewest conceded", "gol_kebobolan", True, "{:.2f}", "goals per game"),
        ("Most clean sheets", "clean_sheet", False, "{:.0f}", "games"),
        ("Best at home", "poin_kandang", False, "{:.2f}", "points per game"),
    ],
    "Finishing": [
        ("Most clinical", "gol_per_tepat", False, "{:.2f}", "goals per shot on target"),
        ("Most wasteful", "tembakan_per_gol", False, "{:.1f}", "shots per goal"),
        ("Most possession", "penguasaan_bola", False, "{:.1f}", "% possession"),
        ("Best passing", "akurasi_umpan", False, "{:.1f}", "% passes completed"),
    ],
    "Momentum": [
        ("Comeback kings", "poin_comeback", False, "{:.0f}", "points after trailing at half time"),
        ("Most leads dropped", "hilang_unggul", False, "{:.0f}", "games"),
        ("Best second half", "selisih_babak2", False, "{:+.0f}", "second-half goal difference"),
        ("Best away", "poin_tandang", False, "{:.2f}", "points per game"),
    ],
    "Discipline": [
        ("Fewest cards", "kartu", True, "{:.2f}", "cards per game"),
        ("Most cards", "kartu", False, "{:.2f}", "cards per game"),
    ],
    "Weakest": [
        ("Weakest attack", "indeks_serangan", True, "{:+.2f}", "score"),
        ("Weakest defence", "indeks_pertahanan", True, "{:+.2f}", "score"),
    ],
}


def _posisi(v: float, batas: float = BATAS) -> float:
    """Indeks ke persen sumbu (0-100), dijepit supaya logo tidak keluar bidang."""
    return min(max((v + batas) / (2 * batas) * 100, 4.0), 96.0)


def _renggangkan(titik: list[list[float]], jarak: float = 7.5, rasio: float = 1.8,
                 putaran: int = 80) -> list[list[float]]:
    """Dorong logo yang saling tumpuk menjauh sedikit demi sedikit.

    Koordinat dalam persen bidang; `rasio` = lebar bidang dibagi tingginya, supaya jarak
    mendatar dan tegak dihitung dalam ukuran yang sama. Titik tidak menyeberang garis
    rata-rata (50%), jadi kuadran tiap klub tetap benar."""
    t = [list(q) for q in titik]
    asal = [list(q) for q in titik]
    for _ in range(putaran):
        geser = False
        for i in range(len(t)):
            for j in range(i + 1, len(t)):
                dx = (t[j][0] - t[i][0]) * rasio
                dy = t[j][1] - t[i][1]
                d = (dx * dx + dy * dy) ** 0.5
                if d >= jarak:
                    continue
                if d < 1e-6:
                    dx, dy, d = 1.0, 0.0, 1.0
                dorong = (jarak - d) / 2
                ux, uy = dx / d / rasio, dy / d
                t[i][0] -= ux * dorong; t[i][1] -= uy * dorong
                t[j][0] += ux * dorong; t[j][1] += uy * dorong
                geser = True
        for q, a in zip(t, asal):
            for k in (0, 1):
                bawah, atas = (4.0, 49.0) if a[k] < 50 else (51.0, 96.0)
                q[k] = min(max(q[k], bawah), atas)
        if not geser:
            break
    return t


def _koma(teks: str) -> str:
    return teks


def peta(sub: pd.DataFrame, musim: str) -> str:
    """Bidang serangan x pertahanan; setiap klub berupa logo berbingkai warna kategorinya."""
    # Streamlit memakai ulang elemen HTML yang sama saat musim berganti dan hanya mengubah
    # atributnya. Titik diurutkan per nama klub, jadi elemen ke-n kebanyakan tetap klub yang
    # sama dan transisi CSS pada left/bottom membuatnya meluncur ke posisi musim baru.
    # Urutan kemunculan pertama (--i) tetap mengikuti poin, dari yang tertinggi.
    urut = sub.sort_values("klub").reset_index(drop=True)
    # skala per musim: sumbu memakai rentang data musim itu (tetap simetris di nol), lalu logo
    # yang bertumpuk direnggangkan
    bx = max(float(urut.indeks_serangan.abs().max()) * 1.15, 1.0)
    by = max(float(urut.indeks_pertahanan.abs().max()) * 1.15, 1.0)
    posisi = _renggangkan([[_posisi(r.indeks_serangan, bx), _posisi(r.indeks_pertahanan, by)]
                           for r in urut.itertuples()])
    peringkat_poin = urut["poin"].rank(ascending=False, method="first").astype(int) - 1
    titik = []
    for _, r in urut.iterrows():
        i = int(peringkat_poin[_])
        x, y = posisi[_]
        warna = WARNA.get(r.kategori, "#5F7883")
        label = (f"{r.klub}, {r.kategori}. attack {_koma(f'{r.indeks_serangan:+.2f}')}, "
                 f"defence {_koma(f'{r.indeks_pertahanan:+.2f}')}, {int(r.poin)} points from {int(r.main)} games")
        sisi = "kiri" if x > 60 else "kanan"  # kartu keterangan membuka ke ruang yang lapang
        titik.append(
            f'<span class="peta-titik {sisi}" tabindex="0" aria-label="{escape(label)}" '
            f'style="left:{x:.1f}%;bottom:{y:.1f}%;--warna:{warna};--i:{i}">'
            f'{logo_kecil(r.klub, "peta-logo")}'
            f'<span class="peta-tip" aria-hidden="true"><b>{escape(r.klub)}</b>'
            f'<i style="color:{warna}">{escape(r.kategori)}</i>'
            f'<small>Attack {_koma(f"{r.indeks_serangan:+.1f}")} · '
            f'Defence {_koma(f"{r.indeks_pertahanan:+.1f}")}</small>'
            f'<small>{int(r.poin)} points from {int(r.main)} games</small></span></span>'
        )
    kuadran = (
        # label pojok sengaja kosong: kelompok berasal dari K-Means, bukan dari kuadran
        '<div class="peta-kuadran ka"></div><div class="peta-kuadran ki"></div>'
        '<div class="peta-kuadran ba"></div><div class="peta-kuadran bi"></div>'
    )
    return (
        '<div class="blok gaya-peta"><div class="blok-judul"><b>Style map</b>'
        f'<span>{len(urut)} clubs, {escape(musim)}</span></div>'
        '<div class="peta-bingkai">'
        '<span class="peta-sumbu-y">Defence, higher is tighter</span>'
        f'<div class="peta-bidang" role="group" aria-label="Style map {escape(musim)}">'
        f'{kuadran}<i class="peta-garis datar"></i><i class="peta-garis tegak"></i>'
        f'{"".join(titik)}</div>'
        '<span class="peta-sumbu-x">Attack, further right is sharper</span>'
        '</div>'
        '<p class="peta-ket">Dashed lines show the league average. Ring colour shows the style group of each club.</p></div>'
    )


def kategori(sub: pd.DataFrame, musim: str, putar: str = "") -> str:
    """Lima kategori K-Means: arti singkat dan logo klubnya, urut poin."""
    baris = []
    for j, (nama, warna) in enumerate(WARNA.items()):
        klub = sub[sub.kategori == nama].sort_values("poin", ascending=False).klub.tolist()
        if klub:
            logo = "".join(
                f'<span class="kat-logo" style="--i:{k}" title="{escape(n)}">{logo_kecil(n)}'
                f'<span class="sr">{escape(n)}</span></span>'
                for k, n in enumerate(klub))
        else:
            logo = '<span class="kat-kosong">No clubs this season</span>'
        baris.append(
            f'<div class="kat-baris" style="--warna:{warna};--j:{j}">'
            f'<div class="kat-kepala"><b style="color:{warna}">{nama}</b>'
            f'<span class="kat-jumlah">{len(klub)} club{"" if len(klub) == 1 else "s"}</span></div>'
            f'<p>{ARTI[nama]}</p><div class="kat-logo-baris">{logo}</div></div>'
        )
    return (f'<div class="blok gaya-kategori{putar}"><div class="blok-judul"><b>Style groups</b>'
            f'<span>{escape(musim)}</span></div>{"".join(baris)}</div>')


def _peringkat(sub: pd.DataFrame, judul: str, kolom: str, naik: bool, fmt: str, satuan: str,
               urutan: int) -> str:
    """Satu daftar lima besar; batang menunjukkan nilai relatif terhadap peringkat pertama."""
    atas = sub.dropna(subset=[kolom]).sort_values(kolom, ascending=naik).head(5)
    if atas.empty:
        return ""
    nilai = atas[kolom].abs()
    puncak = nilai.max() or 1.0
    terkecil = nilai.min() or 1.0
    baris = []
    for i, r in enumerate(atas.itertuples(), 1):
        v = abs(getattr(r, kolom))
        # untuk "kecil lebih baik", peringkat pertama tetap batang terpanjang
        lebar = (terkecil / v if v else 1.0) if naik else v / puncak
        warna = WARNA.get(r.kategori, "#5F7883")
        baris.append(
            f'<li style="--i:{i - 1}"><span class="rk-no">{i}</span>{logo_kecil(r.klub)}'
            f'<span class="rk-nama"><b>{escape(r.klub)}</b>'
            f'<small style="color:{warna}">{escape(r.kategori)}</small></span>'
            f'<span class="rk-nilai">{_koma(fmt.format(getattr(r, kolom)))}</span>'
            f'<span class="rk-lajur"><i style="width:{100 * max(lebar, 0.04):.1f}%;background:{warna}"></i></span></li>'
        )
    return (f'<div class="rk-kartu" style="--urutan:{urutan}"><div class="rk-judul"><b>{judul}</b>'
            f'<span>{escape(satuan)}</span></div><ol class="rk-daftar">{"".join(baris)}</ol></div>')


def _putaran(nama: str, pilihan: tuple) -> str:
    """Kelas "putar-b" yang bergantian setiap kali `pilihan` berubah.

    Streamlit memakai ulang elemen HTML yang sama saat halaman dijalankan ulang dan hanya
    mengganti isinya, jadi animasi masuk yang sudah selesai tidak diputar lagi. Peramban
    selalu memutar ulang animasi yang namanya berubah; kelas ini menukar nama animasi ke
    kembarannya (isi sama, nama beda) setiap kali tema atau musim berganti.
    """
    lalu = st.session_state.get(f"_{nama}_pilihan")
    balik = st.session_state.get(f"_{nama}_balik", False)
    if lalu is not None and lalu != pilihan:
        balik = not balik
    st.session_state[f"_{nama}_pilihan"] = pilihan
    st.session_state[f"_{nama}_balik"] = balik
    return " putar-b" if balik else ""


def tampil() -> None:
    df = muat()
    daftar = sorted(df.musim.unique(), reverse=True)
    kol_judul, kol_musim = st.columns([4, 1.3], vertical_alignment="top")
    with kol_judul:
        st.markdown('<div class="kepala-hal"><div><h2>Team Styles</h2>'
                    '<p>How every club plays</p></div></div>', unsafe_allow_html=True)
    with kol_musim:
        musim = st.selectbox("Season", daftar, key="gaya_musim")
    sub = df[df.musim == musim].copy()

    with st.container(key="gaya-atas"):
        kol_peta, kol_kat = st.columns([1.45, 1], gap="medium", vertical_alignment="top")
        with kol_peta:
            st.markdown(peta(sub, musim), unsafe_allow_html=True)
        with kol_kat:
            # ganti musim: baris dan logo kategori muncul bergantian lagi
            st.markdown(kategori(sub, musim, _putaran("gaya_kat", (musim,))), unsafe_allow_html=True)

    with st.container(key="gaya-peringkat"):
        st.markdown('<div class="rk-kepala"><b>Club rankings</b></div>', unsafe_allow_html=True)
        tema = st.pills("Ranking theme", list(PERINGKAT), default="Attack", key="gaya_tema",
                        label_visibility="collapsed") or "Attack"
        kartu = "".join(_peringkat(sub, *p, urutan=i) for i, p in enumerate(PERINGKAT[tema]))
        if not kartu:
            kartu = '<div class="kartu-kosong">No data for this theme this season.</div>'
        # ganti tema atau musim: kartu naik dan batang tumbuh lagi
        putar = _putaran("gaya_rk", (tema, musim))
        st.markdown(f'<div class="rk-grid{putar}">{kartu}</div>', unsafe_allow_html=True)

