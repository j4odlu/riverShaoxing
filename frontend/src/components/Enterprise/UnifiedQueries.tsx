import { useQuery } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"
import { type BusinessEntry, WorkbenchService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  errorText,
  Field,
  formatTime,
  selectClass,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"

export const businessDomains: Record<string, string> = {
  customers: "客户",
  catalog: "产品物料",
  orders: "销售订单",
  production: "生产工单",
  stock: "库存单据",
  shipments: "发货",
  logistics: "物流",
  finance: "业务财务",
  expenses: "费用",
  services: "技术服务",
  feedback: "问题需求反馈",
  lab_requests: "实验申请",
  lab_reports: "实验报告",
  matters: "部门事项",
  department_tasks: "订单部门接收",
  dispatch: "发货12小时任务",
}
const states: Record<string, string> = {
  active: "启用",
  inactive: "停用",
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
  pending: "待接收",
  received: "已接收",
  processing: "处理中",
  completed: "已完成",
  submitted: "已提交待接收",
  assigned: "已分派",
  resolved: "待复核",
  closed: "已关闭",
  returned: "已退回",
  published: "已发布",
  execution_completed: "执行完成待报告",
  report_published: "报告已发布",
  released: "已下达",
  in_progress: "执行中",
  partial: "部分完成",
  registered: "已登记",
  in_transit: "运输中",
  delivered: "已签收",
  exception: "异常",
  waiting: "待备货",
  stopped: "已停止",
  running: "计时中",
  reversed: "已冲销",
}
const categoryChoices: Record<string, Record<string, string>> = {
  stock: {
    receipt: "材料入库",
    sales_issue: "销售出库",
    adjust_in: "调整增加",
    adjust_out: "调整减少",
    material_issue: "生产领料",
    material_return: "生产退料",
    finished_receipt: "完工入库",
    reversal: "冲销",
  },
  services: { onsite: "现场服务", remote: "远程服务", other: "其他服务" },
  feedback: {
    quality: "产品质量问题",
    usage: "产品使用问题",
    need: "客户其他需求",
    improvement: "产品改进建议",
    other: "其他协调事项",
  },
  matters: {
    administrative: "行政事项",
    publicity: "宣传协作",
    supervision: "总经办督办",
  },
  department_tasks: { production: "生产需求接收", warehouse: "仓库需求接收" },
}
export type BusinessTab = "all" | "todo" | "done" | "overdue" | "recent"
type Domain =
  | "customers"
  | "catalog"
  | "orders"
  | "production"
  | "stock"
  | "shipments"
  | "logistics"
  | "finance"
  | "expenses"
  | "services"
  | "feedback"
  | "lab_requests"
  | "lab_reports"
  | "matters"
  | "department_tasks"
  | "dispatch"

export function BusinessEntries({
  entries,
  empty = "暂无授权业务记录",
}: {
  entries: BusinessEntry[]
  empty?: string
}) {
  const nav = useNavigate()
  const open = (r: BusinessEntry) => {
    if (r.domain === "department_tasks")
      return nav({
        to:
          r.category === "production"
            ? "/production-tasks"
            : "/warehouse-tasks",
        search: { code: r.code },
      })
    if (r.domain === "lab_reports")
      return nav({ to: "/laboratory", search: { report_id: r.link_id } })
    if (r.domain === "expenses")
      return nav({ to: "/finance", search: { tab: "expenses", id: r.link_id } })
    if (r.domain === "finance")
      return nav({ to: "/finance", search: { tab: "business", id: r.link_id } })
    switch (r.route) {
      case "/customers":
        return nav({ to: "/customers", search: { id: r.link_id } })
      case "/orders":
        return nav({ to: "/orders", search: { id: r.link_id } })
      case "/production":
        return nav({ to: "/production", search: { id: r.link_id } })
      case "/inventory":
        return nav({ to: "/inventory", search: { id: r.link_id } })
      case "/shipments":
        return nav({ to: "/shipments", search: { id: r.link_id } })
      case "/services":
        return nav({ to: "/services", search: { id: r.link_id } })
      case "/feedback":
        return nav({ to: "/feedback", search: { id: r.link_id } })
      case "/laboratory":
        return nav({ to: "/laboratory", search: { id: r.link_id } })
      case "/matters":
        return nav({ to: "/matters", search: { id: r.link_id } })
      case "/dispatch-tasks":
        return nav({ to: "/dispatch-tasks" })
      case "/catalog":
        return nav({ to: "/catalog", search: { code: r.code } })
    }
  }
  if (!entries.length) return <p>{empty}</p>
  return (
    <div className="space-y-3">
      {entries.map((r) => (
        <button
          key={`${r.domain}-${r.id}`}
          type="button"
          className="w-full rounded-lg border p-4 text-left space-y-2 break-words"
          onClick={() => open(r)}
          data-testid="business-entry"
          data-domain={r.domain}
        >
          <p className="font-semibold">
            {r.code} · {r.title}
          </p>
          <p>
            {businessDomains[r.domain] || "业务记录"} ·{" "}
            {r.domain === "lab_reports" && r.status === "confirmed"
              ? "已确认待发布"
              : states[r.status] || "业务状态更新"}
          </p>
          <p className="text-sm text-muted-foreground">
            业务日期：{r.business_date} · 记录：{formatTime(r.occurred_at)}
          </p>
          {(r.due_date || r.due_at) && (
            <p>
              期望或截止时间：{r.due_at ? formatTime(r.due_at) : r.due_date}
            </p>
          )}
          {r.domain === "department_tasks" && (
            <p className="text-sm">部门接收需求不代表已完成实际生产或发货。</p>
          )}
        </button>
      ))}
    </div>
  )
}
export function BusinessPager({
  offset,
  count,
  onChange,
}: {
  offset: number
  count: number
  onChange: (v: number) => void
}) {
  return (
    <div className="flex gap-3 items-center">
      <Button
        variant="outline"
        disabled={!offset}
        onClick={() => onChange(offset - 10)}
      >
        上一页
      </Button>
      <span>第 {Math.floor(offset / 10) + 1} 页</span>
      <Button
        variant="outline"
        disabled={offset + 10 >= count}
        onClick={() => onChange(offset + 10)}
      >
        下一页
      </Button>
    </div>
  )
}

export function UnifiedQueries() {
  const { data: context } = useEnterprise()
  const [domain, setDomain] = useState("")
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [category, setCategory] = useState("")
  const [customer, setCustomer] = useState("")
  const [employee, setEmployee] = useState("")
  const [item, setItem] = useState("")
  const [from, setFrom] = useState("")
  const [to, setTo] = useState("")
  const [offset, setOffset] = useState(0)
  const invalidDates = Boolean(from && to && from > to)
  const records = useQuery({
    queryKey: [
      "unified-business",
      domain,
      search,
      status,
      category,
      customer,
      employee,
      item,
      from,
      to,
      offset,
    ],
    queryFn: async () =>
      (
        await WorkbenchService.business({
          query: {
            domain: (domain || undefined) as Domain | undefined,
            search,
            status,
            category,
            customer_id: customer || undefined,
            employee_id: employee || undefined,
            item_id: item || undefined,
            date_from: from || undefined,
            date_to: to || undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: Boolean(context) && !invalidDates,
  })
  const options = useQuery({
    queryKey: ["business-query-options"],
    queryFn: async () => (await WorkbenchService.options()).data,
    enabled: Boolean(context),
  })
  const change = (setter: (v: string) => void) => (value: string) => {
    setter(value)
    setOffset(0)
  }
  if (!context) return <p>正在加载…</p>
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">统一业务查询</h1>
      <p>
        按当前授权查询原业务数据，点击记录进入对应模块。敏感金额和实验原始资料不在此页展示；报告可见范围由后端授权决定。
      </p>
      <TextField
        label="搜索业务编号或名称"
        value={search}
        onChange={change(setSearch)}
      />
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="查询业务类型">
          <select
            className={selectClass}
            value={domain}
            onChange={(e) => {
              setDomain(e.target.value)
              setStatus("")
              setCategory("")
              setOffset(0)
            }}
          >
            <option value="">全部授权业务</option>
            {Object.entries(records.data?.available_domains || {}).map(
              ([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ),
            )}
          </select>
        </Field>
        <Field label="查询业务状态">
          <select
            className={selectClass}
            value={status}
            onChange={(e) => change(setStatus)(e.target.value)}
          >
            <option value="">全部状态</option>
            {Object.entries(states)
              .filter(
                ([key]) =>
                  !["pending", "waiting", "running"].includes(key) ||
                  domain === "dispatch" ||
                  domain === "department_tasks",
              )
              .map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
          </select>
        </Field>
        {["customers", "catalog", "expenses"].includes(domain) && (
          <TextField
            label="分类名称（可选）"
            value={category}
            onChange={change(setCategory)}
          />
        )}
        {Object.keys(categoryChoices[domain] || {}).length > 0 && (
          <Field label="业务分类筛选">
            <select
              className={selectClass}
              value={category}
              onChange={(e) => change(setCategory)(e.target.value)}
            >
              <option value="">全部分类</option>
              {Object.entries(categoryChoices[domain]).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        )}
        {Boolean(options.data?.customers.length) && (
          <Field label="查询关联客户">
            <select
              className={selectClass}
              value={customer}
              onChange={(e) => change(setCustomer)(e.target.value)}
            >
              <option value="">全部授权客户</option>
              {options.data?.customers.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} · {c.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        {Boolean(options.data?.products.length) && (
          <Field label="查询涉及产品">
            <select
              className={selectClass}
              value={item}
              onChange={(e) => change(setItem)(e.target.value)}
            >
              <option value="">全部涉及产品</option>
              {options.data?.products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} · {p.name}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="查询相关人员">
          <select
            className={selectClass}
            value={employee}
            onChange={(e) => change(setEmployee)(e.target.value)}
          >
            <option value="">全部授权人员范围</option>
            {context.employee && (
              <option value={context.employee.id}>仅与我相关</option>
            )}
            {options.data?.people
              .filter((p) => p.id !== context.employee?.id)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
          </select>
        </Field>
        <TextField
          label="业务开始日期（北京时间）"
          type="date"
          value={from}
          onChange={change(setFrom)}
        />
        <TextField
          label="业务结束日期（北京时间）"
          type="date"
          value={to}
          onChange={change(setTo)}
        />
      </div>
      {invalidDates && <p role="alert">开始日期不能晚于结束日期</p>}
      {(records.error || options.error) && (
        <p role="alert">{errorText(records.error || options.error)}</p>
      )}
      <p>共 {invalidDates ? "—" : records.data?.count || 0} 条授权业务记录</p>
      {!invalidDates && (
        <>
          <BusinessEntries entries={records.data?.data || []} />
          <BusinessPager
            offset={offset}
            count={records.data?.count || 0}
            onChange={setOffset}
          />
        </>
      )}
    </div>
  )
}
