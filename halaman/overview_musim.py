"""Panel Overview untuk musim berjalan: posisi klub di liga, proyeksi simulasi, gol vs xG,
jadwal berikutnya, dan sorotan liga. Angka selalu diberi pembanding (peringkat atau rata-rata liga)."""
from html import escape
from urllib.parse import quote

import altair as alt
import pandas as pd
import streamlit as st

from gaya.komponen import LOGO_SEDANG, angka_hitung, atribut_logo, logo_kecil
from inti.klub import logo_klub, singkatan
from halaman.klasemen_liga import JALUR_JADWAL, MUSIM_BERJALAN, _tgl
from inti.model import prediksi_ensemble
from inti.sesi import AKAR

JALUR_SIMULASI = AKAR / "pipeline" / "data" / "simulasi_juara.csv"
JALUR_PREDIKSI = AKAR / "pipeline" / "data" / "prediksi_laga.csv"
JALUR_KLASTER = AKAR / "data" / "klaster_gaya.csv"


def _koma(v: float, d: int = 2) -> str:
    return f"{v:.{d}f}"


def _logo(klub: str) -> str:
    return logo_kecil(klub, "logo-klasemen").replace("<img ", '<img width="20" height="20" ')


def _kartu(judul: str, ket: str, isi: str) -> str:
    return (f'<div class="kartu"><div class="judul">{escape(judul)}</div>'
            f'<div class="ket">{escape(ket)}</div><div class="isi"><div class="ov-isi">{isi}</div></div></div>')


@st.cache_data
def _baca(jalur: str, tanggal: bool = False) -> pd.DataFrame:
    try:
        return pd.read_csv(jalur, low_memory=False, parse_dates=["tanggal"] if tanggal else None)
    except FileNotFoundError:
        return pd.DataFrame()


def _xg(sub: pd.DataFrame, sisi: str) -> pd.Series:
    asli = sub[f"xg_{sisi}"] if f"xg_{sisi}" in sub else pd.Series(index=sub.index, dtype=float)
    api = sub[f"xg_api_{sisi}"] if f"xg_api_{sisi}" in sub else pd.Series(index=sub.index, dtype=float)
    # 2025/26 hanya punya xG dari BBC
    bbc = sub[f"xg_bbc_{sisi}"] if f"xg_bbc_{sisi}" in sub else pd.Series(index=sub.index, dtype=float)
    return asli.fillna(api).fillna(bbc)


def tabel_klub(df: pd.DataFrame, musim: str = MUSIM_BERJALAN) -> pd.DataFrame:
    """Satu baris per klub musim berjalan: angka per laga untuk KPI dan peringkatnya."""
    sub = df[df.musim == musim]
    potong = []
    for sisi, lawan in (("kandang", "tandang"), ("tandang", "kandang")):
        potong.append(pd.DataFrame({
            "klub": sub[f"tim_{sisi}"], "gol": sub[f"gol_{sisi}"], "kebobolan": sub[f"gol_{lawan}"],
            "xg": _xg(sub, sisi), "penguasaan": sub.get(f"penguasaan_bola_{sisi}")}))
    return pd.concat(potong).groupby("klub").agg(
        main=("gol", "size"), gol=("gol", "mean"), kebobolan=("kebobolan", "mean"),
        xg=("xg", "mean"), penguasaan=("penguasaan", "mean"),
        total_gol=("gol", "sum"), total_xg=("xg", lambda s: s.sum(min_count=1)))


def kepala_klub(df: pd.DataFrame, klub: str, musim: str = MUSIM_BERJALAN) -> str:
    from halaman.history import klasemen
    from halaman.klasemen_liga import _form
    papan = klasemen(df, musim)
    if klub not in set(papan.klub):
        return ""
    pos = int(papan.index[papan.klub == klub][0]) + 1
    r = papan[papan.klub == klub].iloc[0]
    k = _baca(str(JALUR_KLASTER))
    kat = k[(k.musim == musim) & (k.klub == klub)].kategori if not k.empty else []
    gaya = f'<span class="ov-chip">{escape(kat.iloc[0])}</span>' if len(kat) else ""
    form = _form(df[df.musim == musim], klub)
    return (f'<div class="ov-kepala-klub"><span class="ov-pos">{pos}</span>'
            f'<span>Position <b>{pos}</b> · <b>{r.poin}</b> pts · {r.main} games</span>{gaya}<span class="ov-form">{form}</span></div>')


def kpi_klub(df: pd.DataFrame, klub: str, musim: str = MUSIM_BERJALAN) -> str:
    t = tabel_klub(df, musim)
    if klub not in t.index:
        return ""
    r, n = t.loc[klub], len(t)
    sel = [("Goals per game", "gol", False, 2, ""), ("Conceded per game", "kebobolan", True, 2, ""),
           ("xG per game", "xg", False, 2, ""), ("Possession", "penguasaan", False, 1, "%")]
    bagian = []
    for label, kol, kecil, d, akhir in sel:
        if pd.isna(r[kol]):
            continue
        rank = int(t[kol].rank(ascending=kecil, method="min")[klub])
        kelas = "atas" if rank <= 4 else "bawah" if rank > n - 4 else ""
        bagian.append(
            f'<div class="kpi-sel kpi-lengkap"><div class="label">{label}</div><div class="kpi-baris">'
            f'<div class="nilai">{angka_hitung(r[kol], d)}<small>{akhir}</small></div>'
            f'<div class="kpi-peringkat {kelas}">#{rank}<small> of {n}</small></div></div>'
            f'<div class="kpi-liga">league {_koma(t[kol].mean(), d)}{akhir}</div></div>')
    return '<div class="kpi">' + "".join(bagian) + "</div>"


def proyeksi_klub(klub: str) -> str:
    s = _baca(str(JALUR_SIMULASI))
    if s.empty or klub not in set(s.tim):
        return _kartu("End of season", "", '<div class="kartu-kosong">No simulation yet.</div>')
    r = s[s.tim == klub].iloc[0]
    bar = "".join(
        f'<div class="ov-bar"><span>{label}</span><div><i style="width:{100 * v:.1f}%"></i></div>'
        f'<b>{round(100 * v)}%</b></div>'
        for label, v in [("Champions", r.peluang_juara), ("Top four", r.peluang_empat_besar),
                         ("Relegation", r.peluang_degradasi)])
    bawah, atas = int(r.posisi_rata_rata), -int(-r.posisi_rata_rata // 1)
    posisi = f"{bawah}–{atas}" if atas != bawah else f"{bawah}"
    isi = (bar + f'<div class="ov-poin">Projected points: <b>{round(r.poin_harapan)}</b> · '
           f'Projected finish: <b>{posisi}</b></div>')
    return _kartu("End of season", "Based on simulating the rest of the season", f'<div class="ov-proyeksi">{isi}</div>')



# Dua grafik per klub (League position, Goals vs xG) bersebelahan: tinggi total sama, termasuk
# legenda Goals vs xG yang ditulis sebagai HTML di tengah bawah grafik.
TINGGI_GRAFIK = 260
TINGGI_LEGENDA = 28


def _gaya_grafik(grafik: alt.LayerChart, tinggi: int) -> alt.LayerChart:
    """Ukuran pas ke kotak (autosize fit, termasuk sumbu) dan gaya sumbu yang tipis."""
    return grafik.properties(height=tinggi, autosize=alt.AutoSizeParams(type="fit", contains="padding")).configure(
        background="transparent", padding={"left": 0, "right": 8, "top": 8, "bottom": 0}).configure_view(
        stroke=None).configure_axis(
        labelColor="#65736C", titleColor="#65736C", gridColor="#EEF1EC", domain=False, ticks=False,
        labelPadding=8, titleFontWeight=400, titlePadding=8).configure_axisX(grid=False)


def gol_vs_xg(df: pd.DataFrame, klub: str, musim: str = MUSIM_BERJALAN) -> None:
    sub = df[(df.musim == musim) & ((df.tim_kandang == klub) | (df.tim_tandang == klub))]
    sub = sub.sort_values("tanggal")
    if sub.empty:
        return
    kandang = sub.tim_kandang == klub
    d = pd.DataFrame({"laga": range(1, len(sub) + 1),
                      "Goals": sub.gol_kandang.where(kandang, sub.gol_tandang).cumsum().to_numpy(),
                      "xG": _xg(sub, "kandang").where(kandang, _xg(sub, "tandang")).cumsum().to_numpy()})
    if d.xG.isna().all():
        return
    selisih = d.Goals.iloc[-1] - d.xG.iloc[-1]
    nada = (" · Scoring above their xG" if selisih > 1.5
            else " · Wasting chances" if selisih < -1.5 else "")
    st.markdown(f'<div class="ov-judul-grafik"><b>Goals vs xG</b>'
                f'<span>Cumulative by game: {int(d.Goals.iloc[-1])} goals from {_koma(d.xG.iloc[-1], 1)} xG{nada}</span></div>', unsafe_allow_html=True)
    panjang = d.melt("laga", var_name="seri", value_name="nilai")
    warna = alt.Scale(domain=["Goals", "xG"], range=["#0F766E", "#94A3B8"])
    garis_putus = alt.Scale(domain=["Goals", "xG"], range=[[1, 0], [6, 4]])
    x = alt.X("laga:Q", title=None, axis=alt.Axis(tickMinStep=1))
    y = alt.Y("nilai:Q", title=None)
    # area tipis di bawah garis gol, garis halus tanpa titik, titik hanya di laga terakhir
    area = alt.Chart(d).mark_area(interpolate="monotone", line=False, color=alt.Gradient(
        gradient="linear", x1=1, x2=1, y1=1, y2=0,
        stops=[alt.GradientStop(color="rgba(15,118,110,0)", offset=0),
               alt.GradientStop(color="rgba(15,118,110,0.18)", offset=1)])).encode(x=x, y="Goals:Q")
    garis = alt.Chart(panjang).mark_line(interpolate="monotone", strokeWidth=2.5, strokeCap="round").encode(
        x=x, y=y,
        color=alt.Color("seri:N", title=None, scale=warna, legend=None),
        strokeDash=alt.StrokeDash("seri:N", title=None, scale=garis_putus, legend=None))
    akhir = alt.Chart(panjang[panjang.laga == panjang.laga.max()]).mark_point(
        filled=True, size=70, opacity=1, stroke="#FFFFFF", strokeWidth=2).encode(
        x=x, y=y, color=alt.Color("seri:N", scale=warna, legend=None))
    sorot = alt.selection_point(fields=["laga"], nearest=True, on="pointerover", empty=False, clear="pointerout")
    pemandu = alt.Chart(d).mark_rule(color="#CFD6CC").encode(
        x=x, opacity=alt.condition(sorot, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("laga:Q", title="Game"), alt.Tooltip("Goals:Q", title="Goals"),
                 alt.Tooltip("xG:Q", title="xG", format=".1f")]).add_params(sorot)
    grafik = _gaya_grafik(alt.layer(area, garis, pemandu, akhir), TINGGI_GRAFIK - TINGGI_LEGENDA)
    st.altair_chart(grafik, use_container_width=True)
    st.markdown('<div class="ov-legenda"><span><i class="garis"></i>Goals</span>'
                '<span><i class="putus"></i>xG</span></div>', unsafe_allow_html=True)


def laga_berikut(klub: str, n: int = 5) -> str:
    j = _baca(str(JALUR_JADWAL), tanggal=True)
    if j.empty:
        return ""
    j = j[(j.musim == MUSIM_BERJALAN) & ~j.sudah_main.astype(str).str.lower().eq("true")
          & ((j.tim_kandang == klub) | (j.tim_tandang == klub))].sort_values("tanggal").head(n)
    baris, total = [], 0.0
    for r in j.itertuples():
        kandang = r.tim_kandang == klub
        lawan = r.tim_tandang if kandang else r.tim_kandang
        p = prediksi_ensemble(r.tim_kandang, r.tim_tandang)
        peluang = ""
        if p:
            m = p["p_menang_kandang"] if kandang else p["p_menang_tandang"]
            k = p["p_menang_tandang"] if kandang else p["p_menang_kandang"]
            s = p["p_seri"]
            total += 3 * m + s
            peluang = (f'<span class="ov-mini" title="win {round(100 * m)}%, draw {round(100 * s)}%, '
                       f'loss {round(100 * k)}%"><i class="form-M" style="flex:{m:.3f}"></i>'
                       f'<i class="form-S" style="flex:{s:.3f}"></i><i class="form-K" style="flex:{k:.3f}"></i>'
                       f'</span><b>{round(100 * m)}%</b>')
        tautan = f'?buka=analisis&sim={quote(r.tim_kandang)}|{quote(r.tim_tandang)}'
        baris.append(f'<a class="ov-jadwal ov-jadwal-tautan" href="{tautan}" target="_self"><small>{_tgl(r.tanggal)}</small>'
                     f'<span>{_logo(lawan)} {escape(lawan)} '
                     f'<em class="{"di-kandang" if kandang else "di-tandang"}">{"Home" if kandang else "Away"}</em>'
                     f'</span>{peluang}</a>')
    if not baris:
        return ""
    # label kolom "Win" di baris keterangan (kanan) supaya daftar mulai tepat di bawah judul
    return (f'<div class="kartu"><div class="judul">Next {len(baris)} games</div>'
            f'<div class="ket ov-ket-baris"><span>About {round(total)} points expected</span><span>Win</span></div>'
            f'<div class="isi"><div class="ov-isi"><div class="ov-mendatang">{"".join(baris)}</div></div></div></div>')


# ---------------------------------------------------------------- tampilan liga

def perburuan() -> str:
    s = _baca(str(JALUR_SIMULASI))
    if s.empty:
        return ""
    kartu = []
    for judul, kol in [("Title race", "peluang_juara"), ("Top four race", "peluang_empat_besar"),
                       ("Relegation fight", "peluang_degradasi")]:
        top = s.sort_values(kol, ascending=False).head(5)
        isi = "".join(
            f'<div class="ov-bar"><span>{_logo(r.tim)} {escape(r.tim)}</span>'
            f'<div><i style="width:{100 * getattr(r, kol):.1f}%"></i></div>'
            f'<b>{round(100 * getattr(r, kol))}%</b></div>' for r in top.itertuples())
        kartu.append(_kartu(judul, "", isi))
    return '<div class="ov-tiga">' + "".join(kartu) + "</div>"


def tajam_boros(df: pd.DataFrame, musim: str = MUSIM_BERJALAN) -> str:
    t = tabel_klub(df, musim)
    t = t[t.total_xg.notna()].copy()
    if t.empty:
        return ""
    t["selisih"] = t.total_gol - t.total_xg
    urut = t.selisih.sort_values(ascending=False)

    def daftar(bagian: pd.Series) -> str:
        return "".join(f'<div class="ov-jadwal"><span>{_logo(k)} {escape(k)}</span>'
                       f'<b>{"+" if v > 0 else ""}{_koma(v, 1)}</b></div>' for k, v in bagian.items())
    isi = (f'<div class="ov-dua"><div><small>Above xG</small>{daftar(urut.head(3))}</div>'
           f'<div><small>Below xG</small>{daftar(urut.tail(3)[::-1])}</div></div>')
    return _kartu("Sharpest vs most wasteful", "Goals compared with xG", isi)


def sorotan_pekan() -> str:
    p = _baca(str(JALUR_PREDIKSI))
    if p.empty:
        return ""
    p = p[(p.musim == MUSIM_BERJALAN) & p.sudah_main.astype(str).str.lower().eq("true") & p.peluang_seri.notna()]
    if p.empty:
        return ""
    pekan = p.pekan.max()
    p = p[p.pekan == pekan].copy()
    kol = {"H": "peluang_menang_kandang", "D": "peluang_seri", "A": "peluang_menang_tandang"}
    p["peluang_hasil"] = [r[kol[r.hasil]] for _, r in p.iterrows()]
    p["total_gol"] = p.gol_kandang + p.gol_tandang
    kejutan = p.sort_values("peluang_hasil").iloc[0]
    seru = p.sort_values("total_gol", ascending=False).iloc[0]

    def laga(r) -> str:
        return (f'{_logo(r.tim_kandang)} {escape(r.tim_kandang)} <b>{int(r.gol_kandang)}-{int(r.gol_tandang)}</b> '
                f'{escape(r.tim_tandang)} {_logo(r.tim_tandang)}')
    isi = (f'<div class="ov-sorot"><small>Biggest upset</small><div>{laga(kejutan)}</div>'
           f'<em>Model gave it {round(100 * kejutan.peluang_hasil)}%</em></div>'
           f'<div class="ov-sorot"><small>Most goals</small><div>{laga(seru)}</div>'
           f'<em>{int(seru.total_gol)} goals</em></div>')
    return _kartu(f"Matchweek {int(pekan)} highlights", "", isi)



# ------------------------------------------------------- highlight musim berjalan

def _prediksi_musim() -> pd.DataFrame:
    p = _baca(str(JALUR_PREDIKSI), tanggal=True)
    if p.empty:
        return p
    p = p[(p.musim == MUSIM_BERJALAN) & p.peluang_seri.notna()].copy()
    p["main"] = p.sudah_main.astype(str).str.lower().eq("true")
    return p


def akhir_pekan(n: int = 4) -> str:
    """Laga terbesar di pekan berikutnya (dua tim dengan Elo tertinggi), bisa diklik."""
    p = _prediksi_musim()
    if p.empty:
        return ""
    sisa = p[~p.main]
    if sisa.empty:
        return ""
    pekan = sisa[sisa.tanggal <= sisa.tanggal.min() + pd.Timedelta(days=4)]
    besar = pekan.assign(kuat=pekan.elo_k + pekan.elo_t).sort_values("kuat", ascending=False).head(n)
    kartu = []
    for r in besar.sort_values(["tanggal", "waktu"]).itertuples():
        pk, ps, pt = (round(100 * v) for v in (r.peluang_menang_kandang, r.peluang_seri, r.peluang_menang_tandang))
        waktu = f"{_tgl(r.tanggal)}" + (f", {r.waktu}" if isinstance(r.waktu, str) else "")
        kartu.append(
            f'<a class="ov-laga" href="?buka=analisis&sim={quote(r.tim_kandang)}|{quote(r.tim_tandang)}" target="_self">'
            f'<small>{waktu}</small>'
            f'<div class="ov-laga-tim"><span>{_logo(r.tim_kandang)}{escape(r.tim_kandang)}</span><b>{pk}%</b></div>'
            f'<div class="ov-laga-tim"><span>{_logo(r.tim_tandang)}{escape(r.tim_tandang)}</span><b>{pt}%</b></div>'
            f'<div class="ov-laga-bar"><i style="flex:{pk}"></i><i class="s" style="flex:{ps}"></i>'
            f'<i class="t" style="flex:{pt}"></i></div>'
            f'<em>Draw {ps}% · Score {escape(str(r.skor_dugaan))}</em></a>')
    return (f'<div class="ov-pekan"><div class="ov-pekan-judul"><b>This weekend</b>'
            f'<span>Biggest games and the model\'s odds</span></div>'
            f'<div class="ov-pekan-isi">{"".join(kartu)}</div></div>')


def pekan_lalu() -> str:
    """Semua hasil pekan terakhir; hasil yang peluangnya di bawah 25% ditandai kejutan."""
    p = _prediksi_musim()
    p = p[p.main] if not p.empty else p
    if p.empty:
        return ""
    pekan = int(p.pekan.max())
    p = p[p.pekan == pekan].sort_values("tanggal")
    kol = {"H": "peluang_menang_kandang", "D": "peluang_seri", "A": "peluang_menang_tandang"}
    baris = []
    for _, r in p.iterrows():
        peluang = r[kol[r.hasil]]
        tanda = (f'<em class="ov-upset">Upset · {round(100 * peluang)}%</em>' if peluang < 0.25 else "")
        baris.append(
            f'<div class="ov-hasil"><span class="k">{escape(r.tim_kandang)}{_logo(r.tim_kandang)}</span>'
            f'<b>{int(r.gol_kandang)}-{int(r.gol_tandang)}</b>'
            f'<span class="t">{_logo(r.tim_tandang)}{escape(r.tim_tandang)}</span>{tanda}</div>')
    return _kartu(f"Matchweek {pekan} results", "Upset = the model gave that result under 25%", "".join(baris))


def form_guide(df: pd.DataFrame, n: int = 5, musim: str = MUSIM_BERJALAN) -> str:
    """Tim terpanas dan terdingin dari poin lima laga terakhir musim ini."""
    sub = df[df.musim == musim].sort_values("tanggal")
    klub = sorted(set(sub.tim_kandang) | set(sub.tim_tandang))
    poin = {}
    for k in klub:
        laga = sub[(sub.tim_kandang == k) | (sub.tim_tandang == k)].tail(5)
        sendiri = laga.gol_kandang.where(laga.tim_kandang == k, laga.gol_tandang)
        lawan = laga.gol_tandang.where(laga.tim_kandang == k, laga.gol_kandang)
        poin[k] = int((3 * (sendiri > lawan) + (sendiri == lawan)).sum())
    urut = pd.Series(poin).sort_values(ascending=False, kind="stable")

    def daftar(bagian: pd.Series) -> str:
        return "".join(f'<div class="ov-jadwal"><span>{_logo(k)} {escape(k)}</span><b>{v} pts</b></div>'
                       for k, v in bagian.items())
    isi = (f'<div class="ov-dua"><div><small>Hottest</small>{daftar(urut.head(n))}</div>'
           f'<div><small>Coldest</small>{daftar(urut.tail(n)[::-1])}</div></div>')
    return _kartu("Form guide", "Points from the last 5 games", isi)


@st.cache_data(show_spinner=False)
def _posisi_klub(jalur: str, klub: str, musim: str) -> pd.DataFrame | None:
    """Posisi klasemen klub setelah tiap laganya. Menghitung ulang klasemen untuk setiap laga
    itu mahal, jadi hasilnya disimpan per klub dan musim."""
    from inti.data import muat_pertandingan
    df = muat_pertandingan(jalur)
    sub = df[df.musim == musim].sort_values("tanggal")
    if sub.empty or klub not in set(sub.tim_kandang) | set(sub.tim_tandang):
        return None
    klub_semua = sorted(set(sub.tim_kandang) | set(sub.tim_tandang))
    tanggal_klub = sub[(sub.tim_kandang == klub) | (sub.tim_tandang == klub)].tanggal.tolist()
    baris = []
    for i, tgl in enumerate(tanggal_klub, 1):
        s = sub[sub.tanggal <= tgl]
        tab = {k: [0, 0, 0] for k in klub_semua}  # poin, selisih, gol
        for r in s.itertuples():
            gk, gt = int(r.gol_kandang), int(r.gol_tandang)
            tab[r.tim_kandang][0] += 3 if gk > gt else 1 if gk == gt else 0
            tab[r.tim_tandang][0] += 3 if gt > gk else 1 if gk == gt else 0
            tab[r.tim_kandang][1] += gk - gt
            tab[r.tim_tandang][1] += gt - gk
            tab[r.tim_kandang][2] += gk
            tab[r.tim_tandang][2] += gt
        urut = sorted(klub_semua, key=lambda k: (-tab[k][0], -tab[k][1], -tab[k][2], k))
        baris.append({"laga": i, "posisi": urut.index(klub) + 1})
    d = pd.DataFrame(baris)
    return d


def posisi_per_pekan(df: pd.DataFrame, klub: str, musim: str = MUSIM_BERJALAN) -> None:
    """Posisi klasemen klub setelah setiap pekan musim ini."""
    from inti.sesi import JALUR_DATA
    d = _posisi_klub(str(JALUR_DATA), klub, musim)
    if d is None:
        return
    st.markdown(f'<div class="ov-judul-grafik"><b>League position</b>'
                f'<span>{escape(klub)} after each game of {escape(musim)}</span></div>', unsafe_allow_html=True)
    x = alt.X("laga:Q", title=None, axis=alt.Axis(tickMinStep=1))
    y = alt.Y("posisi:Q", title=None, scale=alt.Scale(domain=[20, 1], nice=False),
              axis=alt.Axis(values=[1, 4, 8, 12, 17, 20]))
    # area dari garis ke dasar klasemen, garis halus, titik hanya di laga terakhir
    area = alt.Chart(d).mark_area(interpolate="monotone", color=alt.Gradient(
        gradient="linear", x1=1, x2=1, y1=1, y2=0,
        stops=[alt.GradientStop(color="rgba(21,125,123,0)", offset=0),
               alt.GradientStop(color="rgba(21,125,123,0.16)", offset=1)])).encode(
        x=x, y=y, y2=alt.datum(20))
    garis = alt.Chart(d).mark_line(interpolate="monotone", strokeWidth=2.5, strokeCap="round",
                                   color="#157D7B").encode(x=x, y=y)
    akhir = alt.Chart(d.tail(1)).mark_point(filled=True, size=70, opacity=1, color="#157D7B",
                                            stroke="#FFFFFF", strokeWidth=2).encode(x=x, y=y)
    sorot = alt.selection_point(fields=["laga"], nearest=True, on="pointerover", empty=False, clear="pointerout")
    pemandu = alt.Chart(d).mark_rule(color="#CFD6CC").encode(
        x=x, opacity=alt.condition(sorot, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("laga:Q", title="Game"), alt.Tooltip("posisi:Q", title="Position")]).add_params(sorot)
    # tinggi sama dengan grafik Goals vs xG dan legenda setinggi legendanya, supaya sumbu x
    # kedua grafik sejajar
    grafik = _gaya_grafik(alt.layer(area, garis, pemandu, akhir), TINGGI_GRAFIK - TINGGI_LEGENDA)
    st.altair_chart(grafik, use_container_width=True)
    st.markdown('<div class="ov-legenda"><span><i class="garis posisi"></i>Position</span>'
                '<span><b class="titik"></b>After the last game</span></div>', unsafe_allow_html=True)



def form_dan_xg(df: pd.DataFrame, musim: str = MUSIM_BERJALAN) -> str:
    """Form guide dan Sharpest vs most wasteful dalam satu kartu, dipisah garis tipis."""
    def isi_dari(html: str) -> str:
        if not html:
            return ""
        a = html.index('<div class="ov-isi">') + len('<div class="ov-isi">')
        return html[a:html.rindex("</div></div></div>")]
    akhir = "" if musim == MUSIM_BERJALAN else " of the season"
    bagian = [("Form guide", f"Points from the last 5 games{akhir}", isi_dari(form_guide(df, musim=musim))),
              ("Sharpest vs most wasteful", "Goals compared with xG", isi_dari(tajam_boros(df, musim)))]
    isi = "".join(f'<div class="ov-bagian"><div class="judul">{j}</div><div class="ket">{k}</div>{h}</div>'
                  for j, k, h in bagian if h)
    return f'<div class="kartu ov-gabung">{isi}</div>'


# ------------------------------------------------------- musim lama (bukan musim berjalan)

def ringkasan_musim(df: pd.DataFrame, musim: str) -> str:
    """Pengganti Title race untuk musim yang sudah selesai: juara, empat besar, degradasi."""
    from halaman.history import klasemen
    from halaman.klasemen_liga import POTONGAN
    papan = klasemen(df, musim)
    if papan.empty:
        return ""
    for (m, klub), kurang in POTONGAN.items():
        if m == musim:
            papan.loc[papan.klub == klub, "poin"] -= kurang
    papan = papan.sort_values(["poin", "selisih", "gol_memasukkan"], ascending=False).reset_index(drop=True)

    def daftar(bagian: pd.DataFrame, awal: int) -> str:
        return "".join(f'<div class="ov-jadwal"><span>{i}. {_logo(r.klub)} {escape(r.klub)}</span><b>{r.poin} pts</b></div>'
                       for i, r in enumerate(bagian.itertuples(), awal))
    juara = papan.iloc[0]
    jalur = logo_klub(juara.klub)
    logo_juara = (f'<img {atribut_logo(str(jalur), LOGO_SEDANG)} alt="">' if jalur is not None
                  else f'<span class="kode-kecil">{escape(singkatan(juara.klub))}</span>')
    kartu = [
        # tata letak: juara besar di tengah kartu, runner-up di pita bawah
        _kartu("Champions", f"{juara.poin} points, {juara.menang} wins",
               f'<div class="ov-juara"><span class="ov-juara-logo">{logo_juara}</span>'
               f'<b>{escape(juara.klub)}</b></div>'
               f'<div class="ov-runner">{_logo(papan.klub[1])}'
               f'<span><small>Runners-up</small>{escape(papan.klub[1])}</span>'
               f'<b>{papan.poin[1]} pts</b></div>'),
        _kartu("Top four", "", daftar(papan.head(4), 1)),
        _kartu("Relegated", "", daftar(papan.tail(3), len(papan) - 2)),
    ]
    return '<div class="ov-tiga">' + "".join(kartu) + "</div>"


def pekan_akhir(df: pd.DataFrame, musim: str, n: int = 10) -> str:
    """Hasil laga terakhir musim itu (biasanya hari terakhir liga)."""
    sub = df[df.musim == musim].sort_values("tanggal").tail(n)
    if sub.empty:
        return ""
    baris = "".join(
        f'<a class="ov-hasil ov-jadwal-tautan" href="?buka=analisis&laga={i}" target="_self">'
        f'<span class="k">{escape(r.tim_kandang)}{_logo(r.tim_kandang)}</span>'
        f'<b>{int(r.gol_kandang)}-{int(r.gol_tandang)}</b>'
        f'<span class="t">{_logo(r.tim_tandang)}{escape(r.tim_tandang)}</span></a>'
        for i, r in sub.iterrows())
    t = sub.tanggal.max()
    return _kartu("Final day results", f"Last {len(sub)} games, up to {_tgl(t)}", baris)
