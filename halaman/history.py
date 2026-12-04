"""Halaman History: rekor pertemuan historis, bentuk permainan, dan klasemen."""
from html import escape
from urllib.parse import quote

import pandas as pd
import streamlit as st

from gaya.komponen import LOGO_SEDANG, angka_hitung, atribut_logo, lencana_laga, logo_kecil, warna_aksen
from inti.data import klub_musim, muat_pertandingan
from inti.klub import logo_klub, singkatan, warna_klub
from inti.model import prediksi_ensemble
from inti.sesi import BULAN, JALUR_DATA

MUSIM_BERJALAN = "2026/27"
KABUT = "#8FA6B0"


def rekor_pertemuan(df: pd.DataFrame, klub_a: str, klub_b: str) -> dict:
    """Rekor head-to-head seluruh pertemuan dari sudut pandang klub_a."""
    laga_ab = df[(df["tim_kandang"] == klub_a) & (df["tim_tandang"] == klub_b)]
    laga_ba = df[(df["tim_kandang"] == klub_b) & (df["tim_tandang"] == klub_a)]

    menang = int((laga_ab["hasil"] == "H").sum() + (laga_ba["hasil"] == "A").sum())
    seri = int((laga_ab["hasil"] == "D").sum() + (laga_ba["hasil"] == "D").sum())
    kalah = int((laga_ab["hasil"] == "A").sum() + (laga_ba["hasil"] == "H").sum())
    total = menang + seri + kalah

    return {"menang": menang, "seri": seri, "kalah": kalah, "total": total}


def keadaan_riwayat(total: int) -> str:
    """Status riwayat pertemuan: kosong (0), tipis (1-3), penuh (>=4)."""
    if total == 0:
        return "kosong"
    elif total < 4:
        return "tipis"
    return "penuh"


def klasemen(df: pd.DataFrame, musim: str) -> pd.DataFrame:
    """Tabel klasemen lengkap untuk musim tertentu terurut menurun berdasarkan poin."""
    sub = df[df["musim"] == musim]
    klub_list = sorted(set(sub["tim_kandang"]) | set(sub["tim_tandang"]))

    baris = []
    for k in klub_list:
        kandang = sub[sub["tim_kandang"] == k]
        tandang = sub[sub["tim_tandang"] == k]

        m_k = int((kandang["hasil"] == "H").sum())
        s_k = int((kandang["hasil"] == "D").sum())
        k_k = int((kandang["hasil"] == "A").sum())
        gm_k = int(kandang["gol_kandang"].sum())
        gk_k = int(kandang["gol_tandang"].sum())

        m_t = int((tandang["hasil"] == "A").sum())
        s_t = int((tandang["hasil"] == "D").sum())
        k_t = int((tandang["hasil"] == "H").sum())
        gm_t = int(tandang["gol_tandang"].sum())
        gk_t = int(tandang["gol_kandang"].sum())

        main = len(kandang) + len(tandang)
        menang = m_k + m_t
        seri = s_k + s_t
        kalah = k_k + k_t
        gm = gm_k + gm_t
        gk = gk_k + gk_t
        selisih = gm - gk
        poin = menang * 3 + seri * 1

        baris.append({
            "klub": k,
            "main": main,
            "menang": menang,
            "seri": seri,
            "kalah": kalah,
            "gol_memasukkan": gm,
            "gol_kemasukan": gk,
            "selisih": selisih,
            "poin": poin,
        })

    res = pd.DataFrame(baris)
    res = res.sort_values(
        by=["poin", "selisih", "gol_memasukkan", "klub"],
        ascending=[False, False, False, True],
        kind="stable",
    ).reset_index(drop=True)
    return res


def laga_terakhir(df: pd.DataFrame, klub: str, n: int = 10) -> pd.DataFrame:
    """n laga terakhir klub, urut waktu (lama ke baru)."""
    return df[(df["tim_kandang"] == klub) | (df["tim_tandang"] == klub)].sort_values(
        "tanggal", kind="stable"
    ).tail(n)


def bentuk_permainan(df: pd.DataFrame, klub: str, n: int = 10) -> list[str]:
    """Hasil n laga terakhir klub ('M', 'S', 'K') urut waktu."""
    laga_klub = laga_terakhir(df, klub, n)

    hasil = []
    for row in laga_klub.itertuples():
        if row.tim_kandang == klub:
            res = "M" if row.hasil == "H" else ("S" if row.hasil == "D" else "K")
        else:
            res = "M" if row.hasil == "A" else ("S" if row.hasil == "D" else "K")
        hasil.append(res)
    return hasil


def _daftar_pertemuan(df: pd.DataFrame, klub_a: str, klub_b: str, n: int = 10) -> pd.DataFrame:
    """Daftar pertemuan head-to-head terakhir antara dua klub."""
    sub = df[
        ((df["tim_kandang"] == klub_a) & (df["tim_tandang"] == klub_b))
        | ((df["tim_kandang"] == klub_b) & (df["tim_tandang"] == klub_a))
    ].sort_values("tanggal", kind="stable").tail(n)
    return sub


def fakta_pertemuan(df: pd.DataFrame, klub: str, lawan: str) -> list[str]:
    """Kalimat singkat tentang seluruh pertemuan dua klub, dari sisi `klub`."""
    semua = _daftar_pertemuan(df, klub, lawan, n=10_000)
    if semua.empty:
        return [f"{escape(klub)} and {escape(lawan)} have never met in the Premier League."]
    k, t = escape(klub), escape(lawan)
    sendiri = semua.gol_kandang.where(semua.tim_kandang == klub, semua.gol_tandang)
    kemasukan = semua.gol_tandang.where(semua.tim_kandang == klub, semua.gol_kandang)
    selisih = sendiri - kemasukan
    fakta = []

    rekor = rekor_pertemuan(df, klub, lawan)
    unggul = k if rekor["menang"] > rekor["kalah"] else t if rekor["kalah"] > rekor["menang"] else None
    fakta.append(f"<b>{unggul}</b> lead the head-to-head, {max(rekor['menang'], rekor['kalah'])} wins "
                 f"to {min(rekor['menang'], rekor['kalah'])}." if unggul
                 else f"The head-to-head is level at {rekor['menang']} wins each.")

    kandang = semua[semua.tim_kandang == klub]
    if len(kandang):
        m = int((kandang.hasil == "H").sum())
        fakta.append(f"At home, {k} have won {m} of {len(kandang)} meetings.")

    fakta.append(f"{_koma_satu((sendiri + kemasukan).mean())} goals per game on average.")

    # rentetan saat ini dari sisi klub
    hasil = ["M" if x > 0 else "S" if x == 0 else "K" for x in selisih]
    akhir, n = hasil[-1], 0
    for h in reversed(hasil):
        if (akhir == "K") != (h == "K"):
            break
        n += 1
    if n >= 2:
        fakta.append(f"{k} are unbeaten in the last {n} meetings." if akhir != "K"
                     else f"{t} are unbeaten in the last {n} meetings.")
    return fakta


def _koma_satu(v: float) -> str:
    return f"{v:.1f}"


# ------------------------------------------------------------- potongan HTML

def _tgl(ts: pd.Timestamp) -> str:
    return f"{ts.day} {BULAN[ts.month - 1][:3]} {ts.year}"


def _logo_duel(klub: str) -> str:
    jalur = logo_klub(klub)
    if jalur is None:
        return f'<span class="kode-besar">{escape(singkatan(klub))}</span>'
    return f'<img {atribut_logo(str(jalur), LOGO_SEDANG)} alt="">'


def _hasil_klub(row, klub: str) -> str:
    if row.hasil == "D":
        return "S"
    return "M" if (row.tim_kandang == klub) == (row.hasil == "H") else "K"


def _duel(df: pd.DataFrame, klub: str, lawan: str, aksen: str) -> str:
    """Kepala navy: dua klub berhadapan, rekor menang-seri-kalah di tengah, batang proporsi di bawah."""
    rekor = rekor_pertemuan(df, klub, lawan)
    status = keadaan_riwayat(rekor["total"])
    warna_lawan = warna_aksen(warna_klub(lawan))
    if warna_lawan == aksen:
        warna_lawan = KABUT
    if status == "kosong":
        angka = '<div class="duel-angka"><div><b>0</b><small>meetings</small></div></div>'
        batang = ""
        catatan = '<div class="duel-catatan">Never met in the Premier League.</div>'
    else:
        angka = (
            '<div class="duel-angka">'
            f'<div><b>{angka_hitung(rekor["menang"])}</b>'
            f'<small>{escape(singkatan(klub))} wins</small></div>'
            f'<div><b>{angka_hitung(rekor["seri"], tunda_ms=200)}</b><small>draws</small></div>'
            f'<div><b>{angka_hitung(rekor["kalah"], tunda_ms=280)}</b>'
            f'<small>{escape(singkatan(lawan))} wins</small></div>'
            '</div>'
        )
        bagian = [(rekor["menang"], aksen), (rekor["seri"], "#7FA6B5"), (rekor["kalah"], warna_lawan)]
        batang = '<div class="duel-batang">' + "".join(
            f'<span style="flex:{n};background:{w};--i:{i}"></span>'
            for i, (n, w) in enumerate(bagian) if n > 0
        ) + "</div>"
        if status == "tipis":
            catatan = (f'<div class="duel-catatan peringatan">Only {rekor["total"]} meetings, '
                       'too few to read much into.</div>')
        else:
            catatan = (f'<div class="duel-catatan">{rekor["total"]} Premier League meetings '
                       'since 2000/01.</div>')
    return (
        '<div class="duel"><div class="duel-baris">'
        f'<div class="duel-tim">{_logo_duel(klub)}<div><b>{escape(klub)}</b>'
        '</div></div>'
        f'{angka}'
        f'<div class="duel-tim kanan">{_logo_duel(lawan)}<div><b>{escape(lawan)}</b>'
        '</div></div>'
        f'</div>{batang}{catatan}{_lima_terakhir(df, klub, lawan)}</div>'
        f'{_pertemuan_berikut(klub, lawan)}'
    )


def _lini_pertemuan(df: pd.DataFrame, klub: str, lawan: str) -> str:
    laga = _daftar_pertemuan(df, klub, lawan, 10).iloc[::-1]  # terbaru di atas
    if laga.empty:
        isi = '<div class="kartu-kosong">No meetings yet.</div>'
    else:
        baris = []
        for i, r in enumerate(laga.itertuples()):
            hasil = _hasil_klub(r, klub)
            baris.append(
                f'<a class="lini-baris lini-tautan" href="?buka=analisis&laga={r.Index}" target="_self" '
                f'style="--i:{i}"><time>{_tgl(r.tanggal)}</time>'
                f'<div class="tuan"><span>{escape(r.tim_kandang)}</span>{logo_kecil(r.tim_kandang)}</div>'
                f'<span class="lini-skor {hasil}">{int(r.gol_kandang)} - {int(r.gol_tandang)}</span>'
                f'<div class="tamu">{logo_kecil(r.tim_tandang)}<span>{escape(r.tim_tandang)}</span></div>'
                '</a>'
            )
        isi = f'<div class="lini">{"".join(baris)}</div>'
    return (f'<div class="blok" style="--urutan:1"><div class="blok-judul"><b>Match history</b>'
            f'<span>Tap a game for its stats</span></div>{isi}</div>')


def _blok_klasemen(df: pd.DataFrame, klub: str, lawan: str, aksen: str) -> str:
    papan = klasemen(df, MUSIM_BERJALAN)
    akhir = df.loc[df["musim"] == MUSIM_BERJALAN, "tanggal"].max()
    n = len(papan)
    baris = []
    for i, r in enumerate(papan.itertuples(), start=1):
        kelas = []
        if i <= 4:
            kelas.append("eropa")
        if i > n - 3:
            kelas.append("degradasi")
        if r.klub == klub:
            kelas.append("saya")
        gaya = f"--i:{i};--aksen:{aksen}" if r.klub == klub else f"--i:{i}"
        nama = escape(r.klub) + (' <small class="keterangan">lawan</small>' if r.klub == lawan else "")
        baris.append(
            f'<tr class="{" ".join(kelas)}" style="{gaya}">'
            f'<td class="pos kiri"><span>{i}</span></td>'
            f'<td class="klub kiri"><span class="klub-isi">{logo_kecil(r.klub)}<span>{nama}</span></span></td>'
            f'<td>{r.main}</td><td>{r.menang}</td><td>{r.seri}</td><td>{r.kalah}</td>'
            f'<td>{r.gol_memasukkan}</td><td>{r.gol_kemasukan}</td><td>{r.selisih:+d}</td>'
            f'<td class="poin">{r.poin}</td></tr>'
        )
    kepala = "".join(f"<th>{h}</th>" for h in ["Main", "M", "S", "K", "GM", "GK", "SG", "Poin"])
    return (
        f'<div class="blok" style="--urutan:3"><div class="blok-judul"><b>Klasemen {MUSIM_BERJALAN}</b>'
        f'<span>Sampai {akhir.day} {BULAN[akhir.month - 1]} {akhir.year}</span></div>'
        '<table class="klasemen"><thead><tr><th class="kiri">Pos</th><th class="kiri">Klub</th>'
        f'{kepala}</tr></thead><tbody>{"".join(baris)}</tbody></table>'
        '<div class="klasemen-legenda"><span><i style="background:#157D7B"></i>Empat besar</span>'
        '<span><i style="background:#A4161A"></i>Zona degradasi</span></div></div>'
    )


# ------------------------------------------------------------- tambahan Match History

def _hasil_semua(df: pd.DataFrame, klub: str, lawan: str) -> pd.DataFrame:
    """Semua pertemuan dengan kolom gol klub, gol lawan, dan hasil dari sisi klub."""
    semua = _daftar_pertemuan(df, klub, lawan, n=10_000).copy()
    kandang = semua.tim_kandang == klub
    semua["gol_a"] = semua.gol_kandang.where(kandang, semua.gol_tandang).astype(int)
    semua["gol_b"] = semua.gol_tandang.where(kandang, semua.gol_kandang).astype(int)
    semua["h"] = ["M" if x > y else "S" if x == y else "K" for x, y in zip(semua.gol_a, semua.gol_b)]
    return semua


def _lima_terakhir(df: pd.DataFrame, klub: str, lawan: str) -> str:
    semua = _hasil_semua(df, klub, lawan).tail(5)
    if semua.empty:
        return ""
    # lencana polos tanpa kartu keterangan saat disorot
    huruf = {"M": "W", "S": "D", "K": "L"}
    bulat = "".join(f'<span class="{r.h}" style="--i:{i}">{huruf[r.h]}</span>'
                    for i, r in enumerate(semua.itertuples()))
    return (f'<div class="duel-lima"><small>Last {len(semua)} meetings for {escape(klub)}</small>'
            f'<div class="bentuk">{bulat}</div></div>')


def _pertemuan_berikut(klub: str, lawan: str) -> str:
    """Strip di bawah kepala duel kalau dua klub masih akan bertemu musim ini."""
    from halaman.klasemen_liga import JALUR_JADWAL
    from halaman.overview_musim import _baca
    j = _baca(str(JALUR_JADWAL), tanggal=True)
    if j.empty:
        return ""
    j = j[(j.musim == MUSIM_BERJALAN) & ~j.sudah_main.astype(str).str.lower().eq("true")
          & (((j.tim_kandang == klub) & (j.tim_tandang == lawan))
             | ((j.tim_kandang == lawan) & (j.tim_tandang == klub)))].sort_values("tanggal")
    if j.empty:
        return ""
    r = j.iloc[0]
    p = prediksi_ensemble(r.tim_kandang, r.tim_tandang)
    peluang = ""
    if p:
        peluang = (f'<span>{escape(r.tim_kandang)} <b>{round(100 * p["p_menang_kandang"])}%</b></span>'
                   f'<span>Draw <b>{round(100 * p["p_seri"])}%</b></span>'
                   f'<span>{escape(r.tim_tandang)} <b>{round(100 * p["p_menang_tandang"])}%</b></span>')
    tautan = f'?buka=analisis&sim={quote(r.tim_kandang)}|{quote(r.tim_tandang)}'
    return (f'<a class="duel-berikut" href="{tautan}" target="_self"><div><small>Next meeting</small>'
            f'<b>{_tgl(r.tanggal)}, at {escape(r.tim_kandang)}</b></div>'
            f'<div class="duel-berikut-peluang">{peluang}</div><span class="duel-berikut-buka">Prediction →</span></a>')


def _runtun(hasil: list[str], aman) -> tuple[int, int]:
    """Panjang dan posisi akhir rentetan terpanjang yang memenuhi `aman`."""
    terbaik, akhir, n = 0, -1, 0
    for i, h in enumerate(hasil):
        n = n + 1 if aman(h) else 0
        if n > terbaik:
            terbaik, akhir = n, i
    return terbaik, akhir


def _sorotan(df: pd.DataFrame, klub: str, lawan: str) -> str:
    """Empat kartu cerita: kemenangan terbesar tiap klub, laga paling banyak gol, rentetan terpanjang."""
    semua = _hasil_semua(df, klub, lawan).reset_index(drop=True)
    if semua.empty:
        return ""

    def kartu(label: str, angka: str, ket: str, i: int) -> str:
        return (f'<div class="h2h-sorot" style="--i:{i}"><small>{label}</small><b>{angka}</b>'
                f'<span>{ket}</span></div>')

    def laga(r) -> str:
        return f'{_tgl(r.tanggal)}, at {escape(r.tim_kandang)}'

    isi = []
    for nama, kol_a, kol_b in ((klub, "gol_a", "gol_b"), (lawan, "gol_b", "gol_a")):
        selisih = semua[kol_a] - semua[kol_b]
        if (selisih > 0).any():
            r = semua.loc[selisih.idxmax()]
            isi.append(kartu(f"Biggest {escape(nama)} win", f'{r[kol_a]}-{r[kol_b]}', laga(r), len(isi)))
        else:
            isi.append(kartu(f"Biggest {escape(nama)} win", "None", "No wins in this fixture yet", len(isi)))

    total = semua.gol_a + semua.gol_b
    r = semua.loc[total.idxmax()]
    # nama klub disingkat (ARS, AST, ...) bila keduanya terlalu panjang untuk satu baris kartu
    k_, t_ = r.tim_kandang, r.tim_tandang
    if len(k_) + len(t_) > 16:
        k_, t_ = singkatan(k_), singkatan(t_)
    isi.append(kartu("Most goals in a game", f'{int(total.max())} goals',
                     f'{escape(k_)} {int(r.gol_kandang)}-{int(r.gol_tandang)} '
                     f'{escape(t_)}, {_tgl(r.tanggal)}', len(isi)))

    hasil = list(semua.h)
    n_a, i_a = _runtun(hasil, lambda h: h != "K")
    n_b, i_b = _runtun(hasil, lambda h: h != "M")
    nama, n, i = (klub, n_a, i_a) if n_a >= n_b else (lawan, n_b, i_b)
    awal = semua.tanggal.iloc[i - n + 1].year
    akhir = semua.tanggal.iloc[i].year
    rentang = f"{awal}" if awal == akhir else f"{awal} to {akhir}"
    isi.append(kartu("Longest unbeaten run", f'{n} games', f'{escape(nama)}, {rentang}', len(isi)))
    return f'<div class="h2h-sorotan">{"".join(isi)}</div>'


def _posisi_seri(menang: int, seri: int, kalah: int) -> float:
    """Posisi (persen) titik tengah ruas seri pada batang, untuk meletakkan label "Draw".

    Dijepit 25-75% supaya label seri tidak menabrak label kedua klub di ujung batang.
    """
    total = (menang + seri + kalah) or 1
    return min(max(100 * (menang + seri / 2) / total, 25.0), 75.0)


def _kandang_tandang(df: pd.DataFrame, klub: str, lawan: str, aksen: str, warna_lawan: str) -> str:
    """Rekor pertemuan dipisah menurut tuan rumah."""
    semua = _hasil_semua(df, klub, lawan)
    baris = []
    for tuan in (klub, lawan):
        sub = semua[semua.tim_kandang == tuan]
        if sub.empty:
            continue
        m, s_, k = (int((sub.h == x).sum()) for x in ("M", "S", "K"))
        batang = "".join(f'<span style="flex:{n};background:{w}"></span>'
                         for n, w in ((m, aksen), (s_, "#B8C4C9"), (k, warna_lawan)) if n)
        baris.append(
            f'<div class="kt-h2h"><div class="kt-h2h-kepala">{logo_kecil(tuan)}<b>At {escape(tuan)}</b>'
            f'<span>{len(sub)} games</span></div>'
            f'<div class="kt-h2h-batang">{batang}</div>'
            f'<div class="kt-h2h-angka"><span>{escape(singkatan(klub))} {m}</span>'
            f'<span class="tengah" style="left:{_posisi_seri(m, s_, k):.1f}%">Draw {s_}</span>'
            f'<span>{escape(singkatan(lawan))} {k}</span></div>'
            f'<small>Goals {int(sub.gol_a.sum())}-{int(sub.gol_b.sum())} for {escape(klub)}</small></div>')
    if not baris:
        return ""
    return (f'<div class="blok" style="--urutan:2"><div class="blok-judul"><b>Home and away</b>'
            f'<span>Who wins where</span></div>{"".join(baris)}</div>')


def insight_pertemuan(df: pd.DataFrame, klub: str, lawan: str) -> list[str]:
    """Insight pertemuan dua klub: membaca pola, bukan sekadar membacakan angka.

    Paling banyak tiga kalimat: siapa yang menguasai laga ini (kepala duel), pengaruh
    kandang, dan gol di kedua kandang (kartu "Home and away"). Setiap kalimat hanya mengutip
    angka yang sudah tampil di halaman; perbandingan dipakai untuk menarik kesimpulan.
    """
    semua = _hasil_semua(df, klub, lawan).reset_index(drop=True)
    k, t = f"<b>{escape(klub)}</b>", f"<b>{escape(lawan)}</b>"
    if semua.empty:
        return [f"{k} and {t} have never met in the Premier League, so there is no history to read yet."]
    isi = []

    # 1. siapa yang menguasai laga ini (kepala duel)
    rekor = rekor_pertemuan(df, klub, lawan)
    m, s_, kl, total = rekor["menang"], rekor["seri"], rekor["kalah"], rekor["total"]
    if total < 4:
        isi.append(f"Only {total} meetings so far, too few to call a clear pattern in this fixture.")
    elif max(m, kl) >= 2 * max(min(m, kl), 1):
        kuat, lemah = (k, t) if m > kl else (t, k)
        isi.append(f"{kuat} clearly dominate this fixture: {max(m, kl)} wins against {min(m, kl)} "
                   f"for {lemah}, so {kuat} usually go in as the stronger side.")
    elif m != kl:
        kuat = k if m > kl else t
        isi.append(f"{kuat} have the edge ({max(m, kl)} wins to {min(m, kl)}), but not by much; "
                   f"this fixture is fairly competitive.")
    else:
        isi.append(f"Perfectly balanced at {m} wins each, so neither side can count on history here.")

    # 2. pengaruh kandang (kartu Home and away)
    di_kandang = semua[semua.tim_kandang == klub]
    di_tandang = semua[semua.tim_kandang == lawan]
    # kesimpulan soal kandang dan gol baru bermakna bila tiap tempat punya cukup laga
    if len(di_kandang) >= 2 and len(di_tandang) >= 2 and total >= 4:
        mk, mt = int((di_kandang.h == "M").sum()), int((di_tandang.h == "M").sum())
        lk, lt = int((di_kandang.h == "K").sum()), int((di_tandang.h == "K").sum())
        klub_lebih_baik_di_kandang = mk / len(di_kandang) > mt / len(di_tandang)
        lawan_lebih_baik_di_kandang = lt / len(di_tandang) > lk / len(di_kandang)
        if klub_lebih_baik_di_kandang and lawan_lebih_baik_di_kandang:
            isi.append(f"Both sides win more often on home soil ({k} {mk} of {len(di_kandang)} at home, "
                       f"{t} {lt} of {len(di_tandang)} at home), so venue likely shapes the result.")
        elif klub_lebih_baik_di_kandang:
            isi.append(f"Home helps {k} ({mk} wins in {len(di_kandang)} at home against {mt} in "
                       f"{len(di_tandang)} away), while {t} do no better at their own ground.")
        elif lawan_lebih_baik_di_kandang:
            isi.append(f"{t} are tougher at home ({lt} wins there against {lk} away), while {k} "
                       f"fare about the same anywhere, so the away trip is the harder test for {k}.")
        else:
            isi.append(f"Venue barely matters: {k} win {mk} of {len(di_kandang)} at home and "
                       f"{mt} of {len(di_tandang)} away, so the stronger side tends to win anywhere.")

        # 3. gol: siapa yang lebih tajam di kedua tempat
        ga_k, gb_k = int(di_kandang.gol_a.sum()), int(di_kandang.gol_b.sum())
        ga_t, gb_t = int(di_tandang.gol_a.sum()), int(di_tandang.gol_b.sum())
        if ga_k > gb_k and ga_t > gb_t:
            isi.append(f"{k} outscore {t} at both grounds ({ga_k}-{gb_k} and {ga_t}-{gb_t}), "
                       f"so their edge comes from attacking quality, not just home support.")
        elif ga_k < gb_k and ga_t < gb_t:
            isi.append(f"{t} outscore {k} at both grounds ({gb_k}-{ga_k} and {gb_t}-{ga_t}), "
                       f"a sign of a consistent gap in attacking quality.")
        elif ga_k > gb_k and ga_t < gb_t:
            isi.append(f"Goals follow the venue ({ga_k}-{gb_k} at {escape(klub)}, {ga_t}-{gb_t} at "
                       f"{escape(lawan)}): each side scores more at home, which again points to "
                       f"home advantage.")
        else:
            isi.append(f"Neither side is consistently sharper in front of goal ({ga_k}-{gb_k} at "
                       f"{escape(klub)}, {ga_t}-{gb_t} at {escape(lawan)}), so goals have been hard "
                       f"to call in this fixture.")

    return isi


def _blok_insight(df: pd.DataFrame, klub: str, lawan: str) -> str:
    """Kartu insight dengan gaya catatan di Match Analysis."""
    isi = "".join(f'<div style="--i:{i}"><i></i><span>{t}</span></div>'
                  for i, t in enumerate(insight_pertemuan(df, klub, lawan)))
    return (f'<div class="blok blok-insight" style="--urutan:3"><div class="blok-judul"><b>Insight</b>'
            f'<span>What the history suggests</span></div><div class="catatan">{isi}</div></div>')


def tampil() -> None:
    df = muat_pertandingan(str(JALUR_DATA))
    semua_klub = klub_musim(df, MUSIM_BERJALAN)
    if st.session_state.get("hist_klub") not in semua_klub:
        bawaan = st.session_state.get("klub", "Arsenal")
        st.session_state["hist_klub"] = bawaan if bawaan in semua_klub else semua_klub[0]

    kol_judul, kol_klub, kol_lawan = st.columns([3, 1.3, 1.3], vertical_alignment="top")
    with kol_judul:
        st.markdown(
            '<div class="kepala-hal"><div><h2>History</h2>'
            '<p>Head-to-head and the table</p></div></div>',
            unsafe_allow_html=True,
        )
    with kol_klub:
        klub = st.selectbox("Club", semua_klub, key="hist_klub")
    daftar_lawan = [k for k in semua_klub if k != klub]
    if st.session_state.get("history_lawan") not in daftar_lawan:
        st.session_state["history_lawan"] = daftar_lawan[0]
    with kol_lawan:
        lawan = st.selectbox("Opponent", daftar_lawan, key="history_lawan")
    aksen = warna_aksen(warna_klub(klub))

    warna_lawan = warna_aksen(warna_klub(lawan))
    if warna_lawan == aksen:
        warna_lawan = KABUT

    st.markdown(_duel(df, klub, lawan, aksen), unsafe_allow_html=True)
    st.markdown(_sorotan(df, klub, lawan), unsafe_allow_html=True)
    with st.container(key="hist-grid"):
        kol_a, kol_b = st.columns([1.25, 1])
        with kol_a:
            st.markdown(_lini_pertemuan(df, klub, lawan), unsafe_allow_html=True)
        with kol_b:
            st.markdown(_kandang_tandang(df, klub, lawan, aksen, warna_lawan), unsafe_allow_html=True)
            st.markdown(_blok_insight(df, klub, lawan), unsafe_allow_html=True)
    from halaman.klasemen_liga import panel_klasemen, pilih_musim
    with st.container(key="klasemen-history"):
        musim_kl = pilih_musim(df, "hist_musim_klasemen")
        st.markdown(panel_klasemen(df, musim_kl, sorot=klub, lawan=lawan), unsafe_allow_html=True)
    from halaman.overview import _panel_juara
    st.markdown(_panel_juara(df, klub, aksen), unsafe_allow_html=True)
