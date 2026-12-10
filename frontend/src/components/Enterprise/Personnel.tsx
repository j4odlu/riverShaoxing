import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import {
  type Department,
  type PersonInput,
  PersonnelService,
  type PersonView,
  type Position,
} from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  selectClass,
  TextField,
  useEnterprise,
} from "@/lib/enterprise"

const notice =
  "暂定人事演示功能：维护现有员工的基础姓名、部门、岗位和启停状态，不代表完整人力资源系统。账号关联及角色权限须由系统管理员在原系统管理中维护。"
export function Personnel() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [department, setDepartment] = useState("")
  const [active, setActive] = useState("")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<PersonView | "new" | null>(null)
  const [message, setMessage] = useState("")
  const records = useQuery({
    queryKey: ["personnel", search, department, active, offset],
    queryFn: async () =>
      (
        await PersonnelService.records({
          query: {
            search,
            department_id: department || undefined,
            is_active: active ? active === "yes" : undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "people.read"),
  })
  if (!context) return <p>正在加载…</p>
  if (!can(context, "people.read"))
    return <p role="alert">没有基础人员访问权限</p>
  if (editing && records.data)
    return (
      <PersonForm
        existing={editing === "new" ? undefined : editing}
        departments={records.data.departments}
        positions={records.data.positions}
        selfId={context.employee?.id}
        onCancel={() => setEditing(null)}
        onSaved={async () => {
          setEditing(null)
          setMessage("基础人员已保存")
          await qc.invalidateQueries()
        }}
      />
    )
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">基础人员管理</h1>
      <p className="text-sm text-muted-foreground">{notice}</p>
      {message && <p role="status">{message}</p>}
      {can(context, "people.manage") && (
        <Button
          onClick={() => {
            setMessage("")
            setEditing("new")
          }}
        >
          新建基础人员
        </Button>
      )}
      <TextField
        label="搜索基础人员姓名"
        value={search}
        onChange={(v) => {
          setSearch(v)
          setOffset(0)
        }}
      />
      <div className="grid sm:grid-cols-2 gap-3">
        <Field label="人员部门筛选">
          <select
            className={selectClass}
            value={department}
            onChange={(e) => {
              setDepartment(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部授权部门</option>
            {records.data?.departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="人员状态筛选">
          <select
            className={selectClass}
            value={active}
            onChange={(e) => {
              setActive(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部状态</option>
            <option value="yes">启用</option>
            <option value="no">停用</option>
          </select>
        </Field>
      </div>
      {records.error && <p role="alert">{errorText(records.error)}</p>}
      <p>共 {records.data?.count || 0} 位授权人员</p>
      {records.data?.data.map((p) => (
        <section
          key={p.id}
          className="rounded-lg border p-4 space-y-3"
          data-testid="personnel-record"
        >
          <h2 className="font-semibold">
            {p.name} · {p.is_active ? "启用" : "停用"}
          </h2>
          <p>
            {p.department_name} · {p.position_name || "未指定岗位"}
          </p>
          {can(context, "people.manage") && (
            <Button
              variant="outline"
              aria-label={`编辑基础人员${p.name}`}
              onClick={() => {
                setMessage("")
                setEditing(p)
              }}
            >
              编辑与启停
            </Button>
          )}
        </section>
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
          disabled={offset + 10 >= (records.data?.count || 0)}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function PersonForm({
  existing,
  departments,
  positions,
  selfId,
  onCancel,
  onSaved,
}: {
  existing?: PersonView
  departments: Department[]
  positions: Position[]
  selfId?: string
  onCancel: () => void
  onSaved: () => Promise<void>
}) {
  const [data, setData] = useState<PersonInput>({
    name: existing?.name || "",
    department_id: existing?.department_id || "",
    position_id: existing?.position_id || null,
    is_active: existing?.is_active ?? true,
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
            await PersonnelService.updatePerson({
              path: { object_id: existing.id },
              body: data,
            })
          else await PersonnelService.createPerson({ body: data })
          await onSaved()
        } catch (err) {
          setError(errorText(err))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {existing ? "编辑基础人员" : "新建基础人员"}
      </h1>
      <p>{notice}</p>
      {error && <p role="alert">{error}</p>}
      <TextField
        label="基础人员姓名"
        required
        maxLength={100}
        value={data.name}
        onChange={(name) => setData({ ...data, name })}
      />
      <Field label="基础人员所属部门">
        <select
          className={selectClass}
          required
          value={data.department_id}
          onChange={(e) => setData({ ...data, department_id: e.target.value })}
        >
          <option value="">请选择部门</option>
          {departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="基础人员岗位">
        <select
          className={selectClass}
          value={data.position_id || ""}
          onChange={(e) =>
            setData({ ...data, position_id: e.target.value || null })
          }
        >
          <option value="">不指定岗位</option>
          {positions.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </Field>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={data.is_active}
          disabled={Boolean(existing && existing.id === selfId)}
          onChange={(e) => setData({ ...data, is_active: e.target.checked })}
        />
        基础人员启用
      </label>
      {existing?.id === selfId && <p>不能停用当前登录员工自身。</p>}
      <p>停用保留历史业务记录；本页面不修改登录账号关联和角色分配。</p>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" disabled={busy}>
          保存基础人员
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑人员
        </Button>
      </div>
    </form>
  )
}
