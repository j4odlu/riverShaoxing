import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import {
  LogisticsService,
  type TrackingCreate,
  type TrackingView,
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

const states: Record<string, string> = {
  registered: "已登记",
  in_transit: "运输中",
  delivered: "已签收",
  exception: "物流异常",
  cancelled: "已取消",
}

function beijingInput(value?: string | null): string {
  if (!value) return ""
  const parts = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(new Date(value))
  const part = (name: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === name)?.value || ""
  return `${part("year")}-${part("month")}-${part("day")}T${part("hour")}:${part("minute")}`
}
function aware(value: string): string | null {
  return value ? new Date(`${value}:00+08:00`).toISOString() : null
}

export function Logistics({ shipmentId }: { shipmentId: string }) {
  const { data: context } = useEnterprise()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState<TrackingView | "new" | null>(null)
  const entries = useQuery({
    queryKey: ["shipment-logistics", shipmentId],
    queryFn: async () =>
      (
        await LogisticsService.listTracking({
          path: { shipment_id: shipmentId },
        })
      ).data,
  })
  const manage = can(context, "logistics.manage")
  if (editing && manage)
    return (
      <TrackingForm
        shipmentId={shipmentId}
        existing={editing === "new" ? undefined : editing}
        onDone={async () => {
          setEditing(null)
          await queryClient.invalidateQueries()
        }}
        onCancel={() => setEditing(null)}
      />
    )
  return (
    <section className="space-y-4" data-testid="shipment-logistics">
      <h2 className="font-semibold">物流记录与运单</h2>
      <p className="text-sm text-muted-foreground">
        人工登记与更新，可关联多个运单。尚未接入物流平台自动追踪；物流、发货和财务状态分别管理。
      </p>
      {manage && (
        <Button onClick={() => setEditing("new")}>新增物流运单</Button>
      )}
      {entries.error && <p role="alert">{errorText(entries.error)}</p>}
      {!entries.isLoading && !entries.error && !entries.data?.length && (
        <p>暂无物流运单</p>
      )}
      {entries.data?.map((entry) => (
        <article
          className="rounded-lg border p-4 space-y-3 break-words"
          key={entry.id}
        >
          <h3 className="font-semibold">
            {entry.carrier} · {entry.tracking_number} ·{" "}
            {states[entry.status] || entry.status}
          </h3>
          <p>物流联系方式：{entry.contact || "—"}</p>
          <p>交物流时间：{formatTime(entry.shipping_at)}</p>
          <p>预计到达：{formatTime(entry.expected_at)}</p>
          <p>签收时间：{formatTime(entry.signed_at)}</p>
          <p>实际交接记录：{formatTime(entry.handoff_at)}</p>
          <p>状态更新时间：{formatTime(entry.updated_at)}</p>
          <p>物流备注：{entry.notes || "—"}</p>
          {manage && (
            <Button
              variant="outline"
              aria-label={`编辑运单${entry.tracking_number}`}
              onClick={() => setEditing(entry)}
            >
              编辑运单
            </Button>
          )}
          <BusinessFiles
            kind="logistics"
            objectId={entry.id}
            writable={manage && entry.status !== "cancelled"}
          />
          <TrackingHistory trackingId={entry.id} />
        </article>
      ))}
    </section>
  )
}

function TrackingHistory({ trackingId }: { trackingId: string }) {
  const query = useQuery({
    queryKey: ["tracking-history", trackingId],
    queryFn: async () =>
      (
        await LogisticsService.trackingAudit({
          path: { tracking_id: trackingId },
        })
      ).data,
  })
  const fields: Record<string, string> = {
    carrier: "物流公司",
    tracking_number: "运单编号",
    contact: "物流联系方式",
    status: "物流状态",
    shipping_at: "交物流时间",
    expected_at: "预计到达时间",
    signed_at: "签收时间",
    notes: "物流备注",
    reason: "修改原因",
    filename: "附件名称",
    size: "附件字节数",
  }
  const value = (field: string, raw: unknown) =>
    raw === null || raw === undefined || raw === ""
      ? "无"
      : field.endsWith("_at") && typeof raw === "string"
        ? formatTime(raw)
        : field === "status"
          ? states[String(raw)] || "物流状态更新"
          : String(raw)
  return (
    <section className="space-y-2">
      <h4 className="font-semibold">运单更新历史</h4>
      {query.error && <p role="alert">{errorText(query.error)}</p>}
      {query.data?.map((event) => (
        <div key={event.id} className="rounded border p-3 space-y-1 text-sm">
          <p>
            {event.action === "attachment.upload"
              ? "上传物流凭证"
              : "更新物流信息"}{" "}
            · {formatTime(event.occurred_at)} ·{" "}
            {event.result === "success" ? "更新成功" : "更新失败"}
          </p>
          {Object.entries(event.changes)
            .filter(([field]) => field in fields)
            .map(([field, raw]) => {
              const change = raw as { before: unknown; after: unknown }
              return (
                <p className="break-words" key={field}>
                  {fields[field]}：{value(field, change.before)} →{" "}
                  {value(field, change.after)}
                </p>
              )
            })}
        </div>
      ))}
    </section>
  )
}

function TrackingForm({
  shipmentId,
  existing,
  onDone,
  onCancel,
}: {
  shipmentId: string
  existing?: TrackingView
  onDone: () => Promise<void>
  onCancel: () => void
}) {
  const [data, setData] = useState<TrackingCreate>({
    request_id: crypto.randomUUID(),
    carrier: existing?.carrier || "",
    tracking_number: existing?.tracking_number || "",
    contact: existing?.contact || "",
    shipping_at: existing?.shipping_at || null,
    expected_at: existing?.expected_at || null,
    signed_at: existing?.signed_at || null,
    status: (existing?.status as TrackingCreate["status"]) || "registered",
    notes: existing?.notes || "",
  })
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  return (
    <form
      className="rounded-lg border p-4 space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (busy) return
        setBusy(true)
        setError("")
        try {
          if (existing) {
            const { request_id: _requestId, ...values } = data
            await LogisticsService.updateTracking({
              path: { tracking_id: existing.id },
              body: { ...values, version: existing.version, reason },
            })
          } else
            await LogisticsService.createTracking({
              path: { shipment_id: shipmentId },
              body: data,
            })
          await onDone()
        } catch (error) {
          setError(errorText(error))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h2 className="font-semibold">
        {existing ? "编辑物流运单" : "登记物流运单"}
      </h2>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="物流公司"
        required
        maxLength={100}
        value={data.carrier}
        onChange={(carrier) => setData({ ...data, carrier })}
      />
      <TextField
        label="运单编号"
        required
        maxLength={100}
        value={data.tracking_number}
        onChange={(tracking_number) => setData({ ...data, tracking_number })}
      />
      <TextField
        label="物流联系方式"
        maxLength={100}
        value={data.contact || ""}
        onChange={(contact) => setData({ ...data, contact })}
      />
      <Field label="当前物流状态">
        <select
          className={selectClass}
          value={data.status}
          onChange={(e) =>
            setData({
              ...data,
              status: e.target.value as TrackingCreate["status"],
            })
          }
        >
          {Object.entries(states).map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="交物流时间（北京时间）"
        type="datetime-local"
        value={beijingInput(data.shipping_at)}
        onChange={(value) => setData({ ...data, shipping_at: aware(value) })}
      />
      <TextField
        label="预计到达时间（北京时间）"
        type="datetime-local"
        value={beijingInput(data.expected_at)}
        onChange={(value) => setData({ ...data, expected_at: aware(value) })}
      />
      <TextField
        label="签收时间（北京时间）"
        type="datetime-local"
        value={beijingInput(data.signed_at)}
        onChange={(value) => setData({ ...data, signed_at: aware(value) })}
      />
      <TextField
        label="物流备注"
        maxLength={2000}
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      {existing && (
        <TextField
          label="物流修改原因"
          required
          maxLength={500}
          value={reason}
          onChange={setReason}
        />
      )}
      <p className="text-sm text-muted-foreground">
        时间明确按北京时间记录；实际交物流后不得以修改物流字段抹除历史交接。
      </p>
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          {busy ? "保存中…" : "保存物流运单"}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑物流
        </Button>
      </div>
    </form>
  )
}
