import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  CatalogService,
  type FinishedReceiptCreate,
  type MaterialCreate,
  ProductionService,
  type RecordCreate,
  type WorkOrderCreate,
  type WorkView,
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
import { AuditSummary } from "./AuditSummary"
import { BusinessFiles } from "./BusinessFiles"
import { stockKind, stockStatus } from "./Inventory"

export const productionStatus: Record<string, string> = {
  draft: "草稿",
  released: "已下达",
  in_progress: "生产中",
  partial: "部分完成",
  completed: "已完成",
  cancelled: "已取消",
}
export function Production() {
  const { data: context } = useEnterprise()
  const { id } = useSearch({ from: "/_layout/production" })
  const nav = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const [material, setMaterial] = useState(false)
  const [entry, setEntry] = useState<"record" | "receipt" | null>(null)
  const [reason, setReason] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "production.read")
  const works = useQuery({
    queryKey: ["production", search, offset],
    queryFn: async () =>
      (await ProductionService.works({ query: { search, offset, limit: 10 } }))
        .data,
    enabled: allowed && !id,
  })
  const detail = useQuery({
    queryKey: ["work-order", id],
    queryFn: async () =>
      (await ProductionService.detail({ path: { work_order_id: id! } })).data,
    enabled: allowed && Boolean(id) && id !== "new",
  })
  const audit = useQuery({
    queryKey: ["production-audit", id],
    queryFn: async () =>
      (await ProductionService.workAudit({ path: { work_order_id: id! } }))
        .data,
    enabled: allowed && Boolean(id) && id !== "new" && Boolean(detail.data),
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
  if (!allowed) return <p role="alert">没有生产业务访问权限</p>
  if (id === "new")
    return (
      <WorkForm
        defaultOwner={context.employee?.id || ""}
        onSaved={async (id) => {
          await qc.invalidateQueries()
          nav({ to: "/production", search: { id } })
        }}
        onCancel={() => nav({ to: "/production", search: {} })}
      />
    )
  if (id) {
    const work = detail.data
    if (entry && work)
      return (
        <ExecutionForm
          work={work}
          kind={entry}
          onDone={async () => {
            setEntry(null)
            await qc.invalidateQueries()
          }}
        />
      )
    if (material && work)
      return (
        <MaterialForm
          work={work}
          onDone={async () => {
            setMaterial(false)
            await qc.invalidateQueries()
          }}
        />
      )
    return (
      <div className="space-y-5">
        <Button
          variant="outline"
          onClick={() => {
            setMessage("")
            nav({ to: "/production", search: {} })
          }}
        >
          返回生产列表
        </Button>
        {detail.error && <p role="alert">{errorText(detail.error)}</p>}
        {work && (
          <>
            <h1 className="text-2xl font-semibold">生产工单详情</h1>
            <p>
              {work.code} · {productionStatus[work.status]}
            </p>
            <section className="border rounded-lg p-4 space-y-2">
              <p>
                {work.item_code} · {work.item_name} · {work.specification}
              </p>
              <p>
                计划生产：{decimalText(work.planned_quantity)} {work.unit_name}
              </p>
              <p data-testid="production-actual">
                实际合格完成：{decimalText(work.completed_quantity)}{" "}
                {work.unit_name}；实际入库：
                {decimalText(work.received_quantity)} {work.unit_name}
              </p>
              <p>
                累计不合格：{decimalText(work.rejected_quantity)}{" "}
                {work.unit_name}
              </p>
              <p>
                入库进度：
                {String(work.received_quantity) === "0.0000" ||
                String(work.received_quantity) === "0"
                  ? "未入库"
                  : String(work.received_quantity) ===
                      String(work.completed_quantity)
                    ? "合格品已全部入库"
                    : "部分入库"}
              </p>
              <p>
                计划：{work.start_date} 至 {work.due_date}
              </p>
              <p>来源订单：{work.order_code}</p>
              <p>
                责任部门：{work.department_name} · 责任员工：{work.owner_name}
              </p>
              <p>备注：{work.notes || "—"}</p>
            </section>
            {message && <p role="status">{message}</p>}
            {work.status === "draft" && can(context, "production.manage") && (
              <Button
                disabled={busy}
                onClick={() =>
                  run(() =>
                    ProductionService.change({
                      path: { work_order_id: id, action: "release" },
                      body: { version: work.version },
                    }),
                  )
                }
              >
                下达生产工单
              </Button>
            )}
            {["released", "in_progress", "partial", "completed"].includes(
              work.status,
            ) &&
              can(context, "production.manage") && (
                <Button onClick={() => setMaterial(true)}>
                  登记领料或退料
                </Button>
              )}
            {["released", "in_progress", "partial"].includes(work.status) &&
              can(context, "production.record") && (
                <Button onClick={() => setEntry("record")}>登记生产记录</Button>
              )}
            {["partial", "completed", "in_progress"].includes(work.status) &&
              can(context, "production.manage") && (
                <Button variant="outline" onClick={() => setEntry("receipt")}>
                  申请成品入库
                </Button>
              )}
            {work.status !== "cancelled" &&
              can(context, "production.manage") && (
                <form
                  className="border rounded-lg p-4 space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault()
                    run(() =>
                      ProductionService.change({
                        path: { work_order_id: id, action: "cancel" },
                        body: { version: work.version, reason },
                      }),
                    )
                  }}
                >
                  <TextField
                    label="工单取消原因"
                    required
                    value={reason}
                    onChange={setReason}
                  />
                  <Button variant="outline" disabled={busy} type="submit">
                    取消生产工单
                  </Button>
                  <p className="text-sm text-muted-foreground">
                    有库存或生产历史时禁止直接取消。
                  </p>
                </form>
              )}
            <h2 className="font-semibold">领退料与成品入库单据</h2>
            {work.documents.map((doc) => (
              <section key={doc.id} className="border rounded-lg p-4 space-y-3">
                <h3>
                  {doc.code} · {stockKind[doc.kind]} · {stockStatus[doc.status]}
                </h3>
                <p>{doc.source_description}</p>
                {doc.lines.map((line) => (
                  <p key={line.id}>
                    {line.item_code} · {line.item_name} ·{" "}
                    {decimalText(line.quantity)} {line.unit_name}
                  </p>
                ))}
                {doc.status === "draft" &&
                  can(
                    context,
                    doc.kind === "material_issue"
                      ? "inventory.issue"
                      : "inventory.receipt",
                  ) && (
                    <Button
                      disabled={busy}
                      onClick={() =>
                        run(() =>
                          ProductionService.postStock({
                            path: { document_id: doc.id, action: "confirm" },
                            body: { version: doc.version },
                          }),
                        )
                      }
                    >
                      确认{doc.code}
                    </Button>
                  )}
                {doc.status === "confirmed" &&
                  can(context, "inventory.reverse") && (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => {
                        const reason = window.prompt("填写本次冲销原因")
                        if (reason)
                          run(() =>
                            ProductionService.postStock({
                              path: { document_id: doc.id, action: "reverse" },
                              body: { version: doc.version, reason },
                            }),
                          )
                      }}
                    >
                      冲销{doc.code}
                    </Button>
                  )}
              </section>
            ))}
            <h2 className="font-semibold">实际生产记录</h2>
            {!work.records.length && <p>尚无实际生产记录</p>}
            {work.records.map((r) => (
              <section key={r.id} className="border rounded-lg p-4 space-y-2">
                <p>
                  {r.production_date} · 本次合格 {decimalText(r.good_quantity)}{" "}
                  · 不合格 {decimalText(r.rejected_quantity)} {work.unit_name}
                </p>
                <p>
                  累计合格 {decimalText(r.cumulative_good)} {work.unit_name} ·
                  登记时间 {formatTime(r.created_at)}
                </p>
                <p>执行员工：{r.executor_name}</p>
                <p>{r.notes || "—"}</p>
                <BusinessFiles
                  kind="production_record"
                  objectId={r.id}
                  writable={can(context, "production.record")}
                />
              </section>
            ))}
            <h2 className="font-semibold">生产及库存操作历史</h2>
            {audit.data?.map((event) => (
              <AuditSummary
                key={event.id}
                event={event}
                actorName={
                  event.actor_id === context.employee?.user_id
                    ? context.employee.name
                    : `账号 ${event.actor_id || "未知"}`
                }
              />
            ))}
          </>
        )}
      </div>
    )
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">轻量生产工单</h1>
      {can(context, "production.manage") && (
        <Button
          onClick={() => nav({ to: "/production", search: { id: "new" } })}
        >
          新建生产工单
        </Button>
      )}
      <TextField
        label="搜索生产工单编号"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      {works.error && <p role="alert">{errorText(works.error)}</p>}
      <p>共 {works.data?.count || 0} 张授权工单</p>
      {works.data?.data.map((work) => (
        <button
          type="button"
          key={work.id}
          className="w-full text-left border rounded-lg p-4"
          onClick={() => nav({ to: "/production", search: { id: work.id } })}
        >
          {work.code} · {work.item_name} · {productionStatus[work.status]}
        </button>
      ))}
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
          disabled={!works.data || offset + 10 >= works.data.count}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function ExecutionForm({
  work,
  kind,
  onDone,
}: {
  work: WorkView
  kind: "record" | "receipt"
  onDone: () => Promise<void>
}) {
  const options = useQuery({
    queryKey: ["execution-options"],
    queryFn: async () => (await ProductionService.options()).data,
    enabled: kind === "receipt",
  })
  const today = new Date().toLocaleDateString("sv-SE", {
    timeZone: "Asia/Shanghai",
  })
  const [record, setRecord] = useState<RecordCreate>({
    request_id: crypto.randomUUID(),
    production_date: today,
    good_quantity: "1",
    rejected_quantity: "0",
    notes: "",
  })
  const [receipt, setReceipt] = useState<FinishedReceiptCreate>({
    request_id: crypto.randomUUID(),
    code: "",
    warehouse_id: "",
    business_date: today,
    quantity: "1",
    source_description: "",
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
          if (kind === "record")
            await ProductionService.addRecord({
              path: { work_order_id: work.id },
              body: record,
            })
          else
            await ProductionService.requestReceipt({
              path: { work_order_id: work.id },
              body: receipt,
            })
          await onDone()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {kind === "record" ? "登记实际生产" : "申请成品入库"}
      </h1>
      <p>
        {work.code} · {work.item_name} · 合格完成{" "}
        {decimalText(work.completed_quantity)} · 已入库{" "}
        {decimalText(work.received_quantity)} {work.unit_name}
      </p>
      <p>生产记录不增加库存；成品入库经仓库确认后才增加实际库存。</p>
      {error && <p role="alert">{error}</p>}
      {kind === "record" ? (
        <>
          <TextField
            label="生产记录日期"
            type="date"
            required
            value={record.production_date}
            onChange={(production_date) =>
              setRecord({ ...record, production_date })
            }
          />
          <TextField
            label="本次合格数量"
            required
            value={String(record.good_quantity)}
            onChange={(good_quantity) =>
              setRecord({ ...record, good_quantity })
            }
          />
          <TextField
            label="本次不合格数量"
            required
            value={String(record.rejected_quantity)}
            onChange={(rejected_quantity) =>
              setRecord({ ...record, rejected_quantity })
            }
          />
          <TextField
            label="生产记录备注"
            value={record.notes || ""}
            onChange={(notes) => setRecord({ ...record, notes })}
          />
        </>
      ) : (
        <>
          <TextField
            label="成品入库单编号"
            required
            value={receipt.code}
            onChange={(code) => setReceipt({ ...receipt, code })}
          />
          <Field label="成品入库仓库">
            <select
              required
              className={selectClass}
              value={receipt.warehouse_id}
              onChange={(e) =>
                setReceipt({ ...receipt, warehouse_id: e.target.value })
              }
            >
              <option value="">请选择成品仓或综合仓</option>
              {options.data?.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </Field>
          <TextField
            label="成品入库日期"
            type="date"
            required
            value={receipt.business_date}
            onChange={(business_date) =>
              setReceipt({ ...receipt, business_date })
            }
          />
          <TextField
            label="本次成品入库数量"
            required
            value={String(receipt.quantity)}
            onChange={(quantity) => setReceipt({ ...receipt, quantity })}
          />
          <TextField
            label="成品入库说明"
            required
            value={receipt.source_description}
            onChange={(source_description) =>
              setReceipt({ ...receipt, source_description })
            }
          />
        </>
      )}
      <div className="flex flex-wrap gap-3">
        <Button disabled={busy} type="submit">
          {kind === "record" ? "保存生产记录" : "提交成品入库申请"}
        </Button>
        <Button type="button" variant="outline" onClick={() => onDone()}>
          返回生产工单
        </Button>
      </div>
    </form>
  )
}

function WorkForm({
  defaultOwner,
  onSaved,
  onCancel,
}: {
  defaultOwner: string
  onSaved: (id: string) => Promise<void>
  onCancel: () => void
}) {
  const [search, setSearch] = useState("")
  const options = useQuery({
    queryKey: ["production-options", search],
    queryFn: async () =>
      (await ProductionService.options({ query: { search } })).data,
  })
  const [data, setData] = useState<WorkOrderCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    order_line_id: "",
    quantity: "1",
    start_date: new Date().toLocaleDateString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }),
    due_date: new Date().toLocaleDateString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }),
    owner_id: defaultOwner,
    notes: "",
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
          const r = await ProductionService.create({ body: data })
          await onSaved(r.data.id)
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">新建生产工单</h1>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="生产工单编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField label="查找来源订单编号" value={search} onChange={setSearch} />
      <Field label="来源订单明细">
        <select
          className={selectClass}
          required
          value={data.order_line_id}
          onChange={(e) => setData({ ...data, order_line_id: e.target.value })}
        >
          <option value="">请选择来源</option>
          {options.data?.lines.map((line) => (
            <option key={line.order_line_id} value={line.order_line_id}>
              {line.order_code} · {line.item_code} · 可分配{" "}
              {decimalText(line.remaining)} {line.unit_name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="计划生产数量"
        required
        value={String(data.quantity)}
        onChange={(quantity) => setData({ ...data, quantity })}
      />
      <TextField
        label="计划开始日期"
        type="date"
        required
        value={data.start_date}
        onChange={(start_date) => setData({ ...data, start_date })}
      />
      <TextField
        label="计划完成日期"
        type="date"
        required
        value={data.due_date}
        onChange={(due_date) => setData({ ...data, due_date })}
      />
      <Field label="生产责任人">
        <select
          className={selectClass}
          required
          value={data.owner_id}
          onChange={(e) => setData({ ...data, owner_id: e.target.value })}
        >
          <option value="">请选择责任人</option>
          {options.data?.employees.map((e) => (
            <option key={e.id} value={e.id}>
              {e.name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="生产备注"
        maxLength={2000}
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          保存生产草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑
        </Button>
      </div>
    </form>
  )
}

function MaterialForm({
  work,
  onDone,
}: {
  work: WorkView
  onDone: () => Promise<void>
}) {
  const options = useQuery({
    queryKey: ["material-options"],
    queryFn: async () => (await ProductionService.options()).data,
  })
  const [search, setSearch] = useState("")
  const items = useQuery({
    queryKey: ["material-items", search],
    queryFn: async () =>
      (
        await CatalogService.items({
          query: { search, active: true, limit: 100 },
        })
      ).data,
  })
  const [data, setData] = useState<MaterialCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    warehouse_id: "",
    kind: "material_issue",
    business_date: new Date().toLocaleDateString("sv-SE", {
      timeZone: "Asia/Shanghai",
    }),
    source_description: "",
    original_issue_id: null,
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
          await ProductionService.materials({
            path: { work_order_id: work.id },
            body: data,
          })
          await onDone()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">生产领退料申请</h1>
      <p>由仓库授权人员确认后才发生实际库存变动。</p>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="领退料单编号"
        required
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <Field label="领退料类型">
        <select
          className={selectClass}
          value={data.kind}
          onChange={(e) =>
            setData({ ...data, kind: e.target.value as MaterialCreate["kind"] })
          }
        >
          <option value="material_issue">领料</option>
          <option value="material_return">退料</option>
        </select>
      </Field>
      {data.kind === "material_return" && (
        <Field label="原领料单">
          <select
            className={selectClass}
            required
            value={data.original_issue_id || ""}
            onChange={(e) => {
              const original = work.documents.find(
                (d) => d.id === e.target.value,
              )
              setData({
                ...data,
                original_issue_id: e.target.value,
                warehouse_id: original?.warehouse_id || "",
              })
            }}
          >
            <option value="">请选择原领料单</option>
            {work.documents
              .filter(
                (d) => d.kind === "material_issue" && d.status === "confirmed",
              )
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code}
                </option>
              ))}
          </select>
        </Field>
      )}
      <Field label="领退料仓库">
        <select
          className={selectClass}
          required
          disabled={data.kind === "material_return"}
          value={data.warehouse_id}
          onChange={(e) => setData({ ...data, warehouse_id: e.target.value })}
        >
          <option value="">请选择仓库</option>
          {options.data?.warehouses.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="领退料说明"
        required
        value={data.source_description}
        onChange={(source_description) =>
          setData({ ...data, source_description })
        }
      />
      <TextField label="查找生产材料" value={search} onChange={setSearch} />
      {data.lines.map((line, index) => (
        <div className="grid gap-3 sm:grid-cols-2" key={index}>
          <Field label={`生产材料${index + 1}`}>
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
              <option value="">请选择材料</option>
              {items.data?.data
                .filter((i) => i.is_stocked && i.is_production)
                .map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.code} · {i.name}
                  </option>
                ))}
            </select>
          </Field>
          <TextField
            label={`领退料数量${index + 1}`}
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
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          提交领退料申请
        </Button>
        <Button type="button" variant="outline" onClick={() => onDone()}>
          返回工单
        </Button>
      </div>
    </form>
  )
}
