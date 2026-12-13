import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  AlarmClock,
  Boxes,
  Building2,
  ChartColumn,
  ClipboardList,
  Factory,
  FlaskConical,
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
import { can, errorText, useEnterprise } from "@/lib/enterprise"
import { BusinessEntries } from "./UnifiedQueries"

type ModuleCard = {
  to: string
  title: string
  desc: string
  icon: typeof Users
  perm?: string
  anyPerm?: string[]
}

const MODULES: ModuleCard[] = [
  {
    to: "/customers",
    title: "客户档案",
    desc: "客户与销售/技术服务绑定",
    icon: Users,
    perm: "customers.read",
  },
  {
    to: "/catalog",
    title: "产品及物料",
    desc: "成品、原料与业务字典",
    icon: Package,
    perm: "catalog.read",
  },
  {
    to: "/orders",
    title: "销售订单",
    desc: "下单、确认与跨部门履约",
    icon: ShoppingCart,
    perm: "orders.read",
  },
  {
    to: "/production-tasks",
    title: "生产需求",
    desc: "部门接收生产任务",
    icon: Factory,
    perm: "tasks.read",
  },
  {
    to: "/production",
    title: "生产工单",
    desc: "领退料、完工与入库",
    icon: ClipboardList,
    perm: "production.read",
  },
  {
    to: "/inventory",
    title: "库存台账",
    desc: "出入库、调整与对账",
    icon: Boxes,
    perm: "inventory.read",
  },
  {
    to: "/shipments",
    title: "发货物流",
    desc: "分批发货与物流轨迹",
    icon: Truck,
    perm: "shipments.read",
  },
  {
    to: "/dispatch-tasks",
    title: "待发货及提醒",
    desc: "12 小时超时提醒",
    icon: AlarmClock,
    perm: "dispatch.read",
  },
  {
    to: "/finance",
    title: "业务财务",
    desc: "业务金额、收款与费用",
    icon: Wallet,
    anyPerm: ["finance.read", "expenses.read"],
  },
  {
    to: "/services",
    title: "技术服务",
    desc: "服务记录与销售回传",
    icon: Wrench,
    perm: "services.read",
  },
  {
    to: "/feedback",
    title: "反馈与总经办",
    desc: "问题反馈、分派与闭环",
    icon: MessageSquareWarning,
    perm: "feedback.read",
  },
  {
    to: "/laboratory",
    title: "实验室",
    desc: "实验执行与报告发布",
    icon: FlaskConical,
    perm: "lab.read",
  },
  {
    to: "/matters",
    title: "部门协作",
    desc: "宣传/人事/行政事项",
    icon: Building2,
    perm: "matters.read",
  },
  {
    to: "/reports",
    title: "数据报表",
    desc: "经营看板（只读汇总）",
    icon: ChartColumn,
  },
  {
    to: "/business-query",
    title: "业务查询",
    desc: "跨业务域按条件调取",
    icon: Search,
  },
  {
    to: "/system",
    title: "系统管理",
    desc: "组织、账号与权限",
    icon: Settings,
    perm: "organization.manage",
  },
]

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border p-4">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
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
          query: { tab: "recent", offset: 0, limit: 5 },
        })
      ).data,
    enabled: Boolean(data),
  })

  if (isLoading) return <p>正在加载企业首页…</p>
  if (error) return <p role="alert">企业首页加载失败，请刷新重试</p>

  const visible = MODULES.filter((m) =>
    m.anyPerm
      ? m.anyPerm.some((p) => can(data, p))
      : m.perm
        ? can(data, m.perm)
        : true,
  )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">企业首页</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {data?.employee?.name || "尚未关联员工档案"} ·{" "}
            {data?.department?.name || "—"} ·{" "}
            {data?.position?.name || "—"}
          </p>
        </div>
        <Link
          to="/workbench"
          className="rounded-md border px-3 py-1.5 text-sm hover:bg-accent"
        >
          进入个人工作台 →
        </Link>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Kpi
          label="授权客户"
          value={new Intl.NumberFormat("zh-CN").format(
            data?.customer_count || 0,
          )}
        />
        <Kpi
          label="授权订单"
          value={orders.data ? String(orders.data.count) : "—"}
        />
        <Kpi label="我的待办" value={String(summary.data?.todo ?? "—")} />
        <Kpi label="超时任务" value={String(summary.data?.overdue ?? "—")} />
        <Kpi label="未读通知" value={String(summary.data?.unread ?? "—")} />
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">业务入口</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {visible.map((m) => (
            <Link
              key={m.to}
              to={m.to}
              className="group flex items-start gap-3 rounded-lg border p-4 transition-colors hover:border-primary/40 hover:bg-accent/40"
            >
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground group-hover:bg-primary/10 group-hover:text-primary">
                <m.icon className="h-4 w-4" />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-medium">{m.title}</span>
                <span className="mt-0.5 block text-xs text-muted-foreground">
                  {m.desc}
                </span>
              </span>
            </Link>
          ))}
        </div>
        {visible.length === 0 && (
          <p className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
            当前账号未分配任何业务权限，请联系管理员配置角色。
          </p>
        )}
      </section>

      <section className="rounded-lg border border-primary/25 bg-primary/5 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-sm font-medium">演示原型 · 18 条需求全流程</div>
            <p className="mt-0.5 text-xs text-muted-foreground">
              客户→订单→生产→库存→发货→财务→技术服务→实验报告的交互演示；数据存本机浏览器，不代表正式业务数据。
            </p>
          </div>
          <a
            href="/demo/?as=root"
            className="shrink-0 rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
          >
            打开演示原型 →
          </a>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold">最近业务</h2>
          <Link to="/business-query" className="text-sm underline">
            前往业务查询
          </Link>
        </div>
        {recent.error && <p role="alert">{errorText(recent.error)}</p>}
        <BusinessEntries
          entries={recent.data?.data || []}
          empty="当前授权范围内暂无业务记录"
        />
      </section>
    </div>
  )
}
