"""Parser NAV per manajer investasi: BNT memakai titik koma, desimal koma, tanggal DD/MM/YYYY."""
from qb.extract import files


def test_bnt_format(tmp_path, monkeypatch):
    (tmp_path / "BNT").mkdir()
    (tmp_path / "BNT" / "BNT-PU_2026-10.csv").write_text(
        "tgl;kode;nab;aum_idr\n"
        "01/10/2026;BNT-PU;1234,5678;150000000000\n"
        "02/10/2026;BNT-PU;1234,9012;150100000000\n"
        "05/10/2026;BNT-PU;1235,1111;150200000000\n")
    monkeypatch.setattr(files, "NAV_DIR", tmp_path)
    df = files.read_nav("2026-10-01", "2026-10-03 00:00:00+07")
    assert list(df["date"]) == ["2026-10-01", "2026-10-02"]          # 5 Okt di luar jendela
    assert list(df["nav"]) == ["1234.5678", "1234.9012"]
    assert set(df["fund_code"]) == {"BNT-PU"}
    assert list(df.columns) == ["fund_code", "date", "nav", "aum", "source_file"]
