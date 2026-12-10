import uuid

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.feedback.service import commit
from app.modules.files.models import BusinessAttachment
from app.modules.laboratory.models import (
    LabHistory,
    LabReport,
    ReportAction,
    ReportCreate,
    ReportUpdate,
)
from app.modules.laboratory.policy import internal_access, lab_access, report_access
from app.modules.laboratory.service import digest, lock_customer, task_for
from app.modules.organization.policy import employee_for
from app.modules.shipping.models import ShippingEvent


def save_report(
    session: Session,
    user: User,
    lab_id: uuid.UUID,
    data: ReportCreate | ReportUpdate,
    object_id: uuid.UUID | None = None,
) -> LabReport:
    initial = lab_access(session, user, lab_id, "lab.report")
    lock_customer(session, initial.customer_id)
    request = lab_access(session, user, lab_id, "lab.report", True)
    internal_access(session, user, request, "lab.report")
    if isinstance(data, ReportCreate):
        existing = session.exec(
            select(LabReport).where(col(LabReport.request_id) == data.request_id)
        ).first()
        if existing:
            if (
                existing.lab_id != request.id
                or existing.created_by != user.id
                or existing.request_hash != digest(data)
            ):
                raise HTTPException(409, "报告请求标识已用于不同内容")
            return report_access(session, user, existing.id, "lab.report")
    if request.status not in ("execution_completed", "report_published"):
        raise HTTPException(409, "实际实验执行完成后才能编制报告")
    obj = (
        report_access(session, user, object_id, "lab.report", True)
        if object_id
        else None
    )
    before = (
        obj.model_dump(
            mode="json", exclude={"request_id", "request_hash", "created_by"}
        )
        if obj
        else {}
    )
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "编制人员须关联员工")
    if obj:
        if (
            not isinstance(data, ReportUpdate)
            or obj.lab_id != request.id
            or obj.status != "draft"
            or obj.revision != data.revision
        ):
            raise HTTPException(
                409, "仅当前修订草稿报告可编辑；已确认/发布必须新版本纠正"
            )
        if data.code.upper() != obj.code:
            raise HTTPException(422, "报告编号不可更换")
        obj.sqlmodel_update(
            {**data.model_dump(exclude={"revision"}), "code": data.code.upper()}
        )
        obj.revision += 1
    else:
        assert isinstance(data, ReportCreate)
        latest = session.exec(
            select(LabReport)
            .where(col(LabReport.lab_id) == request.id)
            .order_by(col(LabReport.version).desc())
            .with_for_update()
        ).first()
        if latest:
            if (
                latest.status not in ("confirmed", "published")
                or data.previous_report_id != latest.id
                or not data.correction_reason.strip()
                or data.code.upper() != latest.code
            ):
                raise HTTPException(
                    409,
                    "更正须基于最新已确认或已发布报告，保持编号并填写原因；先完成当前草稿",
                )
        elif data.previous_report_id:
            raise HTTPException(422, "首版报告没有前一版本")
        obj = LabReport(
            **data.model_dump(exclude={"previous_report_id"}),
            previous_report_id=latest.id if latest else None,
            request_hash=digest(data),
            lab_id=request.id,
            version=latest.version + 1 if latest else 1,
            compiler_id=actor.id,
            created_by=user.id,
        )
        obj.code = data.code.upper()
    session.add(obj)
    record(
        session,
        user,
        "lab.report.save",
        "lab_report",
        obj.id,
        obj.code,
        before,
        obj.model_dump(
            mode="json", exclude={"request_id", "request_hash", "created_by"}
        ),
    )
    commit(session)
    session.refresh(obj)
    return obj


def change_report(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: ReportAction
) -> LabReport:
    permission = "lab.confirm" if action == "confirm" else "lab.publish"
    initial = report_access(session, user, object_id, permission)
    initial_request = lab_access(session, user, initial.lab_id)
    lock_customer(session, initial_request.customer_id)
    request = lab_access(session, user, initial.lab_id, lock=True)
    internal_access(session, user, request, permission)
    task = task_for(session, request)
    obj = report_access(session, user, object_id, permission, True)
    target = "confirmed" if action == "confirm" else "published"
    if obj.status == target:
        return obj
    if obj.revision != data.revision or obj.status != (
        "draft" if action == "confirm" else "confirmed"
    ):
        raise HTTPException(409, "报告状态/修订已变更；须先上传、确认后才能发布")
    latest = session.exec(
        select(LabReport)
        .where(col(LabReport.lab_id) == request.id)
        .order_by(col(LabReport.version).desc())
    ).first()
    if not latest or latest.id != obj.id:
        raise HTTPException(
            409, "存在更新报告版本，请确认/发布最新版本；旧历史不可再次发布"
        )
    files = session.exec(
        select(BusinessAttachment).where(
            col(BusinessAttachment.object_type) == "lab_report",
            col(BusinessAttachment.object_id) == obj.id,
        )
    ).all()
    if not files:
        raise HTTPException(409, "须先上传真实报告文件")
    from app.modules.files.router import verify_content

    for file in files:
        verify_content(file)
    if request.status not in ("execution_completed", "report_published") or not task:
        raise HTTPException(409, "申请/任务不是已完成实验状态")
    previous = obj.status
    obj.status = target
    obj.revision += 1
    if action == "confirm":
        obj.confirmed_by = user.id
        obj.confirmed_at = get_datetime_utc()
    else:
        obj.published_by = user.id
        obj.published_at = get_datetime_utc()
        old_state = request.status
        request.status = "report_published"
        request.version += 1
        request.updated_at = get_datetime_utc()
        task.status = "completed"
        actor = employee_for(session, user)
        if not actor:
            raise HTTPException(422, "发布人员须关联员工")
        session.add(
            LabHistory(
                lab_id=request.id,
                sequence=request.version,
                action="report_publish",
                from_status=old_state,
                to_status=request.status,
                actor_id=actor.id,
                assignee_id=request.assignee_id,
                reason=data.reason,
            )
        )
        session.add(request)
        session.add(task)
        session.add(
            ShippingEvent(
                source_type="lab_report", source_id=obj.id, kind="lab.report.published"
            )
        )
    session.add(obj)
    record(
        session,
        user,
        "lab.report." + action,
        "lab_report",
        obj.id,
        obj.code,
        {"status": previous},
        {"status": obj.status},
        context={"reason": data.reason, "report_version": obj.version},
    )
    commit(session)
    session.refresh(obj)
    return obj
