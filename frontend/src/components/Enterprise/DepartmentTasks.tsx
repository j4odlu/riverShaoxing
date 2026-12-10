import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { SalesService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  formatTime,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"
import { decimalText, taskKind, taskStatus } from "@/lib/sales"

export function DepartmentTasks({
  kind, initialSearch,
}: {
  initialSearch?:string
  kind: "production" | "warehouse"
}) {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [search, setSearch] = useState(initialSearch||"")
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "tasks.read")
  const query = useQuery({
    queryKey: ["department-tasks", kind, search, offset],
    queryFn: async () =>
      (await SalesService.tasks({ query: { kind, search, offset, limit: 10 } }))
        .data,
    enabled: allowed,
  })
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有部门任务访问权限</p>
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">
        {kind === "production" ? "生产部门任务" : "仓库履约任务"}
      </h1>
      <p>
        只显示分配给本部门的任务。接收表示部门已知悉需求，不代表已经生产、备货或发货。
      </p>
      <TextField
        label="按订单编号搜索任务"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      {(query.error || error) && (
        <p role="alert">{error || errorText(query.error)}</p>
      )}
      <p>共 {query.data?.count || 0} 项授权任务</p>
      {query.data?.data.map((task) => (
        <section key={task.id} className="border rounded-lg p-4 space-y-3">
          <h2 className="font-semibold">
            {task.order_code} · {taskKind[task.kind]} ·{" "}
            {taskStatus[task.status]}
          </h2>
          <p>
            来源：销售订单 · 客户：{task.customer_name} · 责任部门：
            {task.department_name}
          </p>
          <p>
            创建：{formatTime(task.created_at)} · 计划交付：{task.delivery_date}
          </p>
          {task.lines.map((line) => (
            <p key={line.id}>
              {line.item_code} · {line.item_name} · {line.specification || "—"}{" "}
              · {decimalText(line.quantity)} {line.unit_name}
            </p>
          ))}
          {task.delivery_address && (
            <p className="break-words">
              收货：{task.recipient} · {task.recipient_phone} ·{" "}
              {task.delivery_address}
            </p>
          )}
          {task.status === "pending" && can(context, "tasks.receive") && (
            <Button
              disabled={busy}
              onClick={async () => {
                setBusy(true)
                setError("")
                try {
                  await SalesService.receive({ path: { task_id: task.id } })
                  await qc.invalidateQueries()
                } catch (err) {
                  setError(errorText(err))
                } finally {
                  setBusy(false)
                }
              }}
            >
              接收{task.order_code}
            </Button>
          )}
          {task.received_at && <p>接收时间：{formatTime(task.received_at)}</p>}
        </section>
      ))}
      {!query.isLoading && !query.data?.count && <p>暂无本部门任务</p>}
      <div className="flex gap-3">
        <Button
          variant="outline"
          disabled={!offset}
          onClick={() => setOffset(offset - 10)}
        >
          上一页
        </Button>
        <Button
          variant="outline"
          disabled={!query.data || offset + 10 >= query.data.count}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}
