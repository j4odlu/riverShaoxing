import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  CatalogService,
  InventoryService,
  type StockCreate,
  type Warehouse,
  type WarehouseInput,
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

export const stockKind: Record<string, string> = {
  receipt: "材料入库",
  sales_issue: "销售出库",
  adjust_in: "调整增加",
  adjust_out: "调整减少",
  material_issue: "生产领料",
  material_return: "生产退料",
  finished_receipt: "完工入库",
  reversal: "冲销",
}
export const stockStatus: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  reversed: "已冲销",
  cancelled: "已取消",
}
export function Inventory() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const { id } = useSearch({ from: "/_layout/inventory" })
  const nav = useNavigate()
  const [tab, setTab] = useState("documents")
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const [reason, setReason] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const [warehouseEdit, setWarehouseEdit] = useState<Warehouse | "new" | null>(
    null,
  )
  const allowed = can(context, "inventory.read")
  const warehouses = useQuery({
    queryKey: ["warehouses"],
    queryFn: async () => (await InventoryService.warehouses()).data,
    enabled: allowed,
  })
  const docs = useQuery({
    queryKey: ["stock-documents", search, offset],
    queryFn: async () =>
      (
        await InventoryService.documents({
          query: { search, offset, limit: 10 },
        })
      ).data,
    enabled: allowed && !id && tab === "documents",
  })
  const detail = useQuery({
    queryKey: ["stock-document", id],
    queryFn: async () =>
      (await InventoryService.document({ path: { document_id: id! } })).data,
    enabled: allowed && Boolean(id) && id !== "new",
  })
  const balances = useQuery({
    queryKey: ["stock-balances", search, offset],
    queryFn: async () =>
      (
        await InventoryService.balances({
          query: { search, offset, limit: 20 },
        })
      ).data,
    enabled: allowed && tab === "balances" && !id,
  })
  const ledger = useQuery({
    queryKey: ["stock-ledger", offset],
    queryFn: async () =>
      (await InventoryService.ledger({ query: { offset, limit: 20 } })).data,
    enabled: allowed && tab === "ledger" && !id,
  })
  const report = useQuery({
    queryKey: ["stock-reconcile"],
    queryFn: async () => (await InventoryService.reconcile()).data,
    enabled: allowed && tab === "reconcile" && !id,
  })
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return
    setBusy(true)
    try {
      await fn()
      await qc.invalidateQueries()
      setMessage("操作成功")
    } catch (e) {
      setMessage(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有库存访问权限</p>
  if (warehouseEdit)
    return (
      <WarehouseForm
        existing={warehouseEdit === "new" ? undefined : warehouseEdit}
        onDone={async () => {
          setWarehouseEdit(null)
          await qc.invalidateQueries()
        }}
      />
    )
  if (id === "new")
    return (
      <StockForm
        warehouses={warehouses.data || []}
        allowAdjust={can(context, "inventory.adjust")}
        allowReceipt={can(context, "inventory.receipt")}
        onSaved={async (savedId) => {
          await qc.invalidateQueries()
          nav({ to: "/inventory", search: { id: savedId } })
        }}
        onCancel={() => nav({ to: "/inventory", search: {} })}
      />
    )
  if (id) {
    const doc = detail.data
    return (
      <div className="space-y-4">
        <Button
          variant="outline"
          onClick={() => {
            setMessage("")
            nav({ to: "/inventory", search: {} })
          }}
        >
          返回库存业务
        </Button>
        {detail.error && <p role="alert">{errorText(detail.error)}</p>}
        {doc && (
          <>
            <h1 className="text-2xl font-semibold">库存业务单据</h1>
            <p>
              {doc.code} · {stockKind[doc.kind]} · {stockStatus[doc.status]}
            </p>
            <p>
              仓库：
              {warehouses.data?.find((w) => w.id === doc.warehouse_id)?.name} ·
              业务日期：{doc.business_date}
            </p>
            <p>来源及原因：{doc.source_description}</p>
            {doc.work_order_id && (
              <Link
                className="underline"
                to="/production"
                search={{ id: doc.work_order_id }}
              >
                查看来源生产工单及确认操作
              </Link>
            )}
            {doc.shipment_id && (
              <Link
                className="underline block"
                to="/shipments"
                search={{ id: doc.shipment_id }}
              >
                查看来源发货单及履约操作
              </Link>
            )}
            <p>经办时间：{formatTime(doc.created_at)}</p>
            {doc.reversal_reason && <p>冲销原因：{doc.reversal_reason}</p>}
            {doc.lines.map((line) => (
              <p className="border rounded-lg p-3" key={line.id}>
                {line.item_code} · {line.item_name} ·{" "}
                {decimalText(line.quantity)} {line.unit_name}
              </p>
            ))}
            {message && <p role="status">{message}</p>}
            {doc.status === "draft" &&
              ["receipt", "adjust_in", "adjust_out"].includes(doc.kind) &&
              can(
                context,
                doc.kind === "receipt"
                  ? "inventory.receipt"
                  : "inventory.adjust",
              ) && (
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(() =>
                      InventoryService.confirm({
                        path: { document_id: id },
                        body: { version: doc.version },
                      }),
                    )
                  }
                >
                  确认库存单据
                </Button>
              )}
            {doc.status === "confirmed" &&
              ["receipt", "adjust_in", "adjust_out"].includes(doc.kind) &&
              can(context, "inventory.reverse") && (
                <form
                  className="space-y-3 border p-4 rounded-lg"
                  onSubmit={(e) => {
                    e.preventDefault()
                    run(() =>
                      InventoryService.reverse({
                        path: { document_id: id },
                        body: { version: doc.version, reason },
                      }),
                    )
                  }}
                >
                  <TextField
                    label="冲销原因"
                    required
                    value={reason}
                    onChange={setReason}
                  />
                  <Button type="submit" disabled={busy} variant="outline">
                    冲销库存单据
                  </Button>
                </form>
              )}
            <BusinessFiles
              kind="stock_document"
              objectId={id}
              writable={
                doc.status === "draft" &&
                can(
                  context,
                  doc.kind === "receipt"
                    ? "inventory.receipt"
                    : "inventory.adjust",
                )
              }
            />
          </>
        )}
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">仓库与统一库存台账</h1>
      <div className="flex flex-wrap gap-2">
        {Object.entries({
          documents: "入库与调整",
          warehouses: "仓库档案",
          balances: "库存余额",
          ledger: "库存流水",
          reconcile: "库存对账",
        }).map(([key, label]) => (
          <Button
            key={key}
            variant={tab === key ? "default" : "outline"}
            onClick={() => {
              setTab(key)
              setOffset(0)
              setSearch("")
              setMessage("")
            }}
          >
            {label}
          </Button>
        ))}
      </div>
      {tab === "warehouses" ? (
        <>
          {can(context, "inventory.manage") && (
            <Button onClick={() => setWarehouseEdit("new")}>新建仓库</Button>
          )}
          {warehouses.data?.map((w) => (
            <section
              key={w.id}
              className="border rounded-lg p-4 flex justify-between gap-3"
            >
              <div>
                {w.code} · {w.name} · {w.is_active ? "启用" : "停用"}
              </div>
              {can(context, "inventory.manage") && (
                <Button variant="outline" onClick={() => setWarehouseEdit(w)}>
                  编辑{w.code}
                </Button>
              )}
            </section>
          ))}
        </>
      ) : tab === "reconcile" ? (
        <section className="border p-4 rounded-lg">
          <h2 className="font-semibold">库存余额与流水对账</h2>
          <Button variant="outline" onClick={() => report.refetch()}>
            重新对账
          </Button>
          {report.error && <p role="alert">{errorText(report.error)}</p>}
          {report.data && (
            <>
              <p data-testid="stock-reconcile">
                已检查 {report.data.checked} 组库存，差异{" "}
                {report.data.differences.length} 组
              </p>
              {report.data.differences.map((r) => (
                <p key={`${r.warehouse_id}-${r.item_id}`}>
                  余额 {decimalText(r.balance)} / 流水合计{" "}
                  {decimalText(r.ledger_total)}
                </p>
              ))}
            </>
          )}
        </section>
      ) : (
        <>
          {tab !== "ledger" && (
            <TextField
              label={
                tab === "documents"
                  ? "搜索库存单据编号"
                  : "搜索库存物品编号或名称"
              }
              value={search}
              onChange={(v) => {
                setSearch(v)
                setOffset(0)
              }}
            />
          )}{" "}
          {tab === "documents" && (
            <>
              {(can(context, "inventory.receipt") ||
                can(context, "inventory.adjust")) && (
                <Button
                  onClick={() =>
                    nav({ to: "/inventory", search: { id: "new" } })
                  }
                >
                  新建入库或调整
                </Button>
              )}
              {docs.error && <p role="alert">{errorText(docs.error)}</p>}
              <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
                <table className="w-full text-sm">
                  <thead className="bg-muted/60 text-xs text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5 text-left font-medium">单据编号</th>
                      <th className="px-4 py-2.5 text-left font-medium">类型</th>
                      <th className="px-4 py-2.5 text-left font-medium">业务日期</th>
                      <th className="px-4 py-2.5 text-left font-medium">来源</th>
                      <th className="px-4 py-2.5 text-left font-medium">状态</th>
                      <th className="px-4 py-2.5 text-right font-medium">操作</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {(docs.data?.data ?? []).map((doc) => (
                      <tr key={doc.id} className="hover:bg-accent/40">
                        <td className="px-4 py-3 font-medium whitespace-nowrap">
                          {doc.code}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {stockKind[doc.kind] ?? doc.kind}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                          {doc.business_date}
                        </td>
                        <td className="px-4 py-3 text-muted-foreground">
                          {doc.source_description || "—"}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={
                              doc.status === "confirmed"
                                ? "rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs text-primary"
                                : doc.status === "cancelled"
                                  ? "rounded-md border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-xs text-destructive"
                                  : "rounded-md border bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                            }
                          >
                            {stockStatus[doc.status] ?? doc.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() =>
                              nav({ to: "/inventory", search: { id: doc.id } })
                            }
                          >
                            查看 / 确认
                          </Button>
                        </td>
                      </tr>
                    ))}
                    {docs.data && docs.data.data.length === 0 && (
                      <tr>
                        <td
                          colSpan={6}
                          className="px-4 py-10 text-center text-sm text-muted-foreground"
                        >
                          暂无库存单据。可新建入库或调整单，确认后写入库存台账。
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {tab === "balances" && (
            <>
              <p>
                当前按基础单位管理实际数量；尚未启用库存预留，可用量等于实际数量。
              </p>
              {balances.error && (
                <p role="alert">{errorText(balances.error)}</p>
              )}
              {balances.data?.data.map((b) => (
                <section
                  key={`${b.warehouse_id}-${b.item_id}`}
                  className="border rounded-lg p-4"
                >
                  <strong>
                    {b.warehouse_name} · {b.item_code} · {b.item_name}
                  </strong>
                  <p>
                    实际库存：{decimalText(b.quantity)} {b.unit_name}；可用：
                    {decimalText(b.available)} {b.unit_name}
                  </p>
                </section>
              ))}
            </>
          )}
          {tab === "ledger" && (
            <>
              {ledger.error && <p role="alert">{errorText(ledger.error)}</p>}
              {ledger.data?.data.map((r) => (
                <section
                  key={r.id}
                  className="border rounded-lg p-4 space-y-2 break-words"
                >
                  <p>
                    {stockKind[r.business_type]} · 来源单据：{r.source_code}
                  </p>
                  <p>
                    变动：{r.direction === 1 ? "+" : "-"}
                    {decimalText(r.quantity)} {r.unit_name}；变动前{" "}
                    {decimalText(r.before_quantity)} → 变动后{" "}
                    {decimalText(r.after_quantity)}
                  </p>
                  <p>
                    {formatTime(r.occurred_at)} · {r.notes}
                  </p>
                  {r.is_reversal && <p>已关联原流水的冲销记录</p>}
                </section>
              ))}
            </>
          )}
          <div className="flex gap-3">
            <Button
              variant="outline"
              disabled={!offset}
              onClick={() =>
                setOffset(Math.max(0, offset - (tab === "documents" ? 10 : 20)))
              }
            >
              上一页
            </Button>
            <Button
              variant="outline"
              disabled={
                offset + (tab === "documents" ? 10 : 20) >=
                (tab === "documents"
                  ? docs.data?.count || 0
                  : tab === "balances"
                    ? balances.data?.count || 0
                    : ledger.data?.count || 0)
              }
              onClick={() =>
                setOffset(offset + (tab === "documents" ? 10 : 20))
              }
            >
              下一页
            </Button>
          </div>
        </>
      )}
    </div>
  )
}

function StockForm({
  warehouses,
  allowAdjust,
  allowReceipt,
  onSaved,
  onCancel,
}: {
  warehouses: Warehouse[]
  allowAdjust: boolean
  allowReceipt: boolean
  onSaved: (id: string) => Promise<void>
  onCancel: () => void
}) {
  const [search, setSearch] = useState("")
  const items = useQuery({
    queryKey: ["stock-items", search],
    queryFn: async () =>
      (
        await CatalogService.items({
          query: { search, active: true, limit: 100 },
        })
      ).data,
  })
  const [data, setData] = useState<StockCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    warehouse_id: "",
    kind: allowReceipt ? "receipt" : "adjust_in",
    business_date: new Date().toLocaleDateString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }),
    source_description: "",
    lines: [{ item_id: "", quantity: "1" }],
  })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        try {
          const r = await InventoryService.createDocument({ body: data })
          await onSaved(r.data.id)
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">新建库存草稿</h1>
      {error && <p role="alert">{error}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="库存单据编号"
          required
          maxLength={50}
          value={data.code}
          onChange={(code) => setData({ ...data, code })}
        />
        <Field label="库存业务类型">
          <select
            className={selectClass}
            value={data.kind}
            onChange={(e) =>
              setData({ ...data, kind: e.target.value as StockCreate["kind"] })
            }
          >
            {allowReceipt && <option value="receipt">材料入库</option>}
            {allowAdjust && (
              <>
                <option value="adjust_in">调整增加</option>
                <option value="adjust_out">调整减少</option>
              </>
            )}
          </select>
        </Field>
        <Field label="业务仓库">
          <select
            className={selectClass}
            required
            value={data.warehouse_id}
            onChange={(e) => setData({ ...data, warehouse_id: e.target.value })}
          >
            <option value="">请选择仓库</option>
            {warehouses
              .filter((w) => w.is_active)
              .map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code} · {w.name}
                </option>
              ))}
          </select>
        </Field>
        <TextField
          label="库存业务日期"
          required
          type="date"
          value={data.business_date}
          onChange={(business_date) => setData({ ...data, business_date })}
        />
      </div>
      <TextField
        label="来源说明或调整原因"
        required
        maxLength={1000}
        value={data.source_description}
        onChange={(source_description) =>
          setData({ ...data, source_description })
        }
      />
      <TextField label="查找库存物品" value={search} onChange={setSearch} />
      {data.lines.map((line, index) => (
        <div
          className="grid gap-3 sm:grid-cols-2 border p-3 rounded-lg"
          key={index}
        >
          <Field label={`库存物品${index + 1}`}>
            <select
              className={selectClass}
              required
              value={line.item_id}
              onChange={(e) =>
                setData({
                  ...data,
                  lines: data.lines.map((r, i) =>
                    i === index ? { ...r, item_id: e.target.value } : r,
                  ),
                })
              }
            >
              <option value="">请选择物品（使用基础单位）</option>
              {items.data?.data
                .filter((i) => i.is_stocked)
                .map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.code} · {i.name}
                  </option>
                ))}
            </select>
          </Field>
          <TextField
            label={`库存数量${index + 1}`}
            required
            value={String(line.quantity)}
            onChange={(quantity) =>
              setData({
                ...data,
                lines: data.lines.map((r, i) =>
                  i === index ? { ...r, quantity } : r,
                ),
              })
            }
          />
        </div>
      ))}
      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="outline"
          onClick={() =>
            setData({
              ...data,
              lines: [...data.lines, { item_id: "", quantity: "1" }],
            })
          }
        >
          增加库存明细
        </Button>
        <Button type="submit" disabled={busy}>
          保存库存草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑
        </Button>
      </div>
    </form>
  )
}

function WarehouseForm({
  existing,
  onDone,
}: {
  existing?: Warehouse
  onDone: () => Promise<void>
}) {
  const managers = useQuery({
    queryKey: ["warehouse-managers"],
    queryFn: async () =>
      (await InventoryService.managers()).data as {
        id: string
        name: string
      }[],
  })
  const [data, setData] = useState<WarehouseInput>(
    existing
      ? {
          code: existing.code,
          name: existing.name,
          warehouse_type:
            existing.warehouse_type as WarehouseInput["warehouse_type"],
          manager_id: existing.manager_id,
          is_active: existing.is_active,
          notes: existing.notes,
        }
      : {
          code: "",
          name: "",
          warehouse_type: "general",
          manager_id: "",
          is_active: true,
          notes: "",
        },
  )
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        try {
          if (existing)
            await InventoryService.saveWarehouse({
              path: { warehouse_id: existing.id! },
              body: data,
            })
          else await InventoryService.createWarehouse({ body: data })
          await onDone()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">仓库档案</h1>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="仓库编号"
        required
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="仓库名称"
        required
        value={data.name}
        onChange={(name) => setData({ ...data, name })}
      />
      <Field label="仓库类型">
        <select
          className={selectClass}
          value={data.warehouse_type}
          onChange={(e) =>
            setData({
              ...data,
              warehouse_type: e.target
                .value as WarehouseInput["warehouse_type"],
            })
          }
        >
          <option value="raw">原材料仓</option>
          <option value="finished">成品仓</option>
          <option value="general">综合仓</option>
        </select>
      </Field>
      <Field label="仓库负责人">
        <select
          className={selectClass}
          required
          value={data.manager_id}
          onChange={(e) => setData({ ...data, manager_id: e.target.value })}
        >
          <option value="">请选择负责人</option>
          {managers.data?.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
      </Field>
      <label className="flex gap-2">
        <input
          type="checkbox"
          checked={data.is_active}
          onChange={(e) => setData({ ...data, is_active: e.target.checked })}
        />
        启用仓库
      </label>
      <TextField
        label="仓库备注"
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      <div className="flex gap-3">
        <Button disabled={busy} type="submit">
          保存仓库
        </Button>
        <Button variant="outline" type="button" onClick={() => onDone()}>
          返回仓库档案
        </Button>
      </div>
    </form>
  )
}
