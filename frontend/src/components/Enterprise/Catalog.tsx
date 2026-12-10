import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link,useSearch } from "@tanstack/react-router"
import { useState } from "react"
import { type CatalogInput, type CatalogItem, CatalogService } from "@/client"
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
import { AuditSummary } from "./AuditSummary"
import { BusinessFiles } from "./BusinessFiles"

export function Catalog() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const route=useSearch({from:"/_layout/catalog"})
  const [search, setSearch] = useState(route.code||"")
  const [category, setCategory] = useState("")
  const [active, setActive] = useState("")
  const [offset, setOffset] = useState(0)
  const [editing, setEditing] = useState<CatalogItem | "new" | null>(null)
  const [message, setMessage] = useState("")
  const allowed = can(context, "catalog.read")
  const dictionaries = useQuery({
    queryKey: ["catalog-dictionaries"],
    queryFn: async () => (await CatalogService.dictionaries()).data,
    enabled: allowed,
  })
  const items = useQuery({
    queryKey: ["catalog", search, category, active, offset],
    queryFn: async () =>
      (
        await CatalogService.items({
          query: {
            search,
            category_id: category || undefined,
            active: active ? active === "yes" : undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: allowed,
  })
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有物品主数据访问权限</p>
  const editable = can(context, "catalog.manage")
  if (editing && dictionaries.data)
    return (
      <CatalogForm
        existing={editing === "new" ? undefined : editing}
        categories={dictionaries.data.categories}
        units={dictionaries.data.units}
        editable={editable}
        onCancel={() => setEditing(null)}
        onSaved={async () => {
          await qc.invalidateQueries()
          setEditing(null)
          setMessage("物品保存成功")
        }}
      />
    )
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">产品及物料管理</h1>
      <p>成品、原材料、半成品、包装材料及其他物料共用一套物品档案。</p>
      <div className="flex flex-wrap gap-3">
        {editable && (
          <>
            <Button onClick={() => setEditing("new")}>新建物品</Button>
            <Link className="underline self-center" to="/dictionaries">
              分类、单位及任务部门配置
            </Link>
          </>
        )}
      </div>
      {message && <p role="status">{message}</p>}
      <div className="grid gap-3 sm:grid-cols-3">
        <TextField
          label="搜索物品编号、名称或规格"
          value={search}
          onChange={(v) => {
            setSearch(v)
            setOffset(0)
          }}
        />
        <Field label="物品分类筛选">
          <select
            className={selectClass}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">全部分类</option>
            {dictionaries.data?.categories.map((c) => (
              <option value={c.id} key={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="物品状态筛选">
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
      {items.error && <p role="alert">{errorText(items.error)}</p>}
      <p>共 {items.data?.count || 0} 个物品</p>
      {items.data?.data.map((item) => (
        <button
          type="button"
          key={item.id}
          className="block w-full border rounded-lg p-4 text-left space-y-2"
          onClick={() => setEditing(item)}
        >
          <strong>
            {item.code} · {item.name}
          </strong>
          <p>
            {item.specification || "暂无规格"} ·{" "}
            {dictionaries.data?.units.find((u) => u.id === item.unit_id)?.name}{" "}
            · {item.is_active ? "启用" : "停用"} ·{" "}
            {item.is_sellable ? "可销售" : "不销售"}
          </p>
        </button>
      ))}
      <div className="flex gap-3">
        <Button
          variant="outline"
          disabled={offset === 0}
          onClick={() => setOffset(offset - 10)}
        >
          上一页
        </Button>
        <Button
          variant="outline"
          disabled={!items.data || offset + 10 >= items.data.count}
          onClick={() => setOffset(offset + 10)}
        >
          下一页
        </Button>
      </div>
    </div>
  )
}

function CatalogForm({
  existing,
  categories,
  units,
  editable,
  onCancel,
  onSaved,
}: {
  existing?: CatalogItem
  categories: { id?: string; name: string; is_active?: boolean }[]
  units: { id?: string; name: string; is_active?: boolean }[]
  editable: boolean
  onCancel: () => void
  onSaved: () => Promise<void>
}) {
  const [data, setData] = useState<CatalogInput>(
    existing || {
      code: "",
      name: "",
      specification: "",
      category_id: "",
      unit_id: "",
      is_sellable: false,
      is_production: false,
      is_stocked: true,
      is_active: true,
      notes: "",
    },
  )
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">
        {existing ? "物品档案" : "新建物品档案"}
      </h1>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault()
          if (busy || !editable) return
          setBusy(true)
          setError("")
          try {
            const {
              code,
              name,
              specification,
              category_id,
              unit_id,
              is_sellable,
              is_production,
              is_stocked,
              is_active,
              notes,
            } = data
            const body = {
              code,
              name,
              specification,
              category_id,
              unit_id,
              is_sellable,
              is_production,
              is_stocked,
              is_active,
              notes,
            }
            if (existing)
              await CatalogService.updateItem({
                path: { item_id: existing.id! },
                body: { ...body, version: existing.version! },
              })
            else await CatalogService.createItem({ body })
            await onSaved()
          } catch (err) {
            setError(errorText(err))
          } finally {
            setBusy(false)
          }
        }}
      >
        {error && <p role="alert">{error}</p>}
        <fieldset disabled={!editable} className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="物品编号"
            required
            maxLength={50}
            value={data.code}
            onChange={(code) => setData({ ...data, code })}
          />
          <TextField
            label="物品名称"
            required
            maxLength={200}
            value={data.name}
            onChange={(name) => setData({ ...data, name })}
          />
          <TextField
            label="规格型号"
            maxLength={500}
            value={data.specification || ""}
            onChange={(specification) => setData({ ...data, specification })}
          />
          <Field label="物品分类">
            <select
              className={selectClass}
              required
              value={data.category_id}
              onChange={(e) =>
                setData({ ...data, category_id: e.target.value })
              }
            >
              <option value="">请选择分类</option>
              {categories.map((c) => (
                <option value={c.id} key={c.id}>
                  {c.name}
                  {c.is_active ? "" : "（停用）"}
                </option>
              ))}
            </select>
          </Field>
          <Field label="基础计量单位">
            <select
              className={selectClass}
              required
              value={data.unit_id}
              onChange={(e) => setData({ ...data, unit_id: e.target.value })}
            >
              <option value="">请选择单位</option>
              {units.map((u) => (
                <option value={u.id} key={u.id}>
                  {u.name}
                  {u.is_active ? "" : "（停用）"}
                </option>
              ))}
            </select>
          </Field>
          <div className="space-y-3">
            {(
              [
                ["is_sellable", "允许销售"],
                ["is_production", "参与生产"],
                ["is_stocked", "参与库存管理"],
                ["is_active", "启用物品"],
              ] as const
            ).map(([key, label]) => (
              <label className="flex gap-2" key={key}>
                <input
                  type="checkbox"
                  checked={Boolean(data[key])}
                  onChange={(e) =>
                    setData({ ...data, [key]: e.target.checked })
                  }
                />
                {label}
              </label>
            ))}
          </div>
          <TextField
            label="物品备注"
            value={data.notes || ""}
            maxLength={4000}
            onChange={(notes) => setData({ ...data, notes })}
          />
        </fieldset>
        <div className="flex gap-3">
          {editable && (
            <Button type="submit" disabled={busy}>
              保存物品
            </Button>
          )}
          <Button type="button" variant="outline" onClick={onCancel}>
            返回物品列表
          </Button>
        </div>
      </form>
      {existing && (
        <section className="border rounded-lg p-4 space-y-2">
          <h2 className="font-semibold">创建及修改记录</h2>
          <p>
            创建：{formatTime(existing.created_at)} · 最近修改：
            {formatTime(existing.updated_at)}
          </p>
          <CatalogHistory itemId={existing.id!} />
        </section>
      )}
      {existing && (
        <BusinessFiles
          kind="catalog_item"
          objectId={existing.id!}
          writable={editable}
        />
      )}
    </div>
  )
}

export function CatalogDictionaries() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [kind, setKind] = useState<"categories" | "units">("categories")
  const [name, setName] = useState("")
  const [id, setId] = useState("")
  const [active, setActive] = useState(true)
  const [production, setProduction] = useState("")
  const [warehouse, setWarehouse] = useState("")
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "catalog.manage")
  const dict = useQuery({
    queryKey: ["catalog-dictionaries"],
    queryFn: async () => (await CatalogService.dictionaries()).data,
    enabled: allowed,
  })
  const routing = useQuery({
    queryKey: ["order-routing"],
    queryFn: async () => (await CatalogService.routing()).data,
    enabled: allowed,
  })
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    try {
      await fn()
      setMessage("保存成功")
      await qc.invalidateQueries()
    } catch (e) {
      setMessage(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed) return <p role="alert">没有主数据管理权限</p>
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">物品分类及计量单位管理</h1>
      <Link className="underline" to="/catalog">
        返回物品管理
      </Link>
      {message && <p role="status">{message}</p>}
      <div className="flex gap-3">
        {(["categories", "units"] as const).map((k) => (
          <Button
            key={k}
            variant={kind === k ? "default" : "outline"}
            onClick={() => {
              setKind(k)
              setId("")
              setName("")
              setActive(true)
            }}
          >
            {k === "categories" ? "分类管理" : "单位管理"}
          </Button>
        ))}
      </div>
      <form
        className="space-y-3 border rounded-lg p-4"
        onSubmit={(e) => {
          e.preventDefault()
          run(async () => {
            if (id)
              await CatalogService.saveDictionary({
                path: { kind, object_id: id },
                body: { name, is_active: active },
              })
            else
              await CatalogService.createDictionary({
                path: { kind },
                body: { name, is_active: active },
              })
            setId("")
            setName("")
            setActive(true)
          })
        }}
      >
        <TextField
          label={kind === "categories" ? "分类名称" : "单位名称"}
          required
          maxLength={80}
          value={name}
          onChange={setName}
        />
        <label className="flex gap-2">
          <input
            type="checkbox"
            checked={active}
            onChange={(e) => setActive(e.target.checked)}
          />
          启用
        </label>
        <Button disabled={busy} type="submit">
          保存分类或单位
        </Button>
      </form>
      {dict.data?.[kind].map((d) => (
        <div
          className="flex justify-between gap-3 border rounded-lg p-3"
          key={d.id}
        >
          <span>
            {d.name} · {d.is_active ? "启用" : "停用"}
          </span>
          <Button
            variant="outline"
            onClick={() => {
              setId(d.id!)
              setName(d.name)
              setActive(Boolean(d.is_active))
            }}
          >
            编辑{d.name}
          </Button>
        </div>
      ))}
      <form
        className="space-y-3 border rounded-lg p-4"
        onSubmit={(e) => {
          e.preventDefault()
          run(() =>
            CatalogService.saveRouting({
              body: {
                production_department_id:
                  production ||
                  routing.data?.routing?.production_department_id ||
                  "",
                warehouse_department_id:
                  warehouse ||
                  routing.data?.routing?.warehouse_department_id ||
                  "",
              },
            }),
          )
        }}
      >
        <h2 className="font-semibold">订单确认任务责任部门</h2>
        <p>修改后仅影响今后确认的订单；不改动已生成任务。</p>
        {(
          [
            [
              "生产责任部门",
              production ||
                routing.data?.routing?.production_department_id ||
                "",
              setProduction,
            ],
            [
              "仓库责任部门",
              warehouse || routing.data?.routing?.warehouse_department_id || "",
              setWarehouse,
            ],
          ] as const
        ).map(([label, value, change]) => (
          <Field key={label} label={label}>
            <select
              className={selectClass}
              required
              value={value}
              onChange={(e) => change(e.target.value)}
            >
              <option value="">请选择部门</option>
              {routing.data?.departments.map((d) => (
                <option value={d.id} key={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </Field>
        ))}
        <Button type="submit" disabled={busy}>
          保存任务部门
        </Button>
      </form>
    </div>
  )
}

function CatalogHistory({ itemId }: { itemId: string }) {
  const query = useQuery({
    queryKey: ["catalog-audit", itemId],
    queryFn: async () =>
      (await CatalogService.itemAudit({ path: { item_id: itemId } })).data,
  })
  return (
    <div className="space-y-3">
      {query.error && <p role="alert">{errorText(query.error)}</p>}
      {query.data?.map((event) => (
        <AuditSummary key={event.id} event={event} />
      ))}
    </div>
  )
}
