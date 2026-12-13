import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  AlarmClock,
  Bell,
  Boxes,
  Building2,
  ChartColumn,
  ClipboardList,
  Factory,
  FlaskConical,
  ListChecks,
  MessageSquareWarning,
  Package,
  Search,
  Settings,
  ShoppingCart,
  Truck,
  Users,
  Wallet,
  Wrench,
} from "lucide-react"

import { SalesService, WorkbenchService } from "@/client"
import { can, errorText, formatTime, useEnterprise } from "@/lib/enterprise"

type ModuleCard = {
  to: string
  title: string
  desc: string
  icon: typeof Users
  perm?: string
  anyPerm?: string[]
}

const MODULES: ModuleCard[] = [
  { to: "/customers", title: "客户档案", desc: "客户与销售/技术服务绑定", icon: Users, perm: "customers.read" },
  { to: "/catalog", title: "产品及物料", desc: "成品、原料与业务字典", icon: Package, perm: "catalog.read" },
  { to: "/orders", title: "销售订单", desc: "下单、确认与跨部门履约", icon: ShoppingCart, perm: "orders.read" },
  { to: "/production-tasks", title: "生产需求", desc: "部门接收生产任务", icon: Factory, perm: "tasks.read" },
  { to: "/production", title: "生产工单", desc: "领退料、完工与入库", icon: ClipboardList, perm: "production.read" },
  { to: "/inventory", title: "库存台账", desc: "出入库、调整与对账", icon: Boxes, perm: "inventory.read" },
  { to: "/shipments", title: "发货物流", desc: "分批发货与物流轨迹", icon: Truck, perm: "shipments.read" },
  { to: "/dispatch-tasks", title: "待发货及提醒", desc: "12 小时超时提醒", icon: AlarmClock, perm: "dispatch.read" },
  { to: "/finance", title: "业务财务", desc: "业务金额、收款与费用", icon: Wallet, anyPerm: ["finance.read", "expenses.read"] },
  { to: "/services", title: "技术服务", desc: "服务记录与销售回传", icon: Wrench, perm: "services.read" },
  { to: "/feedback", title: "反馈与总经办", desc: "问题反馈、分派与闭环", icon: MessageSquareWarning, perm: "feedback.read" },
  { to: "/laboratory", title: "实验室", desc: "实验执行与报告发布", icon: FlaskConical, perm: "lab.read" },
  { to: "/matters", title: "部门协作", desc: "宣传/人事/行政事项", icon: Building2, perm: "matters.read" },
  { to: "/reports", title: "数据报表", desc: "经营看板（只读汇总）", icon: ChartColumn },
  { to: "/business-query", title: "业务查询", desc: "跨业务域按条件调取", icon: Search },
  { to: "/system", title: "系统管理", desc: "组织、账号与权限", icon: Settings, perm: "organization.manage" },
]

const DOMAIN_LABEL: Record<string, string> = {
  customers: "客户",
  catalog: "产品物料",
  orders: "销售订单",
  production: "生产工单",
  stock: "库存",
  shipments: "发货",
  logistics: "物流",
  finance: "业务财务",
  expenses: "费用",
  services: "技术服务",
  feedback: "问题反馈",
  lab_requests: "实验申请",
  lab_reports: "实验报告",
  matters: "部门事项",
  department_tasks: "部门任务",
  dispatch: "待发货",
}

const STATUS_LABEL: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  confirmed: "已确认",
  cancelled: "已取消",
  received: "已接收",
  pending: "待接收",
  processing: "处理中",
  closed: "已关闭",
  completed: "已完成",
  execution_completed: "执行完成",
  report_published: "报告已发布",
  published: "已发布",
  rejected: "已退回",
  shipped: "已发货",
  registered: "已登记",
  in_transit: "运输中",
  delivered: "已签收",
  ready: "备货完成",
  produced: "已完工",
  issued: "已出库",
  received_in: "已入库",
  reversed: "已冲销",
  assigned: "已分派",
}

/* 语义状态 → 胶囊配色（成功/失败/进行中/中性） */
const STATUS_TONE: Record<string, string> = {
  confirmed: "pill-ok",
  completed: "pill-ok",
  published: "pill-ok",
  report_published: "pill-ok",
  delivered: "pill-ok",
  received: "pill-ok",
  received_in: "pill-ok",
  closed: "pill-ok",
  ready: "pill-ok",
  cancelled: "pill-danger",
  rejected: "pill-danger",
  reversed: "pill-danger",
  pending: "pill-warn",
  draft: "pill-warn",
  submitted: "pill-warn",
}

const toneOf = (status: string) => STATUS_TONE[status] ?? "pill-off"

function Kpi({
  label,
  value,
  hint,
  icon: Icon,
  tone = "default",
}: {
  label: string
  value: string
  hint?: string
  icon?: typeof Users
  tone?: "default" | "primary" | "danger"
}) {
  const valueTone =
    tone === "danger"
      ? "text-destructive"
      : tone === "primary"
        ? "text-foreground"
        : "text-foreground"
  return (
    <div className="kpi transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between gap-2">
        <span className="kpi-label">{label}</span>
        {Icon ? <Icon className="size-4 text-muted-foreground/70" /> : null}
      </div>
      <div className={`kpi-value ${valueTone}`}>{value}</div>
      {hint ? (
        <div className="mt-1.5 text-xs text-muted-foreground">{hint}</div>
      ) : null}
    </div>
  )
}

export function Home() {
  const { data, isLoading, error } = useEnterprise()
  const summary = useQuery({
    queryKey: ["home-summary"],
    queryFn: async () => (await WorkbenchService.summary()).data,
    enabled: Boolean(data),
    refetchInterval: 30000,
  })
  const orders = useQuery({
    queryKey: ["home-orders-count"],
    queryFn: async () =>
      (await SalesService.orders({ query: { limit: 1, offset: 0 } })).data,
    enabled: Boolean(data) && can(data, "orders.read"),
  })
  const recent = useQuery({
    queryKey: ["home-recent"],
    queryFn: async () =>
      (
        await WorkbenchService.business({
          query: { tab: "recent", offset: 0, limit: 6 },
        })
      ).data,
    enabled: Boolean(data),
  })

  if (isLoading) return <p className="text-sm text-muted-foreground">正在加载企业首页…</p>
  if (error) return <p role="alert">企业首页加载失败，请刷新重试</p>

  const visible = MODULES.filter((m) =>
    m.anyPerm
      ? m.anyPerm.some((p) => can(data, p))
      : m.perm
        ? can(data, m.perm)
        : true,
  )
  const todo = summary.data?.todo ?? 0
  const overdue = summary.data?.overdue ?? 0
  const unread = summary.data?.unread ?? 0
  const fmt = (n: number) => new Intl.NumberFormat("zh-CN").format(n)

  return (
    <div className="space-y-8">
      {/* 页头：身份 + 今日概览 + 主操作 */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
            {data?.department?.name || "未分配部门"} ·{" "}
            {data?.employee?.name || "未关联员工"}
          </div>
          <h1 className="page-title mt-1">企业首页</h1>
          <p className="page-sub">
            今日 {todo} 项待办 · {overdue} 项超时 · {unread} 条未读通知
          </p>
        </div>
        <Link
          to="/workbench"
          className="inline-flex items-center gap-1.5 rounded-lg border bg-card px-3.5 py-2 text-sm font-medium shadow-xs transition-colors hover:bg-accent"
        >
          进入个人工作台
          <span aria-hidden>→</span>
        </Link>
      </div>

      {/* KPI：一屏内 5 个，只保留最该被看到的数字 */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Kpi
          label="授权客户"
          value={fmt(data?.customer_count || 0)}
          hint="当前数据范围内可见"
          icon={Users}
        />
        <Kpi
          label="授权订单"
          value={orders.data ? fmt(orders.data.count) : "—"}
          hint="含草稿与已确认"
          icon={ShoppingCart}
        />
        <Kpi
          label="我的待办"
          value={fmt(todo)}
          hint="已接收未完成"
          icon={ListChecks}
          tone="primary"
        />
        <Kpi
          label="超时任务"
          value={fmt(overdue)}
          hint={overdue > 0 ? "需优先处理" : "暂无超时"}
          icon={AlarmClock}
          tone={overdue > 0 ? "danger" : "default"}
        />
        <Kpi
          label="未读通知"
          value={fmt(unread)}
          hint="业务回传与提醒"
          icon={Bell}
        />
      </div>

      {/* 业务入口 */}
      <section className="space-y-3">
        <div className="flex items-baseline gap-2">
          <h2 className="text-base font-semibold">业务入口</h2>
          <span className="text-xs text-muted-foreground">
            {visible.length} 个模块可用
          </span>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {visible.map((m) => (
            <Link
              key={m.to}
              to={m.to}
              className="group flex items-start gap-3 rounded-xl border bg-card p-4 shadow-xs transition-all hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-sm"
            >
              <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <m.icon className="size-4" />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-medium">{m.title}</span>
                <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">
                  {m.desc}
                </span>
              </span>
            </Link>
          ))}
        </div>
        {visible.length === 0 && (
          <p className="card-surface p-6 text-center text-sm text-muted-foreground">
            当前账号未分配任何业务权限，请联系管理员配置角色。
          </p>
        )}
      </section>

      {/* 最近业务：数据表格，行高紧凑、状态用胶囊 */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold">最近业务</h2>
          <Link
            to="/business-query"
            className="text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
          >
            前往业务查询
          </Link>
        </div>
        {recent.error && <p role="alert">{errorText(recent.error)}</p>}
        <div className="card-surface overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="table-head">
              <tr>
                <th className="text-left">业务域</th>
                <th className="text-left">单号</th>
                <th className="text-left">标题</th>
                <th className="text-left">状态</th>
                <th className="text-left">业务日期</th>
                <th className="text-right">记录时间</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {(recent.data?.data ?? []).map((row) => (
                <tr
                  key={`${row.domain}-${row.id}`}
                  className="h-11 transition-colors hover:bg-muted/50"
                >
                  <td className="px-4 py-2.5">
                    <span className="pill pill-off">
                      {DOMAIN_LABEL[row.domain] ?? row.domain}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 font-medium whitespace-nowrap">
                    {row.code}
                  </td>
                  <td className="px-4 py-2.5">{row.title}</td>
                  <td className="px-4 py-2.5">
                    <span className={`pill ${toneOf(row.status)}`}>
                      {STATUS_LABEL[row.status] ?? row.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 whitespace-nowrap text-muted-foreground tabular-nums">
                    {row.business_date ?? "—"}
                  </td>
                  <td className="px-4 py-2.5 text-right whitespace-nowrap text-muted-foreground tabular-nums">
                    {formatTime(row.occurred_at)}
                  </td>
                </tr>
              ))}
              {!recent.isLoading && (recent.data?.data ?? []).length === 0 && (
                <tr>
                  <td
                    colSpan={6}
                    className="px-4 py-10 text-center text-sm text-muted-foreground"
                  >
                    当前授权范围内暂无业务记录。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
