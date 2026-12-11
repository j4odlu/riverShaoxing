import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState } from "react"
import {
  type ExecutionInput,
  type LabCreate,
  LaboratoryService,
  type LabView,
  type ReportCreate,
  type ReportView,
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
  draft: "草稿",
  submitted: "待实验室接收",
  returned: "已退回补充",
  received: "实验室已接收",
  assigned: "已分派",
  processing: "实验执行中",
  execution_completed: "执行完成待报告",
  report_published: "报告已发布",
  cancelled: "已取消",
  confirmed: "已确认待发布",
  published: "已发布",
  awaiting_report: "等待报告",
  pending: "待接收",
  completed: "已完成",
}
const actions: Record<string, string> = {
  submit: "提交申请",
  receive: "实验室接收",
  assign: "分派实验人员",
  return: "退回补充资料",
  cancel: "取消实验申请",
  start: "开始实验",
  complete: "完成实验执行",
  report_publish: "发布实验报告",
}
const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Shanghai" })

export function RelatedLaboratory({
  customerId,
  serviceId,
  feedbackId,
}: {
  customerId?: string
  serviceId?: string
  feedbackId?: string
}) {
  const { data: context } = useEnterprise()
  const nav = useNavigate()
  const [offset, setOffset] = useState(0)
  const records = useQuery({
    queryKey: ["related-laboratory", customerId, serviceId, feedbackId, offset],
    queryFn: async () =>
      (
        await LaboratoryService.records({
          query: {
            customer_id: customerId,
            service_id: serviceId,
            feedback_id: feedbackId,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "lab.read"),
  })
  if (!can(context, "lab.read")) return null
  return (
    <section className="space-y-3" data-testid="related-laboratory">
      <h2 className="font-semibold">实验申请与报告</h2>
      {records.error && <p role="alert">{errorText(records.error)}</p>}
      {records.data?.data.map((r) => (
        <Button
          key={r.id}
          variant="outline"
          className="w-full h-auto whitespace-normal text-left justify-start break-words"
          onClick={() => nav({ to: "/laboratory", search: { id: r.id } })}
        >
          {r.code} · {r.name} · {states[r.status]}
        </Button>
      ))}
      <p>共 {records.data?.count || 0} 条授权实验申请</p>
      <Pager
        offset={offset}
        count={records.data?.count || 0}
        onChange={setOffset}
      />
    </section>
  )
}

export function Laboratory() {
  const route = useSearch({ from: "/_layout/laboratory" })
  const { data: context } = useEnterprise()
  const nav = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [customer, setCustomer] = useState(route.customer_id || "")
  const [status, setStatus] = useState("")
  const [mine, setMine] = useState(Boolean(route.mine))
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState(false)
  const options = useQuery({
    queryKey: ["lab-list-options"],
    queryFn: async () => (await LaboratoryService.options()).data,
    enabled: can(context, "lab.read"),
  })
  const report = useQuery({
    queryKey: ["lab-report", route.report_id],
    queryFn: async () =>
      (
        await LaboratoryService.reportDetail({
          path: { report_id: route.report_id! },
        })
      ).data,
    enabled: can(context, "lab.read") && Boolean(route.report_id),
  })
  const labId = route.id || report.data?.lab_id
  const detail = useQuery({
    queryKey: ["lab-detail", labId],
    queryFn: async () =>
      (await LaboratoryService.detail({ path: { object_id: labId! } })).data,
    enabled: can(context, "lab.read") && Boolean(labId),
  })
  const records = useQuery({
    queryKey: [
      "lab-list",
      search,
      customer,
      status,
      mine,
      offset,
      route.service_id,
      route.feedback_id,
    ],
    queryFn: async () =>
      (
        await LaboratoryService.records({
          query: {
            search,
            customer_id: customer || undefined,
            status: status || undefined,
            mine,
            offset,
            limit: 10,
            service_id: route.service_id,
            feedback_id: route.feedback_id,
          },
        })
      ).data,
    enabled:
      can(context, "lab.read") && !route.id && !route.report_id && !route.new,
  })
  const go = (id?: string, create?: boolean) => {
    setEditing(false)
    nav({
      to: "/laboratory",
      search: {
        id,
        new: create,
        customer_id: customer || undefined,
        service_id: route.service_id,
        feedback_id: route.feedback_id,
      },
    })
  }
  const changed = async () => {
    await qc.invalidateQueries()
  }
  if (!context) return <p>正在加载…</p>
  if (!can(context, "lab.read")) return <p role="alert">没有实验申请访问权限</p>
  if (route.new || (editing && detail.data))
    return (
      <LabForm
        existing={editing ? detail.data : undefined}
        customerId={customer}
        serviceId={route.service_id}
        feedbackId={route.feedback_id}
        onCancel={() => (editing ? setEditing(false) : go())}
        onSaved={async (r) => {
          qc.setQueryData(["lab-detail", r.id], r)
          go(r.id)
          await changed()
        }}
      />
    )
  if (route.id || route.report_id)
    return (
      <div className="space-y-4">
        <Button variant="outline" onClick={() => go()}>
          返回实验申请列表
        </Button>
        <h1 className="text-2xl font-semibold">实验申请详情</h1>
        {(report.error || detail.error) && (
          <p role="alert">{errorText(report.error || detail.error)}</p>
        )}
        {detail.data && (
          <LabDetail
            record={detail.data}
            selectedReport={route.report_id}
            onEdit={() => setEditing(true)}
            onChanged={changed}
          />
        )}
      </div>
    )
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">实验室业务</h1>
      <p>申请、实际执行、报告确认和发布分别记录；执行完成不代表报告已发布。</p>
      {can(context, "lab.create") && (
        <Button onClick={() => go(undefined, true)}>新建实验申请</Button>
      )}
      <TextField
        label="搜索实验编号名称或客户"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="实验客户筛选">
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
        <Field label="实验状态筛选">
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
              .filter(([s]) =>
                [
                  "draft",
                  "submitted",
                  "returned",
                  "received",
                  "assigned",
                  "processing",
                  "execution_completed",
                  "report_published",
                  "cancelled",
                ].includes(s),
              )
              .map(([s, label]) => (
                <option key={s} value={s}>
                  {label}
                </option>
              ))}
          </select>
        </Field>
      </div>
      <label className="flex gap-2 items-center">
        <input
          type="checkbox"
          checked={mine}
          onChange={(e) => {
            setMine(e.target.checked)
            setOffset(0)
          }}
        />
        仅我申请或接收的实验任务
      </label>
      {(records.error || options.error) && (
        <p role="alert">{errorText(records.error || options.error)}</p>
      )}
      <p>共 {records.data?.count || 0} 条授权实验申请</p>
      {records.data?.data.map((r) => (
        <button
          type="button"
          key={r.id}
          className="w-full rounded-lg border p-4 text-left space-y-2 break-words"
          onClick={() => go(r.id)}
        >
          <p className="font-semibold">
            {r.code} · {r.name}
          </p>
          <p>
            {r.customer_name} · {states[r.status]} ·{" "}
            {r.assignee_name || "尚未分派"}
          </p>
          <p>期望完成：{r.desired_date}</p>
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
  maxLength = 8000,
  required = true,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  maxLength?: number
  required?: boolean
}) {
  return (
    <Field label={label}>
      <textarea
        className={`${selectClass} min-h-24`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        maxLength={maxLength}
      />
    </Field>
  )
}

function LabForm({
  existing,
  customerId,
  serviceId,
  feedbackId,
  onCancel,
  onSaved,
}: {
  existing?: LabView
  customerId: string
  serviceId?: string
  feedbackId?: string
  onCancel: () => void
  onSaved: (r: LabView) => Promise<void>
}) {
  const { data: context } = useEnterprise()
  const [data, setData] = useState<LabCreate>({
    code: existing?.code || "",
    request_id: crypto.randomUUID(),
    customer_id: existing?.customer_id || customerId,
    product_ids: existing?.products.map((p) => String(p.id)) || [],
    name: existing?.name || "",
    purpose: existing?.purpose || "",
    requirements: existing?.requirements || "",
    sample_description: existing?.sample_description || "",
    desired_date: existing?.desired_date || today(),
    service_id: existing?.service_id || serviceId || null,
    feedback_id: existing?.feedback_id || feedbackId || null,
  })
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const options = useQuery({
    queryKey: ["lab-form-options", data.customer_id, Boolean(existing)],
    queryFn: async () =>
      (
        await LaboratoryService.options({
          query: {
            customer_id: data.customer_id || undefined,
            for_create: !existing,
          },
        })
      ).data,
  })
  if (!can(context, existing ? "lab.update" : "lab.create"))
    return <p role="alert">没有实验申请填写权限</p>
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
            ? await LaboratoryService.updateRequest({
                path: { object_id: existing.id },
                body: { ...input, version: existing.version },
              })
            : await LaboratoryService.createRequest({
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
        {existing ? "编辑实验申请" : "新建实验申请"}
      </h1>
      <p>
        申请可独立创建，服务与反馈为可选关联。保存草稿后可上传样品图片及申请资料。
      </p>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="实验申请编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="实验名称"
        required
        maxLength={200}
        value={data.name}
        onChange={(name) => setData({ ...data, name })}
      />
      <Field label="实验申请客户">
        <select
          className={selectClass}
          required
          value={data.customer_id}
          onChange={(e) =>
            setData({
              ...data,
              customer_id: e.target.value,
              service_id: null,
              feedback_id: null,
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
      <TextField
        label="期望完成日期"
        required
        type="date"
        value={data.desired_date}
        onChange={(desired_date) => setData({ ...data, desired_date })}
      />
      <LongField
        label="实验目的"
        maxLength={4000}
        value={data.purpose}
        onChange={(purpose) => setData({ ...data, purpose })}
      />
      <LongField
        label="实验要求"
        value={data.requirements}
        onChange={(requirements) => setData({ ...data, requirements })}
      />
      <LongField
        label="样品说明"
        maxLength={4000}
        value={data.sample_description}
        onChange={(sample_description) =>
          setData({ ...data, sample_description })
        }
      />
      <Field label="可选关联实验服务">
        <select
          className={selectClass}
          value={data.service_id || ""}
          onChange={(e) =>
            setData({ ...data, service_id: e.target.value || null })
          }
        >
          <option value="">不关联服务</option>
          {options.data?.services.map((s) => (
            <option key={s.id} value={s.id}>
              {s.code}
            </option>
          ))}
        </select>
      </Field>
      <Field label="可选关联问题反馈">
        <select
          className={selectClass}
          value={data.feedback_id || ""}
          onChange={(e) =>
            setData({ ...data, feedback_id: e.target.value || null })
          }
        >
          <option value="">不关联问题反馈</option>
          {options.data?.feedback.map((f) => (
            <option key={f.id} value={f.id}>
              {f.code}
            </option>
          ))}
        </select>
      </Field>
      <fieldset className="rounded-lg border p-3 space-y-2">
        <legend>实验涉及产品</legend>
        {options.data?.products.map((p) => (
          <label className="flex gap-2 text-sm" key={p.id}>
            <input
              type="checkbox"
              aria-label={`实验产品${p.code}`}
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
          保存实验申请草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑申请
        </Button>
      </div>
    </form>
  )
}

function LabDetail({
  record,
  selectedReport,
  onEdit,
  onChanged,
}: {
  record: LabView
  selectedReport?: string
  onEdit: () => void
  onChanged: () => Promise<void>
}) {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [reason, setReason] = useState("")
  const [assignee, setAssignee] = useState(record.assignee_id || "")
  const [planned, setPlanned] = useState(record.planned_date || today())
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [execution, setExecution] = useState(false)
  const [reportForm, setReportForm] = useState<{
    existing?: ReportView
    previous?: ReportView
  } | null>(null)
  const options = useQuery({
    queryKey: ["lab-assignment-options", record.id],
    queryFn: async () =>
      (await LaboratoryService.options({ query: { lab_id: record.id } })).data,
    enabled: record.internal_access && can(context, "lab.assign"),
  })
  const audit = useQuery({
    queryKey: ["lab-audit", record.id],
    queryFn: async () =>
      (await LaboratoryService.audit({ path: { object_id: record.id } })).data,
  })
  const act = async (
    action:
      | "submit"
      | "receive"
      | "assign"
      | "return"
      | "cancel"
      | "start"
      | "complete",
  ) => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      const response = await LaboratoryService.action({
        path: { object_id: record.id, action },
        body: {
          version: record.version,
          reason,
          assignee_id: action === "assign" ? assignee || null : undefined,
          planned_date: action === "assign" ? planned || null : undefined,
        },
      })
      setReason("")
      qc.setQueryData(["lab-detail", record.id], response.data)
      await onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  if (execution)
    return (
      <ExecutionForm
        labId={record.id}
        onCancel={() => setExecution(false)}
        onSaved={async () => {
          setExecution(false)
          await onChanged()
        }}
      />
    )
  if (reportForm)
    return (
      <ReportForm
        labId={record.id}
        {...reportForm}
        onCancel={() => setReportForm(null)}
        onSaved={async () => {
          setReportForm(null)
          await onChanged()
        }}
      />
    )
  const editable = ["draft", "returned"].includes(record.status)
  const internal = record.internal_access
  const latest = [...record.reports].sort((a, b) => b.version - a.version)[0]
  const orderedReports = [...record.reports].sort(
    (a, b) =>
      Number(b.id === selectedReport) - Number(a.id === selectedReport) ||
      b.version - a.version,
  )
  return (
    <div className="space-y-4 break-words">
      <p data-testid="lab-status" className="font-semibold">
        {record.code} · {states[record.status]}
      </p>
      <h2 className="text-xl font-semibold">{record.name}</h2>
      <p>
        客户：{record.customer_code} · {record.customer_name}
      </p>
      <p>
        申请人：{record.applicant_name} · 创建：{formatTime(record.created_at)}
      </p>
      <p>
        发生时销售：{record.sales_name} · 技术责任人：{record.technical_name}
      </p>
      <p className="text-sm text-muted-foreground">
        历史责任关系已保留；姓名按当前员工档案显示，未留存的历史姓名不能还原。
      </p>
      <p>
        当前销售：{record.current_sales_name} · 当前技术责任人：
        {record.current_technical_name}
      </p>
      <section
        className="rounded-lg border p-4 space-y-3"
        data-testid="lab-input"
      >
        <h3 className="font-semibold">申请内容</h3>
        <p className="whitespace-pre-wrap">实验目的：{record.purpose}</p>
        <p className="whitespace-pre-wrap">实验要求：{record.requirements}</p>
        <p className="whitespace-pre-wrap">
          样品说明：{record.sample_description}
        </p>
        <p>期望完成：{record.desired_date}</p>
        <p>
          关联服务：{record.service_id ? "已关联" : "未关联"} · 问题反馈：
          {record.feedback_id ? "已关联" : "未关联"}
        </p>
        {record.products.map((p) => (
          <p key={String(p.id)}>
            {String(p.code)} · {String(p.name)} ·{" "}
            {String(p.specification || "")}
          </p>
        ))}
      </section>
      <section className="rounded-lg border p-4 space-y-2">
        <h3 className="font-semibold">实验任务</h3>
        <p>
          接收部门：{record.department_name || "尚未提交"} · 实验人员：
          {record.assignee_name || "尚未分派"}
        </p>
        <p>计划完成：{record.planned_date || "尚未安排"}</p>
        <p data-testid="lab-task" data-task-id={record.task_id || undefined}>
          处理任务：{record.task_id ? "已建立" : "未创建"} ·{" "}
          {states[record.task_status] || "未创建"}
        </p>
        <p>执行完成：{formatTime(record.execution_completed_at)}</p>
      </section>
      {error && <p role="alert">{error}</p>}
      {editable && (
        <div className="flex flex-wrap gap-3">
          {can(context, "lab.update") && (
            <Button variant="outline" onClick={onEdit}>
              编辑实验申请
            </Button>
          )}
          {can(context, "lab.submit") && (
            <Button disabled={busy} onClick={() => act("submit")}>
              提交实验申请
            </Button>
          )}
        </div>
      )}
      {internal &&
        record.status === "submitted" &&
        can(context, "lab.receive") && (
          <Button disabled={busy} onClick={() => act("receive")}>
            实验室接收申请
          </Button>
        )}
      {internal &&
        ["received", "assigned", "processing"].includes(record.status) &&
        can(context, "lab.assign") && (
          <form
            className="rounded-lg border p-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault()
              act("assign")
            }}
          >
            <h3 className="font-semibold">分派实验任务</h3>
            {options.error && <p role="alert">{errorText(options.error)}</p>}
            <Field label="实验执行人员">
              <select
                required
                className={selectClass}
                value={assignee}
                onChange={(e) => setAssignee(e.target.value)}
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
              label="实验计划完成日期"
              required
              type="date"
              value={planned}
              onChange={setPlanned}
            />
            <TextField
              label="实验分派说明或改派原因"
              required={Boolean(record.assignee_id)}
              maxLength={1000}
              value={reason}
              onChange={setReason}
            />
            <Button type="submit" disabled={busy}>
              分派实验任务
            </Button>
          </form>
        )}
      {((can(context, "lab.cancel") &&
        ["draft", "returned", "submitted", "received", "assigned"].includes(
          record.status,
        )) ||
        (internal &&
          can(context, "lab.receive") &&
          ["submitted", "received", "assigned"].includes(record.status))) && (
        <section className="rounded-lg border p-4 space-y-3">
          <TextField
            label="实验退回或取消原因"
            maxLength={1000}
            required
            value={reason}
            onChange={setReason}
          />
          <div className="flex flex-wrap gap-3">
            {internal &&
              can(context, "lab.receive") &&
              ["submitted", "received", "assigned"].includes(record.status) && (
                <Button
                  variant="outline"
                  disabled={busy || !reason.trim()}
                  onClick={() => act("return")}
                >
                  退回补充申请资料
                </Button>
              )}
            {can(context, "lab.cancel") && (
              <Button
                variant="outline"
                disabled={busy || !reason.trim()}
                onClick={() => act("cancel")}
              >
                取消实验申请
              </Button>
            )}
          </div>
        </section>
      )}
      {internal && can(context, "lab.work") && record.status === "assigned" && (
        <Button disabled={busy} onClick={() => act("start")}>
          开始实验执行
        </Button>
      )}
      {internal &&
        can(context, "lab.work") &&
        record.status === "processing" && (
          <div className="flex flex-wrap gap-3">
            <Button onClick={() => setExecution(true)}>新增实验执行记录</Button>
            <Button
              variant="outline"
              disabled={busy}
              onClick={() => act("complete")}
            >
              标记实验执行完成
            </Button>
          </div>
        )}
      {(internal || can(context, "lab.create")) && (
        <BusinessFiles
          kind="lab_request"
          objectId={record.id}
          writable={editable && can(context, "lab.update")}
        />
      )}
      {internal && (
        <section className="space-y-3" data-testid="lab-executions">
          <h2 className="font-semibold">内部实验执行记录与原始资料</h2>
          {record.executions.map((e) => (
            <article className="rounded-lg border p-4 space-y-3" key={e.id}>
              <h3 className="font-semibold">
                {e.execution_date} · {e.executor_name} ·{" "}
                {e.outcome === "success" ? "有效完成" : "失败待重试"}
              </h3>
              {[
                ["实验内容", e.content],
                ["实验方法", e.method],
                ["实验过程", e.process],
                ["原始数据", e.data_text],
                ["实验结果", e.result],
                ["实验结论", e.conclusion],
                ["备注", e.remarks],
              ].map(([label, v]) => (
                <p className="whitespace-pre-wrap" key={label}>
                  {label}：{v || "—"}
                </p>
              ))}
              <BusinessFiles
                kind="lab_execution"
                objectId={e.id}
                writable={
                  record.status === "processing" && can(context, "lab.work")
                }
              />
            </article>
          ))}
          {!record.executions.length && <p>暂无实际执行记录</p>}
        </section>
      )}
      <section className="space-y-3" data-testid="lab-reports">
        <h2 className="font-semibold">实验报告与版本</h2>
        <p>
          只有已发布报告可回传销售及技术服务；确认与发布分别操作，旧版报告保留查询下载。
        </p>
        {internal &&
          can(context, "lab.report") &&
          ["execution_completed", "report_published"].includes(record.status) &&
          (!latest || ["confirmed", "published"].includes(latest.status)) && (
            <Button
              onClick={() => setReportForm(latest ? { previous: latest } : {})}
            >
              {latest ? "新建报告更正版本" : "编制实验报告"}
            </Button>
          )}
        {orderedReports.map((r) => (
          <ReportCard
            key={r.id}
            report={r}
            internal={internal}
            onEdit={() => setReportForm({ existing: r })}
            onChanged={onChanged}
          />
        ))}
        {!record.reports.length && <p>暂无当前授权可查看的报告</p>}
      </section>
      <section className="space-y-3" data-testid="lab-history">
        <h2 className="font-semibold">实验流转历史</h2>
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
              {h.actor_name} · {h.assignee_name || "尚未指定实验人员"}
            </p>
            {h.reason && <p>原因：{h.reason}</p>}
          </article>
        ))}
      </section>
      <section className="space-y-3">
        <h2 className="font-semibold">实验操作审计</h2>
        {audit.error && <p role="alert">{errorText(audit.error)}</p>}
        {audit.data?.map((entry) => (
          <article
            className="rounded-lg border p-3 text-sm space-y-2"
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
                  "name",
                  "summary",
                  "correction_reason",
                  "filename",
                  "size",
                ].includes(key),
              )
              .map(([key, raw]) => {
                const names: Record<string, string> = {
                  status: "状态",
                  name: "名称",
                  summary: "报告摘要",
                  correction_reason: "更正原因",
                  filename: "附件名称",
                  size: "附件字节数",
                }
                const change = raw as { before: unknown; after: unknown }
                const show = (v: unknown) =>
                  v === null || v === undefined
                    ? "无"
                    : states[String(v)] || String(v)
                return (
                  <p className="whitespace-pre-wrap" key={key}>
                    {names[key]}：{show(change.before)} → {show(change.after)}
                  </p>
                )
              })}
          </article>
        ))}
      </section>
    </div>
  )
}

function ExecutionForm({
  labId,
  onCancel,
  onSaved,
}: {
  labId: string
  onCancel: () => void
  onSaved: () => Promise<void>
}) {
  const [data, setData] = useState<ExecutionInput>({
    request_id: crypto.randomUUID(),
    execution_date: today(),
    content: "",
    method: "",
    process: "",
    data_text: "",
    result: "",
    conclusion: "",
    outcome: "success",
    remarks: "",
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
        setError("")
        try {
          await LaboratoryService.addExecution({
            path: { object_id: labId },
            body: data,
          })
          await onSaved()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h2 className="text-xl font-semibold">登记实验执行记录</h2>
      <p>原始记录追加保存；失败后可以重新实验并追加记录，不覆盖失败历史。</p>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="实验执行日期"
        required
        type="date"
        value={data.execution_date}
        onChange={(execution_date) => setData({ ...data, execution_date })}
      />
      {(
        [
          ["content", "执行实验内容"],
          ["method", "执行实验方法"],
          ["process", "执行实验过程"],
          ["data_text", "执行实验原始数据"],
          ["result", "执行实验结果"],
          ["conclusion", "执行实验结论"],
          ["remarks", "执行实验备注"],
        ] as const
      ).map(([key, label]) => (
        <LongField
          key={key}
          label={label}
          maxLength={key === "method" || key === "remarks" ? 4000 : 8000}
          required={key !== "remarks"}
          value={data[key] || ""}
          onChange={(v) => setData({ ...data, [key]: v })}
        />
      ))}
      <Field label="本次实验执行结果">
        <select
          className={selectClass}
          value={data.outcome}
          onChange={(e) =>
            setData({
              ...data,
              outcome: e.target.value as "success" | "failed",
            })
          }
        >
          <option value="success">有效完成</option>
          <option value="failed">失败待重试</option>
        </select>
      </Field>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存实验执行记录
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消填写执行记录
        </Button>
      </div>
    </form>
  )
}

function ReportForm({
  labId,
  existing,
  previous,
  onCancel,
  onSaved,
}: {
  labId: string
  existing?: ReportView
  previous?: ReportView
  onCancel: () => void
  onSaved: () => Promise<void>
}) {
  const [data, setData] = useState<ReportCreate>({
    request_id: crypto.randomUUID(),
    code: existing?.code || previous?.code || "",
    name: existing?.name || previous?.name || "",
    report_date: existing?.report_date || today(),
    summary: existing?.summary || "",
    previous_report_id: previous?.id || null,
    correction_reason: "",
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
        setError("")
        try {
          if (existing)
            await LaboratoryService.updateReport({
              path: { report_id: existing.id },
              body: {
                code: data.code,
                name: data.name,
                report_date: data.report_date,
                summary: data.summary,
                revision: existing.revision,
              },
            })
          else
            await LaboratoryService.createReport({
              path: { object_id: labId },
              body: data,
            })
          await onSaved()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h2 className="text-xl font-semibold">
        {existing
          ? "编辑报告草稿"
          : previous
            ? "新建报告更正版本"
            : "编制实验报告"}
      </h2>
      <p>保存后上传真实报告文件，确认后才能发布。已发布版本不能覆盖。</p>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="实验报告编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="实验报告名称"
        required
        maxLength={200}
        value={data.name}
        onChange={(name) => setData({ ...data, name })}
      />
      <TextField
        label="实验报告日期"
        required
        type="date"
        value={data.report_date}
        onChange={(report_date) => setData({ ...data, report_date })}
      />
      <LongField
        label="实验报告结论摘要"
        value={data.summary}
        onChange={(summary) => setData({ ...data, summary })}
      />
      {previous && (
        <>
          <p>基于报告第{previous.version}版，保留原版内容与附件。</p>
          <LongField
            label="实验报告更正原因"
            maxLength={1000}
            value={data.correction_reason || ""}
            onChange={(correction_reason) =>
              setData({ ...data, correction_reason })
            }
          />
        </>
      )}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存报告草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑报告
        </Button>
      </div>
    </form>
  )
}

function ReportCard({
  report,
  internal,
  onEdit,
  onChanged,
}: {
  report: ReportView
  internal: boolean
  onEdit: () => void
  onChanged: () => Promise<void>
}) {
  const { data: context } = useEnterprise()
  const [reason, setReason] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const act = async (action: "confirm" | "publish") => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      await LaboratoryService.reportAction({
        path: { report_id: report.id, action },
        body: { revision: report.revision, reason },
      })
      await onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <article
      className="rounded-lg border p-4 space-y-3"
      data-testid={`lab-report-${report.version}`}
      data-report-id={report.id}
    >
      <h3 className="font-semibold">
        {report.code} · 第{report.version}版 · {states[report.status]}
      </h3>
      <p>
        {report.name} · 报告日期：{report.report_date}
      </p>
      <p className="whitespace-pre-wrap">结论摘要：{report.summary}</p>
      <p>
        编制人：{report.compiler_name} · 创建：{formatTime(report.created_at)}
      </p>
      <p>
        确认：{report.confirmed_name || "尚未确认"} ·{" "}
        {formatTime(report.confirmed_at)}
      </p>
      <p>
        发布：{report.published_name || "尚未发布"} ·{" "}
        {formatTime(report.published_at)}
      </p>
      {report.correction_reason && (
        <p className="whitespace-pre-wrap">
          更正原因：{report.correction_reason}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {internal && report.status === "draft" && can(context, "lab.report") && (
        <Button variant="outline" onClick={onEdit}>
          编辑报告第{report.version}版草稿
        </Button>
      )}
      {internal &&
        ((report.status === "draft" && can(context, "lab.confirm")) ||
          (report.status === "confirmed" && can(context, "lab.publish"))) && (
          <section className="space-y-3">
            <TextField
              label={`报告第${report.version}版确认发布说明`}
              maxLength={1000}
              value={reason}
              onChange={setReason}
            />
            {report.status === "draft" && can(context, "lab.confirm") && (
              <Button disabled={busy} onClick={() => act("confirm")}>
                确认报告第{report.version}版
              </Button>
            )}
            {report.status === "confirmed" && can(context, "lab.publish") && (
              <Button disabled={busy} onClick={() => act("publish")}>
                发布报告第{report.version}版
              </Button>
            )}
          </section>
        )}
      <BusinessFiles
        kind="lab_report"
        objectId={report.id}
        writable={
          internal && report.status === "draft" && can(context, "lab.report")
        }
      />
    </article>
  )
}
