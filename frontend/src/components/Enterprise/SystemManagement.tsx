import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import {
  type Department,
  type EmployeeInput,
  type EmployeeView,
  EnterpriseService,
  type Position,
  type Role,
  type RoleInput,
} from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  selectClass,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"
import { AuditSummary } from "./AuditSummary"
import { MatterRouting } from "./MatterRouting"
import { ServiceRouting } from "./ServiceRouting"

type Section =
  | "departments"
  | "positions"
  | "employees"
  | "roles"
  | "accounts"
  | "audit"
const labels: Record<Section, string> = {
  departments: "部门管理",
  positions: "岗位管理",
  employees: "员工管理",
  roles: "角色权限",
  accounts: "登录账号",
  audit: "操作审计",
}
const permissionLabels = {
  "people.read":"查询人员基本档案",
  "people.manage":"维护人员基本档案和状态（不含账号角色）",
  "matters.read": "查看授权部门事项",
  "matters.create": "提交本人事项草稿",
  "matters.update": "编辑/取消本人草稿",
  "matters.submit": "正式提交本人事项",
  "matters.receive": "接收本部门事项",
  "matters.assign": "改派部门事项",
  "matters.work": "处理事项/结果回传",
  "lab.read": "查看实验申请及授权报告",
  "lab.create": "新建实验申请",
  "lab.update": "编辑草稿/退回申请",
  "lab.submit": "提交实验申请",
  "lab.cancel": "有原因取消未执行申请",
  "lab.receive": "实验室接收/退回",
  "lab.assign": "分派实验人员",
  "lab.work": "执行实验/完成记录",
  "lab.report": "编制报告及上传文件",
  "lab.confirm": "确认实验报告",
  "lab.publish": "发布实验报告",
  "feedback.read": "反馈查看",
  "feedback.create": "反馈新建",
  "feedback.update": "反馈草稿编辑",
  "feedback.submit": "反馈提交",
  "feedback.receive": "总经办接收反馈",
  "feedback.assign": "反馈责任分派",
  "feedback.work": "反馈任务处理",
  "feedback.close": "反馈关闭及退回",
  "services.read": "查看技术服务",
  "services.create": "新建技术服务",
  "services.update": "编辑服务草稿",
  "services.submit": "提交技术服务",
  "services.supplement": "补充纠错服务",
  "finance.read": "查看业务财务",
  "finance.confirm": "确认财务业务",
  "finance.payment": "登记确认收付款",
  "finance.export": "导出授权财务数据",
  "expenses.read": "查看费用",
  "expenses.create": "录入费用",
  "expenses.confirm": "确认费用",
  "dispatch.read": "查看发货任务与提醒",
  "dispatch.ready": "确认备货就绪计时",
  "logistics.manage": "维护物流信息",
  "shipments.read": "查看发货",
  "shipments.create": "起草发货",
  "shipments.confirm": "确认销售出库",
  "shipments.reverse": "冲销发货",
  "inventory.read": "查看库存",
  "inventory.manage": "管理仓库",
  "inventory.receipt": "确认入库",
  "inventory.issue": "确认出库",
  "inventory.adjust": "库存调整",
  "inventory.reverse": "库存冲销",
  "production.read": "查看生产",
  "production.manage": "管理工单及领退料",
  "production.record": "登记生产完成",
  "catalog.read": "查看物品",
  "catalog.manage": "管理物品分类单位",
  "orders.read": "查看订单",
  "orders.create": "建立订单",
  "orders.update": "编辑草稿订单",
  "orders.confirm": "确认订单",
  "orders.cancel": "取消订单",
  "orders.price": "访问订单价格",
  "tasks.read": "查看本部门任务",
  "tasks.receive": "接收本部门任务",
  "customers.read": "查看客户",
  "customers.create": "建立客户",
  "customers.update": "编辑客户",
  "customers.assign": "变更负责人",
  "organization.manage": "管理组织与角色",
  "audit.read": "查看全局审计",
} as const
const scopeLabels = {
  own: "本人负责客户",
  department: "本部门数据（按业务角色范围）",
  granted: "仅指定授权客户",
  all: "全部客户",
}

export function SystemManagement() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [section, setSection] = useState<Section>("departments")
  const [editingId, setEditingId] = useState("")
  const [error, setError] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const [name, setName] = useState("")
  const [parent, setParent] = useState("")
  const [employee, setEmployee] = useState<EmployeeInput>({
    name: "",
    department_id: "",
    position_id: null,
    user_id: null,
    is_active: true,
    role_ids: [],
  })
  const [role, setRole] = useState<RoleInput>({
    name: "",
    permissions: [],
    customer_scope: "own",
  })
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const allowed = can(context, "organization.manage")
  const query = useQuery({
    queryKey: ["organization"],
    queryFn: async () => (await EnterpriseService.organization()).data,
    enabled: allowed,
  })
  const audit = useQuery({
    queryKey: ["global-audit"],
    queryFn: async () => (await EnterpriseService.audit()).data,
    enabled: section === "audit" && can(context, "audit.read"),
  })
  const org = query.data
  const reset = () => {
    setEditingId("")
    setName("")
    setParent("")
    setEmployee({
      name: "",
      department_id: "",
      position_id: null,
      user_id: null,
      is_active: true,
      role_ids: [],
    })
    setRole({ name: "", permissions: [], customer_scope: "own" })
    setEmail("")
    setPassword("")
    setError("")
  }
  const save = async () => {
    if (section === "departments") {
      const body = { name, parent_id: parent || null }
      return editingId
        ? EnterpriseService.updateDepartment({
            path: { object_id: editingId },
            body,
          })
        : EnterpriseService.createDepartment({ body })
    }
    if (section === "positions")
      return editingId
        ? EnterpriseService.savePosition({
            path: { object_id: editingId },
            body: { name },
          })
        : EnterpriseService.createPosition({ body: { name } })
    if (section === "employees")
      return editingId
        ? EnterpriseService.updateEmployee({
            path: { object_id: editingId },
            body: employee,
          })
        : EnterpriseService.createEmployee({ body: employee })
    if (section === "roles")
      return editingId
        ? EnterpriseService.updateRole({
            path: { object_id: editingId },
            body: role,
          })
        : EnterpriseService.createRole({ body: role })
    if (section === "accounts")
      return EnterpriseService.createAccount({
        body: { email, password, full_name: name },
      })
  }
  const edit = (obj: Department | Position | EmployeeView | Role) => {
    setError("")
    setMessage("")
    setEditingId(obj.id!)
    setName(obj.name)
    if (section === "departments")
      setParent((obj as Department).parent_id || "")
    if (section === "employees") {
      const e = obj as EmployeeView
      setEmployee({
        name: e.name,
        department_id: e.department_id,
        position_id: e.position_id,
        user_id: e.user_id,
        is_active: e.is_active,
        role_ids: e.role_ids || [],
      })
    }
    if (section === "roles") {
      const r = obj as Role
      setRole({
        name: r.name,
        permissions: r.permissions as RoleInput["permissions"],
        customer_scope: r.customer_scope as RoleInput["customer_scope"],
      })
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有系统管理权限</p>
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">系统管理</h1>
      <ServiceRouting />
      <MatterRouting />
      <p className="text-sm text-muted-foreground">
        初始角色为测试演示配置，正式权限矩阵待客户确认。
      </p>
      <div className="flex flex-wrap gap-2">
        {(Object.keys(labels) as Section[]).map((key) => (
          <Button
            variant={section === key ? "default" : "outline"}
            key={key}
            onClick={() => {
              reset()
              setSection(key)
              setMessage("")
            }}
          >
            {labels[key]}
          </Button>
        ))}
      </div>
      {(query.error || error) && (
        <p role="alert" className="text-red-600">
          {error || errorText(query.error)}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {org && section !== "audit" && (
        <form
          className="space-y-4 rounded-lg border p-4"
          onSubmit={async (e) => {
            e.preventDefault()
            if (busy) return
            setBusy(true)
            setError("")
            try {
              await save()
              reset()
              setMessage("保存成功")
              await qc.invalidateQueries()
            } catch (err) {
              setError(errorText(err))
            } finally {
              setBusy(false)
            }
          }}
        >
          <h2 className="font-semibold">
            {editingId ? "编辑" : "新建"}
            {labels[section]}
          </h2>
          <div className="grid gap-4 sm:grid-cols-2">
            {section !== "employees" && section !== "roles" && (
              <TextField
                label={section === "accounts" ? "账号姓名" : "名称"}
                value={name}
                onChange={setName}
                required
                maxLength={100}
              />
            )}
            {section === "departments" && (
              <Field label="上级部门">
                <select
                  className={selectClass}
                  value={parent}
                  onChange={(e) => setParent(e.target.value)}
                >
                  <option value="">无上级部门</option>
                  {org.departments
                    .filter((d) => d.id !== editingId)
                    .map((d) => (
                      <option value={d.id} key={d.id}>
                        {d.name}
                      </option>
                    ))}
                </select>
              </Field>
            )}
            {section === "accounts" && (
              <>
                <TextField
                  label="登录邮箱"
                  type="email"
                  value={email}
                  onChange={setEmail}
                  required
                />
                <TextField
                  label="初始密码（至少8位）"
                  type="password"
                  value={password}
                  onChange={setPassword}
                  required
                  maxLength={128}
                />
                <p className="text-sm">
                  员工档案与登录账号分开建立，在员工管理中关联。账号状态由原有账号管理维护。
                </p>
              </>
            )}
            {section === "employees" && (
              <>
                <TextField
                  label="员工姓名"
                  value={employee.name}
                  onChange={(v) => setEmployee({ ...employee, name: v })}
                  required
                  maxLength={100}
                />
                <Field label="所属部门">
                  <select
                    className={selectClass}
                    required
                    value={employee.department_id}
                    onChange={(e) =>
                      setEmployee({
                        ...employee,
                        department_id: e.target.value,
                      })
                    }
                  >
                    <option value="">请选择部门</option>
                    {org.departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="所属岗位">
                  <select
                    className={selectClass}
                    value={employee.position_id || ""}
                    onChange={(e) =>
                      setEmployee({
                        ...employee,
                        position_id: e.target.value || null,
                      })
                    }
                  >
                    <option value="">暂无岗位</option>
                    {org.positions.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="关联登录账号">
                  <select
                    className={selectClass}
                    value={employee.user_id || ""}
                    onChange={(e) =>
                      setEmployee({
                        ...employee,
                        user_id: e.target.value || null,
                      })
                    }
                  >
                    <option value="">不关联账号</option>
                    {org.users.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.email}
                        {u.is_active ? "" : "（账号停用）"}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="员工状态">
                  <select
                    className={selectClass}
                    value={employee.is_active ? "active" : "inactive"}
                    onChange={(e) =>
                      setEmployee({
                        ...employee,
                        is_active: e.target.value === "active",
                      })
                    }
                  >
                    <option value="active">启用</option>
                    <option value="inactive">停用</option>
                  </select>
                </Field>
                <fieldset className="space-y-2">
                  <legend className="text-sm">员工角色（可多选）</legend>
                  {org.roles.map((r) => (
                    <label className="flex gap-2 text-sm" key={r.id}>
                      <input
                        type="checkbox"
                        checked={employee.role_ids?.includes(r.id!) || false}
                        onChange={(e) =>
                          setEmployee({
                            ...employee,
                            role_ids: e.target.checked
                              ? [...(employee.role_ids || []), r.id!]
                              : employee.role_ids?.filter((id) => id !== r.id),
                          })
                        }
                      />
                      {r.name}
                    </label>
                  ))}
                </fieldset>
              </>
            )}
            {section === "roles" && (
              <>
                <TextField
                  label="角色名称"
                  required
                  maxLength={100}
                  value={role.name}
                  onChange={(v) => setRole({ ...role, name: v })}
                />
                <Field label="客户数据范围">
                  <select
                    className={selectClass}
                    value={role.customer_scope}
                    onChange={(e) =>
                      setRole({
                        ...role,
                        customer_scope: e.target
                          .value as RoleInput["customer_scope"],
                      })
                    }
                  >
                    {Object.entries(scopeLabels).map(([key, value]) => (
                      <option value={key} key={key}>
                        {value}
                      </option>
                    ))}
                  </select>
                </Field>
                <fieldset className="space-y-2">
                  <legend className="text-sm">菜单及API操作权限</legend>
                  {Object.entries(permissionLabels).map(([key, label]) => (
                    <label className="flex gap-2 text-sm" key={key}>
                      <input
                        type="checkbox"
                        checked={
                          role.permissions?.includes(
                            key as NonNullable<
                              RoleInput["permissions"]
                            >[number],
                          ) || false
                        }
                        onChange={(e) => {
                          const p = key as NonNullable<
                            RoleInput["permissions"]
                          >[number]
                          setRole({
                            ...role,
                            permissions: e.target.checked
                              ? [...(role.permissions || []), p]
                              : role.permissions?.filter((v) => v !== p),
                          })
                        }}
                      />
                      {label}
                    </label>
                  ))}
                </fieldset>
              </>
            )}
          </div>
          <div className="flex gap-3">
            <Button
              type="submit"
              disabled={busy || (section === "accounts" && !context.is_admin)}
            >
              {busy ? "保存中…" : "保存"}
            </Button>
            {editingId && (
              <Button variant="outline" type="button" onClick={reset}>
                取消编辑
              </Button>
            )}
          </div>
        </form>
      )}
      <section className="space-y-3">
        {section === "departments" &&
          org?.departments.map((d) => (
            <Row
              key={d.id}
              label={d.name}
              subtitle={`上级：${org.departments.find((p) => p.id === d.parent_id)?.name || "无"}`}
              onEdit={() => edit(d)}
            />
          ))}
        {section === "positions" &&
          org?.positions.map((p) => (
            <Row key={p.id} label={p.name} onEdit={() => edit(p)} />
          ))}
        {section === "roles" &&
          org?.roles.map((r) => (
            <Row
              key={r.id}
              label={r.name}
              subtitle={`${scopeLabels[r.customer_scope as keyof typeof scopeLabels]} · ${r.permissions?.map((p) => permissionLabels[p as keyof typeof permissionLabels]).join("、") || "无操作权限"}`}
              onEdit={() => edit(r)}
            />
          ))}
        {section === "employees" &&
          org?.employees.map((e) => (
            <Row
              key={e.id}
              label={e.name}
              subtitle={`${org.departments.find((d) => d.id === e.department_id)?.name} / ${org.positions.find((p) => p.id === e.position_id)?.name || "暂无岗位"} · ${e.is_active ? "启用" : "停用"} · ${org.users.find((u) => u.id === e.user_id)?.email || "未关联账号"} · ${e.role_ids?.map((id) => org.roles.find((r) => r.id === id)?.name).join("、") || "无角色"}`}
              onEdit={() => edit(e)}
            />
          ))}
        {section === "accounts" &&
          org?.users.map((u) => (
            <div className="rounded-lg border p-4" key={u.id}>
              {u.email} · {u.is_active ? "启用" : "停用"}
            </div>
          ))}
        {section === "audit" && (
          <>
            <h2>最近100条操作审计（只读）</h2>
            {audit.error && <p role="alert">{errorText(audit.error)}</p>}
            {audit.data?.map((a) => (
              <AuditSummary
                key={a.id}
                event={a}
                actorName={
                  org?.employees.find((e) => e.user_id === a.actor_id)?.name ||
                  org?.users.find((u) => u.id === a.actor_id)?.full_name ||
                  undefined
                }
                resolve={(field, value) => {
                  if (typeof value === "string") {
                    if (
                      [
                        "sales_employee_id",
                        "technical_employee_id",
                        "employee_id",
                      ].includes(field)
                    )
                      return org?.employees.find((e) => e.id === value)?.name
                    if (["department_id", "parent_id"].includes(field))
                      return org?.departments.find((d) => d.id === value)?.name
                    if (field === "position_id")
                      return org?.positions.find((p) => p.id === value)?.name
                    if (field === "user_id")
                      return org?.users.find((u) => u.id === value)?.email
                  }
                  if (field === "role_ids" && Array.isArray(value))
                    return (
                      value
                        .map(
                          (id) =>
                            org?.roles.find((r) => r.id === id)?.name ||
                            "历史角色",
                        )
                        .join("、") || "无"
                    )
                  return undefined
                }}
              />
            ))}
          </>
        )}
      </section>
    </div>
  )
}
function Row({
  label,
  subtitle,
  onEdit,
}: {
  label: string
  subtitle?: string
  onEdit: () => void
}) {
  return (
    <div className="flex flex-wrap justify-between items-center gap-3 rounded-lg border p-4">
      <div className="min-w-0">
        <h3 className="font-semibold">{label}</h3>
        {subtitle && (
          <p className="text-sm text-muted-foreground break-words">
            {subtitle}
          </p>
        )}
      </div>
      <Button variant="outline" aria-label={`编辑${label}`} onClick={onEdit}>
        编辑
      </Button>
    </div>
  )
}
