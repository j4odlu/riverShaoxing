import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  CatalogService,
  CustomersService,
  DispatchService,
  FinanceService,
  type OrderCreate,
  type OrderPricing,
  type OrderView,
  SalesService,
  ShippingService,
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
import {
  decimalText,
  orderStatus,
  pricingNotice,
  taskKind,
  taskStatus,
} from "@/lib/sales"
import { AuditSummary } from "./AuditSummary"
import { BusinessFiles } from "./BusinessFiles"
import { RelatedFeedback } from "./Feedback"
import { Logistics } from "./Logistics"
import { RelatedServices } from "./Services"

type OrderInput = Omit<OrderCreate, "request_id">

export function Orders() {
  const { data: context } = useEnterprise()
  const { id } = useSearch({ from: "/_layout/orders" })
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const [reason, setReason] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "orders.read")
  const list = useQuery({
    queryKey: ["orders", search, status, offset],
    queryFn: async () =>
      (
        await SalesService.orders({
          query: {
            search,
            status: status
              ? (status as "draft" | "confirmed" | "cancelled")
              : undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: allowed && !id,
  })
  const detail = useQuery({
    queryKey: ["order", id],
    queryFn: async () =>
      (await SalesService.detail({ path: { order_id: id! } })).data,
    enabled: allowed && Boolean(id) && id !== "new",
  })
  const ownerQuery = useQuery({
    queryKey: ["customer-owners"],
    queryFn: async () => (await CustomersService.owners()).data,
    enabled: can(context, "customers.read"),
  })
  const priceAllowed = can(context, "orders.price")
  const pricing = useQuery({
    queryKey: ["order-pricing", id],
    queryFn: async () =>
      (await SalesService.pricing({ path: { order_id: id! } })).data,
    enabled: allowed && priceAllowed && Boolean(detail.data),
  })
  const audit = useQuery({
    queryKey: ["order-audit", id],
    queryFn: async () =>
      (await SalesService.audit({ path: { order_id: id! } })).data,
    enabled: allowed && priceAllowed && Boolean(detail.data),
  })
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      await fn()
      await qc.invalidateQueries()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有销售订单访问权限</p>
  const order = detail.data
  if (
    (id === "new" && can(context, "orders.create") && priceAllowed) ||
    (editing && order && pricing.data)
  )
    return (
      <OrderForm
        existing={editing ? order : undefined}
        pricing={editing ? pricing.data : undefined}
        onCancel={() => {
          setEditing(false)
          if (id === "new") navigate({ to: "/orders", search: {} })
        }}
        onSaved={async (saved) => {
          await qc.invalidateQueries()
          setEditing(false)
          navigate({ to: "/orders", search: { id: saved.id } })
        }}
      />
    )
  if (id)
    return (
      <div className="space-y-5">
        <Button
          variant="outline"
          onClick={() => {
            setError("")
            navigate({ to: "/orders", search: {} })
          }}
        >
          返回订单列表
        </Button>
        {detail.error ? (
          <p role="alert">{errorText(detail.error)}</p>
        ) : !order ? (
          <p>正在加载订单…</p>
        ) : (
          <>
            <h1 className="text-2xl font-semibold">销售订单详情</h1>
            <p className="font-semibold">
              {order.code} · {orderStatus[order.status]}
            </p>
            {error && <p role="alert">{error}</p>}
            <section className="border rounded-lg p-4 grid gap-3 sm:grid-cols-2">
              <p>
                客户：{order.customer_code} · {order.customer_name}
              </p>
              <Link
                className="underline"
                to="/customers"
                search={{ id: order.customer_id }}
              >
                查看客户档案
              </Link>
              <p>
                负责销售：
                {ownerQuery.data?.find(
                  (person) => person.id === order.sales_employee_id,
                )?.name || "历史销售人员"}
              </p>
              <p>下单日期：{order.order_date}</p>
              <p>计划交付：{order.delivery_date}</p>
              <p>
                收货人：{order.recipient} · {order.recipient_phone}
              </p>
              <p className="break-words">收货地址：{order.delivery_address}</p>
              <p>订单备注：{order.notes || "—"}</p>
              <p>创建时间：{formatTime(order.created_at)}</p>
              {order.cancel_reason && <p>取消原因：{order.cancel_reason}</p>}
            </section>
            <section className="space-y-3">
              <h2 className="font-semibold">订单明细（交易快照）</h2>
              {order.lines.map((line) => (
                <div className="border rounded-lg p-4" key={line.id}>
                  <strong>
                    {line.line_number}. {line.item_code} · {line.item_name}
                  </strong>
                  <p>规格：{line.specification || "—"}</p>
                  <p>
                    数量：{decimalText(line.quantity)} {line.unit_name}
                  </p>
                  {pricing.data && (
                    <p>
                      单价：¥
                      {decimalText(
                        pricing.data.lines.find((p) => p.id === line.id)
                          ?.unit_price,
                      )}
                      ；金额：¥
                      {decimalText(
                        pricing.data.lines.find((p) => p.id === line.id)
                          ?.amount,
                      )}
                    </p>
                  )}
                </div>
              ))}
            </section>
            {pricing.data && (
              <section className="border rounded-lg p-4">
                <p className="font-semibold" data-testid="order-total">
                  订单金额：¥{decimalText(pricing.data.total_amount)}
                </p>
                <p className="text-sm text-muted-foreground">{pricingNotice}</p>
              </section>
            )}
            {pricing.error && (
              <p role="alert">价格信息：{errorText(pricing.error)}</p>
            )}
            <div className="flex flex-wrap gap-3">
              {order.status === "draft" &&
                can(context, "orders.update") &&
                priceAllowed && (
                  <Button
                    disabled={!pricing.data}
                    onClick={() => setEditing(true)}
                  >
                    编辑草稿
                  </Button>
                )}
              {order.status === "draft" && can(context, "orders.confirm") && (
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(() =>
                      SalesService.confirm({
                        path: { order_id: order.id },
                        body: { version: order.version },
                      }),
                    )
                  }
                >
                  确认订单
                </Button>
              )}
            </div>
            {order.status !== "cancelled" && can(context, "orders.cancel") && (
              <form
                className="border rounded-lg p-4 space-y-3"
                onSubmit={(e) => {
                  e.preventDefault()
                  run(() =>
                    SalesService.cancel({
                      path: { order_id: order.id },
                      body: { version: order.version, reason },
                    }),
                  )
                }}
              >
                <TextField
                  label="取消原因"
                  required
                  maxLength={500}
                  value={reason}
                  onChange={setReason}
                />
                <Button disabled={busy} variant="outline" type="submit">
                  取消订单
                </Button>
                <p className="text-sm text-muted-foreground">
                  部门已接收的任务不可直接取消，需要另行协调。
                </p>
              </form>
            )}
            <section className="border rounded-lg p-4 space-y-3">
              <h2 className="font-semibold">部门流转状态</h2>
              <p className="text-sm text-muted-foreground">
                任务接收不代表生产、库存、发货或财务已经完成。
              </p>
              {order.tasks.length ? (
                order.tasks.map((t) => (
                  <p key={t.id}>
                    {taskKind[t.kind]}：{taskStatus[t.status]} · 创建{" "}
                    {formatTime(t.created_at)}
                    {t.received_at && ` · 接收 ${formatTime(t.received_at)}`}
                  </p>
                ))
              ) : (
                <p>草稿尚未下达任务</p>
              )}
            </section>
            <OrderProduction orderId={order.id} />
            <RelatedServices orderId={order.id} />
            <RelatedFeedback orderId={order.id} />
            <OrderFulfillment orderId={order.id} />
            <OrderFinanceStatus orderId={order.id} />
            {priceAllowed && !pricing.error && (
              <>
                <BusinessFiles
                  kind="sales_order"
                  objectId={order.id}
                  writable={
                    order.status === "draft" && can(context, "orders.update")
                  }
                />
                <section className="space-y-3">
                  <h2 className="font-semibold">订单操作历史</h2>
                  {audit.data?.map((event) => (
                    <AuditSummary
                      key={event.id}
                      event={event}
                      actorName={
                        ownerQuery.data?.find(
                          (person) => person.user_id === event.actor_id,
                        )?.name
                      }
                    />
                  ))}
                </section>
              </>
            )}
          </>
        )}
      </div>
    )
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h1 className="text-2xl font-semibold">销售订单</h1>
        {can(context, "orders.create") && priceAllowed && (
          <Button
            onClick={() => navigate({ to: "/orders", search: { id: "new" } })}
          >
            新建订单
          </Button>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="搜索订单编号或客户名称"
          value={search}
          onChange={(v) => {
            setSearch(v)
            setOffset(0)
          }}
        />
        <Field label="订单状态筛选">
          <select
            className={selectClass}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(orderStatus).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
      </div>
      {list.error && <p role="alert">{errorText(list.error)}</p>}
      <p data-testid="orders-count">共 {list.data?.count || 0} 张授权订单</p>
      {/* 列表统一为可扫读的数据表格（需求文档 十一 · PC 端数据表格/筛选/分页） */}
      <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/60 text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2.5 text-left font-medium">订单编号</th>
              <th className="px-4 py-2.5 text-left font-medium">客户</th>
              <th className="px-4 py-2.5 text-left font-medium">状态</th>
              <th className="px-4 py-2.5 text-left font-medium">订单日期</th>
              <th className="px-4 py-2.5 text-left font-medium">计划交付</th>
              <th className="px-4 py-2.5 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(list.data?.data ?? []).map((o) => (
              <tr key={o.id} className="hover:bg-accent/40">
                <td className="px-4 py-3 font-medium whitespace-nowrap">
                  {o.code}
                </td>
                <td className="px-4 py-3">
                  {o.customer_name}
                  <div className="text-xs text-muted-foreground">
                    {o.customer_code}
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span
                    className={
                      o.status === "confirmed"
                        ? "rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs text-primary"
                        : o.status === "cancelled"
                          ? "rounded-md border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-xs text-destructive"
                          : "rounded-md border bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                    }
                  >
                    {orderStatus[o.status] ?? o.status}
                  </span>
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {o.order_date}
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {o.delivery_date}
                </td>
                <td className="px-4 py-3 text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      navigate({ to: "/orders", search: { id: o.id } })
                    }
                  >
                    查看 / 流转
                  </Button>
                </td>
              </tr>
            ))}
            {list.data && list.data.data.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-4 py-10 text-center text-sm text-muted-foreground"
                >
                  当前授权范围内没有订单。可点击右上角「新建订单」录入，或调整筛选条件。
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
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
          disabled={!list.data || offset + 10 >= list.data.count}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function OrderProduction({ orderId }: { orderId: string }) {
  const progress = useQuery({
    queryKey: ["order-production", orderId],
    queryFn: async () =>
      (await SalesService.productionProgress({ path: { order_id: orderId } }))
        .data,
  })
  const states: Record<string, string> = {
    draft: "草稿",
    released: "已下达",
    in_progress: "生产中",
    partial: "部分完成",
    completed: "已完成",
    cancelled: "已取消",
  }
  return (
    <section
      className="border rounded-lg p-4 space-y-3"
      data-testid="order-production-progress"
    >
      <h2 className="font-semibold">实际生产进度</h2>
      <p>生产完成与成品实际入库分别记录；不代表发货或正式应收。</p>
      {progress.error && <p role="alert">{errorText(progress.error)}</p>}
      {!progress.data?.length && <p>尚无关联生产工单</p>}
      {progress.data?.map((w) => (
        <div key={w.id} className="border rounded-lg p-3 space-y-1">
          <p>
            {w.code} · {w.item_code} · {w.item_name} ·{" "}
            {states[w.status] || w.status}
          </p>
          <p>
            计划 {decimalText(w.planned_quantity)} · 合格完成{" "}
            {decimalText(w.completed_quantity)} · 不合格{" "}
            {decimalText(w.rejected_quantity)} · 实际入库{" "}
            {decimalText(w.received_quantity)} {w.unit_name}
          </p>
        </div>
      ))}
    </section>
  )
}

function OrderForm({
  existing,
  pricing,
  onCancel,
  onSaved,
}: {
  existing?: OrderView
  pricing?: OrderPricing
  onCancel: () => void
  onSaved: (order: OrderView) => Promise<void>
}) {
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date())
  const [data, setData] = useState<OrderInput>(
    existing
      ? {
          code: existing.code,
          customer_id: existing.customer_id,
          order_date: existing.order_date,
          delivery_date: existing.delivery_date,
          recipient: existing.recipient,
          recipient_phone: existing.recipient_phone,
          delivery_address: existing.delivery_address,
          notes: existing.notes,
          lines: existing.lines.map((line) => ({
            item_id: line.item_id,
            quantity: String(line.quantity),
            unit_price: String(
              pricing?.lines.find((p) => p.id === line.id)?.unit_price || "0",
            ),
          })),
        }
      : {
          code: "",
          customer_id: "",
          order_date: today,
          delivery_date: today,
          recipient: "",
          recipient_phone: "",
          delivery_address: "",
          notes: "",
          lines: [{ item_id: "", quantity: "1", unit_price: "0" }],
        },
  )
  const [requestId] = useState(() => crypto.randomUUID())
  const [customerSearch, setCustomerSearch] = useState("")
  const [itemSearch, setItemSearch] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const customers = useQuery({
    queryKey: ["order-customers", customerSearch],
    queryFn: async () =>
      (
        await CustomersService.listCustomers({
          query: { search: customerSearch, limit: 100 },
        })
      ).data,
  })
  const products = useQuery({
    queryKey: ["order-products", itemSearch],
    queryFn: async () =>
      (
        await CatalogService.items({
          query: {
            search: itemSearch,
            active: true,
            sellable: true,
            limit: 100,
          },
        })
      ).data,
  })
  const dict = useQuery({
    queryKey: ["catalog-dictionaries"],
    queryFn: async () => (await CatalogService.dictionaries()).data,
  })
  const selectedCustomer = customers.data?.data.find(
    (c) => c.id === data.customer_id,
  )
  const changeLine = (
    index: number,
    key: "item_id" | "quantity" | "unit_price",
    value: string,
  ) =>
    setData({
      ...data,
      lines: data.lines.map((line, i) =>
        i === index ? { ...line, [key]: value } : line,
      ),
    })
  return (
    <form
      className="space-y-5"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        setError("")
        try {
          const result = existing
            ? await SalesService.update({
                path: { order_id: existing.id },
                body: { ...data, version: existing.version },
              })
            : await SalesService.create({
                body: { ...data, request_id: requestId },
              })
          await onSaved(result.data)
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {existing ? "编辑销售订单草稿" : "新建销售订单"}
      </h1>
      <p className="text-sm text-muted-foreground">
        {pricingNotice} 确认后锁定交易内容；修改须另建草稿，暂不建立复杂审批。
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="订单编号"
          required
          maxLength={50}
          value={data.code}
          onChange={(code) => setData({ ...data, code })}
        />
        <TextField
          label="查找授权客户"
          value={customerSearch}
          onChange={setCustomerSearch}
        />
        <Field label="订单客户">
          <select
            className={selectClass}
            required
            value={data.customer_id}
            onChange={(e) => {
              const c = customers.data?.data.find(
                (c) => c.id === e.target.value,
              )
              setData({
                ...data,
                customer_id: e.target.value,
                recipient: c?.contact_name || data.recipient,
                recipient_phone: c?.phone || data.recipient_phone,
                delivery_address: c?.address || data.delivery_address,
              })
            }}
          >
            <option value="">请选择授权客户</option>
            {existing && !selectedCustomer && (
              <option value={existing.customer_id}>
                {existing.customer_code} · {existing.customer_name}
              </option>
            )}
            {customers.data?.data.map((c) => (
              <option value={c.id} key={c.id} disabled={!c.is_active}>
                {c.code} · {c.name}
                {c.is_active ? "" : "（停用）"}
              </option>
            ))}
          </select>
        </Field>
        <TextField
          label="下单日期"
          type="date"
          required
          value={data.order_date}
          onChange={(order_date) => setData({ ...data, order_date })}
        />
        <TextField
          label="计划交付日期"
          type="date"
          required
          value={data.delivery_date}
          onChange={(delivery_date) => setData({ ...data, delivery_date })}
        />
        <TextField
          label="收货人"
          required
          maxLength={100}
          value={data.recipient}
          onChange={(recipient) => setData({ ...data, recipient })}
        />
        <TextField
          label="收货电话"
          required
          maxLength={50}
          value={data.recipient_phone}
          onChange={(recipient_phone) => setData({ ...data, recipient_phone })}
        />
        <TextField
          label="收货地址"
          required
          maxLength={500}
          value={data.delivery_address}
          onChange={(delivery_address) =>
            setData({ ...data, delivery_address })
          }
        />
        <TextField
          label="订单备注"
          maxLength={4000}
          value={data.notes || ""}
          onChange={(notes) => setData({ ...data, notes })}
        />
      </div>
      <h2 className="font-semibold">产品明细</h2>
      <TextField
        label="查找可销售物品"
        value={itemSearch}
        onChange={setItemSearch}
      />
      {products.error && <p role="alert">{errorText(products.error)}</p>}
      {data.lines.map((line, index) => {
        const item = products.data?.data.find((p) => p.id === line.item_id)
        const historical = existing?.lines.find(
          (l) => l.item_id === line.item_id,
        )
        return (
          <div className="border rounded-lg p-4 space-y-3" key={index}>
            <h3>第 {index + 1} 行</h3>
            <Field label={`产品${index + 1}`}>
              <select
                className={selectClass}
                required
                value={line.item_id}
                onChange={(e) => changeLine(index, "item_id", e.target.value)}
              >
                <option value="">请选择启用且可销售的物品</option>
                {historical && !item && (
                  <option value={historical.item_id}>
                    {historical.item_code} · {historical.item_name}
                  </option>
                )}
                {products.data?.data.map((p) => (
                  <option value={p.id} key={p.id}>
                    {p.code} · {p.name} · {p.specification}
                  </option>
                ))}
              </select>
            </Field>
            <p>
              规格及单位：
              {item
                ? `${item.specification || "—"} / ${dict.data?.units.find((u) => u.id === item.unit_id)?.name || "—"}`
                : historical
                  ? `${historical.specification} / ${historical.unit_name}`
                  : "选定物品后显示"}
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <TextField
                label={`数量${index + 1}`}
                required
                maxLength={20}
                value={String(line.quantity)}
                onChange={(v) => changeLine(index, "quantity", v)}
              />
              <TextField
                label={`单价${index + 1}`}
                required
                maxLength={20}
                value={String(line.unit_price)}
                onChange={(v) => changeLine(index, "unit_price", v)}
              />
            </div>
            <Button
              type="button"
              variant="outline"
              disabled={data.lines.length === 1}
              onClick={() =>
                setData({
                  ...data,
                  lines: data.lines.filter((_, i) => i !== index),
                })
              }
            >
              删除第{index + 1}行
            </Button>
          </div>
        )
      })}
      <p className="text-sm text-muted-foreground">
        数量与单价最多4位小数，保存后由服务器精确计算每行金额及合计。
      </p>
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="outline"
          disabled={data.lines.length >= 100}
          onClick={() =>
            setData({
              ...data,
              lines: [
                ...data.lines,
                { item_id: "", quantity: "1", unit_price: "0" },
              ],
            })
          }
        >
          增加明细
        </Button>
        <Button disabled={busy} type="submit">
          保存订单草稿
        </Button>
        <Button variant="outline" type="button" onClick={onCancel}>
          取消编辑
        </Button>
      </div>
    </form>
  )
}

export function RelatedOrders({ customerId }: { customerId: string }) {
  const { data: context } = useEnterprise()
  const [expanded, setExpanded] = useState("")
  const [offset, setOffset] = useState(0)
  const allowed = can(context, "orders.read")
  const query = useQuery({
    queryKey: ["customer-orders", customerId, offset],
    queryFn: async () =>
      (
        await SalesService.orders({
          query: { customer_id: customerId, limit: 5, offset },
        })
      ).data,
    enabled: allowed,
  })
  return (
    <section className="border rounded-lg p-4 space-y-3">
      <h2 className="font-semibold">销售订单</h2>
      {!allowed ? (
        <p>没有订单访问权限</p>
      ) : (
        <>
          {query.error && <p role="alert">{errorText(query.error)}</p>}
          {query.data?.data.map((order) => (
            <div className="space-y-3 border-b pb-3" key={order.id}>
              <Link
                className="block underline"
                to="/orders"
                search={{ id: order.id }}
              >
                {order.code} · {orderStatus[order.status]}
              </Link>
              <Button
                variant="outline"
                onClick={() =>
                  setExpanded(expanded === order.id ? "" : order.id)
                }
              >
                查询此订单实际生产进度
              </Button>
              {expanded === order.id && <OrderProduction orderId={order.id} />}
            </div>
          ))}
          {!query.data?.count && <p>暂无关联的授权订单</p>}
          <div className="flex gap-3">
            <Button
              variant="outline"
              disabled={!offset}
              onClick={() => setOffset(offset - 5)}
            >
              上一页订单
            </Button>
            <Button
              variant="outline"
              disabled={!query.data || offset + 5 >= query.data.count}
              onClick={() => setOffset(offset + 5)}
            >
              下一页订单
            </Button>
          </div>
        </>
      )}
    </section>
  )
}

export function OrderWorkbench() {
  const { data: context } = useEnterprise()
  const query = useQuery({
    queryKey: ["workbench-orders"],
    queryFn: async () =>
      (await SalesService.orders({ query: { limit: 5 } })).data,
    enabled: can(context, "orders.read"),
  })
  if (!can(context, "orders.read")) return null
  return (
    <section className="border rounded-lg p-4 space-y-3">
      <h2 className="font-semibold">我的授权订单</h2>
      <p>共 {query.data?.count || 0} 张订单</p>
      {query.data?.data.map((o) => (
        <Link
          className="block underline"
          key={o.id}
          to="/orders"
          search={{ id: o.id }}
        >
          {o.code} · {orderStatus[o.status]}
        </Link>
      ))}
      <Link className="block underline" to="/orders">
        进入销售订单
      </Link>
    </section>
  )
}

function OrderFulfillment({ orderId }: { orderId: string }) {
  const deadline = useQuery({
    queryKey: ["order-deadline", orderId],
    queryFn: async () =>
      (await DispatchService.orderDeadline({ path: { order_id: orderId } }))
        .data,
  })
  const q = useQuery({
    queryKey: ["order-fulfillment", orderId],
    queryFn: async () =>
      (await ShippingService.fulfillment({ path: { order_id: orderId } })).data,
  })
  const states: Record<string, string> = {
    pending: "未发货",
    partial: "部分发货",
    completed: "已全部发货",
  }
  return (
    <section
      className="border rounded-lg p-4 space-y-3"
      data-testid="order-fulfillment"
    >
      <h2 className="font-semibold">真实发货履约</h2>
      {deadline.data ? (
        <p>
          备货就绪：{formatTime(deadline.data.ready_at)} · 截止：
          {formatTime(deadline.data.due_at)} ·{" "}
          {deadline.data.state === "completed"
            ? "已完成"
            : deadline.data.reminder_state === "sent"
              ? "超时提醒已送达站内"
              : "按持久化截止时间等待扫描"}
        </p>
      ) : (
        <p>尚未确认备货就绪，不虚构12小时起点。</p>
      )}
      {q.error && <p role="alert">{errorText(q.error)}</p>}
      <p>履约状态：{states[q.data?.status || "pending"]}</p>
      {q.data?.lines.map((r) => (
        <p key={r.order_line_id}>
          {r.item_code} · {r.item_name} · 订单 {decimalText(r.ordered)} · 已发{" "}
          {decimalText(r.shipped)} · 待发 {decimalText(r.remaining)} · 已冲销{" "}
          {decimalText(r.reversed)} {r.unit_name}
        </p>
      ))}
      <p className="text-sm text-muted-foreground">
        正式退货/补发规则尚未开放。
      </p>
      {q.data?.shipments.map((s) => (
        <div className="border rounded-lg p-3" key={s.id}>
          <Link className="underline" to="/shipments" search={{ id: s.id }}>
            {s.code}
          </Link>
          <span>
            {" "}
            ·{" "}
            {
              (
                {
                  draft: "草稿",
                  confirmed: "已确认出库",
                  cancelled: "已取消",
                  reversed: "已冲销",
                } as Record<string, string>
              )[s.status]
            }{" "}
            · {s.shipping_date}
          </span>
          <Logistics shipmentId={s.id} />
        </div>
      ))}
    </section>
  )
}

function OrderFinanceStatus({ orderId }: { orderId: string }) {
  const q = useQuery({
    queryKey: ["order-finance-status", orderId],
    queryFn: async () =>
      (await FinanceService.orderFinanceStatus({ path: { order_id: orderId } }))
        .data,
  })
  return (
    <section
      className="border rounded-lg p-4 space-y-2"
      data-testid="order-finance-status"
    >
      <h2 className="font-semibold">业务财务处理状态</h2>
      {q.error && <p role="alert">{errorText(q.error)}</p>}
      {q.data && (
        <>
          <p>
            待处理 {q.data.pending} 笔 · 业务已确认 {q.data.confirmed} 笔 ·
            来源已冲销 {q.data.cancelled} 笔
          </p>
          <p>{q.data.note}</p>
        </>
      )}
    </section>
  )
}
