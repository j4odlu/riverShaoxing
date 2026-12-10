import { Link } from "@tanstack/react-router"
import { can, formatTime, useEnterprise } from "@/lib/enterprise"
import { NotificationInbox } from "./DispatchTasks"
import { RelatedFeedback } from "./Feedback"
import { RelatedLaboratory } from "./Laboratory"
import { MatterWorkbench } from "./Matters"
import { OrderWorkbench } from "./Orders"

export function Workbench({ home = false }: { home?: boolean }) {
  const { data, isLoading, error } = useEnterprise()
  if (isLoading) return <p>正在加载工作台…</p>
  if (error) return <p role="alert">工作台加载失败，请刷新重试</p>
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">
        {home ? "企业首页" : "个人工作台"}
      </h1>
      <p>欢迎使用企业经营管理系统</p>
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
      {can(data, "customers.read") && (
        <>
          <Link className="underline" to="/customers">
            进入客户管理
          </Link>
          <h2 className="text-lg font-semibold">最近新增的授权客户</h2>
          {data?.recent_customers.length ? (
            <ul className="space-y-3">
              {data.recent_customers.map((c) => (
                <li key={c.id}>
                  <Link
                    className="underline"
                    to="/customers"
                    search={{ id: c.id }}
                  >
                    {c.code} · {c.name}
                  </Link>
                  <span className="ml-3 text-sm text-muted-foreground">
                    {formatTime(c.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>暂无授权客户</p>
          )}
        </>
      )}
      <NotificationInbox />
      <MatterWorkbench />
      <OrderWorkbench />
      {can(data, "lab.read") && (
        <>
          <Link
            className="underline block"
            to="/laboratory"
            search={{ mine: true }}
          >
            实验申请、任务及报告
          </Link>
          <RelatedLaboratory />
        </>
      )}
      {can(data, "feedback.read") && (
        <>
          <Link
            className="underline block"
            to="/feedback"
            search={{ mine: true }}
          >
            反馈与总经办待办处理
          </Link>
          <RelatedFeedback />
        </>
      )}
      {can(data, "services.read") && (
        <Link className="underline block" to="/services">
          技术服务与客户回传
        </Link>
      )}
      {(can(data, "finance.read") || can(data, "expenses.read")) && (
        <Link className="underline block" to="/finance">
          业务财务、收付款及独立费用
        </Link>
      )}
      {can(data, "dispatch.read") && (
        <Link className="underline block" to="/dispatch-tasks">
          待发货与12小时提醒
        </Link>
      )}
      {can(data, "shipments.read") && (
        <Link className="underline block" to="/shipments">
          发货单与履约
        </Link>
      )}
      {can(data, "production.read") && (
        <Link className="underline block" to="/production">
          生产工单与领退料
        </Link>
      )}
      {can(data, "inventory.read") && (
        <Link className="underline block" to="/inventory">
          仓库与库存业务
        </Link>
      )}
      {can(data, "tasks.read") && (
        <div className="flex flex-wrap gap-4">
          <Link className="underline" to="/production-tasks">
            生产部门任务
          </Link>
          <Link className="underline" to="/warehouse-tasks">
            仓库履约任务
          </Link>
        </div>
      )}
      {can(data, "organization.manage") && (
        <Link className="block underline" to="/system">
          管理组织与权限
        </Link>
      )}
    </div>
  )
}
