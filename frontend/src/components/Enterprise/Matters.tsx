import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import { type MatterCreate, MattersService, type MatterView } from "@/client"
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

const kinds: Record<string, string> = {
  administrative: "行政事项",
  publicity: "宣传协作",
  supervision: "总经办督办",
}
const states: Record<string, string> = {
  draft: "草稿",
  submitted: "待部门接收",
  received: "已接收",
  processing: "处理中",
  completed: "已完成",
  cancelled: "已取消",
  pending: "待接收",
}
const actions: Record<string, string> = {
  submit: "提交事项",
  cancel: "取消草稿",
  receive: "接收事项",
  assign: "改派处理人",
  start: "开始处理",
  progress: "登记处理进展",
  complete: "提交处理结果",
}
const notice =
  "暂定演示功能：仅验证员工提交、部门接收处理及结果回传。正式事项分类、表单、时限及管理制度仍待客户确认。"
type Action =
  | "submit"
  | "cancel"
  | "receive"
  | "assign"
  | "start"
  | "progress"
  | "complete"

export function MatterWorkbench() {
  const { data: context } = useEnterprise()
  const nav = useNavigate()
  const records = useQuery({
    queryKey: ["matter-workbench"],
    queryFn: async () =>
      (
        await MattersService.records({
          query: { mine: true, offset: 0, limit: 5 },
        })
      ).data,
    enabled: can(context, "matters.read"),
  })
  if (!can(context, "matters.read")) return null
  return (
    <section className="space-y-3" data-testid="matter-workbench">
      <h2 className="font-semibold">我的事项（暂定演示功能）</h2>
      {records.error && <p role="alert">{errorText(records.error)}</p>}
      {records.data?.data.map((r) => (
        <Button
          variant="outline"
          className="w-full h-auto whitespace-normal justify-start text-left break-words"
          key={r.id}
          onClick={() => nav({ to: "/matters", search: { id: r.id } })}
        >
          {r.code} · {r.title} · {states[r.status]}
        </Button>
      ))}
      {!records.isLoading && !records.error && !records.data?.count && (
        <p>暂无授权事项</p>
      )}
      <Button
        variant="outline"
        onClick={() => nav({ to: "/matters", search: { mine: true } })}
      >
        查看我的事项
      </Button>
    </section>
  )
}

export function Matters() {
  const route = useSearch({ from: "/_layout/matters" })
  const nav = useNavigate()
  const qc = useQueryClient()
  const { data: context } = useEnterprise()
  const [search, setSearch] = useState("")
  const [kind, setKind] = useState(route.kind || "")
  const [status, setStatus] = useState("")
  const [person, setPerson] = useState(route.mine ? "mine" : "")
  const [dateFrom, setDateFrom] = useState("")
  const [dateTo, setDateTo] = useState("")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const invalidDates = Boolean(dateFrom && dateTo && dateFrom > dateTo)
  const records = useQuery({
    queryKey: [
      "matter-list",
      search,
      kind,
      status,
      person,
      dateFrom,
      dateTo,
      offset,
    ],
    queryFn: async () =>
      (
        await MattersService.records({
          query: {
            search,
            kind: (kind || undefined) as MatterCreate["kind"] | undefined,
            status: status || undefined,
            creator_id:
              person === "created" ? context?.employee?.id : undefined,
            assignee_id:
              person === "assigned" ? context?.employee?.id : undefined,
            mine: person === "mine",
            date_from: dateFrom || undefined,
            date_to: dateTo || undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled:
      can(context, "matters.read") && !route.id && !route.new && !invalidDates,
  })
  const detail = useQuery({
    queryKey: ["matter-detail", route.id],
    queryFn: async () =>
      (await MattersService.detail({ path: { object_id: route.id! } })).data,
    enabled: can(context, "matters.read") && Boolean(route.id),
  })
  const go = (id?: string, create?: boolean) => {
    setEditing(false)
    nav({
      to: "/matters",
      search: {
        id,
        new: create,
        kind: kind || undefined,
        mine: person === "mine" || undefined,
      },
    })
  }
  if (!context) return <p>正在加载…</p>
  if (!can(context, "matters.read")) return <p role="alert">没有事项访问权限</p>
  if (route.new || (editing && detail.data))
    return (
      <MatterForm
        existing={editing ? detail.data : undefined}
        initialKind={kind}
        onCancel={() => (editing ? setEditing(false) : go())}
        onSaved={async (r) => {
          qc.setQueryData(["matter-detail", r.id], r)
          go(r.id)
          await qc.invalidateQueries()
        }}
      />
    )
  if (route.id)
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => go()}>
          返回事项列表
        </Button>
        <h1 className="text-2xl font-semibold">事项详情</h1>
        <p className="text-sm text-muted-foreground">{notice}</p>
        {detail.error && <p role="alert">{errorText(detail.error)}</p>}
        {detail.data && (
          <MatterDetail
            key={detail.data.id}
            record={detail.data}
            onEdit={() => setEditing(true)}
          />
        )}
      </div>
    )
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">部门事项协作</h1>
      <p className="text-sm text-muted-foreground">{notice}</p>
      {can(context, "matters.create") && (
        <Button onClick={() => go(undefined, true)}>新建事项</Button>
      )}
      <TextField
        label="搜索事项编号或标题"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      <div className="grid sm:grid-cols-3 gap-3">
        <Field label="事项类型筛选">
          <select
            className={selectClass}
            value={kind}
            onChange={(e) => {
              setKind(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部演示类型</option>
            {Object.entries(kinds).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="事项状态筛选">
          <select
            className={selectClass}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(states)
              .filter(([key]) => key !== "pending")
              .map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
          </select>
        </Field>
        <Field label="事项人员范围">
          <select
            className={selectClass}
            value={person}
            onChange={(e) => {
              setPerson(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部授权事项</option>
            <option value="mine">我提交、负责或部门接收</option>
            <option value="created">仅我提交</option>
            <option value="assigned">仅我负责处理</option>
          </select>
        </Field>
        <TextField
          label="创建开始日期（北京时间）"
          type="date"
          value={dateFrom}
          onChange={(v) => {
            setDateFrom(v)
            setOffset(0)
          }}
        />
        <TextField
          label="创建结束日期（北京时间）"
          type="date"
          value={dateTo}
          onChange={(v) => {
            setDateTo(v)
            setOffset(0)
          }}
        />
      </div>
      {invalidDates && <p role="alert">开始日期不能晚于结束日期</p>}
      {records.error && <p role="alert">{errorText(records.error)}</p>}
      <p>共 {invalidDates ? "—" : records.data?.count || 0} 条授权事项</p>
      {!invalidDates &&
        records.data?.data.map((r) => (
          <button
            type="button"
            className="w-full rounded-lg border p-4 text-left space-y-2 break-words"
            key={r.id}
            onClick={() => go(r.id)}
          >
            <p className="font-semibold">
              {r.code} · {r.title}
            </p>
            <p>
              {kinds[r.kind]} · {states[r.status]}
              {r.overdue ? " · 已超过期望日期" : ""}
            </p>
            <p>
              {r.creator_name} · {r.department_name || "尚未提交"} ·{" "}
              {r.assignee_name || "尚未接收"}
            </p>
          </button>
        ))}
      {!invalidDates && (
        <Pager
          offset={offset}
          count={records.data?.count || 0}
          onChange={setOffset}
        />
      )}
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
  onChange: (v: number) => void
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
  required = true,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  required?: boolean
}) {
  return (
    <Field label={label}>
      <textarea
        className={`${selectClass} min-h-24`}
        required={required}
        maxLength={8000}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </Field>
  )
}

function MatterForm({
  existing,
  initialKind,
  onCancel,
  onSaved,
}: {
  existing?: MatterView
  initialKind: string
  onCancel: () => void
  onSaved: (r: MatterView) => Promise<void>
}) {
  const { data: context } = useEnterprise()
  const [data, setData] = useState<MatterCreate>({
    code: existing?.code || "",
    request_id: crypto.randomUUID(),
    kind: (existing?.kind ||
      initialKind ||
      "administrative") as MatterCreate["kind"],
    title: existing?.title || "",
    description: existing?.description || "",
    requested_date: existing?.requested_date || null,
  })
  const options = useQuery({
    queryKey: ["matter-routes"],
    queryFn: async () => (await MattersService.options()).data,
  })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  if (!can(context, existing ? "matters.update" : "matters.create"))
    return <p role="alert">没有事项填写权限</p>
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
            ? await MattersService.updateMatter({
                path: { object_id: existing.id },
                body: { ...input, version: existing.version },
              })
            : await MattersService.createMatter({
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
        {existing ? "编辑事项草稿" : "新建部门事项"}
      </h1>
      <p className="text-sm text-muted-foreground">{notice}</p>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="事项编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <Field label="事项类型">
        <select
          className={selectClass}
          value={data.kind}
          onChange={(e) =>
            setData({ ...data, kind: e.target.value as MatterCreate["kind"] })
          }
        >
          {Object.entries(kinds).map(([key, label]) => (
            <option key={key} value={key}>
              {label}（暂定演示）
            </option>
          ))}
        </select>
      </Field>
      <p>
        当前接收部门：
        {options.data?.routes.find((r) => r.kind === data.kind)
          ?.department_name || "尚未配置，请联系管理员"}
      </p>
      <TextField
        label="事项标题"
        required
        maxLength={200}
        value={data.title}
        onChange={(title) => setData({ ...data, title })}
      />
      <LongField
        label="事项详细说明"
        value={data.description}
        onChange={(description) => setData({ ...data, description })}
      />
      <TextField
        label="期望处理日期（可选）"
        type="date"
        value={data.requested_date || ""}
        onChange={(requested_date) =>
          setData({ ...data, requested_date: requested_date || null })
        }
      />
      <p>
        期望日期仅供人工处理参考；超期显示提示，不代表已确认的催办或考核制度。
      </p>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存事项草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑事项
        </Button>
      </div>
    </form>
  )
}

function MatterDetail({
  record,
  onEdit,
}: {
  record: MatterView
  onEdit: () => void
}) {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [reason, setReason] = useState("")
  const [content, setContent] = useState("")
  const [person, setPerson] = useState(record.assignee_id || "")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const owns = context?.is_admin || record.creator_id === context?.employee?.id
  const handling =
    can(context, "matters.work") &&
    ["received", "processing"].includes(record.status)
  const options = useQuery({
    queryKey: ["matter-assignment-options", record.id],
    queryFn: async () =>
      (await MattersService.options({ query: { object_id: record.id } })).data,
    enabled:
      can(context, "matters.assign") &&
      ["received", "processing"].includes(record.status),
  })
  const audit = useQuery({
    queryKey: ["matter-audit", record.id],
    queryFn: async () =>
      (await MattersService.audit({ path: { object_id: record.id } })).data,
  })
  const act = async (action: Action) => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      const response = await MattersService.action({
        path: { object_id: record.id, action },
        body: {
          version: record.version,
          reason: ["cancel", "assign"].includes(action) ? reason : "",
          content: ["progress", "complete"].includes(action) ? content : "",
          assignee_id: action === "assign" ? person || null : undefined,
        },
      })
      if (["cancel", "assign"].includes(action)) setReason("")
      if (["progress", "complete"].includes(action)) setContent("")
      qc.setQueryData(["matter-detail", record.id], response.data)
      await qc.invalidateQueries()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-4 break-words">
      <p className="font-semibold" data-testid="matter-status">
        {record.code} · {states[record.status]}
      </p>
      <h2 className="text-xl font-semibold">{record.title}</h2>
      <p>
        {kinds[record.kind]}（暂定演示） · 提交人：{record.creator_name}
      </p>
      <p>
        创建：{formatTime(record.created_at)} · 最后修改：
        {formatTime(record.updated_at)}
      </p>
      <p>
        提交：{formatTime(record.submitted_at)} · 完成：
        {formatTime(record.completed_at)}
      </p>
      <section
        className="rounded-lg border p-4 space-y-3"
        data-testid="matter-original"
      >
        <h3 className="font-semibold">事项说明</h3>
        <p className="whitespace-pre-wrap">{record.description}</p>
        <p>
          期望处理：{record.requested_date || "未指定"}
          {record.overdue ? " · 已超过期望日期" : ""}
        </p>
      </section>
      <section className="rounded-lg border p-4 space-y-2">
        <h3 className="font-semibold">接收与处理</h3>
        <p>接收部门：{record.department_name || "草稿尚未提交"}</p>
        <p>当前处理人：{record.assignee_name || "尚未接收"}</p>
        <p data-testid="matter-task" data-task-id={record.task_id || undefined}>
          处理任务：
          {record.task_id ? states[record.task_status] || "已建立" : "尚未创建"}
        </p>
        <p className="whitespace-pre-wrap" data-testid="matter-result">
          处理结果：{record.result || "尚未完成"}
        </p>
      </section>
      {error && <p role="alert">{error}</p>}
      {record.status === "draft" && owns && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-3">
            {can(context, "matters.update") && (
              <Button variant="outline" disabled={busy} onClick={onEdit}>
                编辑事项草稿
              </Button>
            )}
            {can(context, "matters.submit") && (
              <Button disabled={busy} onClick={() => act("submit")}>
                提交事项
              </Button>
            )}
          </div>
          {can(context, "matters.update") && (
            <form
              className="space-y-3 rounded-lg border p-4"
              onSubmit={(e) => {
                e.preventDefault()
                act("cancel")
              }}
            >
              <TextField
                label="事项取消原因"
                required
                maxLength={1000}
                value={reason}
                onChange={setReason}
              />
              <Button type="submit" disabled={busy} variant="outline">
                取消事项草稿
              </Button>
            </form>
          )}
        </div>
      )}
      {record.status === "submitted" &&
        can(context, "matters.receive") &&
        can(context, "matters.work") && (
          <Button disabled={busy} onClick={() => act("receive")}>
            接收并由我处理
          </Button>
        )}
      {can(context, "matters.assign") &&
        ["received", "processing"].includes(record.status) && (
          <form
            className="space-y-3 rounded-lg border p-4"
            onSubmit={(e) => {
              e.preventDefault()
              act("assign")
            }}
          >
            <h3 className="font-semibold">同部门改派</h3>
            {options.error && <p role="alert">{errorText(options.error)}</p>}
            <Field label="事项改派处理人">
              <select
                className={selectClass}
                required
                value={person}
                onChange={(e) => setPerson(e.target.value)}
              >
                <option value="">请选择接收部门人员</option>
                {options.data?.people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </Field>
            <TextField
              label="事项改派原因"
              required
              maxLength={1000}
              value={reason}
              onChange={setReason}
            />
            <Button type="submit" disabled={busy}>
              确认改派处理人
            </Button>
          </form>
        )}
      {handling && (
        <section className="rounded-lg border p-4 space-y-3">
          <h3 className="font-semibold">事项处理</h3>
          {record.status === "received" && (
            <Button disabled={busy} onClick={() => act("start")}>
              开始处理事项
            </Button>
          )}
          <LongField
            label="事项处理进展或结果"
            value={content}
            onChange={setContent}
          />
          <div className="flex flex-wrap gap-3">
            <Button
              disabled={busy || !content.trim()}
              variant="outline"
              onClick={() => act("progress")}
            >
              保存事项处理进展
            </Button>
            <Button
              disabled={busy || !content.trim()}
              onClick={() => act("complete")}
            >
              完成并回传结果
            </Button>
          </div>
        </section>
      )}
      <BusinessFiles
        kind="matter"
        objectId={record.id}
        writable={
          (record.status === "draft" &&
            owns &&
            can(context, "matters.update")) ||
          handling
        }
      />
      <section className="space-y-3" data-testid="matter-history">
        <h2 className="font-semibold">事项流转历史</h2>
        {record.history.map((h) => (
          <article className="rounded-lg border p-3 space-y-2" key={h.id}>
            <p>
              {formatTime(h.created_at)} ·{" "}
              {actions[h.action || ""] || "业务操作"}
            </p>
            <p>
              {states[h.from_status || ""]} → {states[h.to_status || ""]}
            </p>
            <p>
              操作人：{h.actor_name} · 处理人：{h.assignee_name || "尚未接收"}
            </p>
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
        <h2 className="font-semibold">事项操作审计</h2>
        {audit.error && <p role="alert">{errorText(audit.error)}</p>}
        {audit.data?.map((entry) => (
          <article
            className="rounded-lg border p-3 space-y-2 text-sm"
            key={entry.id}
          >
            <p>
              {formatTime(entry.occurred_at)} ·{" "}
              {entry.result === "success" ? "操作成功" : "操作失败"}
            </p>
            {Object.entries(entry.changes)
              .filter(([key]) =>
                [
                  "status",
                  "title",
                  "description",
                  "kind",
                  "requested_date",
                  "filename",
                  "size",
                ].includes(key),
              )
              .map(([key, raw]) => {
                const labels: Record<string, string> = {
                  status: "状态",
                  title: "标题",
                  description: "说明",
                  kind: "演示类型",
                  requested_date: "期望日期",
                  filename: "附件名称",
                  size: "附件字节数",
                }
                const change = raw as { before: unknown; after: unknown }
                const show = (v: unknown) =>
                  v === null || v === undefined
                    ? "无"
                    : states[String(v)] || kinds[String(v)] || String(v)
                return (
                  <p key={key} className="whitespace-pre-wrap">
                    {labels[key]}：{show(change.before)} → {show(change.after)}
                  </p>
                )
              })}
          </article>
        ))}
      </section>
    </div>
  )
}
