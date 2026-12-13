import { useQuery } from "@tanstack/react-query"

import { FinanceService, SalesService, WorkbenchService } from "@/client"
import { can, errorText, formatTime, useEnterprise } from "@/lib/enterprise"

function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string
  value: string
  hint?: string
  tone?: "primary" | "warn" | "danger"
}) {
  const toneClass =
    tone === "primary"
      ? "border-primary/30 bg-primary/10"
      : tone === "danger"
        ? "border-destructive/30 bg-destructive/10"
        : tone === "warn"
          ? "border bg-muted/60"
          : "bg-card"
  return (
    <div className={`rounded-xl border bg-card p-4 shadow-sm ${toneClass}`}>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
      {hint ? (
        <div className="mt-1 text-xs text-muted-foreground">{hint}</div>
      ) : null}
    </div>
  )
}

function money(value?: string) {
  if (value === undefined || value === null) return "—"
  const n = Number(value)
  if (Number.isNaN(n)) return value
  return `¥${n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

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
}

export function Reports() {
  const { data: context } = useEnterprise()
  const canFinance =
    can(context, "finance.read") || can(context, "expenses.read")

  const summary = useQuery({
    queryKey: ["reports-workbench-summary"],
    queryFn: async () => (await WorkbenchService.summary()).data,
  })

  const orders = useQuery({
    queryKey: ["reports-orders-count"],
    queryFn: async () =>
      (await SalesService.orders({ query: { limit: 1, offset: 0 } })).data,
  })

  const finance = useQuery({
    queryKey: ["reports-finance-summary"],
    enabled: !!canFinance,
    queryFn: async () => (await FinanceService.summary()).data,
  })

  const recent = summary.data?.recent ?? []

  return (
    <div className="space-y-4">
      <div className="rounded-xl border bg-card p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">经营看板</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              只读汇总视图：数字直接取自各业务原单与财务来源，不做二次加工；权限范围外的数据不参与统计。
            </p>
          </div>
          <span className="rounded-md border px-2 py-1 text-xs text-muted-foreground">
            数据来源：工作台 / 销售订单 / 业务财务
          </span>
        </div>
      </div>

      {summary.error && <p role="alert">{errorText(summary.error)}</p>}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label="授权订单"
          value={orders.data ? String(orders.data.count) : "—"}
          hint="当前数据范围内可见"
          tone="primary"
        />
        <Stat
          label="我的待办"
          value={summary.data ? String(summary.data.todo) : "—"}
          hint="已接收未完成的事项"
        />
        <Stat
          label="超时任务"
          value={summary.data ? String(summary.data.overdue) : "—"}
          hint="超过约定时限，需优先处理"
          tone={summary.data?.overdue ? "danger" : undefined}
        />
        <Stat
          label="未读通知"
          value={summary.data ? String(summary.data.unread) : "—"}
          hint="业务回传与提醒"
        />
      </div>

      <div className="rounded-xl border bg-card p-5 shadow-sm">
        <h3 className="text-sm font-semibold">业务财务汇总</h3>
        {!canFinance ? (
          <p className="mt-3 text-sm text-muted-foreground">
            当前账号无业务财务查看权限，本区块不显示数据（默认拒绝）。
          </p>
        ) : finance.error ? (
          <p role="alert" className="mt-3 text-sm">
            {errorText(finance.error)}
          </p>
        ) : (
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="订单业务金额" value={money(finance.data?.order_amount)} />
            <Stat label="已确认金额" value={money(finance.data?.confirmed_amount)} />
            <Stat
              label="已收款"
              value={money(finance.data?.received_amount)}
              tone="primary"
            />
            <Stat
              label="未收款"
              value={money(finance.data?.outstanding_amount)}
              tone={
                Number(finance.data?.outstanding_amount ?? 0) > 0
                  ? "warn"
                  : undefined
              }
            />
          </div>
        )}
        <p className="mt-3 text-xs text-muted-foreground">
          说明：业务金额来自订单与发货来源，收款为登记确认，不代表银行到账；费用另行独立录入，不与订单混算。
        </p>
      </div>

      <div className="rounded-xl border bg-card p-5 shadow-sm">
        <h3 className="text-sm font-semibold">最近业务</h3>
        <div className="mt-3 overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/60 text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 text-left font-medium whitespace-nowrap">
                  业务域
                </th>
                <th className="px-4 py-2.5 text-left font-medium">单号</th>
                <th className="px-4 py-2.5 text-left font-medium">标题</th>
                <th className="px-4 py-2.5 text-left font-medium">状态</th>
                <th className="px-4 py-2.5 text-left font-medium">业务日期</th>
                <th className="px-4 py-2.5 text-left font-medium">记录时间</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {recent.map((row) => (
                <tr key={`${row.domain}-${row.id}`} className="hover:bg-accent/40">
                  <td className="px-4 py-3 whitespace-nowrap">
                    <span className="rounded-md border px-2 py-0.5 text-xs">
                      {DOMAIN_LABEL[row.domain] ?? row.domain}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium whitespace-nowrap">
                    {row.code}
                  </td>
                  <td className="px-4 py-3">{row.title}</td>
                  <td className="px-4 py-3 text-muted-foreground">
                    {STATUS_LABEL[row.status] ?? row.status}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                    {row.business_date ?? "—"}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                    {formatTime(row.occurred_at)}
                  </td>
                </tr>
              ))}
              {!summary.isLoading && recent.length === 0 && (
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
        <p className="mt-3 text-xs text-muted-foreground">
          本页为只读视图，不提供导出与修改；需要明细请到「统一业务查询」按业务域与日期区间调取。
        </p>
      </div>
    </div>
  )
}
