import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import { type Customer, type CustomerInput, CustomersService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  formatTime,
  selectClass,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"
import { AuditSummary } from "./AuditSummary"
import { CustomerTransactions } from "./CustomerTransactions"
import { RelatedFeedback } from "./Feedback"
import { RelatedLaboratory } from "./Laboratory"
import { RelatedOrders } from "./Orders"
import { RelatedServices } from "./Services"

type Owner = {
  id: string
  name: string
  user_id?: string | null
  is_active: boolean
}
const unopened: string[] = []

export function Customers() {
  const { data: context } = useEnterprise()
  const searchParams = useSearch({ from: "/_layout/customers" })
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [category, setCategory] = useState("")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<Customer | "new" | null>(null)
  const [message, setMessage] = useState("")
  const allowed = can(context, "customers.read")
  const list = useQuery({
    queryKey: ["customers", search, category, offset],
    queryFn: async () =>
      (
        await CustomersService.listCustomers({
          query: { search, category: category || undefined, offset, limit: 10 },
        })
      ).data,
    enabled: allowed,
  })
  const ownersQuery = useQuery({
    queryKey: ["customer-owners"],
    queryFn: async () => (await CustomersService.owners()).data as Owner[],
    enabled: allowed,
  })
  const owners = ownersQuery.data || []
  const ownerName = (id: string) => owners.find((o) => o.id === id)?.name || id
  const detail = useQuery({
    queryKey: ["customer", searchParams.id],
    queryFn: async () =>
      (await CustomersService.detail({ path: { object_id: searchParams.id! } }))
        .data,
    enabled: allowed && Boolean(searchParams.id),
  })
  const history = useQuery({
    queryKey: ["customer-history", searchParams.id],
    queryFn: async () =>
      (
        await CustomersService.history({
          path: { object_id: searchParams.id! },
        })
      ).data,
    enabled: Boolean(detail.data) && allowed,
  })
  const audit = useQuery({
    queryKey: ["customer-audit", searchParams.id],
    queryFn: async () =>
      (
        await CustomersService.customerAudit({
          path: { object_id: searchParams.id! },
        })
      ).data,
    enabled: Boolean(detail.data) && allowed,
  })
  const refresh = async () => {
    await qc.invalidateQueries()
    setEditing(null)
    setMessage("保存成功")
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有客户档案访问权限</p>
  if (editing)
    return (
      <CustomerForm
        existing={editing === "new" ? undefined : editing}
        owners={owners}
        defaultSales={context.employee?.id || ""}
        assign={can(context, "customers.assign")}
        onCancel={() => setEditing(null)}
        onSaved={refresh}
      />
    )
  const c = detail.data
  if (searchParams.id)
    return (
      <div className="space-y-5">
        <Button
          variant="outline"
          onClick={() => {
            setMessage("")
            navigate({ to: "/customers", search: {} })
          }}
        >
          返回客户列表
        </Button>
        {detail.error ? (
          <p role="alert">{errorText(detail.error)}</p>
        ) : !c ? (
          <p>正在加载…</p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-4">
              <h1 className="text-2xl font-semibold">客户360度档案</h1>
              {can(context, "customers.update") && (
                <Button onClick={() => setEditing(c)}>编辑客户</Button>
              )}
            </div>
            {message && <p role="status">{message}</p>}
            <section className="rounded-lg border p-4 space-y-3">
              <h2 className="font-semibold">基本信息与联系人</h2>
              <dl className="grid gap-3 sm:grid-cols-2">
                {[
                  ["客户编号", c.code],
                  ["客户名称", c.name],
                  ["客户分类", c.category],
                  ["联系人", c.contact_name],
                  ["联系电话", c.phone],
                  ["联系地址", c.address],
                  ["状态", c.is_active ? "启用" : "停用"],
                  ["备注", c.notes],
                  [
                    "创建人员",
                    owners.find((o) => o.user_id === c.created_by)?.name ||
                      "历史账号",
                  ],
                  ["创建时间（北京时间）", formatTime(c.created_at)],
                  ["最后修改时间", formatTime(c.updated_at)],
                ].map(([label, value]) => (
                  <div className="min-w-0 break-words" key={label}>
                    <dt className="text-sm text-muted-foreground">{label}</dt>
                    <dd>{value || "—"}</dd>
                  </div>
                ))}
              </dl>
            </section>
            <section className="rounded-xl border bg-card p-4 shadow-sm">
              <h2 className="font-semibold">负责人员</h2>
              <p>销售：{ownerName(c.sales_employee_id)}</p>
              <p>技术服务：{ownerName(c.technical_employee_id)}</p>
            </section>
            <section className="rounded-lg border p-4 space-y-3">
              <h2 className="font-semibold">客户归属历史</h2>
              <p className="text-sm text-muted-foreground">
                历史责任关系已保留；姓名按当前员工档案显示，未留存的历史姓名不能还原。
              </p>
              {history.error && <p role="alert">历史加载失败</p>}
              {history.data?.map((h) => (
                <p key={h.id}>
                  {ownerName(h.sales_employee_id)} /{" "}
                  {ownerName(h.technical_employee_id)} ·{" "}
                  {formatTime(h.started_at)} 至{" "}
                  {h.ended_at ? formatTime(h.ended_at) : "当前"}
                </p>
              ))}
            </section>
            {can(context, "organization.manage") && (
              <CustomerGrants customerId={c.id!} owners={owners} />
            )}
            <section className="rounded-lg border p-4 space-y-3">
              <h2 className="font-semibold">操作历史</h2>
              {audit.data?.map((a) => (
                <AuditSummary
                  key={a.id}
                  event={a}
                  actorName={owners.find((o) => o.user_id === a.actor_id)?.name}
                  resolve={(field, value) =>
                    [
                      "sales_employee_id",
                      "technical_employee_id",
                      "employee_id",
                    ].includes(field) && typeof value === "string"
                      ? owners.find((o) => o.id === value)?.name
                      : undefined
                  }
                />
              ))}
            </section>
            <RelatedOrders customerId={c.id!} />
            <CustomerTransactions customerId={c.id!} />
            <RelatedServices customerId={c.id!} />
            <RelatedFeedback customerId={c.id!} />
            <RelatedLaboratory customerId={c.id!} />
            {can(context, "lab.create") && (
              <Button
                variant="outline"
                onClick={() =>
                  navigate({
                    to: "/laboratory",
                    search: { new: true, customer_id: c.id! },
                  })
                }
              >
                为客户新建实验申请
              </Button>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              {unopened.map((name) => (
                <section key={name} className="rounded-xl border bg-card p-4 shadow-sm">
                  <h2>{name}</h2>
                  <p className="text-sm text-muted-foreground">尚未开放</p>
                </section>
              ))}
            </div>
          </>
        )}
      </div>
    )
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">客户管理</h1>
        {can(context, "customers.create") && (
          <Button onClick={() => setEditing("new")}>新建客户</Button>
        )}
      </div>
      {message && <p role="status">{message}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="搜索编号、名称或联系人"
          value={search}
          onChange={(v) => {
            setSearch(v)
            setOffset(0)
          }}
        />
        <TextField
          label="客户分类筛选"
          value={category}
          onChange={(v) => {
            setCategory(v)
            setOffset(0)
          }}
        />
      </div>
      {list.error && <p role="alert">{errorText(list.error)}</p>}
      <p data-testid="customer-total">共 {list.data?.count || 0} 位授权客户</p>
      <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/60 text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2.5 text-left font-medium">客户编号</th>
              <th className="px-4 py-2.5 text-left font-medium">客户名称</th>
              <th className="px-4 py-2.5 text-left font-medium">分类</th>
              <th className="px-4 py-2.5 text-left font-medium">联系人</th>
              <th className="px-4 py-2.5 text-left font-medium">联系电话</th>
              <th className="px-4 py-2.5 text-left font-medium">状态</th>
              <th className="px-4 py-2.5 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(list.data?.data ?? []).map((row) => (
              <tr key={row.id} className="hover:bg-accent/40">
                <td className="px-4 py-3 font-medium whitespace-nowrap">
                  {row.code}
                </td>
                <td className="px-4 py-3">{row.name}</td>
                <td className="px-4 py-3 text-muted-foreground">
                  {row.category}
                </td>
                <td className="px-4 py-3">{row.contact_name || "—"}</td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {row.phone || "—"}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  <span
                    className={
                      row.is_active
                        ? "rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs text-primary"
                        : "rounded-md border bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                    }
                  >
                    {row.is_active ? "启用" : "停用"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setMessage("")
                      navigate({ to: "/customers", search: { id: row.id } })
                    }}
                  >
                    查看 360
                  </Button>
                </td>
              </tr>
            ))}
            {!list.isLoading && !list.data?.count && (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-10 text-center text-sm text-muted-foreground"
                >
                  暂无符合条件的授权客户，可调整关键词或分类筛选。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="flex gap-3">
        <Button
          variant="outline"
          disabled={offset === 0}
          onClick={() => setOffset(offset - 10)}
        >
          上一页
        </Button>
        <span className="self-center">第 {Math.floor(offset / 10) + 1} 页</span>
        <Button
          variant="outline"
          disabled={!list.data || offset + 10 >= list.data.count}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function CustomerForm({
  existing,
  owners,
  defaultSales,
  assign,
  onCancel,
  onSaved,
}: {
  existing?: Customer
  owners: Owner[]
  defaultSales: string
  assign: boolean
  onCancel: () => void
  onSaved: () => Promise<void>
}) {
  const [data, setData] = useState<CustomerInput>(
    existing || {
      code: "",
      name: "",
      category: "普通客户",
      contact_name: "",
      phone: "",
      address: "",
      sales_employee_id: defaultSales,
      technical_employee_id: "",
      notes: "",
      is_active: true,
    },
  )
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const change = <K extends keyof CustomerInput>(
    key: K,
    value: CustomerInput[K],
  ) => setData({ ...data, [key]: value })
  return (
    <form
      className="space-y-5"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        setError("")
        try {
          const {
            code,
            name,
            category,
            contact_name,
            phone,
            address,
            sales_employee_id,
            technical_employee_id,
            notes,
            is_active,
          } = data
          const body = {
            code,
            name,
            category,
            contact_name,
            phone,
            address,
            sales_employee_id,
            technical_employee_id,
            notes,
            is_active,
          }
          if (existing)
            await CustomersService.updateCustomer({
              path: { object_id: existing.id! },
              body: { ...body, version: existing.version! },
            })
          else await CustomersService.createCustomer({ body })
          await onSaved()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {existing ? "编辑客户档案" : "新建客户档案"}
      </h1>
      {error && (
        <p role="alert" className="text-red-600">
          {error}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="客户编号"
          required
          maxLength={50}
          value={data.code}
          onChange={(v) => change("code", v)}
        />
        <TextField
          label="客户名称"
          required
          maxLength={200}
          value={data.name}
          onChange={(v) => change("name", v)}
        />
        <TextField
          label="客户分类"
          required
          maxLength={100}
          value={data.category || ""}
          onChange={(v) => change("category", v)}
        />
        <TextField
          label="联系人"
          maxLength={100}
          value={data.contact_name || ""}
          onChange={(v) => change("contact_name", v)}
        />
        <TextField
          label="联系电话"
          maxLength={50}
          value={data.phone || ""}
          onChange={(v) => change("phone", v)}
        />
        <TextField
          label="联系地址"
          value={data.address || ""}
          onChange={(v) => change("address", v)}
        />
        <Field label="销售负责人">
          <select
            className={selectClass}
            required
            disabled={!assign}
            value={data.sales_employee_id}
            onChange={(e) => change("sales_employee_id", e.target.value)}
          >
            <option value="">请选择</option>
            {owners.map((o) => (
              <option value={o.id} key={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="技术服务负责人">
          <select
            className={selectClass}
            required
            disabled={Boolean(existing) && !assign}
            value={data.technical_employee_id}
            onChange={(e) => change("technical_employee_id", e.target.value)}
          >
            <option value="">请选择</option>
            {owners.map((o) => (
              <option value={o.id} key={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="客户状态">
          <select
            className={selectClass}
            value={data.is_active ? "active" : "inactive"}
            onChange={(e) => change("is_active", e.target.value === "active")}
          >
            <option value="active">启用</option>
            <option value="inactive">停用</option>
          </select>
        </Field>
        <TextField
          label="备注"
          maxLength={4000}
          value={data.notes || ""}
          onChange={(v) => change("notes", v)}
        />
      </div>
      <div className="flex gap-3">
        <Button disabled={busy} type="submit">
          {busy ? "保存中…" : "保存客户"}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消
        </Button>
      </div>
    </form>
  )
}

function CustomerGrants({
  customerId,
  owners,
}: {
  customerId: string
  owners: Owner[]
}) {
  const qc = useQueryClient()
  const [employee, setEmployee] = useState("")
  const [access, setAccess] = useState<"read" | "update">("read")
  const [error, setError] = useState("")
  const grants = useQuery({
    queryKey: ["customer-grants", customerId],
    queryFn: async () =>
      (await CustomersService.grants({ path: { object_id: customerId } })).data,
  })
  const run = async (fn: () => Promise<unknown>) => {
    try {
      await fn()
      await qc.invalidateQueries()
      setError("")
    } catch (e) {
      setError(errorText(e))
    }
  }
  return (
    <section className="rounded-lg border p-4 space-y-3">
      <h2 className="font-semibold">指定客户访问授权</h2>
      <p className="text-sm text-muted-foreground">
        员工还需拥有对应的角色操作权限；指定授权不会授予角色管理权限。
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="授权员工">
          <select
            className={selectClass}
            value={employee}
            onChange={(e) => setEmployee(e.target.value)}
          >
            <option value="">请选择</option>
            {owners.map((o) => (
              <option value={o.id} key={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="访问级别">
          <select
            className={selectClass}
            value={access}
            onChange={(e) => setAccess(e.target.value as "read" | "update")}
          >
            <option value="read">查看</option>
            <option value="update">查看及编辑</option>
          </select>
        </Field>
        <Button
          className="self-end"
          disabled={!employee}
          onClick={() =>
            run(() =>
              CustomersService.grant({
                path: { object_id: customerId },
                body: { employee_id: employee, access },
              }),
            )
          }
        >
          保存授权
        </Button>
      </div>
      {grants.data?.map((g) => (
        <div className="flex flex-wrap gap-3 items-center" key={g.employee_id}>
          <span>
            {owners.find((o) => o.id === g.employee_id)?.name} ·{" "}
            {g.access === "read" ? "查看" : "编辑"}
          </span>
          <Button
            variant="outline"
            onClick={() =>
              run(() =>
                CustomersService.revoke({
                  path: { object_id: customerId, employee_id: g.employee_id },
                }),
              )
            }
          >
            撤销授权
          </Button>
        </div>
      ))}
    </section>
  )
}
