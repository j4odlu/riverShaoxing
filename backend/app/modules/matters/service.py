import hashlib
import json
import uuid

from fastapi import HTTPException
from sqlmodel import Session, col, select

from app.models import User, get_datetime_utc
from app.modules.audit.service import record
from app.modules.matters.models import (
    DepartmentMatter,
    MatterAction,
    MatterCreate,
    MatterHistory,
    MatterRouting,
    MatterUpdate,
)
from app.modules.matters.policy import matter_access
from app.modules.organization.models import Employee
from app.modules.organization.policy import employee_for, require, roles_for
from app.modules.organization.service import commit
from app.modules.sales.models import FulfillmentTask
from app.modules.shipping.models import ShippingEvent


def save_matter(
    session: Session,
    user: User,
    data: MatterCreate | MatterUpdate,
    object_id: uuid.UUID | None = None,
) -> DepartmentMatter:
    permission = "matters.update" if object_id else "matters.create"
    require(session, user, "matters.read")
    require(session, user, permission)
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "提交人员须关联启用员工")
    obj = (
        matter_access(session, user, object_id, permission, True) if object_id else None
    )
    digest = hashlib.sha256(
        json.dumps(data.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    if isinstance(data, MatterCreate):
        old = session.exec(
            select(DepartmentMatter).where(
                col(DepartmentMatter.request_id) == data.request_id
            )
        ).first()
        if old:
            if old.created_by != user.id or old.request_hash != digest:
                raise HTTPException(409, "请求标识已用于不同内容")
            return matter_access(session, user, old.id)
    elif not obj or obj.status != "draft" or obj.version != data.version:
        raise HTTPException(409, "仅当前版本草稿可编辑")
    before = (
        obj.model_dump(
            mode="json", exclude={"request_id", "request_hash", "created_by"}
        )
        if obj
        else {}
    )
    values = data.model_dump(exclude={"version", "request_id"})
    values["code"] = data.code.upper()
    if obj:
        obj.sqlmodel_update(values)
        obj.version += 1
    else:
        assert isinstance(data, MatterCreate)
        obj = DepartmentMatter(
            **values,
            request_id=data.request_id,
            request_hash=digest,
            creator_id=actor.id,
            creator_department_id=actor.department_id,
            created_by=user.id,
        )
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    record(
        session,
        user,
        "matter.save",
        "matter",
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


def act(
    session: Session, user: User, object_id: uuid.UUID, action: str, data: MatterAction
) -> DepartmentMatter:
    permission = {
        "submit": "matters.submit",
        "cancel": "matters.update",
        "receive": "matters.receive",
        "assign": "matters.assign",
        "start": "matters.work",
        "progress": "matters.work",
        "complete": "matters.work",
    }[action]
    obj = matter_access(session, user, object_id, permission, True)
    task = session.exec(
        select(FulfillmentTask)
        .where(
            col(FulfillmentTask.kind) == "matter",
            col(FulfillmentTask.source_id) == obj.id,
        )
        .with_for_update()
    ).first()
    targets = {
        "submit": "submitted",
        "cancel": "cancelled",
        "receive": "received",
        "start": "processing",
        "progress": "processing",
        "complete": "completed",
        "assign": obj.status,
    }
    target = targets[action]
    if (
        action in ("submit", "cancel", "receive", "start", "complete")
        and obj.status == target
    ):
        return obj
    if (
        action == "assign"
        and data.assignee_id
        and obj.assignee_id == data.assignee_id
        and obj.status in ("received", "processing")
    ):
        return obj
    if obj.version != data.version:
        raise HTTPException(409, "事项已更新，请刷新")
    allowed = {
        "submit": {"draft"},
        "cancel": {"draft"},
        "receive": {"submitted"},
        "assign": {"received", "processing"},
        "start": {"received"},
        "progress": {"received", "processing"},
        "complete": {"received", "processing"},
    }
    if obj.status not in allowed[action]:
        raise HTTPException(409, "当前事项状态不允许此操作")
    if action in ("cancel", "assign") and not data.reason.strip():
        raise HTTPException(422, "请填写原因")
    if action in ("progress", "complete") and not data.content.strip():
        raise HTTPException(422, "请填写真实处理进度或结果")
    actor = employee_for(session, user)
    if not actor:
        raise HTTPException(422, "操作人员须关联员工")
    previous = obj.status
    if action == "submit":
        route = session.get(MatterRouting, obj.kind)
        if not route:
            raise HTTPException(409, "管理员尚未配置该暂定演示事项的接收部门")
        obj.department_id = route.department_id
        obj.submitted_at = get_datetime_utc()
        task = FulfillmentTask(
            kind="matter", source_id=obj.id, department_id=route.department_id
        )
    if action == "receive":
        require(session, user, "matters.work")
        obj.assignee_id = actor.id
        assert task
        task.assignee_id = actor.id
        task.status = "received"
        task.received_by = user.id
        task.received_at = get_datetime_utc()
    if action == "assign":
        person = session.get(Employee, data.assignee_id) if data.assignee_id else None
        account = (
            session.get(User, person.user_id) if person and person.user_id else None
        )
        if (
            not person
            or not person.is_active
            or person.department_id != obj.department_id
            or not account
            or not account.is_active
            or not any(
                "matters.read" in r.permissions for r in roles_for(session, account)
            )
            or not any(
                "matters.work" in r.permissions for r in roles_for(session, account)
            )
        ):
            raise HTTPException(
                422, "责任人员须为接收部门启用员工并拥有事项读/处理权限"
            )
        obj.assignee_id = person.id
        assert task
        task.assignee_id = person.id
    if action == "start" or action == "progress":
        assert task
        task.status = "processing"
    if action == "complete":
        assert task
        task.status = "completed"
        obj.result = data.content
        obj.completed_at = get_datetime_utc()
    obj.status = target
    obj.version += 1
    obj.updated_at = get_datetime_utc()
    session.add(obj)
    if task:
        session.add(task)
    history = MatterHistory(
        matter_id=obj.id,
        sequence=obj.version,
        action=action,
        from_status=previous,
        to_status=target,
        actor_id=actor.id,
        assignee_id=obj.assignee_id,
        reason=data.reason,
        content=data.content,
    )
    session.add(history)
    record(
        session,
        user,
        "matter." + action,
        "matter",
        obj.id,
        obj.code,
        {"status": previous},
        {"status": target},
        context={
            "reason": data.reason,
            "content": data.content,
            "assignee_id": str(obj.assignee_id) if obj.assignee_id else None,
        },
    )
    if action in ("submit", "receive", "assign", "complete"):
        session.add(
            ShippingEvent(
                source_type="matter",
                source_id=obj.id,
                kind=f"matter.{action}:{obj.version}",
            )
        )
    commit(session)
    session.refresh(obj)
    return obj
