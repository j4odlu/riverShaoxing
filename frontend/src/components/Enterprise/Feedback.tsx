import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  type FeedbackCreate,
  FeedbackService,
  type FeedbackView,
} from "@/client"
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
import { BusinessFiles } from "./BusinessFiles"
import { RelatedLaboratory } from "./Laboratory"

const categories: Record<string, string> = {
  quality: "产品质量问题",
  usage: "产品使用问题",
  need: "客户其他需求",
  improvement: "产品改进建议",
  other: "其他协调事项",
}
const states: Record<string, string> = {
  draft: "草稿",
  submitted: "待总经办接收",
  received: "总经办已接收",
  assigned: "已分派",
  processing: "处理中",
  resolved: "已提交处理结果",
  closed: "已关闭",
  cancelled: "已取消",
}
const actions: Record<string, string> = {
  submit: "提交反馈",
  cancel: "取消反馈草稿",
  receive: "总经办接收",
  assign: "分派责任人员",
  start: "开始处理",
  progress: "登记处理进展",
  resolve: "提交处理结果",
  close: "确认关闭反馈",
  return: "退回继续处理",
}
type Action =
  | "submit"
  | "cancel"
  | "receive"
  | "assign"
  | "start"
  | "progress"
  | "resolve"
  | "close"
  | "return"

export function RelatedFeedback({
  customerId,
  serviceId,
  orderId,
}: {
  customerId?: string
  serviceId?: string
  orderId?: string
}) {
  const { data: context } = useEnterprise()
  const nav = useNavigate()
  const [offset, setOffset] = useState(0)
  const records = useQuery({
    queryKey: ["related-feedback", customerId, serviceId, orderId, offset],
    queryFn: async () =>
      (
        await FeedbackService.records({
          query: {
            customer_id: customerId,
            service_id: serviceId,
            order_id: orderId,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "feedback.read"),
  })
  if (!can(context, "feedback.read")) return null
  return (
    <section className="space-y-3" data-testid="related-feedback">
      <h2 className="font-semibold">问题与需求反馈</h2>
      {records.error && <p role="alert">{errorText(records.error)}</p>}
      {records.data?.data.map((record) => (
        <Button
          key={record.id}
          variant="outline"
          className="w-full h-auto whitespace-normal text-left justify-start break-words"
          onClick={() => nav({ to: "/feedback", search: { id: record.id } })}
        >
          {record.code} · {record.title} · {states[record.status]}
        </Button>
      ))}
      <p>共 {records.data?.count || 0} 条授权反馈</p>
      <Pager
        offset={offset}
        count={records.data?.count || 0}
        onChange={setOffset}
      />
    </section>
  )
}

export function Feedback() {
  const route = useSearch({ from: "/_layout/feedback" })
  const nav = useNavigate()
  const qc = useQueryClient()
  const { data: context } = useEnterprise()
  const [search, setSearch] = useState("")
  const [category, setCategory] = useState("")
  const [status, setStatus] = useState("")
  const [customer, setCustomer] = useState(route.customer_id || "")
  const [item, setItem] = useState("")
  const [mine, setMine] = useState(Boolean(route.mine))
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const options = useQuery({
    queryKey: ["feedback-list-options"],
    queryFn: async () => (await FeedbackService.options()).data,
    enabled: can(context, "feedback.read"),
  })
  const records = useQuery({
    queryKey: [
      "feedback-list",
      search,
      category,
      status,
      customer,
      item,
      mine,
      offset,
      route.service_id,
      route.order_id,
    ],
    queryFn: async () =>
      (
        await FeedbackService.records({
          query: {
            search,
            category: category || undefined,
            status: status || undefined,
            customer_id: customer || undefined,
            item_id: item || undefined,
            service_id: route.service_id,
            order_id: route.order_id,
            mine,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "feedback.read") && !route.id && !route.new,
  })
  const detail = useQuery({
    queryKey: ["feedback-detail", route.id],
    queryFn: async () =>
      (await FeedbackService.detail({ path: { object_id: route.id! } })).data,
    enabled: can(context, "feedback.read") && Boolean(route.id),
  })
  const go = (id?: string, create?: boolean) => {
    setEditing(false)
    nav({
      to: "/feedback",
      search: {
        id,
        new: create,
        customer_id: customer || undefined,
        service_id: route.service_id,
        order_id: route.order_id,
      },
    })
  }
  const refresh = async () => {
    await qc.invalidateQueries()
  }
  if (!context) return <p>正在加载…</p>
  if (!can(context, "feedback.read"))
    return <p role="alert">没有问题反馈访问权限</p>
  if (route.new || (editing && detail.data))
    return (
      <FeedbackForm
        existing={editing ? detail.data : undefined}
        customerId={customer}
        serviceId={route.service_id}
        orderId={route.order_id}
        onCancel={() => (editing ? setEditing(false) : go())}
        onSaved={async (record) => {
          qc.setQueryData(["feedback-detail", record.id], record)
          go(record.id)
          await refresh()
        }}
      />
    )
  if (route.id)
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => go()}>
          返回反馈列表
        </Button>
        <h1 className="text-2xl font-semibold">问题与需求反馈详情</h1>
        {detail.error && <p role="alert">{errorText(detail.error)}</p>}
        {detail.data && (
          <>
            <FeedbackDetail
              key={detail.data.id}
              record={detail.data}
              onEdit={() => setEditing(true)}
              onChanged={refresh}
            />
            <RelatedLaboratory feedbackId={detail.data.id} />
            {detail.data.submitted_at && can(context, "lab.create") && (
              <Button
                variant="outline"
                onClick={() =>
                  nav({
                    to: "/laboratory",
                    search: {
                      new: true,
                      customer_id: detail.data!.customer_id,
                      feedback_id: detail.data!.id,
                      service_id: detail.data!.service_id || undefined,
                    },
                  })
                }
              >
                从反馈发起实验申请
              </Button>
            )}
          </>
        )}
      </div>
    )
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">产品问题与客户需求反馈</h1>
      <p className="text-sm text-muted-foreground">
        分类为本地测试配置；问题反馈不等同于正式质量事故或质量责任认定。
      </p>
      {can(context, "feedback.create") && (
        <Button onClick={() => go(undefined, true)}>新建问题反馈</Button>
      )}
      <TextField
        label="搜索反馈编号标题或内容"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      <div className="grid sm:grid-cols-3 gap-3">
        <Field label="反馈分类筛选">
          <select
            className={selectClass}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部分类</option>
            {Object.entries(categories).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="反馈状态筛选">
          <select
            className={selectClass}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(states).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="反馈客户筛选">
          <select
            className={selectClass}
            value={customer}
            onChange={(e) => {
              setCustomer(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部授权客户</option>
            {options.data?.customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} · {c.name}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Field label="反馈产品筛选">
        <select
          className={selectClass}
          value={item}
          onChange={(e) => {
            setItem(e.target.value)
            setOffset(0)
          }}
        >
          <option value="">全部涉及产品</option>
          {options.data?.products.map((p) => (
            <option key={p.id} value={p.id}>
              {p.code} · {p.name}
            </option>
          ))}
        </select>
      </Field>
      <label className="flex gap-2 items-center">
        <input
          type="checkbox"
          checked={mine}
          onChange={(e) => {
            setMine(e.target.checked)
            setOffset(0)
          }}
        />
        仅我的部门接收或分派给我的任务
      </label>
      {(records.error || options.error) && (
        <p role="alert">{errorText(records.error || options.error)}</p>
      )}
      <p>共 {records.data?.count || 0} 条授权反馈</p>
      {records.data?.data.map((record) => (
        <button
          className="w-full rounded-lg border p-4 text-left space-y-2 break-words"
          type="button"
          key={record.id}
          onClick={() => go(record.id)}
        >
          <p className="font-semibold">
            {record.code} · {record.title}
          </p>
          <p>
            {states[record.status]} · {categories[record.category]} ·{" "}
            {record.urgency === "urgent" ? "紧急" : "普通"}
          </p>
          <p>
            {record.customer_name} · {record.department_name || "尚未分派"} ·{" "}
            {record.assignee_name || "尚未指定人员"}
          </p>
        </button>
      ))}
      <Pager
        offset={offset}
        count={records.data?.count || 0}
        onChange={setOffset}
      />
    </div>
  )
}

function Pager({
  offset,
  count,
  onChange,
}: {
  offset: number
  count: number
  onChange: (offset: number) => void
}) {
  return (
    <div className="flex gap-3">
      <Button
        variant="outline"
        disabled={!offset}
        onClick={() => onChange(offset - 10)}
      >
        上一页
      </Button>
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
function LongField({
  label,
  value,
  onChange,
  maxLength = 8000,
  required = false,
  disabled = false,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  maxLength?: number
  required?: boolean
  disabled?: boolean
}) {
  return (
    <Field label={label}>
      <textarea
        className={`${selectClass} min-h-24`}
        required={required}
        disabled={disabled}
        maxLength={maxLength}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </Field>
  )
}

function FeedbackForm({
  existing,
  customerId,
  serviceId,
  orderId,
  onSaved,
  onCancel,
}: {
  existing?: FeedbackView
  customerId: string
  serviceId?: string
  orderId?: string
  onSaved: (record: FeedbackView) => Promise<void>
  onCancel: () => void
}) {
  const { data: context } = useEnterprise()
  const [data, setData] = useState<FeedbackCreate>({
    code: existing?.code || "",
    request_id: crypto.randomUUID(),
    customer_id: existing?.customer_id || customerId,
    category: (existing?.category as FeedbackCreate["category"]) || "quality",
    title: existing?.title || "",
    description: existing?.description || "",
    urgency: (existing?.urgency as FeedbackCreate["urgency"]) || "normal",
    product_ids: existing?.products.map((p) => String(p.id)) || [],
    order_id: existing?.order_id || orderId || null,
    service_id: existing?.service_id || serviceId || null,
  })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const options = useQuery({
    queryKey: ["feedback-form-options", data.customer_id, Boolean(existing)],
    queryFn: async () =>
      (
        await FeedbackService.options({
          query: {
            customer_id: data.customer_id || undefined,
            for_create: !existing,
          },
        })
      ).data,
  })
  if (!can(context, existing ? "feedback.update" : "feedback.create"))
    return <p role="alert">没有反馈填写权限</p>
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        setError("")
        try {
          const { request_id, ...input } = data
          const response = existing
            ? await FeedbackService.updateFeedback({
                path: { object_id: existing.id },
                body: { ...input, version: existing.version },
              })
            : await FeedbackService.createFeedback({
                body: { ...input, request_id },
              })
          await onSaved(response.data)
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {existing ? "编辑反馈草稿" : "新建问题与需求反馈"}
      </h1>
      <p>可独立提交，也可关联同客户的服务记录及订单。提交后原始描述只读。</p>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="反馈编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <Field label="反馈客户">
        <select
          className={selectClass}
          required
          value={data.customer_id}
          onChange={(e) =>
            setData({
              ...data,
              customer_id: e.target.value,
              service_id: null,
              order_id: null,
            })
          }
        >
          <option value="">请选择授权客户</option>
          {options.data?.customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.code} · {c.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="反馈类型">
        <select
          className={selectClass}
          value={data.category}
          onChange={(e) =>
            setData({
              ...data,
              category: e.target.value as FeedbackCreate["category"],
            })
          }
        >
          {Object.entries(categories).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="反馈标题"
        required
        maxLength={200}
        value={data.title}
        onChange={(title) => setData({ ...data, title })}
      />
      <LongField
        label="反馈详细描述"
        required
        value={data.description}
        onChange={(description) => setData({ ...data, description })}
      />
      <Field label="紧急程度">
        <select
          className={selectClass}
          value={data.urgency}
          onChange={(e) =>
            setData({
              ...data,
              urgency: e.target.value as FeedbackCreate["urgency"],
            })
          }
        >
          <option value="normal">普通</option>
          <option value="urgent">紧急</option>
        </select>
      </Field>
      <Field label="可选关联服务记录">
        <select
          className={selectClass}
          value={data.service_id || ""}
          onChange={(e) =>
            setData({ ...data, service_id: e.target.value || null })
          }
        >
          <option value="">不关联服务记录</option>
          {options.data?.services.map((s) => (
            <option key={s.id} value={s.id}>
              {s.code}
            </option>
          ))}
        </select>
      </Field>
      <Field label="可选关联反馈订单">
        <select
          className={selectClass}
          value={data.order_id || ""}
          onChange={(e) =>
            setData({ ...data, order_id: e.target.value || null })
          }
        >
          <option value="">不关联订单</option>
          {options.data?.orders.map((o) => (
            <option key={o.id} value={o.id}>
              {o.code}
            </option>
          ))}
        </select>
      </Field>
      <fieldset className="rounded-lg border p-3 space-y-2">
        <legend>涉及产品（可多选）</legend>
        {options.data?.products.map((p) => (
          <label className="flex items-start gap-2 text-sm" key={p.id}>
            <input
              type="checkbox"
              aria-label={`反馈产品${p.code}`}
              checked={(data.product_ids || []).includes(p.id)}
              onChange={(e) =>
                setData({
                  ...data,
                  product_ids: e.target.checked
                    ? [...(data.product_ids || []), p.id]
                    : (data.product_ids || []).filter((id) => id !== p.id),
                })
              }
            />
            {p.code} · {p.name}
          </label>
        ))}
      </fieldset>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存反馈草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑反馈
        </Button>
      </div>
    </form>
  )
}

function FeedbackDetail({
  record,
  onEdit,
  onChanged,
}: {
  record: FeedbackView
  onEdit: () => void
  onChanged: () => Promise<void>
}) {
  const qc = useQueryClient()
  const { data: context } = useEnterprise()
  const [reason, setReason] = useState("")
  const [content, setContent] = useState("")
  const [department, setDepartment] = useState(record.department_id || "")
  const [person, setPerson] = useState(record.assignee_id || "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const options = useQuery({
    queryKey: ["feedback-action-options"],
    queryFn: async () => (await FeedbackService.options()).data,
    enabled: can(context, "feedback.assign"),
  })
  const audit = useQuery({
    queryKey: ["feedback-audit", record.id],
    queryFn: async () =>
      (await FeedbackService.audit({ path: { object_id: record.id } })).data,
  })
  const workable =
    can(context, "feedback.work") &&
    (context?.is_admin || record.assignee_id === context?.employee?.id)
  const act = async (action: Action) => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      const response = await FeedbackService.action({
        path: { object_id: record.id, action },
        body: {
          version: record.version,
          reason,
          content,
          department_id: action === "assign" ? department || null : undefined,
          assignee_id: action === "assign" ? person || null : undefined,
        },
      })
      qc.setQueryData(["feedback-detail", record.id], response.data)
      setReason("")
      if (action === "progress" || action === "resolve") setContent("")
      await onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-4 break-words">
      <p data-testid="feedback-status" className="font-semibold">
        {record.code} · {states[record.status]}
      </p>
      <h2 className="text-xl font-semibold">{record.title}</h2>
      <p>
        客户：{record.customer_code} · {record.customer_name}
      </p>
      <p>
        类型：{categories[record.category]} ·{" "}
        {record.urgency === "urgent" ? "紧急" : "普通"}
      </p>
      <p>
        提交人员：{record.creator_name} · 创建：{formatTime(record.created_at)}
      </p>
      <p>
        提交：{formatTime(record.submitted_at)} · 最近修改：
        {formatTime(record.updated_at)}
      </p>
      <section
        className="rounded-lg border p-4 space-y-3"
        data-testid="feedback-original"
      >
        <h3 className="font-semibold">原始反馈</h3>
        <p className="whitespace-pre-wrap">{record.description}</p>
        <p>
          服务关联：{record.service_id ? "已关联服务记录" : "未关联服务"} ·
          订单关联：{record.order_id ? "已关联订单" : "未关联订单"}
        </p>
        {record.products.map((p) => (
          <p key={String(p.id)}>
            {String(p.code)} · {String(p.name)} ·{" "}
            {String(p.specification || "")}
          </p>
        ))}
      </section>
      <section className="rounded-lg border p-4 space-y-2">
        <h3 className="font-semibold">责任分派与任务</h3>
        <p>责任部门：{record.department_name || "尚未分派"}</p>
        <p>处理人员：{record.assignee_name || "尚未指定"}</p>
        <p
          data-testid="feedback-task"
          data-task-id={record.task_id || undefined}
        >
          关联处理任务：{record.task_id ? "已建立" : "未提交，无处理任务"} ·{" "}
          {(
            {
              pending: "待接收",
              received: "已接收",
              processing: "处理中",
              resolved: "待复核",
              completed: "已完成",
              cancelled: "已取消",
            } as Record<string, string>
          )[record.task_status] || "未创建"}
        </p>
        <p>
          处理结果：
          <span className="whitespace-pre-wrap">
            {record.result || "尚未提交结果"}
          </span>
        </p>
      </section>
      {error && <p role="alert">{error}</p>}
      {record.status === "draft" && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-3">
            {can(context, "feedback.update") && (
              <Button variant="outline" onClick={onEdit}>
                编辑反馈草稿
              </Button>
            )}
            {can(context, "feedback.submit") && (
              <Button disabled={busy} onClick={() => act("submit")}>
                提交反馈
              </Button>
            )}
          </div>
          {can(context, "feedback.update") && (
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault()
                act("cancel")
              }}
            >
              <TextField
                label="反馈取消原因"
                required
                maxLength={1000}
                value={reason}
                onChange={setReason}
              />
              <Button type="submit" variant="outline" disabled={busy}>
                取消反馈草稿
              </Button>
            </form>
          )}
        </div>
      )}
      {record.status === "submitted" && can(context, "feedback.receive") && (
        <Button disabled={busy} onClick={() => act("receive")}>
          总经办接收
        </Button>
      )}
      {["received", "assigned", "processing"].includes(record.status) &&
        can(context, "feedback.assign") && (
          <form
            className="rounded-lg border p-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault()
              act("assign")
            }}
          >
            <h3 className="font-semibold">责任分派</h3>
            {options.error && <p role="alert">{errorText(options.error)}</p>}
            <Field label="反馈责任部门">
              <select
                required
                className={selectClass}
                value={department}
                onChange={(e) => {
                  setDepartment(e.target.value)
                  setPerson("")
                }}
              >
                <option value="">请选择部门</option>
                {options.data?.departments.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="反馈处理人员">
              <select
                required
                className={selectClass}
                value={person}
                onChange={(e) => setPerson(e.target.value)}
              >
                <option value="">请选择部门内人员</option>
                {options.data?.people
                  .filter((p) => p.department_id === department)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </Field>
            <TextField
              label="反馈分派说明或改派原因"
              required={Boolean(record.assignee_id)}
              maxLength={1000}
              value={reason}
              onChange={setReason}
            />
            <Button type="submit" disabled={busy}>
              分派责任人员
            </Button>
          </form>
        )}
      {workable && ["assigned", "processing"].includes(record.status) && (
        <section className="rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">任务处理</h3>
          {record.status === "assigned" && (
            <Button disabled={busy} onClick={() => act("start")}>
              开始处理
            </Button>
          )}
          <LongField
            label="反馈处理进展或结果"
            disabled={busy}
            required
            value={content}
            onChange={setContent}
          />
          <div className="flex flex-wrap gap-3">
            <Button
              variant="outline"
              disabled={busy || !content.trim()}
              onClick={() => act("progress")}
            >
              登记处理进展
            </Button>
            <Button
              disabled={busy || !content.trim()}
              onClick={() => act("resolve")}
            >
              提交处理结果
            </Button>
          </div>
        </section>
      )}
      {record.status === "resolved" && can(context, "feedback.close") && (
        <section className="rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">总经办复核</h3>
          <TextField
            label="反馈关闭或退回原因"
            maxLength={1000}
            value={reason}
            onChange={setReason}
          />
          <div className="flex flex-wrap gap-3">
            <Button disabled={busy} onClick={() => act("close")}>
              确认关闭反馈
            </Button>
            <Button
              variant="outline"
              disabled={busy || !reason.trim()}
              onClick={() => act("return")}
            >
              退回继续处理
            </Button>
          </div>
        </section>
      )}
      <BusinessFiles
        kind="feedback"
        objectId={record.id}
        writable={
          (record.status === "draft" && can(context, "feedback.update")) ||
          (workable && ["assigned", "processing"].includes(record.status))
        }
      />
      <section className="space-y-3" data-testid="feedback-history">
        <h2 className="font-semibold">处理流转历史</h2>
        {record.history.map((h) => (
          <article className="rounded-lg border p-3 space-y-2" key={h.id}>
            <p>
              {formatTime(h.created_at)} ·{" "}
              {actions[h.action || ""] || "业务操作"}
            </p>
            <p>
              {states[h.from_status || ""]} → {states[h.to_status || ""]}
            </p>
            <p>操作人员：{h.actor_name}</p>
            {h.department_name && (
              <p>
                当时责任部门：{h.department_name} · 处理人：
                {h.assignee_name || "尚未指定"}
              </p>
            )}
            {h.reason && (
              <p className="whitespace-pre-wrap">原因：{h.reason}</p>
            )}
            {h.content && (
              <p className="whitespace-pre-wrap">内容：{h.content}</p>
            )}
          </article>
        ))}
      </section>
      <section className="space-y-3">
        <h2 className="font-semibold">反馈操作审计</h2>
        {audit.error && <p role="alert">{errorText(audit.error)}</p>}
        {audit.data?.map((entry) => (
          <article className="rounded-lg border p-3 text-sm" key={entry.id}>
            <p>
              {formatTime(entry.occurred_at)} ·{" "}
              {entry.result === "success" ? "操作成功" : "操作失败"}
            </p>
            {Object.entries(entry.changes)
              .filter(([field]) =>
                [
                  "status",
                  "title",
                  "description",
                  "category",
                  "urgency",
                  "filename",
                  "size",
                ].includes(field),
              )
              .map(([field, raw]) => {
                const names: Record<string, string> = {
                  status: "状态",
                  title: "标题",
                  description: "描述",
                  category: "分类",
                  urgency: "紧急程度",
                  filename: "附件名称",
                  size: "附件字节数",
                }
                const change = raw as { before: unknown; after: unknown }
                const show = (v: unknown) =>
                  v === null || v === undefined
                    ? "无"
                    : states[String(v)] || categories[String(v)] || String(v)
                return (
                  <p className="whitespace-pre-wrap" key={field}>
                    {names[field]}：{show(change.before)} → {show(change.after)}
                  </p>
                )
              })}
          </article>
        ))}
      </section>
    </div>
  )
}
