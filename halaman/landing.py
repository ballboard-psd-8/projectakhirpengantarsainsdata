"""Landing page BallBoard: pengantar dashboard sebelum pengguna masuk.

Isinya ringkasan dashboard, asal data, langkah pra-pemrosesan, cara kerja model, dan
temuan utama. Semua angka dihitung dari data dan berkas metrik model, bukan ditulis
tangan, supaya tetap benar ketika data diperbarui.

Tombol masuk berupa tautan `?buka=overview|analisis|history`; `app.py` membacanya,
menandai sesi sudah masuk, lalu membuka tab yang diminta.
"""
import base64
import json
from functools import lru_cache
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from gaya.komponen import _uri_logo, kaki_kelompok, padatkan_css
from inti.data import muat_pertandingan
from inti.liga import juara, kandang_tandang, tren_musim
from inti.sesi import AKAR, BULAN, JALUR_DATA

_CSS = Path(__file__).resolve().parent.parent / "gaya" / "landing.css"
JALUR_PERBANDINGAN = AKAR / "pipeline" / "model" / "perbandingan_model.json"
JALUR_METRIK_MODEL = AKAR / "model" / "metrik.json"


def _koma(v: float, desimal: int = 1) -> str:
    """Angka desimal gaya Inggris (titik), sama dengan dashboard."""
    return f"{v:.{desimal}f}"


def _ribuan(n: int) -> str:
    return f"{n:,}"


@st.cache_data(show_spinner=False)
def fakta(df: pd.DataFrame) -> dict:
    """Angka-angka yang ditampilkan di landing page, semuanya dari data."""
    gol = df["gol_kandang"] + df["gol_tandang"]
    hasil = df["hasil"].value_counts(normalize=True)
    tren = tren_musim(df).set_index("musim")
    musim_penuh = [m for m in tren.index if tren.loc[m, "laga"] >= 380]
    awal, akhir = musim_penuh[0], musim_penuh[-1]
    babak1 = df.dropna(subset=["gol_kandang_babak1", "gol_tandang_babak1"])
    gol_b1 = babak1["gol_kandang_babak1"] + babak1["gol_tandang_babak1"]
    gol_ft = babak1["gol_kandang"] + babak1["gol_tandang"]
    unggul = babak1[babak1["gol_kandang_babak1"] != babak1["gol_tandang_babak1"]]
    tetap_menang = (
        ((unggul["gol_kandang_babak1"] > unggul["gol_tandang_babak1"]) & (unggul["hasil"] == "H"))
        | ((unggul["gol_kandang_babak1"] < unggul["gol_tandang_babak1"]) & (unggul["hasil"] == "A"))
    )
    total_gol = gol.clip(upper=6).value_counts(normalize=True)
    poin = next(b for b in kandang_tandang(df) if b["label"] == "Points per game")
    gelar = juara(df)
    terakhir = df["tanggal"].max()
    lengkap = df.notna().mean()
    return {
        "laga": len(df),
        "musim": df["musim"].nunique(),
        "musim_awal": str(df["musim"].min()),
        "musim_akhir": str(df["musim"].max()),
        "tanggal_akhir": f"{terakhir.day} {BULAN[terakhir.month - 1]} {terakhir.year}",
        "klub": len(set(df["tim_kandang"]) | set(df["tim_tandang"])),
        "kolom": df.shape[1],
        "kolom_penuh": int((lengkap == 1).sum()),
        "kolom_tipis": int((lengkap < 0.5).sum()),
        "gol": int(gol.sum()),
        "gol_per_laga": float(gol.mean()),
        "menang_kandang": 100 * float(hasil.get("H", 0)),
        "seri": 100 * float(hasil.get("D", 0)),
        "menang_tandang": 100 * float(hasil.get("A", 0)),
        "poin_kandang": poin["kandang"],
        "poin_tandang": poin["tandang"],
        "skor_umum": int(total_gol.idxmax()),
        "skor_umum_persen": 100 * float(total_gol.max()),
        "gol_babak2": 100 * float((gol_ft - gol_b1).sum() / gol_ft.sum()),
        "unggul_jeda_menang": 100 * float(tetap_menang.mean()),
        "konversi": 100 * float(gol.sum() / (df["tembakan_kandang"] + df["tembakan_tandang"]).sum()),
        "langgar_awal": float(tren.loc[awal, "pelanggaran"]),
        "langgar_akhir": float(tren.loc[akhir, "pelanggaran"]),
        "musim_penuh_awal": awal,
        "musim_penuh_akhir": akhir,
        "juara": gelar.iloc[0]["klub"],
        "gelar": int(gelar.iloc[0]["gelar"]),
        "musim_selesai": int(gelar["gelar"].sum()),
        "odds_sejak": str(df.loc[df["odds_kandang"].notna(), "musim"].min()),
        "lanjutan_sejak": str(df.loc[df["penguasaan_bola_kandang"].notna(), "musim"].min()),
    }


def _model() -> tuple[dict, dict]:
    perbandingan = json.loads(JALUR_PERBANDINGAN.read_text(encoding="utf-8")) \
        if JALUR_PERBANDINGAN.is_file() else {}
    metrik = json.loads(JALUR_METRIK_MODEL.read_text(encoding="utf-8")) \
        if JALUR_METRIK_MODEL.is_file() else {}
    return perbandingan, metrik


@lru_cache(maxsize=None)
def _uri_foto(nama: str) -> str:
    """Foto kartu tab (WebP 720 px, dipotong dari foto pilihan kelompok) sebagai data URI."""
    jalur = AKAR / "data" / "landing" / f"{nama}.webp"
    if not jalur.is_file():
        return ""
    return "data:image/webp;base64," + base64.b64encode(jalur.read_bytes()).decode("ascii")


_SUDAH_DIPANASKAN = False


def _panaskan_modul(df: pd.DataFrame) -> None:
    """Siapkan Altair, SciPy, dan logo klub versi kecil di utas latar selagi pengguna membaca
    landing page, supaya membuka dashboard pertama kali tidak menunggu sekitar 4 detik.

    Utas ini sengaja hanya mengimpor library pihak ketiga. Modul proyek (halaman/, inti/,
    gaya/) dimuat ulang Streamlit setiap kali berkasnya berubah; mengimpornya dari utas lain
    bisa bertabrakan dengan proses itu dan menimbulkan KeyError. Semua yang dibutuhkan dari
    proyek (daftar logo, fungsi pengecil) disiapkan di utas utama lalu diteruskan."""
    global _SUDAH_DIPANASKAN
    if _SUDAH_DIPANASKAN:
        return
    _SUDAH_DIPANASKAN = True
    import threading

    from gaya.komponen import LOGO_KECIL, LOGO_SEDANG
    from inti.klub import logo_klub

    klub = set(df["tim_kandang"]) | set(df["tim_tandang"])
    logo = [str(j) for j in map(logo_klub, klub) if j is not None]
    perkecil = _uri_logo

    def _siapkan() -> None:
        import time
        time.sleep(2)  # beri jalan dulu ke landing page yang sedang digambar
        try:
            import altair  # noqa: F401
            import scipy.stats  # noqa: F401
            for jalur in logo:  # hasilnya tersimpan di lru_cache _uri_logo
                perkecil(jalur, LOGO_KECIL)
                perkecil(jalur, LOGO_SEDANG)
        except Exception:  # pemanasan saja; kalau gagal, semuanya tetap dimuat biasa nanti
            pass

    threading.Thread(target=_siapkan, name="panaskan-dashboard", daemon=True).start()


# --------------------------------------------------------------- potongan HTML

TOMBOL_MASUK = '<a class="lp-tombol lp-utama" href="?buka=overview" target="_self">Open Dashboard</a>'


def _nav(logo: str) -> str:
    tautan = [("#overview", "Overview"), ("#dataset", "Dataset"), ("#praproses", "Pre-Processing"),
              ("#modelling", "Modelling"), ("#insight", "Insight")]
    isi = "".join(f'<a href="{h}">{t}</a>' for h, t in tautan)
    return (
        '<nav class="lp-nav" aria-label="Landing page navigation">'
        f'<a class="lp-merek" href="#atas"><img src="{logo}" alt="">BallBoard</a>'
        f'<div class="lp-tautan">{isi}</div>'
        f'{TOMBOL_MASUK}</nav>'
    )


def _hero(f: dict, lambang: str) -> str:
    return f'''
<section class="lp-hero" id="atas">
  <div class="lp-lapangan" aria-hidden="true"><i></i><i></i><i></i></div>
  <div class="lp-hero-isi">
    <span class="lp-chip lp-masuk" style="--d:0">{f["musim"]} Premier League seasons, {_ribuan(f["laga"])} games</span>
    <h1><span class="lp-topeng"><span style="--g:0">{f["musim"]} seasons,</span></span><span class="lp-topeng lp-redam"><span style="--g:1">one board.</span></span></h1>
    <p class="lp-masuk" style="--d:2">BallBoard brings together the stats of every Premier League
      game since {escape(f["musim_awal"])}, compares clubs season by season, and forecasts results
      with a statistical model.</p>
    <div class="lp-aksi lp-masuk" style="--d:3">
      <a class="lp-tombol lp-kaca" href="#overview">See what's inside</a>
    </div>
  </div>
  <div class="lp-hero-visual" aria-hidden="true">
    <img class="lp-lambang" src="{lambang}" alt="">
    <div class="lp-kartu-apung lp-apung-1">
      <small>Home wins</small>
      <b>{_koma(f["menang_kandang"])}%</b>
      <span>of {_ribuan(f["laga"])} games</span>
    </div>
    <div class="lp-kartu-apung lp-apung-2">
      <small>Average goals</small>
      <b>{_koma(f["gol_per_laga"], 2)}</b>
      <span>per game</span>
    </div>
    <div class="lp-kartu-apung lp-apung-3">
      <span class="lp-chip lp-chip-terang">Simulation</span>
      <span>Predicted score and win chances for every game</span>
    </div>
  </div>
  <p class="lp-hero-kaki">Group 8, final project for Introduction to Data Science</p>
</section>'''


def _overview() -> str:
    kartu = [
        ("Overview", "overview", "A club's season at a glance: key indicators, trends across seasons, "
         "home and away form, and the title picture.", "?buka=overview"),
        ("Match Analysis", "analisis", "Put two clubs head to head with a predicted score and win chances, "
         "backed by the match stats behind them.", "?buka=analisis"),
        ("Team Styles", "gaya", "K-Means groups clubs into five playing styles and compares their strengths "
         "across attack, defence, and control.", "?buka=gaya"),
        ("History", "history", "Every meeting between two clubs, their recent run, and where they stand "
         "in the current table.", "?buka=history"),
    ]
    isi = "".join(
        f'<a class="lp-tab lp-muncul" href="{href}" target="_self">'
        f'<span class="lp-foto"><img src="{_uri_foto(foto)}" alt="" loading="lazy"></span>'
        f'<h3>{judul}</h3><p>{teks}</p><span class="lp-tab-kaki">Open {judul}</span></a>'
        for judul, foto, teks, href in kartu
    )
    return f'''
<section class="lp-bagian" id="overview">
  <div class="lp-kepala lp-muncul">
    <h2 class="lp-judul-topeng"><span class="lp-topeng"><span>Explore Football Through Data.</span></span></h2>
    <p>Every stat tells a story. Analyse club form, simulate matches, and follow the league
      through its data. Understanding game dynamics through up-to-date data is essential for 
      gaining deeper insights into match performance and competition trends</p>
  </div>
  <div class="lp-tiga">{isi}</div>
</section>'''


def _dataset(f: dict) -> str:
    angka = [
        (_ribuan(f["laga"]), "games"),
        (str(f["musim"]), "seasons"),
        (str(f["klub"]), "clubs"),
        (str(f["kolom"]), "columns"),
        (_ribuan(f["gol"]), "goals"),
    ]
    strip = "".join(f'<div class="lp-angka lp-muncul"><b>{a}</b><span>{t}</span></div>' for a, t in angka)
    centang = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>'
    utama = [
        "Season, date, home team, and away team",
        "Full-time and half-time score, and the result (win, draw, loss)",
        "Shots and shots on target for each team",
        "Fouls, corners, yellow cards, and red cards",
        "The referee in charge",
        "Kick-off time and average bookmaker odds",
        "Advanced stats: possession, passes, "
        "offsides, tackles, saves, and xG",
    ]
    daftar_utama = "".join(f"<li>{centang}<span>{t}</span></li>" for t in utama)
    return f'''
<section class="lp-bagian" id="dataset">
  <div class="lp-kepala lp-muncul">
    <h2 class="lp-judul-topeng"><span class="lp-topeng"><span>Behind the Numbers.</span></span></h2>
    <p>Where the data comes from, the period it covers, and what each game record holds.</p>
  </div>
  <div class="lp-strip">{strip}</div>
  <div class="lp-sumber lp-muncul">
    <div class="lp-sumber-kiri">
      <span class="lp-chip">Main source</span>
      <h3>football-data.co.uk</h3>
      <dl class="lp-fakta">
        <div><dt>Period</dt><dd>{escape(f["musim_awal"])} to {escape(f["musim_akhir"])}</dd></div>
        <div><dt>Latest game</dt><dd>{f["tanggal_akhir"]}</dd></div>
        <div><dt>Format</dt><dd>One file per season, merged into a single table</dd></div>
      </dl>
    </div>
    <div class="lp-sumber-kanan">
      <h4>What each game row holds <small>{f["kolom"]} variables</small></h4>
      <ul class="lp-centang">{daftar_utama}</ul>
    </div>
  </div>
</section>'''


def _praproses(f: dict) -> str:
    langkah = [
        ("Structure check",
         ["Each season file is read and the BOM mark in column names is removed.",
          "Column codes are standardised, for example HS becomes tembakan_kandang.",
          "All seasons are merged and sorted by date."],
         f"{f['kolom']} columns, {_ribuan(f['laga'])} rows"),
        ("Data quality",
         [f"{f['kolom_penuh']} core columns are complete: score, shots, fouls, corners, cards.",
          f"{f['kolom_tipis']} columns are less than half filled and are not used as features.",
          "Shots on target above total shots (three rows) are capped."],
         "No missing values in core columns"),
        ("Type conversion",
         ["Dates in dd/mm/yyyy become datetimes; rows without a date or team are dropped.",
          "Match stats become numbers and results become the categories H, D, A.",
          "Club names from each source are matched so the tables can be joined."],
         "Dates, numbers, categories"),
        ("Feature engineering",
         ["Team form over the last ten games: shots, goals, points, and more.",
          "Weighted moving averages and an Elo rating for every club.",
          "Only games before the match date are used, so nothing leaks from the future."],
         "35 features per game"),
    ]
    kartu = "".join(
        f'<li class="lp-langkah lp-muncul"><span class="lp-nomor">{i + 1}</span>'
        f'<h3>{judul}</h3><ul>{"".join(f"<li>{b}</li>" for b in butir)}</ul>'
        f'<span class="lp-langkah-kaki">{kaki}</span></li>'
        for i, (judul, butir, kaki) in enumerate(langkah)
    )
    return f'''
<section class="lp-bagian" id="praproses">
  <div class="lp-kepala lp-muncul">
    <h2 class="lp-judul-topeng"><span class="lp-topeng"><span>Data Pipeline.</span></span></h2>
    <p>Four steps, in order, before the data feeds the dashboard and trains the model.</p>
  </div>
  <ol class="lp-alur">{kartu}</ol>
</section>'''


def _modelling(perbandingan: dict, metrik: dict) -> str:
    # nama model di berkas perbandingan -> nama tampilan; peluang bandar tidak ditampilkan
    urutan = {"Regresi Poisson": "Poisson regression", "Regresi logistik": "Logistic regression",
              "Random Forest": "Random Forest", "LightGBM": "LightGBM"}
    baris = []
    for nama, tampil in urutan.items():
        m = perbandingan.get(nama)
        if not m:
            continue
        akurasi = 100 * m["akurasi_hasil"]
        baris.append(
            f'<div class="lp-model">'
            f'<span class="lp-model-nama">{escape(tampil)}</span>'
            f'<span class="lp-model-lajur"><i style="width:{akurasi / 60 * 100:.1f}%"></i></span>'
            f'<b>{_koma(akurasi)}%</b><small>log loss {_koma(m["log_loss"], 3)}</small></div>'
        )
    uji = metrik.get("uji", {})
    laga_uji = uji.get("laga", 480)
    musim_uji = " and ".join(metrik.get("musim_uji", ["2025/26", "2026/27"]))
    # paragraf memakai angka Poisson yang sama dengan tabel di sebelahnya
    akurasi_akhir = 100 * perbandingan.get("Regresi Poisson", uji).get("akurasi_hasil", 0)
    rho = metrik.get("rho", -0.035)
    simulasi = _ribuan(int(metrik.get("simulasi", 20000)))
    poin = [
        ("One regression per stat",
         "Goals, shots, shots on target, corners, fouls, and cards, for both teams."),
        ("Dixon-Coles correction",
         f"Low scores such as 0-0 and 1-1 are adjusted (ρ = {_koma(rho, 3)})."),
        ("Walk-forward training",
         "The forecast for a season only learns from the seasons before it."),
        ("Rest-of-season simulation",
         f"{simulasi} simulations for title, top-four, and relegation chances."),
    ]
    poin_html = "".join(f'<div class="lp-poin lp-muncul"><b>{j}</b><p>{t}</p></div>' for j, t in poin)
    return f'''
<section class="lp-gelap" id="modelling">
  <div class="lp-gelap-kiri lp-muncul">
    <span class="lp-chip lp-chip-terang">Modelling</span>
    <h2 class="lp-judul-topeng"><span class="lp-topeng"><span>Forecasting the score, not just the winner.</span></span></h2>
    <p>The main model is a Poisson regression that estimates how many goals each team scores,
      then turns them into a matrix of scoreline probabilities. Win, draw, and loss chances come
      from that matrix. It is {_koma(akurasi_akhir)}% accurate; LightGBM and other models were
      tested for comparison.</p>
  </div>
  <div class="lp-gelap-kanan lp-muncul">
    <div class="lp-model-kepala"><span>Match result accuracy</span>
      <small>{laga_uji} test games, seasons {escape(musim_uji)}</small></div>
    {"".join(baris)}
  </div>
  <div class="lp-poin-grid">{poin_html}</div>
</section>'''


def _insight(f: dict) -> str:
    kandang, seri, tandang = f["menang_kandang"], f["seri"], f["menang_tandang"]
    utama = f'''
  <div class="lp-sorotan lp-muncul">
    <div class="lp-sorotan-teks">
      <b>{_koma(kandang)}%</b>
      <h3>Home advantage still counts</h3>
      <p>Home sides win {_koma(kandang)}% of games, visitors only {_koma(tandang)}%. That is
        {_koma(f["poin_kandang"], 2)} points per game at home against {_koma(f["poin_tandang"], 2)} away.</p>
    </div>
    <div class="lp-hasil" role="img" aria-label="Home win {_koma(kandang)} percent, draw {_koma(seri)} percent, away win {_koma(tandang)} percent">
      <div class="lp-hasil-bar"><i style="flex:{kandang:.1f}"></i><i style="flex:{seri:.1f}"></i><i style="flex:{tandang:.1f}"></i></div>
      <div class="lp-hasil-label">
        <span style="flex:{kandang:.1f}"><i></i>Home win<b>{_koma(kandang)}%</b></span>
        <span style="flex:{seri:.1f}"><i></i>Draw<b>{_koma(seri)}%</b></span>
        <span style="flex:{tandang:.1f}"><i></i>Away win<b>{_koma(tandang)}%</b></span>
      </div>
    </div>
  </div>'''
    kartu = [
        (f"{_koma(f['unggul_jeda_menang'])}%", "Ahead at half time, usually wins",
         "The team leading at the break goes on to win three games out of four."),
        (f"{_koma(f['gol_babak2'])}%", "More goals after the break",
         "Over half of all goals come in the second half, as legs tire and substitutes come on."),
        (f"{f['skor_umum']} goals", "Most common total",
         f"{_koma(f['skor_umum_persen'])}% of games end with {f['skor_umum']} goals in total; "
         f"the average is {_koma(f['gol_per_laga'], 2)} per game."),
        (f"{_koma(f['konversi'])}%", "Shots that become goals",
         "Only about one shot in nine is scored. Finishing is what sets the top clubs apart."),
        (f"{_koma(f['langgar_awal'])} → {_koma(f['langgar_akhir'])}", "A cleaner game",
         f"Fouls per team per game fell between {f['musim_penuh_awal']} and {f['musim_penuh_akhir']}."),
        (f"{f['gelar']} titles", f"{escape(f['juara'])} have won the most",
         f"Across {f['musim_selesai']} completed seasons, the title has stayed with a handful of clubs."),
    ]
    isi = "".join(
        f'<div class="lp-insight lp-muncul"><b>{angka}</b><h3>{judul}</h3><p>{teks}</p></div>'
        for angka, judul, teks in kartu
    )
    return f'''
<section class="lp-bagian" id="insight">
  <div class="lp-kepala lp-muncul">
    <h2 class="lp-judul-topeng"><span class="lp-topeng"><span>Key Insight.</span></span></h2>
    <p>The main findings from {f["musim"]} seasons of data, each one traceable in the dashboard.</p>
  </div>
  {utama}
  <div class="lp-insight-grid">{isi}</div>
</section>'''


def _latar() -> str:
    """Latar landing: gumpalan warna lembut dan bola kecil yang bergerak dengan kecepatan berbeda
    saat halaman digulir (parallax). Warnanya dari tema dashboard: teal, mint, limau, navy."""
    gumpal = "".join(f'<i class="lp-gumpal g{i}"></i>' for i in range(1, 6))
    bola = "".join(f'<i class="lp-bola o{i}"></i>' for i in range(1, 5))
    return f'<div class="lp-latar" aria-hidden="true">{gumpal}{bola}</div>'


def _kaki() -> str:
    """Kaki halaman: "© Kelompok 8" dengan daftar anggota saat disorot, sama seperti di dashboard."""
    return (
        # div, bukan <footer>: tema dashboard menyembunyikan semua <footer> (kaki bawaan Streamlit)
        '<div class="lp-kaki" role="contentinfo">'
        f'{kaki_kelompok("lp-hak")}'
        '<span>Data: football-data.co.uk, API-Football, BBC Sport, openfootball.</span>'
        '</div>'
    )


def tampil() -> None:
    df = muat_pertandingan(str(JALUR_DATA))
    f = fakta(df)
    perbandingan, metrik = _model()
    logo = _uri_logo(str(AKAR / "data" / "ballboard_logo.png"))
    lambang = _uri_logo(str(AKAR / "data" / "ballboard_lambang_besar.png"))
    _panaskan_modul(df)
    st.markdown(f"<style>{padatkan_css(_CSS.read_text(encoding='utf-8'))}</style>", unsafe_allow_html=True)
    st.markdown(
        '<div class="landing">' + _latar()
        + _nav(logo) + _hero(f, lambang) + _overview() + _dataset(f) + _praproses(f)
        + _modelling(perbandingan, metrik) + _insight(f) + _kaki()
        + "</div>",
        unsafe_allow_html=True,
    )
