import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  type ShipmentCreate,
  type ShipmentView,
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
import { decimalText } from "@/lib/sales"
import { BusinessFiles } from "./BusinessFiles"
import { Logistics } from "./Logistics"

const states: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
  reversed: "已冲销",
}
const actions: Record<string, string> = {
  "shipment.create": "建立发货草稿",
  "shipment.confirm": "确认实际发货",
  "shipment.cancel": "取消发货草稿",
  "shipment.reverse": "冲销发货",
  "attachment.upload": "上传发货附件",
}

export function Shipping() {
  const { data: context } = useEnterprise()
  const { id } = useSearch({ from: "/_layout/shipments" })
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const [reason, setReason] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "shipments.read")
  const list = useQuery({
    queryKey: ["shipments", search, offset],
    queryFn: async () =>
      (
        await ShippingService.shipments({
          query: { search, offset, limit: 10 },
        })
      ).data,
    enabled: allowed && !id,
  })
  const detail = useQuery({
    queryKey: ["shipment", id],
    queryFn: async () =>
      (await ShippingService.detail({ path: { shipment_id: id! } })).data,
    enabled: allowed && Boolean(id) && id !== "new",
  })
  const audit = useQuery({
    queryKey: ["shipment-audit", id],
    queryFn: async () =>
      (await ShippingService.audit({ path: { shipment_id: id! } })).data,
    enabled: allowed && Boolean(detail.data),
  })
  const run = async (
    action: "confirm" | "cancel" | "reverse",
    shipment: ShipmentView,
  ) => {
    if (busy) return
    setBusy(true)
    setMessage("")
    try {
      await ShippingService.change({
        path: { shipment_id: shipment.id, action },
        body: {
          version: shipment.version,
          reason: action === "confirm" ? "" : reason,
        },
      })
      setReason("")
      await qc.invalidateQueries()
      setMessage("操作成功")
    } catch (error) {
      setMessage(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有发货业务访问权限</p>
  if (id === "new")
    return can(context, "shipments.create") ? (
      <ShipmentForm
        onCancel={() => navigate({ to: "/shipments", search: {} })}
        onSaved={async (shipment) => {
          await qc.invalidateQueries()
          navigate({ to: "/shipments", search: { id: shipment.id } })
        }}
      />
    ) : (
      <p role="alert">没有新建发货权限</p>
    )
  if (id) {
    const shipment = detail.data
    return (
      <div className="space-y-5">
        <Button
          variant="outline"
          onClick={() => {
            setMessage("")
            navigate({ to: "/shipments", search: {} })
          }}
        >
          返回发货列表
        </Button>
        {detail.error && <p role="alert">{errorText(detail.error)}</p>}
        {!shipment && !detail.error && <p>正在加载发货单…</p>}
        {shipment && (
          <>
            <h1 className="text-2xl font-semibold">销售发货单详情</h1>
            <p data-testid="shipment-status">
              {shipment.code} · {states[shipment.status] || shipment.status}
            </p>
            <p className="text-sm text-muted-foreground">
              草稿不扣库存；确认才发生实际出库。发货数量独立于生产、物流签收及财务确认。
            </p>
            <section className="rounded-lg border p-4 space-y-2 break-words">
              <h2 className="font-semibold">来源与收货快照</h2>
              <p>订单：{shipment.order_code}</p>
              <p>
                客户：{shipment.customer_code} · {shipment.customer_name}
              </p>
              <p>发货仓库：{shipment.warehouse_name}</p>
              <p>发货日期：{shipment.shipping_date}</p>
              <p>
                收货人：{shipment.recipient} · {shipment.recipient_phone}
              </p>
              <p>收货地址：{shipment.delivery_address}</p>
              <p>备注：{shipment.notes || "—"}</p>
              <p>建立时间：{formatTime(shipment.created_at)}</p>
              {shipment.confirmed_at && (
                <p>确认时间：{formatTime(shipment.confirmed_at)}</p>
              )}
              {shipment.reversal_reason && (
                <p>冲销原因：{shipment.reversal_reason}</p>
              )}
            </section>
            <section className="space-y-3">
              <h2 className="font-semibold">实际发货明细</h2>
              {shipment.lines.map((line) => (
                <div
                  className="rounded-lg border p-4 space-y-2 break-words"
                  key={line.id}
                >
                  <p>
                    {line.item_code} · {line.item_name}
                  </p>
                  <p>规格：{line.specification || "—"}</p>
                  <p>
                    本单数量：{decimalText(line.quantity)} {line.unit_name}
                  </p>
                </div>
              ))}
            </section>
            {message && <p role="status">{message}</p>}
            {shipment.status === "draft" &&
              can(context, "shipments.confirm") && (
                <Button
                  disabled={busy}
                  onClick={() => run("confirm", shipment)}
                >
                  确认实际发货
                </Button>
              )}
            {((shipment.status === "draft" &&
              can(context, "shipments.create")) ||
              (shipment.status === "confirmed" &&
                can(context, "shipments.reverse"))) && (
              <form
                className="rounded-lg border p-4 space-y-3"
                onSubmit={(e) => {
                  e.preventDefault()
                  run(
                    shipment.status === "draft" ? "cancel" : "reverse",
                    shipment,
                  )
                }}
              >
                <TextField
                  label={
                    shipment.status === "draft"
                      ? "发货取消原因"
                      : "发货冲销原因"
                  }
                  required
                  maxLength={500}
                  value={reason}
                  onChange={setReason}
                />
                <Button type="submit" variant="outline" disabled={busy}>
                  {shipment.status === "draft"
                    ? "取消发货草稿"
                    : "冲销实际发货"}
                </Button>
                <p className="text-sm text-muted-foreground">
                  冲销恢复库存和待发数量，保留原单及流水；历史关联限制由服务器校验。
                </p>
              </form>
            )}
            <Logistics shipmentId={shipment.id} />
            <BusinessFiles
              kind="shipment"
              objectId={shipment.id}
              writable={
                shipment.status === "draft" && can(context, "shipments.create")
              }
            />
            <section className="space-y-3">
              <h2 className="font-semibold">发货操作历史</h2>
              {audit.error && <p role="alert">{errorText(audit.error)}</p>}
              {audit.data?.map((event) => {
                const change = event.changes.status as
                  | { before?: string; after?: string }
                  | undefined
                const reason = event.changes.reason as
                  | { after?: string }
                  | undefined
                return (
                  <div
                    key={event.id}
                    className="rounded-lg border p-3 space-y-2"
                  >
                    <p>
                      {actions[event.action] || "发货业务操作"} ·{" "}
                      {event.result === "success" ? "成功" : "失败"}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      {formatTime(event.occurred_at)}
                    </p>
                    {change && (
                      <p>
                        状态：{states[change.before || ""] || "无"} →{" "}
                        {states[change.after || ""] || "无"}
                      </p>
                    )}
                    {reason?.after && <p>原因：{reason.after}</p>}
                  </div>
                )
              })}
            </section>
          </>
        )}
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">销售发货管理</h1>
      {can(context, "shipments.create") && (
        <Button
          onClick={() => navigate({ to: "/shipments", search: { id: "new" } })}
        >
          新建发货单
        </Button>
      )}
      <TextField
        label="搜索发货单编号"
        value={search}
        onChange={(value) => {
          setSearch(value)
          setOffset(0)
        }}
      />
      {list.error && <p role="alert">{errorText(list.error)}</p>}
      <p>共 {list.data?.count || 0} 张授权发货单</p>
      <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
        <table className="w-full text-sm">
          <thead className="bg-muted/60 text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2.5 text-left font-medium">发货单号</th>
              <th className="px-4 py-2.5 text-left font-medium">关联订单</th>
              <th className="px-4 py-2.5 text-left font-medium">客户</th>
              <th className="px-4 py-2.5 text-left font-medium">发货仓</th>
              <th className="px-4 py-2.5 text-left font-medium">发货日期</th>
              <th className="px-4 py-2.5 text-left font-medium">状态</th>
              <th className="px-4 py-2.5 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(list.data?.data ?? []).map((shipment) => (
              <tr key={shipment.id} className="hover:bg-accent/40">
                <td className="px-4 py-3 font-medium whitespace-nowrap">
                  {shipment.code}
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {shipment.order_code}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  {shipment.customer_name}
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {shipment.warehouse_name}
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                  {shipment.shipping_date}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  <span
                    className={
                      shipment.status === "confirmed"
                        ? "rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs whitespace-nowrap text-primary"
                        : shipment.status === "cancelled"
                          ? "rounded-md border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-xs text-destructive"
                          : "rounded-md border bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                    }
                  >
                    {states[shipment.status] ?? shipment.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setMessage("")
                      navigate({
                        to: "/shipments",
                        search: { id: shipment.id },
                      })
                    }}
                  >
                    查看 / 登记
                  </Button>
                </td>
              </tr>
            ))}
            {list.data && list.data.data.length === 0 && (
              <tr>
                <td
                  colSpan={7}
                  className="px-4 py-10 text-center text-sm text-muted-foreground"
                >
                  暂无授权发货单。可在订单确认后由仓库建立发货单。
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

function ShipmentForm({
  onSaved,
  onCancel,
}: {
  onSaved: (shipment: ShipmentView) => Promise<void>
  onCancel: () => void
}) {
  const [search, setSearch] = useState("")
  const options = useQuery({
    queryKey: ["shipment-options", search],
    queryFn: async () =>
      (await ShippingService.options({ query: { search } })).data,
  })
  const [data, setData] = useState<ShipmentCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    order_id: "",
    warehouse_id: "",
    shipping_date: new Date().toLocaleDateString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }),
    notes: "",
    lines: [],
  })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const source = options.data?.orders.find(
    (order) => order.id === data.order_id,
  )
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        if (!data.lines.length) {
          setError("请至少选择一条发货明细")
          return
        }
        setBusy(true)
        setError("")
        try {
          await onSaved((await ShippingService.create({ body: data })).data)
        } catch (error) {
          setError(errorText(error))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">新建销售发货单</h1>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="发货单编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="查找发货来源订单"
        value={search}
        onChange={(value) => {
          setSearch(value)
          setData({ ...data, order_id: "", lines: [] })
        }}
      />
      <Field label="发货来源订单">
        <select
          className={selectClass}
          required
          value={data.order_id}
          onChange={(e) =>
            setData({ ...data, order_id: e.target.value, lines: [] })
          }
        >
          <option value="">请选择已确认的授权订单</option>
          {options.data?.orders.map((order) => (
            <option key={order.id} value={order.id}>
              {order.code} · {order.customer_name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="实际发货仓库">
        <select
          className={selectClass}
          required
          value={data.warehouse_id}
          onChange={(e) => setData({ ...data, warehouse_id: e.target.value })}
        >
          <option value="">请选择仓库</option>
          {options.data?.warehouses.map((warehouse) => (
            <option key={warehouse.id} value={warehouse.id}>
              {warehouse.name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="实际发货日期"
        type="date"
        required
        value={data.shipping_date}
        onChange={(shipping_date) => setData({ ...data, shipping_date })}
      />
      <p className="text-sm text-muted-foreground">
        收货人、电话及地址从已确认订单保存只读快照，建立草稿后核对；仓库不能改写交易收货信息。
      </p>
      <h2 className="font-semibold">选择本次发货明细</h2>
      {source?.fulfillment.map((line) => {
        const selected = data.lines.find(
          (row) => row.order_line_id === line.order_line_id,
        )
        return (
          <section
            className="rounded-lg border p-4 space-y-3"
            key={line.order_line_id}
          >
            <label className="flex gap-2">
              <input
                type="checkbox"
                checked={Boolean(selected)}
                onChange={(e) =>
                  setData({
                    ...data,
                    lines: e.target.checked
                      ? [
                          ...data.lines,
                          { order_line_id: line.order_line_id, quantity: "1" },
                        ]
                      : data.lines.filter(
                          (row) => row.order_line_id !== line.order_line_id,
                        ),
                  })
                }
              />
              <span>
                选择发货{line.item_code} · {line.item_name}
              </span>
            </label>
            <p className="text-sm">
              订单数量 {decimalText(line.ordered)} · 已发{" "}
              {decimalText(line.shipped)} · 剩余待发{" "}
              {decimalText(line.remaining)} {line.unit_name}
            </p>
            {selected && (
              <TextField
                label={`本次发货数量${line.item_code}`}
                required
                value={String(selected.quantity)}
                onChange={(quantity) =>
                  setData({
                    ...data,
                    lines: data.lines.map((row) =>
                      row.order_line_id === line.order_line_id
                        ? { ...row, quantity }
                        : row,
                    ),
                  })
                }
              />
            )}
          </section>
        )
      })}
      <TextField
        label="发货备注"
        maxLength={2000}
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          保存发货草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑
        </Button>
      </div>
    </form>
  )
}
