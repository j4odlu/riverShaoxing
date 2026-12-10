import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"
import { DispatchService,WorkbenchService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  formatTime,
  selectClass,
  useEnterprise,
} from "@/lib/enterprise"
import { decimalText } from "@/lib/sales"

const states: Record<string, string> = {
  waiting: "待确认备货就绪",
  active: "待发货计时中",
  completed: "发货已完成",
  cancelled: "任务已取消",
}
const reminders: Record<string, string> = {
  pending: "提醒待处理",
  sent: "站内提醒已生成",
  failed: "提醒处理失败，等待重试",
}

export function DispatchTasks() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [warehouses, setWarehouses] = useState<Record<string, string>>({})
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState("")
  const allowed = can(context, "dispatch.read")
  const tasks = useQuery({
    queryKey: ["dispatch-tasks"],
    refetchInterval: 15000,
    queryFn: async () => (await DispatchService.tasks()).data,
    enabled: allowed,
  })
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有发货时效任务访问权限</p>
  return (
    <div className="space-y-5" data-testid="dispatch-tasks">
      <h1 className="text-2xl font-semibold">发货时效任务</h1>
      <p className="text-sm text-muted-foreground">
        本地测试规则：仓库确认备货就绪后，连续计算12个自然小时。正式起点、工作日历、缺货暂停、分批结束及升级策略待客户确认。站内提醒与实际发货、物流状态分别记录。
      </p>
      {tasks.error && <p role="alert">{errorText(tasks.error)}</p>}
      {message && <p role="status">{message}</p>}
      <p>共 {tasks.data?.count || 0} 项授权发货任务</p>
      {tasks.data?.data.map((task) => (
        <section
          className="rounded-lg border p-4 space-y-3 break-words"
          key={task.task_id}
        >
          <h2 className="font-semibold">
            {task.order_code} · {states[task.status] || "发货任务"}
          </h2>
          <p>备货就绪时间：{formatTime(task.ready_at)}</p>
          <p>12小时截止时间：{formatTime(task.due_at)}</p>
          <p>
            提醒状态：
            {task.reminder_state
              ? reminders[task.reminder_state] || "站内提醒处理中"
              : "尚无超时提醒"}
          </p>
          {task.lines.map((line) => (
            <p key={line.order_line_id}>
              {line.item_code} · {line.item_name} · 订单{" "}
              {decimalText(line.ordered)} · 已发 {decimalText(line.shipped)} ·
              剩余 {decimalText(line.remaining)} {line.unit_name}
            </p>
          ))}
          {task.status === "waiting" && can(context, "dispatch.ready") && (
            <form
              className="space-y-3"
              onSubmit={async (e) => {
                e.preventDefault()
                if (busy) return
                setBusy(task.task_id)
                setMessage("")
                try {
                  await DispatchService.ready({
                    body: {
                      order_id: task.order_id,
                      warehouse_id: warehouses[task.task_id],
                    },
                  })
                  await qc.invalidateQueries()
                  setMessage("备货就绪已确认，已开始12小时计时")
                } catch (error) {
                  setMessage(errorText(error))
                } finally {
                  setBusy("")
                }
              }}
            >
              <Field label={`备货仓库${task.order_code}`}>
                <select
                  className={selectClass}
                  required
                  value={warehouses[task.task_id] || ""}
                  onChange={(e) =>
                    setWarehouses({
                      ...warehouses,
                      [task.task_id]: e.target.value,
                    })
                  }
                >
                  <option value="">请选择实际备货仓库</option>
                  {tasks.data?.warehouses.map((warehouse) => (
                    <option key={warehouse.id} value={warehouse.id}>
                      {warehouse.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Button
                type="submit"
                disabled={Boolean(busy)}
                aria-label={`确认${task.order_code}备货就绪并开始12小时计时`}
              >
                确认备货就绪并开始12小时计时
              </Button>
            </form>
          )}
          {can(context, "orders.read") && (
            <Button
              variant="outline"
              onClick={() =>
                navigate({ to: "/orders", search: { id: task.order_id } })
              }
            >
              查看{task.order_code}订单
            </Button>
          )}
        </section>
      ))}
      {!tasks.isLoading && !tasks.error && !tasks.data?.data.length && (
        <p>暂无授权发货时效任务</p>
      )}
      <NotificationInbox />
    </div>
  )
}

const noticeKinds: Record<string, string> = {
  "matter.submit": "新事项已提交，等待部门接收",
  "matter.receive": "事项已接收处理",
  "matter.assign": "事项责任人员已调整",
  "matter.complete": "事项处理已完成，结果已回传",
  "service.submitted": "技术服务已提交",
  "service.supplement": "技术服务有新的补充说明",
  "feedback.submit": "客户问题反馈已提交",
  "feedback.assign": "反馈处理任务已分派",
  "feedback.resolve": "反馈处理结果已提交",
  "feedback.close": "反馈已关闭",
  "feedback.return": "反馈已退回继续处理",
  "lab.submit": "实验申请已提交",
  "lab.assign": "实验任务已分派",
  "lab.return": "实验申请已退回补充",
  "lab.report.published": "实验报告已确认发布",
  shipment_confirmed: "实际发货已确认",
  shipment_reversed: "发货已冲销",
  logistics_updated: "物流信息已更新",
  logistics_created: "物流运单已登记",
  dispatch_overdue: "发货任务已超时",
}

export function NotificationInbox() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState("")
  const [noticeState,setNoticeState]=useState("")
  const [noticeOffset,setNoticeOffset]=useState(0)
  const notices = useQuery({
    queryKey: ["business-notices",noticeState,noticeOffset],
    refetchInterval: 10000,
    queryFn: async () => (await WorkbenchService.notifications({query:{unread:noticeState?noticeState==="unread":undefined,offset:noticeOffset,limit:10}})).data,
    enabled: Boolean(context),
  })
  return (
    <section className="space-y-3" data-testid="notification-inbox">
      <h2 className="font-semibold">业务通知</h2>
      <p className="text-sm text-muted-foreground">
        仅显示当前授权范围内的站内业务通知。
      </p>
      {notices.data&&<p data-testid="notification-totals">共{notices.data.count}条授权通知 · 未读{notices.data.unread_count}条</p>}
      <Field label="通知状态"><select className={selectClass} value={noticeState} onChange={e=>{setNoticeState(e.target.value);setNoticeOffset(0)}}><option value="">全部通知</option><option value="unread">只看未读</option><option value="read">只看已读</option></select></Field>
      {(notices.error || error) && (
        <p role="alert">{error || errorText(notices.error)}</p>
      )}
      {!notices.isLoading && !notices.error && !notices.data?.data.length && (
        <p>暂无业务通知</p>
      )}
      {notices.data?.data.map((notice) => (
        <article
          className="rounded-lg border p-3 space-y-2 break-words"
          key={notice.id}
        >
          <p>
            {notice.source_code || notice.order_code} ·{" "}
            {noticeKinds[notice.kind] ||
              noticeKinds[notice.kind.split(":")[0]] ||
              (notice.source_type === "service_record"
                ? "技术服务情况更新"
                : "业务状态更新")}
          </p>
          <p className="text-sm text-muted-foreground">
            {formatTime(notice.created_at)} · {notice.is_read ? "已读" : "未读"}
          </p>
          <Button
            variant="outline"
            disabled={Boolean(busy)}
            aria-label={`查看通知${notice.source_code || notice.order_code}`}
            onClick={async () => {
              setBusy(notice.id)
              setError("")
              try {
                if (!notice.is_read)
                  await DispatchService.readNotice({
                    path: { notice_id: notice.id },
                  })
                await Promise.all([qc.invalidateQueries({ queryKey: ["business-notices"] }),qc.invalidateQueries({queryKey:["workbench-summary"]})])
                if (notice.source_type === "matter")
                  navigate({ to: "/matters", search: { id: notice.source_id } })
                else if (notice.source_type === "service_record")
                  navigate({
                    to: "/services",
                    search: { id: notice.source_id },
                  })
                else if (notice.source_type === "lab_request")
                  navigate({
                    to: "/laboratory",
                    search: { id: notice.source_id },
                  })
                else if (notice.source_type === "lab_report")
                  navigate({
                    to: "/laboratory",
                    search: { report_id: notice.source_id },
                  })
                else if (notice.source_type === "feedback")
                  navigate({
                    to: "/feedback",
                    search: { id: notice.source_id },
                  })
                else if (notice.source_type === "shipment")
                  navigate({
                    to: "/shipments",
                    search: { id: notice.source_id },
                  })
                else if (can(context, "orders.read"))
                  navigate({
                    to: "/orders",
                    search: { id: notice.order_id || undefined },
                  })
                else navigate({ to: "/dispatch-tasks" })
              } catch (error) {
                setError(errorText(error))
              } finally {
                setBusy("")
              }
            }}
          >
            查看业务并标为已读
          </Button>
        </article>
      ))}
      <div className="flex flex-wrap gap-3"><Button variant="outline" disabled={!noticeOffset} onClick={()=>setNoticeOffset(noticeOffset-10)}>上一页通知</Button><Button variant="outline" disabled={noticeOffset+10>=(notices.data?.count||0)} onClick={()=>setNoticeOffset(noticeOffset+10)}>下一页通知</Button></div>
    </section>
  )
}
