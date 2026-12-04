import pytest
from inti.data import muat_pertandingan
from halaman.history import rekor_pertemuan, keadaan_riwayat, klasemen, bentuk_permainan


@pytest.fixture(scope="module")
def df():
    return muat_pertandingan()


def test_keadaan_kosong_untuk_pasangan_yang_belum_pernah_bertemu(df):
    """Review focus 2: enam pasangan punya nol pertemuan."""
    r = rekor_pertemuan(df, "Hull", "Leeds")
    assert r["total"] == 0
    assert keadaan_riwayat(r["total"]) == "kosong"


def test_keadaan_tipis_di_bawah_empat_pertemuan():
    assert keadaan_riwayat(0) == "kosong"
    assert keadaan_riwayat(3) == "tipis"
    assert keadaan_riwayat(4) == "penuh"


def test_rekor_simetris(df):
    a = rekor_pertemuan(df, "Arsenal", "Tottenham")
    b = rekor_pertemuan(df, "Tottenham", "Arsenal")
    assert a["menang"] == b["kalah"] and a["seri"] == b["seri"] and a["total"] == b["total"]


def test_klasemen_dua_puluh_klub_terurut_poin(df):
    k = klasemen(df, "2026/27")
    assert len(k) == 20
    assert k.poin.is_monotonic_decreasing
    assert set(k.main) <= {12, 13}


def test_bentuk_permainan_sepuluh_hasil(df):
    b = bentuk_permainan(df, "Arsenal")
    assert len(b) == 10
    assert set(b) <= {"M", "S", "K"}


def test_insight_pertemuan_hanya_memakai_angka_di_halaman():
    import re

    from halaman.history import (_duel, _kandang_tandang, _posisi_seri, _sorotan,
                                 insight_pertemuan)
    from inti.data import muat_pertandingan
    from inti.sesi import JALUR_DATA
    df = muat_pertandingan(str(JALUR_DATA))
    for klub, lawan in [("Arsenal", "Aston Villa"), ("Man City", "Liverpool"), ("Arsenal", "Coventry")]:
        halaman = (_duel(df, klub, lawan, "#157D7B") + _kandang_tandang(df, klub, lawan, "#157D7B", "#8FA6B0")
                   + _sorotan(df, klub, lawan))
        # angka hitung di kepala duel ditulis sebagai teks tersembunyi untuk pembaca layar
        angka_halaman = set(re.findall(r"\d+", re.sub(r"<[^>]+>", " ", halaman)))
        for kalimat in insight_pertemuan(df, klub, lawan):
            for angka in re.findall(r"\d+", re.sub(r"<[^>]+>", " ", kalimat)):
                assert angka in angka_halaman, (klub, lawan, angka, kalimat)
    assert "never met" in insight_pertemuan(df, "Arsenal", "Klub Fiktif")[0]
    # label "Draw" di tengah ruas seri, dijepit supaya tidak menabrak ujung
    assert _posisi_seri(5, 2, 3) == 60.0
    assert _posisi_seri(0, 1, 9) == 25.0 and _posisi_seri(9, 1, 0) == 75.0
