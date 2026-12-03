"""Model, prediksi, dan distribusi skor.

Prediksi utama berasal dari model regresi Poisson di folder
`pipeline/`, yang hasilnya tersimpan di `pipeline/data/prediksi_laga.csv`.
`prediksi` berbasis fitur di bawah dipakai sebagai cadangan dan untuk
mengukur perubahan relatif saat susunan pemain disunting.
"""
import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import poisson

from inti.fitur import NAMA_FITUR

# Rata-rata data nyata (9.880 laga): kandang 1,53 gol, tandang 1,18 gol.
GOL_RATA_TIM = 1.355
FAKTOR_KANDANG = 1.13   # 1,53 / 1,355
FAKTOR_TANDANG = 0.87   # 1,18 / 1,355
RHO_DIXON_COLES = -0.035  # disetel di pipeline/model_prediksi.py
JALUR_ENSEMBLE = Path(__file__).resolve().parent.parent / "pipeline" / "data" / "prediksi_laga.csv"
STAT_ENSEMBLE = ["tembakan", "tembakan_tepat", "sepak_pojok", "pelanggaran", "kartu_kuning",
                 "penguasaan_bola", "umpan", "akurasi_umpan", "penyelamatan_kiper"]


@lru_cache(maxsize=1)
def _tabel_ensemble(path: str) -> pd.DataFrame | None:
    if not os.path.exists(path):
        return None
    return pd.read_csv(path, low_memory=False).set_index(["musim", "tim_kandang", "tim_tandang"]).sort_index()


JALUR_KESIMPULAN = JALUR_ENSEMBLE.parent / "kesimpulan_laga.json"


@lru_cache(maxsize=1)
def _tabel_kesimpulan(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def kesimpulan_laga(musim: str, tim_k: str, tim_t: str, path: str = str(JALUR_KESIMPULAN)) -> dict | None:
    """Paragraf kesimpulan laga dari pipeline/kesimpulan_laga.py, atau None kalau belum ada.

    Kembalian berisi `teks`, `status` ("selesai" atau "mendatang"), dan `sumber`
    ("gemini" atau "template").
    """
    return _tabel_kesimpulan(path).get(f"{musim}|{tim_k}|{tim_t}")


def prediksi_ensemble(tim_k: str, tim_t: str, musim: str = "2026/27",
                      path: str = str(JALUR_ENSEMBLE)) -> dict | None:
    """Prediksi ensemble untuk satu laga, atau None kalau laganya tidak ada."""
    tabel = _tabel_ensemble(path)
    if tabel is None or (musim, tim_k, tim_t) not in tabel.index:
        return None
    r = tabel.loc[(musim, tim_k, tim_t)]
    r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
    if pd.isna(r["duga_gol_kandang"]):
        return None
    statistik = {}
    for nama in STAT_ENSEMBLE:
        k, t = r.get(f"duga_{nama}_kandang"), r.get(f"duga_{nama}_tandang")
        if pd.notna(k) and pd.notna(t):
            statistik[nama] = (float(k), float(t))
    return {"p_menang_kandang": float(r["peluang_menang_kandang"]),
            "p_seri": float(r["peluang_seri"]),
            "p_menang_tandang": float(r["peluang_menang_tandang"]),
            "gol_harapan_kandang": float(r["duga_gol_kandang"]),
            "gol_harapan_tandang": float(r["duga_gol_tandang"]),
            "statistik": statistik, "sumber": "ensemble",
            "skor_dugaan": str(r.get("skor_dugaan", "")) if pd.notna(r.get("skor_dugaan")) else None}


def muat_model(path: str = "model/model.joblib"):
    """Kembalikan model terlatih, atau None kalau berkasnya belum ada."""
    if not os.path.exists(path):
        return None
    import joblib
    return joblib.load(path)


def muat_evaluasi(path: str = "model/metrik.json") -> dict | None:
    """Kembalikan metrik evaluasi model, atau None kalau belum ada."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _gol_harapan(serang: dict, lawan: dict) -> float:
    """Gabungan serangan satu tim dan kebobolan lawan, dikali faktor kandang.

    Hanya memakai fitur gol dan `penanda_kandang`; kunci yang hilang diisi
    rata-rata liga, jadi dict parsial cukup untuk jalan mundur ini.
    """
    serangan = serang.get("rata_gol_dicetak", GOL_RATA_TIM)
    kebobolan = lawan.get("rata_gol_kebobolan", GOL_RATA_TIM)
    kandang = serang.get("penanda_kandang", 0.5)
    if np.isnan([serangan, kebobolan, kandang]).any():
        raise ValueError("Fitur gol atau penanda_kandang bernilai NaN; gol harapan "
                         "tidak bisa dihitung (bukan 0-0 yang pasti).")
    faktor = FAKTOR_TANDANG + (FAKTOR_KANDANG - FAKTOR_TANDANG) * kandang
    return max(0.0, (serangan + kebobolan) / 2 * faktor)


def distribusi_skor(gol_k: float, gol_t: float, maks: int = 6,
                    rho: float = 0.0) -> dict[tuple[int, int], float]:
    """Sebaran bersama skor (kandang, tandang), dua Poisson dinormalkan.

    `rho` mengaktifkan koreksi Dixon-Coles untuk skor 0-0, 1-0, 0-1, dan 1-1.
    Gol harapan 0 sah: poisson.pmf(0, 0) == 1.
    """
    gol_k, gol_t = max(0.0, gol_k), max(0.0, gol_t)
    ks = np.arange(maks + 1)
    m = np.outer(poisson.pmf(ks, gol_k), poisson.pmf(ks, gol_t))
    if rho:
        m[0, 0] *= 1 - gol_k * gol_t * rho
        m[1, 0] *= 1 + gol_t * rho
        m[0, 1] *= 1 + gol_k * rho
        m[1, 1] *= 1 - rho
    m = np.clip(m, 0, None)
    m /= m.sum()
    return {(int(i), int(j)): float(m[i, j]) for i in ks for j in ks}


def _hasil(k: int, t: int) -> str:
    return "H" if k > t else "A" if k < t else "D"


def skor_utama(dist: dict, hasil: str) -> tuple[int, int]:
    """Skor paling mungkin di antara yang konsisten dengan `hasil` (H/D/A)."""
    cocok = {s: p for s, p in dist.items() if _hasil(*s) == hasil}
    if not cocok:
        raise ValueError(f"Tidak ada skor untuk hasil {hasil!r}")
    return max(cocok, key=cocok.get)


def _peluang_dari_skor(dist: dict) -> tuple[float, float, float]:
    h = sum(p for s, p in dist.items() if _hasil(*s) == "H")
    d = sum(p for s, p in dist.items() if _hasil(*s) == "D")
    return h, d, 1.0 - h - d


def prediksi(fitur_k: dict, fitur_t: dict, model=None) -> dict:
    """Peluang hasil dan gol harapan untuk satu pertandingan.

    Dengan model, KESEPULUH fitur di KEDUA sisi wajib ada (vektor 20 nilai:
    kandang lalu tandang, masing-masing berurutan `NAMA_FITUR`). Tanpa model, jalan mundur Poisson cukup dengan
    fitur gol dan `penanda_kandang` saja.
    """
    gol_k = _gol_harapan(fitur_k, fitur_t)
    gol_t = _gol_harapan(fitur_t, fitur_k)

    if model is None:
        h, d, a = _peluang_dari_skor(distribusi_skor(gol_k, gol_t))
    else:
        for sisi, fitur in (("kandang", fitur_k), ("tandang", fitur_t)):
            hilang = [n for n in NAMA_FITUR if n not in fitur]
            if hilang:
                raise ValueError(
                    f"Fitur sisi {sisi} untuk model tidak lengkap, kurang: {hilang}")
        # Urutan kolom = tabel_pelatihan: sepuluh fitur kandang (_k), lalu
        # sepuluh fitur tandang (_t), masing-masing menurut NAMA_FITUR.
        x = [[fitur_k[n] for n in NAMA_FITUR] + [fitur_t[n] for n in NAMA_FITUR]]
        label = list(model.classes_)
        if set(label) != {"H", "D", "A"} or len(label) != 3:
            raise ValueError(
                f"model.classes_ berisi {label}, padahal kontraknya wajib string "
                '"H", "D", dan "A" (bukan 0/1/2 atau yang lain).')
        # predict_proba berurutan menurut classes_ (sklearn mengurutkan label
        # string, jadi A, D, H); selalu dipetakan lewat posisi, bukan urutan tetap.
        proba = dict(zip(label, model.predict_proba(x)[0]))
        h, d, a = float(proba["H"]), float(proba["D"]), float(proba["A"])

    return {"p_menang_kandang": h, "p_seri": d, "p_menang_tandang": a,
            "gol_harapan_kandang": gol_k, "gol_harapan_tandang": gol_t}


def pembanding(prediksi_uji: pd.DataFrame) -> dict[str, float]:
    """Akurasi model, selalu-kandang, dan ikut-odds pada baris yang sama."""
    df = prediksi_uji
    kolom_odds = ["odds_kandang", "odds_seri", "odds_tandang"]
    hilang = int(df[kolom_odds].isna().any(axis=1).sum())
    if hilang:
        raise ValueError(
            f"{hilang} baris punya odds kosong; pembanding hanya valid bila ketiga "
            "akurasi diukur pada baris yang sama, jadi data uji harus berada "
            "dalam musim 2019/20 atau lebih baru.")
    odds = df[["odds_kandang", "odds_seri", "odds_tandang"]].to_numpy()
    tebak_odds = np.array(["H", "D", "A"])[odds.argmin(axis=1)]
    return {
        "model": float((df["prediksi"] == df["hasil"]).mean()),
        "selalu_kandang": float((df["hasil"] == "H").mean()),
        "ikut_odds": float((tebak_odds == df["hasil"].to_numpy()).mean()),
    }
