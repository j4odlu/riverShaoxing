"""Real PostgreSQL attachment regressions; parent alone executes river_test."""

import base64
import io
import uuid
import zipfile

import pytest
from fastapi import HTTPException
from sqlmodel import select

from app.modules.files.models import BusinessAttachment
from app.modules.files.router import ROOT, validate_format
from tests.test_m1 import demo as base_demo  # noqa:F401
from tests.test_m2 import m2 as base_m2  # noqa:F401
from tests.test_m3_1 import stock as stock_base  # noqa:F401
from tests.test_m5_1 import create, submit
from tests.test_m5_1 import services as services  # noqa:F401

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x04\x00\x00\x00\xb5\x1c\x0c\x02\x00\x00\x00\x0bIDATx\xdac\xfc\xff\x1f\x00\x02\xeb\x01\xf5iz\x95@\x00\x00\x00\x00IEND\xaeB`\x82"
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>\nendobj\n4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000202 00000 n \ntrailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n251\n%%EOF\n"
VIDEO = base64.b64decode(
    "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"
)


def upload(client, env, obj, name, data):
    return client.post(
        f"{API}/business-files/service_record/{obj['id']}",
        headers=env[1]["tech_a"],
        files={"file": (name, data, "application/octet-stream")},
    )


def test_fake_attachment_rejected_before_database_or_file_write(
    client, services, db, tmp_path, monkeypatch
):
    _, obj = create(client, services)
    from app.modules.files import router as files

    monkeypatch.setattr(files, "ROOT", tmp_path)
    before_rows = list(db.exec(select(BusinessAttachment)).all())
    before_files = set(tmp_path.iterdir())
    for name, data in [
        ("fake.png", b"<script>alert(1)</script>"),
        ("fake.pdf", b"plain text"),
        ("bad\x01.txt", b"text"),
        ("bad.txt", b"binary\x00data"),
        ("bad.svg", b"<svg/>"),
        ("bad.csv", b"\xff"),
    ]:
        r = upload(client, services, obj, name, data)
        assert r.status_code == 422, r.text
    db.expire_all()
    assert len(db.exec(select(BusinessAttachment)).all()) == len(before_rows)
    assert set(tmp_path.iterdir()) == before_files


def test_real_service_video_private_download_and_damage_detection(client, services):
    _, obj = create(client, services)
    response = upload(client, services, obj, "现场测试视频.mp4", VIDEO)
    assert response.status_code == 200, response.text
    file = response.json()
    url = f"{API}/business-files/download/{file['id']}/content"
    assert client.get(url, headers=services[1]["sales_b"]).status_code == 404
    assert client.get(url).status_code in (401, 403)
    assert submit(client, services, obj).status_code == 200
    result = client.get(url, headers=services[1]["sales_a"])
    assert result.status_code == 200 and result.content == VIDEO
    assert result.headers["x-content-type-options"] == "nosniff"
    assert result.headers["content-disposition"].startswith("attachment;")
    path = ROOT / uuid.UUID(file["id"]).hex
    path.write_bytes(VIDEO[:-1])
    try:
        assert client.get(url, headers=services[1]["sales_a"]).status_code == 409
    finally:
        path.write_bytes(VIDEO)


def test_path_filename_is_basename_and_zip_formats_are_bounded(client, services):
    _, obj = create(client, services)
    response = upload(client, services, obj, "../../outside.png", PNG)
    assert response.status_code == 200, response.text
    assert response.json()["filename"] == "outside.png"
    assert (ROOT / uuid.UUID(response.json()["id"]).hex).is_file()
    for suffix, member in [("docx", "word/document.xml"), ("xlsx", "xl/workbook.xml")]:
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr("[Content_Types].xml", b"<Types/>")
            z.writestr(member, b"<document/>")
        assert (
            upload(
                client, services, obj, "测试." + suffix, stream.getvalue()
            ).status_code
            == 200
        )
        with zipfile.ZipFile(stream, "a") as z:
            z.writestr("../escape.xml", b"test")
        assert (
            upload(
                client, services, obj, "bad." + suffix, stream.getvalue()
            ).status_code
            == 422
        )
    with pytest.raises(HTTPException) as err:
        validate_format("fake.webm", VIDEO)
    assert err.value.status_code == 422


def test_lab_report_still_rejects_video_without_widening_permissions(
    client, services, db
):
    from app.demo_m5 import seed_m5
    from tests.test_m5_3 import completed, report

    accounts = seed_m5(db)
    headers = dict(services[1])
    # Use superuser for report workflow setup; video rejection occurs after real lab authorization.
    headers["lab_manager"] = headers["admin"]
    env = (accounts, headers, *services[2:])
    obj = completed(client, env)
    _, rpt = report(client, env, obj)
    response = client.post(
        f"{API}/business-files/lab_report/{rpt['id']}",
        headers=headers["lab"],
        files={"file": ("forbidden.mp4", VIDEO, "video/mp4")},
    )
    assert response.status_code == 422, response.text
    assert (
        client.get(
            f"{API}/business-files/lab_report/{rpt['id']}", headers=headers["sales_b"]
        ).status_code
        == 404
    )
