import type { AuditLog } from "@/client"
import { formatTime } from "@/lib/enterprise"

const actions: Record<string, string> = {
  "customer.create": "建立客户",
  "customer.update": "修改客户",
  "customer.assign": "变更负责人",
  "customer.grant": "授予客户访问权限",
  "customer.revoke": "撤销客户访问权限",
  "employee.save": "保存员工及角色",
  "employee.disable": "停用员工",
  "role.permissions.save": "保存角色权限",
  "department.save": "保存部门",
  "position.save": "保存岗位",
  "account.create": "建立登录账号",
}
const fields: Record<string, string> = {
  name: "名称",
  code: "编号",
  category: "客户分类",
  contact_name: "联系人",
  phone: "联系电话",
  address: "联系地址",
  sales_employee_id: "销售负责人",
  technical_employee_id: "技术服务负责人",
  is_active: "状态",
  notes: "备注",
  parent_id: "上级部门",
  department_id: "所属部门",
  position_id: "所属岗位",
  user_id: "关联账号",
  role_ids: "员工角色",
  permissions: "角色权限",
  customer_scope: "客户数据范围",
  access: "指定授权级别",
  email: "登录邮箱",
  full_name: "账号姓名",
}
const values: Record<string, string> = {
  own: "本人负责客户",
  department: "本部门销售负责客户",
  granted: "仅指定授权客户",
  all: "全部客户",
  read: "查看",
  update: "查看及编辑",
  "customers.read": "查看客户",
  "customers.create": "建立客户",
  "customers.update": "编辑客户",
  "customers.assign": "变更负责人",
  "organization.manage": "管理组织与角色",
  "audit.read": "查看全局审计",
}
const display = (value: unknown): string =>
  value === null || value === undefined || value === ""
    ? "无"
    : typeof value === "boolean"
      ? value
        ? "启用"
        : "停用"
      : Array.isArray(value)
        ? value.map(display).join("、") || "无"
        : values[String(value)] || String(value)

export function AuditSummary({
  event,
  actorName,
  resolve,
}: {
  event: AuditLog
  actorName?: string
  resolve?: (field: string, value: unknown) => string | undefined
}) {
  return (
    <div className="rounded-md border p-3 space-y-2">
      <p className="font-medium">
        {actions[event.action] || event.action} · {event.object_code} ·{" "}
        {event.result === "success" ? "成功" : "失败"}
      </p>
      <p className="text-sm text-muted-foreground">
        {formatTime(event.occurred_at)} · 操作人：{actorName || "历史账号"}
      </p>
      <ul className="space-y-1 text-sm break-words">
        {Object.entries(event.changes)
          .filter(([key]) => key in fields)
          .map(([key, raw]) => {
            const change = raw as { before: unknown; after: unknown }
            return (
              <li key={key}>
                {fields[key]}：
                {resolve?.(key, change.before) || display(change.before)} →{" "}
                {resolve?.(key, change.after) || display(change.after)}
              </li>
            )
          })}
      </ul>
      {(event.changes._context as { employee_id?: string } | undefined)
        ?.employee_id && (
        <p className="text-sm">
          受权员工：
          {resolve?.(
            "employee_id",
            (event.changes._context as { employee_id: string }).employee_id,
          ) || "历史员工"}
        </p>
      )}
    </div>
  )
}
