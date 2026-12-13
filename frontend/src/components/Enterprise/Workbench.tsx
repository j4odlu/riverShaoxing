import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"
import { WorkbenchService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  selectClass,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"
import { NotificationInbox } from "./DispatchTasks"
import {
  BusinessEntries,
  BusinessPager,
  type BusinessTab,
} from "./UnifiedQueries"

export function Workbench({ home = false }: { home?: boolean }) {
  const { data, isLoading, error } = useEnterprise()
  const [tab, setTab] = useState<BusinessTab>("todo")
  const [domain, setDomain] = useState("")
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const summary = useQuery({
    queryKey: ["workbench-summary"],
    queryFn: async () => (await WorkbenchService.summary()).data,
    enabled: Boolean(data),
    refetchInterval: 15000,
  })
  const records = useQuery({
    queryKey: ["unified-workbench", tab, domain, search, offset],
    queryFn: async () =>
      (
        await WorkbenchService.business({
          query: {
            tab,
            domain: (domain || undefined) as "matters" | undefined,
            search,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: Boolean(data),
    refetchInterval: 15000,
  })
  const selectTab = (value: BusinessTab) => {
    setTab(value)
    setOffset(0)
  }
  if (isLoading) return <p>正在加载工作台…</p>
  if (error) return <p role="alert">工作台加载失败，请刷新重试</p>
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">
        {home ? "企业首页" : "个人工作台"}
      </h1>
      <p>欢迎使用企业经营管理系统</p>
      {home && (
        <section className="rounded-lg border border-primary/30 bg-primary/10 p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0">
              <h2 className="text-base font-semibold">
                演示原型 · 18 条客户需求全流程
              </h2>
              <p className="mt-1 text-sm leading-6 text-muted-foreground">
                按部门走完「客户档案 → 下单 → 生产 → 库存 → 发货物流 →
                业务财务 → 技术服务 → 实验报告」的交互演示，用于讲解流程与口径；
                演示数据保存在本机浏览器，不代表正式业务数据。
              </p>
            </div>
            <a
              href="/demo/?as=root"
              className="inline-flex shrink-0 items-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary/90"
            >
              打开演示原型 →
            </a>
          </div>
        </section>
      )}
      <section className="grid gap-4 rounded-lg border p-4 sm:grid-cols-3">
        <div>
          当前员工
          <p className="font-semibold">
            {data?.employee?.name || "尚未关联员工档案"}
          </p>
        </div>
        <div>
          所属部门<p>{data?.department?.name || "—"}</p>
        </div>
        <div>
          所属岗位<p>{data?.position?.name || "—"}</p>
        </div>
      </section>
      <p>
        授权客户数量：
        <strong data-testid="customer-count">
          {new Intl.NumberFormat("zh-CN").format(data?.customer_count || 0)}
        </strong>
      </p>
      {summary.error && <p role="alert">{errorText(summary.error)}</p>}
      <section
        className="grid grid-cols-2 sm:grid-cols-4 gap-3"
        data-testid="workbench-summary"
      >
        {(
          [
            ["todo", "我的待办", summary.data?.todo],
            ["done", "我的已办", summary.data?.done],
            ["overdue", "超时任务", summary.data?.overdue],
          ] as const
        ).map(([key, label, count]) => (
          <Button
            key={key}
            variant={tab === key ? "default" : "outline"}
            className="h-auto p-4 flex-col gap-2"
            onClick={() => selectTab(key)}
          >
            {label}
            <strong>
              {count === undefined
                ? "—"
                : new Intl.NumberFormat("zh-CN").format(count)}
            </strong>
          </Button>
        ))}
        <a
          href="#business-notifications"
          className="rounded-lg border p-4 text-center space-y-2"
        >
          <p>未读通知</p>
          <strong>
            {summary.data
              ? new Intl.NumberFormat("zh-CN").format(summary.data.unread)
              : "—"}
          </strong>
        </a>
      </section>
      <section className="space-y-4" data-testid="workbench-business">
        <div className="flex flex-wrap gap-3">
          <Button
            variant={tab === "recent" ? "default" : "outline"}
            onClick={() => selectTab("recent")}
          >
            最近业务
          </Button>
          <Link className="underline self-center" to="/business-query">
            统一业务查询
          </Link>
        </div>
        <p className="text-sm text-muted-foreground">
          已办按当前授权的已处理或已接收记录展示。部门接收订单需求不代表实际生产、发货或财务业务已完成。
        </p>
        <TextField
          label="搜索工作台编号或标题"
          value={search}
          onChange={(v) => {
            setSearch(v)
            setOffset(0)
          }}
        />
        <Field label="工作台业务类型">
          <select
            className={selectClass}
            value={domain}
            onChange={(e) => {
              setDomain(e.target.value)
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
        {records.error && <p role="alert">{errorText(records.error)}</p>}
        <p>共 {records.data?.count || 0} 条授权记录</p>
        <BusinessEntries
          entries={records.data?.data || []}
          empty={tab === "todo" ? "暂无授权待办" : "暂无授权业务记录"}
        />
        <BusinessPager
          offset={offset}
          count={records.data?.count || 0}
          onChange={setOffset}
        />
      </section>
      <div id="business-notifications">
        <NotificationInbox />
      </div>
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">常用功能</h2>
        <div className="flex flex-wrap gap-4">
          {can(data, "customers.read") && (
            <Link className="underline" to="/customers">
              进入客户管理
            </Link>
          )}
          {can(data, "catalog.read") && (
            <Link className="underline" to="/catalog">
              进入产品及物料
            </Link>
          )}
          {can(data, "orders.read") && (
            <Link className="underline" to="/orders">
              进入销售订单
            </Link>
          )}
          {can(data, "production.read") && (
            <Link className="underline" to="/production">
              进入生产工单与领退料
            </Link>
          )}
          {can(data, "inventory.read") && (
            <Link className="underline" to="/inventory">
              进入仓库与库存业务
            </Link>
          )}
          {can(data, "shipments.read") && (
            <Link className="underline" to="/shipments">
              进入发货与物流
            </Link>
          )}
          {can(data, "dispatch.read") && (
            <Link className="underline" to="/dispatch-tasks">
              进入待发货与12小时提醒
            </Link>
          )}
          {(can(data, "finance.read") || can(data, "expenses.read")) && (
            <Link className="underline" to="/finance">
              进入业务财务与费用
            </Link>
          )}
          {can(data, "services.read") && (
            <Link className="underline" to="/services">
              进入技术服务
            </Link>
          )}
          {can(data, "feedback.read") && (
            <Link className="underline" to="/feedback" search={{ mine: true }}>
              进入反馈与总经办处理
            </Link>
          )}
          {can(data, "lab.read") && (
            <Link
              className="underline"
              to="/laboratory"
              search={{ mine: true }}
            >
              进入实验申请与报告
            </Link>
          )}
          {can(data, "matters.read") && (
            <Link className="underline" to="/matters" search={{ mine: true }}>
              进入部门事项（暂定演示）
            </Link>
          )}
          {can(data, "people.read") && (
            <Link className="underline" to="/personnel">
              进入基础人员（暂定演示）
            </Link>
          )}
          {can(data, "organization.manage") && (
            <Link className="underline" to="/system">
              进入组织账号与权限
            </Link>
          )}
        </div>
      </section>
    </div>
  )
}
