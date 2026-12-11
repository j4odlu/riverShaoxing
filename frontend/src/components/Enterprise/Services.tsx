import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import { type ServiceCreate, ServicesService, type ServiceView } from "@/client"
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
import { RelatedFeedback } from "./Feedback"
import { RelatedLaboratory } from "./Laboratory"

const states: Record<string, string> = {
  draft: "草稿",
  submitted: "已提交",
  cancelled: "已取消",
}
const modes: Record<string, string> = {
  onsite: "现场服务",
  remote: "远程服务",
  other: "其他服务",
}
const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Shanghai" })

export function RelatedServices({
  customerId,
  orderId,
}: {
  customerId?: string
  orderId?: string
}) {
  const { data: context } = useEnterprise()
  const nav = useNavigate()
  const [offset, setOffset] = useState(0)
  const list = useQuery({
    queryKey: ["related-services", customerId, orderId, offset],
    queryFn: async () =>
      (
        await ServicesService.records({
          query: {
            customer_id: customerId,
            order_id: orderId,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "services.read"),
  })
  if (!can(context, "services.read")) return null
  return (
    <section className="space-y-3" data-testid="related-services">
      <h2 className="font-semibold">客户技术服务记录</h2>
      {list.error && <p role="alert">{errorText(list.error)}</p>}
      {list.data?.data.map((record) => (
        <Button
          key={record.id}
          variant="outline"
          className="h-auto w-full whitespace-normal justify-start text-left break-words"
          onClick={() => nav({ to: "/services", search: { id: record.id } })}
        >
          {record.code} · {record.service_date} · {states[record.status]}
        </Button>
      ))}
      {!list.isLoading && !list.error && !list.data?.count && (
        <p>暂无授权服务记录</p>
      )}
      <p>共 {list.data?.count || 0} 条授权服务记录</p>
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
          disabled={offset + 10 >= (list.data?.count || 0)}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </section>
  )
}

export function Services() {
  const { data: context } = useEnterprise()
  const route = useSearch({ from: "/_layout/services" })
  const nav = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [customer, setCustomer] = useState(route.customer_id || "")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const [reason, setReason] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const options = useQuery({
    queryKey: ["service-options", customer],
    queryFn: async () =>
      (
        await ServicesService.options({
          query: { customer_id: customer || undefined },
        })
      ).data,
    enabled: can(context, "services.read"),
  })
  const list = useQuery({
    queryKey: ["service-records", search, customer, route.order_id, offset],
    queryFn: async () =>
      (
        await ServicesService.records({
          query: {
            search,
            customer_id: customer || undefined,
            order_id: route.order_id,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "services.read") && !route.id,
  })
  const detail = useQuery({
    queryKey: ["service-detail", route.id],
    queryFn: async () =>
      (await ServicesService.recordDetail({ path: { record_id: route.id! } }))
        .data,
    enabled:
      can(context, "services.read") && Boolean(route.id) && route.id !== "new",
  })
  const go = (id?: string) => {
    setEditing(false)
    setReason("")
    setError("")
    nav({
      to: "/services",
      search: {
        id,
        customer_id: customer || undefined,
        order_id: route.order_id,
      },
    })
  }
  const changed = async () => {
    await qc.invalidateQueries()
  }
  const action = async (kind: "submit" | "cancel") => {
    if (!detail.data || busy) return
    setBusy(true)
    setError("")
    try {
      const response = await ServicesService.recordAction({
        path: { record_id: detail.data.id, action: kind },
        body: { version: detail.data.version, reason },
      })
      qc.setQueryData(["service-detail", response.data.id], response.data)
      await changed()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!can(context, "services.read"))
    return <p role="alert">没有技术服务访问权限</p>
  if (route.id === "new" || (editing && detail.data))
    return (
      <ServiceForm
        existing={editing ? detail.data : undefined}
        initialCustomer={customer}
        onCancel={() => (editing ? setEditing(false) : go())}
        onSaved={async (record) => {
          qc.setQueryData(["service-detail", record.id], record)
          go(record.id)
          await changed()
        }}
      />
    )
  if (route.id)
    return (
      <div className="space-y-5">
        <Button variant="outline" onClick={() => go()}>
          返回服务列表
        </Button>
        <h1 className="text-2xl font-semibold">客户技术服务详情</h1>
        {(detail.error || error) && (
          <p role="alert">{error || errorText(detail.error)}</p>
        )}
        {detail.data && (
          <>
            <ServiceContent record={detail.data} />
            {detail.data.status === "submitted" &&
              can(context, "feedback.create") && (
                <Button
                  variant="outline"
                  onClick={() =>
                    nav({
                      to: "/feedback",
                      search: {
                        new: true,
                        customer_id: detail.data!.customer_id,
                        service_id: detail.data!.id,
                      },
                    })
                  }
                >
                  从服务发起反馈
                </Button>
              )}
            <RelatedFeedback serviceId={detail.data.id} />
            <RelatedLaboratory serviceId={detail.data.id} />
            {detail.data.status === "submitted" &&
              can(context, "lab.create") && (
                <Button
                  variant="outline"
                  onClick={() =>
                    nav({
                      to: "/laboratory",
                      search: {
                        new: true,
                        customer_id: detail.data!.customer_id,
                        service_id: detail.data!.id,
                      },
                    })
                  }
                >
                  从服务发起实验申请
                </Button>
              )}
            {detail.data.status === "draft" && (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-3">
                  {can(context, "services.update") && (
                    <Button variant="outline" onClick={() => setEditing(true)}>
                      编辑服务草稿
                    </Button>
                  )}
                  {can(context, "services.submit") && (
                    <Button disabled={busy} onClick={() => action("submit")}>
                      提交服务记录
                    </Button>
                  )}
                </div>
                {can(context, "services.update") && (
                  <form
                    className="rounded-lg border p-4 space-y-3"
                    onSubmit={(e) => {
                      e.preventDefault()
                      action("cancel")
                    }}
                  >
                    <TextField
                      label="服务取消原因"
                      required
                      value={reason}
                      onChange={setReason}
                    />
                    <Button variant="outline" disabled={busy} type="submit">
                      取消服务草稿
                    </Button>
                  </form>
                )}
              </div>
            )}
            <BusinessFiles
              kind="service_record"
              objectId={detail.data.id}
              writable={
                detail.data.status === "draft" &&
                can(context, "services.update")
              }
            />
            <section className="space-y-3" data-testid="service-supplements">
              <h2 className="font-semibold">提交后的补充与纠错</h2>
              <p className="text-sm text-muted-foreground">
                原始内容保留；补充单独记录原因、人员和时间。
              </p>
              {detail.data.supplements.map((entry) => (
                <article
                  className="rounded-lg border p-4 space-y-3 break-words"
                  key={entry.id}
                >
                  <p>
                    {entry.author_name} · {formatTime(entry.created_at)}
                  </p>
                  <p className="whitespace-pre-wrap">
                    补充原因：{entry.reason}
                  </p>
                  <p className="whitespace-pre-wrap">
                    补充内容：{entry.content}
                  </p>
                  <BusinessFiles
                    kind="service_supplement"
                    objectId={entry.id}
                    writable={can(context, "services.supplement")}
                  />
                </article>
              ))}
              {!detail.data.supplements.length && <p>暂无补充记录</p>}
              {detail.data.status === "submitted" &&
                can(context, "services.supplement") && (
                  <Supplement recordId={detail.data.id} onSaved={changed} />
                )}
            </section>
            <ServiceHistory recordId={detail.data.id} />
          </>
        )}
      </div>
    )
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">客户技术服务</h1>
      <p className="text-sm text-muted-foreground">
        服务可独立于销售订单登记；提交后保留原文，通过补充说明更正。
      </p>
      {can(context, "services.create") && (
        <Button onClick={() => go("new")}>新建服务记录</Button>
      )}
      <TextField
        label="搜索服务编号或内容"
        value={search}
        onChange={(value) => {
          setSearch(value)
          setOffset(0)
        }}
      />
      <Field label="筛选服务客户">
        <select
          className={selectClass}
          value={customer}
          onChange={(e) => {
            setCustomer(e.target.value)
            setOffset(0)
          }}
        >
          <option value="">全部授权客户</option>
          {options.data?.customers.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code} · {item.name}
            </option>
          ))}
        </select>
      </Field>
      {(list.error || options.error) && (
        <p role="alert">{errorText(list.error || options.error)}</p>
      )}
      <p>共 {list.data?.count || 0} 条授权服务记录</p>
      {list.data?.data.map((record) => (
        <button
          type="button"
          className="w-full rounded-lg border p-4 text-left space-y-2 break-words"
          key={record.id}
          onClick={() => go(record.id)}
        >
          <p className="font-semibold">
            {record.code} · {states[record.status]}
          </p>
          <p>
            {record.customer_code} · {record.customer_name} ·{" "}
            {record.service_date}
          </p>
          <p>
            {modes[record.mode]} · {record.purpose}
          </p>
        </button>
      ))}
      {!list.isLoading && !list.error && !list.data?.count && (
        <p>暂无授权服务记录</p>
      )}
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
          disabled={offset + 10 >= (list.data?.count || 0)}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function ServiceContent({ record }: { record: ServiceView }) {
  return (
    <section className="space-y-4 break-words">
      <p className="font-semibold" data-testid="service-status">
        {record.code} · {states[record.status]}
      </p>
      <p>
        客户：{record.customer_code} · {record.customer_name}
      </p>
      <div className="rounded-lg border p-4 space-y-2">
        <h2 className="font-semibold">服务责任信息</h2>
        <p>
          发生时销售关联：{record.sales_name} · 发生时技术责任关联：
          {record.technical_name}
        </p>
        <p>
          当前销售：{record.current_sales_name} · 当前技术责任人：
          {record.current_technical_name}
        </p>
        <p>服务执行人：{record.responsible_technical_name}</p>
        <p className="text-sm text-muted-foreground">
          发生时关联的员工ID保留；以上姓名按当前员工档案显示，未留存的过去姓名无法还原。实际访问权限按当前授权校验。
        </p>
      </div>
      <p>
        服务日期：{record.service_date} · {modes[record.mode]}
      </p>
      <p>服务地点：{record.location || "—"}</p>
      <p>
        创建时间：{formatTime(record.created_at)} · 最后修改：
        {formatTime(record.updated_at)}
      </p>
      <p>提交时间：{formatTime(record.submitted_at)}</p>
      <p>
        关联订单：{record.order_id ? "已关联订单" : "未关联订单（独立服务）"}
      </p>
      <div>
        <h2 className="font-semibold">涉及产品快照</h2>
        {record.products.map((product) => (
          <p key={product.id}>
            {product.code} · {product.name} ·{" "}
            {product.specification || "无规格说明"}
          </p>
        ))}
        {!record.products.length && <p>未指定产品</p>}
      </div>
      <div
        data-testid="service-original"
        className="space-y-3 rounded-lg border p-4"
      >
        {[
          ["服务目的", record.purpose],
          ["服务内容", record.content],
          ["客户反馈", record.customer_feedback],
          ["服务结果", record.result],
          ["后续跟进", record.follow_up],
        ].map(([label, value]) => (
          <div key={label}>
            <h2 className="font-semibold">{label}</h2>
            <p className="whitespace-pre-wrap">{value || "—"}</p>
          </div>
        ))}
      </div>
    </section>
  )
}

function ServiceForm({
  existing,
  initialCustomer,
  onSaved,
  onCancel,
}: {
  existing?: ServiceView
  initialCustomer: string
  onSaved: (record: ServiceView) => Promise<void>
  onCancel: () => void
}) {
  const { data: context } = useEnterprise()
  const [data, setData] = useState<ServiceCreate>({
    code: existing?.code || "",
    request_id: crypto.randomUUID(),
    customer_id: existing?.customer_id || initialCustomer,
    service_date: existing?.service_date || today(),
    mode: (existing?.mode as ServiceCreate["mode"]) || "onsite",
    location: existing?.location || "",
    product_ids: existing?.products.map((p) => p.id) || [],
    order_id: existing?.order_id || null,
    purpose: existing?.purpose || "",
    content: existing?.content || "",
    customer_feedback: existing?.customer_feedback || "",
    result: existing?.result || "",
    follow_up: existing?.follow_up || "",
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const options = useQuery({
    queryKey: ["service-form-options", data.customer_id, Boolean(existing)],
    queryFn: async () =>
      (
        await ServicesService.options({
          query: {
            customer_id: data.customer_id || undefined,
            for_create: !existing,
          },
        })
      ).data,
  })
  if (!can(context, existing ? "services.update" : "services.create"))
    return <p role="alert">没有服务记录填写权限</p>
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
          const saved = existing
            ? await ServicesService.updateRecord({
                path: { record_id: existing.id },
                body: { ...input, version: existing.version },
              })
            : await ServicesService.createRecord({
                body: { ...input, request_id },
              })
          await onSaved(saved.data)
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {existing ? "编辑服务草稿" : "新建客户服务记录"}
      </h1>
      <p>保存草稿后可上传图片或其他凭证，提交后原文及原附件只读。</p>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="服务记录编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <Field label="服务客户">
        <select
          className={selectClass}
          required
          value={data.customer_id}
          onChange={(e) =>
            setData({ ...data, customer_id: e.target.value, order_id: null })
          }
        >
          <option value="">请选择授权客户</option>
          {options.data?.customers.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code} · {item.name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="服务日期"
        required
        type="date"
        value={data.service_date}
        onChange={(service_date) => setData({ ...data, service_date })}
      />
      <Field label="服务方式">
        <select
          className={selectClass}
          value={data.mode}
          onChange={(e) =>
            setData({ ...data, mode: e.target.value as ServiceCreate["mode"] })
          }
        >
          {Object.entries(modes).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="服务地点"
        value={data.location || ""}
        onChange={(location) => setData({ ...data, location })}
      />
      <Field label="可选关联订单">
        <select
          className={selectClass}
          value={data.order_id || ""}
          onChange={(e) =>
            setData({ ...data, order_id: e.target.value || null })
          }
        >
          <option value="">不关联订单（独立服务）</option>
          {options.data?.orders.map((order) => (
            <option key={order.id} value={order.id}>
              {order.code}
            </option>
          ))}
        </select>
      </Field>
      <fieldset className="rounded-lg border p-3 space-y-2">
        <legend>涉及产品（可多选）</legend>
        {options.data?.products.map((product) => (
          <label key={product.id} className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              aria-label={`服务产品${product.code}`}
              checked={(data.product_ids || []).includes(product.id)}
              onChange={(e) =>
                setData({
                  ...data,
                  product_ids: e.target.checked
                    ? [...(data.product_ids || []), product.id]
                    : (data.product_ids || []).filter(
                        (id) => id !== product.id,
                      ),
                })
              }
            />
            <span>
              {product.code} · {product.name}
            </span>
          </label>
        ))}
      </fieldset>
      {(
        [
          ["purpose", "服务目的"],
          ["content", "服务内容"],
          ["customer_feedback", "客户反馈"],
          ["result", "服务结果"],
          ["follow_up", "后续跟进"],
        ] as const
      ).map(([key, label]) => (
        <LongField
          key={key}
          label={label}
          required={key === "purpose" || key === "content"}
          maxLength={
            key === "purpose" ? 2000 : key === "content" ? 10000 : 4000
          }
          value={data[key] || ""}
          onChange={(value) => setData({ ...data, [key]: value })}
        />
      ))}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存服务草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑服务
        </Button>
      </div>
    </form>
  )
}

function LongField({
  label,
  value,
  onChange,
  required = false,
  maxLength = 10000,
}: {
  label: string
  value: string
  maxLength?: number
  onChange: (value: string) => void
  required?: boolean
}) {
  return (
    <Field label={label}>
      <textarea
        className={`${selectClass} min-h-24`}
        maxLength={maxLength}
        required={required}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </Field>
  )
}

function Supplement({
  recordId,
  onSaved,
}: {
  recordId: string
  onSaved: () => Promise<void>
}) {
  const qc = useQueryClient()
  const [reason, setReason] = useState("")
  const [content, setContent] = useState("")
  const [requestId, setRequestId] = useState(crypto.randomUUID())
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  return (
    <form
      className="space-y-3 rounded-lg border p-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        setError("")
        try {
          const response = await ServicesService.supplement({
            path: { record_id: recordId },
            body: { request_id: requestId, reason, content },
          })
          qc.setQueryData(["service-detail", recordId], response.data)
          setReason("")
          setContent("")
          setRequestId(crypto.randomUUID())
          await onSaved()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h3 className="font-semibold">新增补充说明</h3>
      {error && <p role="alert">{error}</p>}
      <LongField
        label="服务补充原因"
        maxLength={500}
        required
        value={reason}
        onChange={setReason}
      />
      <LongField
        label="服务补充内容"
        maxLength={6000}
        required
        value={content}
        onChange={setContent}
      />
      <Button type="submit" disabled={busy}>
        保存服务补充
      </Button>
    </form>
  )
}

function ServiceHistory({ recordId }: { recordId: string }) {
  const history = useQuery({
    queryKey: ["service-history", recordId],
    queryFn: async () =>
      (await ServicesService.recordAudit({ path: { record_id: recordId } }))
        .data,
  })
  const names: Record<string, string> = {
    code: "服务编号",
    status: "状态",
    purpose: "服务目的",
    content: "服务内容",
    customer_feedback: "客户反馈",
    result: "服务结果",
    follow_up: "后续跟进",
    service_date: "服务日期",
    mode: "服务方式",
    location: "地点",
    reason: "操作原因",
    filename: "附件名称",
    size: "附件字节数",
  }
  const show = (value: unknown) =>
    value === null || value === undefined || value === ""
      ? "无"
      : states[String(value)] || modes[String(value)] || String(value)
  return (
    <section className="space-y-3">
      <h2 className="font-semibold">服务操作历史</h2>
      {history.error && <p role="alert">{errorText(history.error)}</p>}
      {history.data?.map((entry) => (
        <article
          className="rounded-lg border p-3 space-y-2 break-words text-sm"
          key={entry.id}
        >
          <p>
            {formatTime(entry.occurred_at)} ·{" "}
            {entry.result === "success" ? "操作成功" : "操作失败"}
          </p>
          {Object.entries(entry.changes)
            .filter(([field]) => field in names)
            .map(([field, raw]) => {
              const change = raw as { before: unknown; after: unknown }
              return (
                <p key={field}>
                  {names[field]}：{show(change.before)} → {show(change.after)}
                </p>
              )
            })}
        </article>
      ))}
    </section>
  )
}
