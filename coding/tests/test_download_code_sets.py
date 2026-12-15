"""Unit tests for scripts.download_code_sets formatting and parser integration."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import requests

from coding.reference.drg_loader import load_drg
from coding.reference.load_code_sets import load_icd10
from scripts.download_code_sets import download_and_prepare_code_set


def _make_zip_bytes(inner_name: str, body: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(inner_name, body)
    return buf.getvalue()


def test_download_icd10cm_zip_and_parse(monkeypatch, tmp_path: Path) -> None:
    """Verify zipped CSV ICD-10-CM file is formatted, renamed, and parsed by load_icd10."""
    csv_body = (
        "code,billable,short_desc,long_desc\n"
        "J18.9,1,Pneumonia unspecified,Pneumonia unspecified organism\n"
        "I21.02,1,STEMI LAD,ST elevation myocardial infarction LAD\n"
    ).encode("utf-8")
    zip_bytes = _make_zip_bytes("nested/icd10cm_order_custom.txt", csv_body)

    mock_resp = MagicMock()
    mock_resp.content = zip_bytes
    mock_resp.raise_for_status.return_value = None
    monkeypatch.setattr(requests, "get", lambda url, timeout: mock_resp)

    dest, count = download_and_prepare_code_set(
        system="icd10cm",
        year=2028,
        period="oct",
        data_dir=tmp_path,
        url="https://example.org/icd10cm_2028.zip",
    )

    assert dest == tmp_path / "icd10cm" / "fy2028_oct" / "icd10cm_order_2028.txt"
    assert count == 2
    loaded = load_icd10(tmp_path)
    cs = loaded["icd10cm_fy2028_oct"]
    code_obj = cs.get_code("J189")
    assert code_obj is not None
    assert code_obj.is_billable() is True


def test_download_icd10pcs_fixed_width_and_parse(monkeypatch, tmp_path: Path) -> None:
    """Verify fixed-width ICD-10-PCS file is saved, renamed, and parsed by load_icd10."""
    line = (
        "00001 027034Z 1 Dilation of Coronary Artery, One Artery                "
        "Dilation of Coronary Artery, One Artery with Drug-eluting Intraluminal Device\n"
    ).encode("utf-8")
    mock_resp = MagicMock()
    mock_resp.content = line
    mock_resp.raise_for_status.return_value = None
    monkeypatch.setattr(requests, "get", lambda url, timeout: mock_resp)

    dest, count = download_and_prepare_code_set(
        system="icd10pcs",
        year=2028,
        period="apr",
        data_dir=tmp_path,
        url="https://example.org/icd10pcs_2028.txt",
    )

    assert dest == tmp_path / "icd10pcs" / "fy2028_apr" / "icd10pcs_order_2028.txt"
    assert count == 1
    loaded = load_icd10(tmp_path)
    assert loaded["icd10pcs_fy2028_apr"].get_code("027034Z") is not None


def test_download_msdrg_csv_zip_and_parse(monkeypatch, tmp_path: Path) -> None:
    """Verify zipped CSV MS-DRG Table 5 converts to tab-delimited text and parses via load_drg."""
    csv_body = (
        "MS-DRG,Post-Acute DRG,Special Pay DRG,MDC,TYPE,MS-DRG Title,"
        "Weights - Before Cap,Weights - 10% Cap Applied,Geometric mean LOS,Arithmetic mean LOS\n"
        '322,No,No,05,SURG,"PERCUTANEOUS CARDIOVASCULAR PROCEDURES",1.8092,1.8092,2.1,2.8\n'
    ).encode("utf-8")
    zip_bytes = _make_zip_bytes("fy2028_table_5.csv", csv_body)

    mock_resp = MagicMock()
    mock_resp.content = zip_bytes
    mock_resp.raise_for_status.return_value = None
    monkeypatch.setattr(requests, "get", lambda url, timeout: mock_resp)

    dest, count = download_and_prepare_code_set(
        system="ms-drg",
        year=2028,
        period="oct",
        data_dir=tmp_path,
        url="https://example.org/msdrg_2028.zip",
    )

    assert dest == tmp_path / "ms-drg" / "fy2028_oct" / "msdrg_table5_2028_oct.txt"
    assert count == 1
    loaded = load_drg(tmp_path, periods={"fy2028_oct"})
    ds = loaded["drg_fy2028_oct"]
    drg_obj = ds.get_code("322")
    assert drg_obj is not None
    assert drg_obj.Weight == 1.8092
