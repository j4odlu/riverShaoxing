import hashlib
import io
import unicodedata
import uuid
import zipfile
import zlib
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlmodel import col, select

from app.api.deps import CurrentUser, SessionDep
from app.models import User
from app.modules.audit.service import record
from app.modules.catalog.models import CatalogItem
from app.modules.files.models import BusinessAttachment
from app.modules.organization.policy import require
from app.modules.organization.service import commit
from app.modules.sales.policy import accessible_order

router = APIRouter(prefix="/business-files", tags=["business_files"])
ROOT = Path(__file__).resolve().parents[4] / ".local/attachments"
ALLOWED = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".txt",
    ".csv",
    ".xlsx",
    ".docx",
    ".mp4",
    ".webm",
}


VIDEO_KINDS = {"service_record", "service_supplement"}


def validate_format(filename: str, data: bytes) -> None:
    """Bounded format checks, not malware scanning or full document validation."""
    suffix = Path(filename).suffix.lower()
    valid = False
    if suffix == ".png":
        valid = (
            data.startswith(b"\x89PNG\r\n\x1a\n")
            and data[12:16] == b"IHDR"
            and data.endswith(b"IEND\xaeB`\x82")
        )
    elif suffix in {".jpg", ".jpeg"}:
        valid = data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9")
    elif suffix == ".webp":
        valid = (
            len(data) >= 20
            and data[:4] == b"RIFF"
            and data[8:12] == b"WEBP"
            and int.from_bytes(data[4:8], "little") + 8 == len(data)
        )
    elif suffix == ".pdf":
        valid = data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]
    elif suffix == ".mp4":
        # ISO BMFF ftyp box at start plus actual media/container boxes.
        first_size = int.from_bytes(data[:4], "big")
        valid = (
            16 <= first_size <= len(data)
            and data[4:8] == b"ftyp"
            and b"moov" in data
            and b"mdat" in data
        )
    elif suffix == ".webm":
        valid = data.startswith(b"\x1aE\xdf\xa3") and b"webm" in data[:4096].lower()
    elif suffix in {".docx", ".xlsx"}:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                required = (
                    "word/document.xml" if suffix == ".docx" else "xl/workbook.xml"
                )
                names = {entry.filename for entry in entries}
                valid = (
                    bool(entries)
                    and len(entries) <= 1000
                    and {"[Content_Types].xml", required}.issubset(names)
                )
                valid = valid and sum(e.file_size for e in entries) <= 50 * 1024 * 1024
                valid = valid and all(
                    not e.flag_bits & 1
                    and e.file_size <= 20 * 1024 * 1024
                    and not e.filename.startswith(("/", "\\"))
                    and ".." not in e.filename.replace("\\", "/").split("/")
                    for e in entries
                )
                if valid:
                    # Read bounded members to verify CRC, never extract to disk.
                    valid = all(
                        bool(archive.read(name))
                        for name in ("[Content_Types].xml", required)
                    )
        except (
            zipfile.BadZipFile,
            ValueError,
            RuntimeError,
            OSError,
            NotImplementedError,
            zlib.error,
        ):
            valid = False
    elif suffix in {".txt", ".csv"}:
        try:
            data.decode("utf-8-sig")
            valid = b"\x00" not in data
        except UnicodeDecodeError:
            valid = False
    if not valid:
        raise HTTPException(422, "附件内容与扩展名不符、格式不完整或超过格式安全限制")


def authorize(
    session: SessionDep,
    user: User,
    kind: str,
    object_id: uuid.UUID,
    write: bool = False,
) -> None:
    if kind == "matter":
        from app.modules.matters.models import DepartmentMatter
        from app.modules.matters.policy import matter_access, matter_filter

        matter_obj = matter_access(session, user, object_id, lock=write)
        if write:
            writable = session.exec(
                select(DepartmentMatter).where(
                    col(DepartmentMatter.id) == object_id,
                    matter_filter(
                        session,
                        user,
                        "matters.update"
                        if matter_obj.status == "draft"
                        else "matters.work",
                    ),
                )
            ).first()
            if not writable or matter_obj.status not in (
                "draft",
                "received",
                "processing",
            ):
                raise HTTPException(409, "仅草稿编制者或当前处理阶段授权人员可追加凭证")
    elif kind in ("lab_request", "lab_execution", "lab_report"):
        from app.modules.customers.models import Customer
        from app.modules.laboratory.models import LabRequest
        from app.modules.laboratory.policy import (
            execution_access,
            internal_access,
            lab_access,
            lab_filter,
            report_access,
        )

        if kind == "lab_report":
            report = report_access(
                session, user, object_id, "lab.report" if write else "lab.read"
            )
            request = lab_access(session, user, report.lab_id)
        elif kind == "lab_execution":
            execution = execution_access(session, user, object_id)
            request = lab_access(session, user, execution.lab_id)
        else:
            request = lab_access(session, user, object_id)
            internal = session.exec(
                select(LabRequest).where(
                    col(LabRequest.id) == request.id,
                    lab_filter(session, user, "lab.create"),
                )
            ).first()
            if not internal:
                internal_access(session, user, request)
        if write:
            session.exec(
                select(Customer)
                .where(col(Customer.id) == request.customer_id)
                .with_for_update()
            ).one()
            request = lab_access(session, user, request.id, lock=True)
            if kind == "lab_report":
                report = report_access(session, user, object_id, "lab.report", True)
                if report.status != "draft":
                    raise HTTPException(
                        409, "已确认/发布报告不可覆盖或追加文件，请新建更正版本"
                    )
            elif kind == "lab_execution":
                internal_access(session, user, request, "lab.work")
                if request.status != "processing":
                    raise HTTPException(409, "仅实验执行中可追加原始资料")
            else:
                request = lab_access(session, user, object_id, "lab.update", True)
                if request.status not in ("draft", "returned"):
                    raise HTTPException(409, "仅草稿/退回申请可追加申请资料")
    elif kind == "feedback":
        from app.modules.customers.models import Customer
        from app.modules.feedback.models import BusinessFeedback
        from app.modules.feedback.policy import feedback_access, feedback_filter

        feedback = feedback_access(session, user, object_id)
        if write:
            session.exec(
                select(Customer)
                .where(col(Customer.id) == feedback.customer_id)
                .with_for_update()
            ).one()
            feedback = feedback_access(session, user, object_id, lock=True)
            editable = session.exec(
                select(BusinessFeedback).where(
                    col(BusinessFeedback.id) == object_id,
                    feedback_filter(session, user, "feedback.update"),
                )
            ).first()
            workable = session.exec(
                select(BusinessFeedback).where(
                    col(BusinessFeedback.id) == object_id,
                    feedback_filter(session, user, "feedback.work"),
                )
            ).first()
            if not (
                (editable and feedback.status == "draft")
                or (workable and feedback.status in ("assigned", "processing"))
            ):
                raise HTTPException(409, "仅草稿编制或当前分派处理阶段可追加反馈凭证")
    elif kind in ("service_record", "service_supplement"):
        from app.modules.customers.models import Customer
        from app.modules.service_records.models import ServiceSupplement
        from app.modules.service_records.policy import service_access

        if kind == "service_record":
            service_file = service_access(
                session,
                user,
                object_id,
                "services.update" if write else "services.read",
            )
        else:
            supplemental_file = session.get(ServiceSupplement, object_id)
            if not supplemental_file:
                raise HTTPException(404, "服务补充不存在")
            service_file = service_access(
                session,
                user,
                supplemental_file.service_id,
                "services.supplement" if write else "services.read",
            )
        if write:
            session.exec(
                select(Customer)
                .where(col(Customer.id) == service_file.customer_id)
                .with_for_update()
            ).one()
            service_file = service_access(
                session,
                user,
                service_file.id,
                "services.update"
                if kind == "service_record"
                else "services.supplement",
                lock=True,
            )
            if (kind == "service_record" and service_file.status != "draft") or (
                kind == "service_supplement" and service_file.status != "submitted"
            ):
                raise HTTPException(409, "提交后原附件只读，请追加补充资料保留历史")
    elif kind in ("finance_business", "expense", "payment"):
        from app.modules.finance.models import Payment
        from app.modules.finance.policy import business_access, expense_access
        from app.modules.finance.router import authorize_object
        from app.modules.finance.service import payment_source
        from app.modules.sales.models import SalesOrder

        if not write:
            authorize_object(session, user, kind, object_id)
        elif kind == "finance_business":
            finance_file = business_access(session, user, object_id, "finance.confirm")
            session.exec(
                select(SalesOrder)
                .where(col(SalesOrder.id) == finance_file.order_id)
                .with_for_update()
            ).one()
            finance_file = business_access(
                session, user, object_id, "finance.confirm", lock=True
            )
            if finance_file.status != "pending":
                raise HTTPException(409, "仅待确认业务可追加财务附件")
        elif kind == "expense":
            expense_file = expense_access(
                session, user, object_id, "expenses.create", lock=True
            )
            if expense_file.status != "draft":
                raise HTTPException(409, "仅费用草稿可追加凭证")
        else:
            authorize_object(session, user, kind, object_id)
            payment_file = session.get(Payment, object_id)
            assert payment_file
            payment_source(
                session, user, payment_file.business_id, payment_file.expense_id
            )
            session.refresh(payment_file)
            if payment_file.status != "draft":
                raise HTTPException(409, "仅收付款草稿可追加凭证")
    elif kind == "logistics":
        from app.modules.inventory.models import StockDocument
        from app.modules.sales.models import SalesOrder
        from app.modules.shipping.logistics_models import Tracking
        from app.modules.shipping.policy import shipment_access

        tracking_file = session.get(Tracking, object_id)
        if not tracking_file:
            raise HTTPException(404, "物流记录不存在")
        shipment_file = shipment_access(
            session,
            user,
            tracking_file.shipment_id,
            "logistics.manage" if write else "shipments.read",
        )
        if write:
            session.exec(
                select(SalesOrder)
                .where(col(SalesOrder.id) == shipment_file.order_id)
                .with_for_update()
            ).one()
            document_file = session.exec(
                select(StockDocument)
                .where(col(StockDocument.id) == shipment_file.stock_document_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).one()
            if document_file.status != "confirmed":
                raise HTTPException(409, "无效发货仅可读取历史物流凭证")
    elif kind == "shipment":
        from app.modules.inventory.models import StockDocument
        from app.modules.sales.models import SalesOrder
        from app.modules.shipping.policy import shipment_access

        obj_shipping = shipment_access(
            session, user, object_id, "shipments.create" if write else "shipments.read"
        )
        if write:
            session.exec(
                select(SalesOrder)
                .where(col(SalesOrder.id) == obj_shipping.order_id)
                .with_for_update()
            ).one()
            doc_shipping = session.exec(
                select(StockDocument)
                .where(col(StockDocument.id) == obj_shipping.stock_document_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).one()
            if doc_shipping.status != "draft":
                raise HTTPException(
                    409, "仅发货草稿可以追加发货附件，物流凭证在物流记录上传"
                )
    elif kind == "production_record":
        from app.modules.production.models import ProductionRecord
        from app.modules.production.policy import work_access

        obj_record = session.get(ProductionRecord, object_id)
        if not obj_record:
            raise HTTPException(404, "生产记录不存在")
        work_access(
            session,
            user,
            obj_record.work_order_id,
            "production.record" if write else "production.read",
        )
    elif kind == "stock_document":
        from app.modules.inventory.models import StockDocument
        from app.modules.inventory.policy import warehouse_access
        from app.modules.inventory.service import stock_permission

        obj = session.exec(
            select(StockDocument)
            .where(col(StockDocument.id) == object_id)
            .with_for_update()
        ).first()
        if not obj:
            raise HTTPException(404, "库存单据不存在")
        warehouse_access(
            session,
            user,
            obj.warehouse_id,
            stock_permission(obj.kind) if write else "inventory.read",
        )
        if write and obj.status != "draft":
            raise HTTPException(409, "仅草稿库存单据可追加附件")
    elif kind == "catalog_item":
        require(session, user, "catalog.manage" if write else "catalog.read")
        if not session.get(CatalogItem, object_id):
            raise HTTPException(404, "物品不存在")
    else:
        # Order files can contain prices; task access never grants file access.
        order = accessible_order(
            session,
            user,
            object_id,
            "orders.update" if write else "orders.price",
            lock=write,
        )
        require(session, user, "orders.price")
        accessible_order(session, user, object_id, "orders.price")
        if write and order.status != "draft":
            raise HTTPException(409, "仅草稿订单允许追加附件")


@router.get("/{kind}/{object_id}", response_model=list[BusinessAttachment])
def list_files(
    kind: Literal[
        "catalog_item",
        "sales_order",
        "stock_document",
        "production_record",
        "shipment",
        "logistics",
        "finance_business",
        "expense",
        "payment",
        "matter",
        "lab_request",
        "lab_execution",
        "lab_report",
        "feedback",
        "service_record",
        "service_supplement",
    ],
    object_id: uuid.UUID,
    session: SessionDep,
    user: CurrentUser,
) -> list[BusinessAttachment]:
    authorize(session, user, kind, object_id)
    return list(
        session.exec(
            select(BusinessAttachment).where(
                col(BusinessAttachment.object_type) == kind,
                col(BusinessAttachment.object_id) == object_id,
            )
        ).all()
    )


@router.post("/{kind}/{object_id}", response_model=BusinessAttachment)
def upload(
    kind: Literal[
        "catalog_item",
        "sales_order",
        "stock_document",
        "production_record",
        "shipment",
        "logistics",
        "finance_business",
        "expense",
        "payment",
        "matter",
        "lab_request",
        "lab_execution",
        "lab_report",
        "feedback",
        "service_record",
        "service_supplement",
    ],
    object_id: uuid.UUID,
    file: UploadFile,
    session: SessionDep,
    user: CurrentUser,
) -> BusinessAttachment:
    authorize(session, user, kind, object_id, write=True)
    original_name = file.filename or ""
    if any(
        unicodedata.category(c) == "Cc" for c in original_name + unquote(original_name)
    ):
        raise HTTPException(422, "文件名不能含控制字符")
    filename = Path(original_name.replace("\\", "/")).name
    if len(filename) > 255 or Path(filename).suffix.lower() not in ALLOWED:
        raise HTTPException(422, "不支持的附件格式或文件名过长")
    if kind == "lab_report" and Path(filename).suffix.lower() not in {
        ".pdf",
        ".docx",
        ".xlsx",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
    }:
        raise HTTPException(
            422, "报告仅支持PDF、Word、Excel及图片；原始资料请上传实验记录"
        )
    if Path(filename).suffix.lower() in {".mp4", ".webm"} and kind not in VIDEO_KINDS:
        raise HTTPException(422, "视频仅支持技术服务记录及补充资料")
    data = file.file.read(10 * 1024 * 1024 + 1)
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(422, "附件必须大于0且不超过10MB")
    validate_format(filename, data)
    attachment = BusinessAttachment(
        object_type=kind,
        object_id=object_id,
        filename=filename,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        created_by=user.id,
    )
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / attachment.id.hex
    try:
        path.write_bytes(data)
        session.add(attachment)
        record(
            session,
            user,
            "attachment.upload",
            kind,
            object_id,
            filename,
            {},
            {"filename": filename, "size": len(data)},
        )
        commit(session)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    session.refresh(attachment)
    return attachment


@router.get("/download/{attachment_id}/content")
def download(
    attachment_id: uuid.UUID, session: SessionDep, user: CurrentUser
) -> FileResponse:
    attachment = session.get(BusinessAttachment, attachment_id)
    if not attachment:
        raise HTTPException(404, "附件不存在")
    authorize(session, user, attachment.object_type, attachment.object_id)
    path = ROOT / attachment.id.hex
    if not path.is_file():
        raise HTTPException(404, "附件内容不存在")
    verify_content(attachment)
    return FileResponse(
        path,
        filename=attachment.filename,
        media_type="application/octet-stream",
        headers={"X-Content-Type-Options": "nosniff"},
    )


def verify_content(attachment: BusinessAttachment) -> Path:
    path = ROOT / attachment.id.hex
    if not path.is_file():
        raise HTTPException(404, "附件内容不存在")
    if path.stat().st_size != attachment.size or (
        attachment.sha256
        and hashlib.sha256(path.read_bytes()).hexdigest() != attachment.sha256
    ):
        raise HTTPException(409, "附件损坏或不完整，请保留历史并联系管理员")
    return path
