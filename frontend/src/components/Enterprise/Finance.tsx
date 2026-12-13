import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate, useSearch } from "@tanstack/react-router"
import { useState,useEffect } from "react"
import {
  type BusinessView,
  type ExpenseCreate,
  type ExpenseView,
  FinanceService,
  type PaymentCreate,
  type PaymentView,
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

type Tab = "business" | "expenses" | "payments"
const states: Record<string, string> = {
  pending: "待业务确认",
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
  reversed: "已冲销",
}
const policy =
  "本地测试制度：人民币、不计算税额。业务确认、收付款及费用不代表正式会计凭证、税务处理或收入确认；正式财务制度仍待客户确认。"
const today = () =>
  new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Shanghai" })
const money = (value: string | number | undefined) => `¥${decimalText(value)}`

export function Finance() {
  const { data: context } = useEnterprise()
  const { id, tab = "business" } = useSearch({ from: "/_layout/finance" })
  const nav = useNavigate()
  const qc = useQueryClient()
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [offset, setOffset] = useState(0)
  const [expenseId, setExpenseId] = useState<string | null>(tab==="expenses"?id||null:null)
  useEffect(()=>{setExpenseId(tab==="expenses"?id||null:null)},[id,tab])
  const [newExpense, setNewExpense] = useState(false)
  const [paymentTarget, setPaymentTarget] = useState<{
    business?: BusinessView
    expense?: ExpenseView
  } | null>(null)
  const [payment, setPayment] = useState<PaymentView | null>(null)
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const allowed = can(context, "finance.read")
  const expenseAllowed = can(context, "expenses.read")
  const summary = useQuery({
    queryKey: ["finance-summary"],
    queryFn: async () => (await FinanceService.summary()).data,
    enabled: allowed,
  })
  const records = useQuery({
    queryKey: ["finance-business", search, status, offset],
    queryFn: async () =>
      (
        await FinanceService.businessRecords({
          query: {
            search,
            status: status
              ? (status as "pending" | "confirmed" | "cancelled")
              : undefined,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: allowed && tab === "business" && !id,
  })
  const business = useQuery({
    queryKey: ["finance-business-detail", id],
    queryFn: async () =>
      (await FinanceService.businessDetail({ path: { business_id: id! } }))
        .data,
    enabled: allowed && tab === "business" && Boolean(id),
  })
  const expenses = useQuery({
    queryKey: ["finance-expenses", search, offset],
    queryFn: async () =>
      (await FinanceService.expenses({ query: { search, offset, limit: 10 } }))
        .data,
    enabled: expenseAllowed && tab === "expenses" && !expenseId && !newExpense,
  })
  const expense = useQuery({
    queryKey: ["finance-expense-detail", expenseId],
    queryFn: async () =>
      (await FinanceService.expenseDetail({ path: { expense_id: expenseId! } }))
        .data,
    enabled: expenseAllowed && Boolean(expenseId),
  })
  const refresh = async () => {
    await qc.invalidateQueries()
    setMessage("操作成功")
  }
  const run = async (fn: () => Promise<unknown>) => {
    if (busy) return
    setBusy(true)
    setMessage("")
    try {
      await fn()
      await refresh()
    } catch (error) {
      setMessage(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  if (!context) return <p>正在加载…</p>
  if (!allowed && !expenseAllowed)
    return <p role="alert">没有业务财务访问权限</p>
  if (paymentTarget)
    return (
      <PaymentForm
        {...paymentTarget}
        onCancel={() => setPaymentTarget(null)}
        onSaved={async (saved) => {
          setPaymentTarget(null)
          setPayment(saved)
          await refresh()
        }}
      />
    )
  if (payment)
    return (
      <PaymentDetail
        payment={payment}
        onBack={() => setPayment(null)}
        onChanged={async (value) => {
          setPayment(value)
          await refresh()
        }}
      />
    )
  if (newExpense)
    return (
      <ExpenseForm
        onCancel={() => setNewExpense(false)}
        onSaved={async (value) => {
          setNewExpense(false)
          setExpenseId(value.id)
          await refresh()
        }}
      />
    )
  const changeTab = (value: Tab) => {
    setExpenseId(null)
    setNewExpense(false)
    setSearch("")
    setStatus("")
    setOffset(0)
    setMessage("")
    nav({ to: "/finance", search: { tab: value } })
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold">业务财务管理</h1>
      <p className="text-sm text-muted-foreground">{policy}</p>
      <div className="flex flex-wrap gap-2">
        {allowed && (
          <Button
            variant={tab === "business" ? "default" : "outline"}
            onClick={() => changeTab("business")}
          >
            发货业务确认
          </Button>
        )}
        {expenseAllowed && (
          <Button
            variant={tab === "expenses" ? "default" : "outline"}
            onClick={() => changeTab("expenses")}
          >
            独立费用
          </Button>
        )}
        {allowed && (
          <Button
            variant={tab === "payments" ? "default" : "outline"}
            onClick={() => changeTab("payments")}
          >
            收付款记录
          </Button>
        )}
      </div>
      {message && <p role="status">{message}</p>}
      {allowed && !id && !expenseId && summary.data && (
        <section
          className="grid gap-3 sm:grid-cols-2"
          data-testid="finance-summary"
        >
          {[
            ["授权订单金额", summary.data.order_amount],
            ["待业务确认金额", summary.data.pending_amount],
            ["已确认业务金额", summary.data.confirmed_amount],
            ["实际收款", summary.data.received_amount],
            ["尚未结清金额", summary.data.outstanding_amount],
            ["已确认费用", summary.data.expense_amount],
            ["实际费用付款", summary.data.paid_expense_amount],
          ].map(([name, value]) => (
            <div className="rounded-lg border p-3" key={String(name)}>
              <p className="text-sm text-muted-foreground">{name}</p>
              <p>{money(value)}</p>
            </div>
          ))}
        </section>
      )}
      {summary.error && allowed && (
        <p role="alert">{errorText(summary.error)}</p>
      )}
      {tab === "business" &&
        (allowed ? (
          id ? (
            business.error ? (
              <p role="alert">{errorText(business.error)}</p>
            ) : business.data ? (
              <BusinessDetail
                business={business.data}
                busy={busy}
                onConfirm={() =>
                  run(() =>
                    FinanceService.confirmBusiness({
                      path: { business_id: business.data!.id },
                      body: {
                        version: business.data!.version,
                        reason: "按本地测试制度进行业务确认",
                      },
                    }),
                  )
                }
                onCreatePayment={() =>
                  setPaymentTarget({ business: business.data! })
                }
                onOpenPayment={setPayment}
                onBack={() =>
                  nav({ to: "/finance", search: { tab: "business" } })
                }
              />
            ) : (
              <p>正在加载财务业务…</p>
            )
          ) : (
            <>
              <TextField
                label="搜索订单或发货业务"
                value={search}
                onChange={(value) => {
                  setSearch(value)
                  setOffset(0)
                }}
              />
              <Field label="业务确认状态">
                <select
                  className={selectClass}
                  value={status}
                  onChange={(e) => {
                    setStatus(e.target.value)
                    setOffset(0)
                  }}
                >
                  <option value="">全部状态</option>
                  <option value="pending">待业务确认</option>
                  <option value="confirmed">已确认</option>
                  <option value="cancelled">已取消</option>
                </select>
              </Field>
              {records.error && <p role="alert">{errorText(records.error)}</p>}
              <p>共 {records.data?.count || 0} 条授权业务记录</p>
              <div className="overflow-x-auto rounded-xl border bg-card shadow-sm">
                <table className="w-full text-sm">
                  <thead className="bg-muted/60 text-xs text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5 text-left font-medium">发货单</th>
                      <th className="px-4 py-2.5 text-left font-medium">关联订单</th>
                      <th className="px-4 py-2.5 text-left font-medium">客户</th>
                      <th className="px-4 py-2.5 text-right font-medium">业务金额</th>
                      <th className="px-4 py-2.5 text-right font-medium">已收</th>
                      <th className="px-4 py-2.5 text-right font-medium">未收</th>
                      <th className="px-4 py-2.5 text-left font-medium">状态</th>
                      <th className="px-4 py-2.5 text-right font-medium">操作</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {(records.data?.data ?? []).map((record) => (
                      <tr key={record.id} className="hover:bg-accent/40">
                        <td className="px-4 py-3 font-medium whitespace-nowrap">
                          {record.shipment_code}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap text-muted-foreground">
                          {record.order_code}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {record.customer_name}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          {money(record.amount)}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap text-muted-foreground">
                          {money(record.paid)}
                        </td>
                        <td className="px-4 py-3 text-right whitespace-nowrap">
                          {Number(record.outstanding) > 0 ? (
                            <span className="text-destructive">
                              {money(record.outstanding)}
                            </span>
                          ) : (
                            <span className="text-muted-foreground">¥0.00</span>
                          )}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={
                              record.status === "confirmed"
                                ? "rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs text-primary"
                                : record.status === "cancelled"
                                  ? "rounded-md border border-destructive/30 bg-destructive/10 px-2 py-0.5 text-xs text-destructive"
                                  : "rounded-md border bg-muted px-2 py-0.5 text-xs text-muted-foreground"
                            }
                          >
                            {states[record.status] ?? record.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setMessage("")
                              nav({
                                to: "/finance",
                                search: { id: record.id, tab: "business" },
                              })
                            }}
                          >
                            查看 / 收款
                          </Button>
                        </td>
                      </tr>
                    ))}
                    {records.data && records.data.data.length === 0 && (
                      <tr>
                        <td
                          colSpan={8}
                          className="px-4 py-10 text-center text-sm text-muted-foreground"
                        >
                          暂无授权业务财务记录。发货确认后会自动生成业务金额来源。
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              <Pager
                offset={offset}
                count={records.data?.count || 0}
                setOffset={setOffset}
              />
              <ExportButton kind="business" search={search} status={status} />
            </>
          )
        ) : (
          <p role="alert">没有财务业务读取权限</p>
        ))}
      {tab === "expenses" &&
        (expenseAllowed ? (
          expenseId ? (
            expense.error ? (
              <p role="alert">{errorText(expense.error)}</p>
            ) : expense.data ? (
              <ExpenseDetail
                expense={expense.data}
                onBack={() => {
                  setExpenseId(null)
                  setMessage("")
                }}
                onCreatePayment={() =>
                  setPaymentTarget({ expense: expense.data! })
                }
                onChanged={refresh}
                onOpenPayment={setPayment}
              />
            ) : (
              <p>正在加载费用…</p>
            )
          ) : (
            <>
              {can(context, "expenses.create") && (
                <Button onClick={() => setNewExpense(true)}>
                  新建独立费用
                </Button>
              )}
              <TextField
                label="搜索费用编号或类别"
                value={search}
                onChange={(value) => {
                  setSearch(value)
                  setOffset(0)
                }}
              />
              {expenses.error && (
                <p role="alert">{errorText(expenses.error)}</p>
              )}
              <p>共 {expenses.data?.count || 0} 条授权费用</p>
              {expenses.data?.data.map((row) => (
                <button
                  type="button"
                  key={row.id}
                  className="w-full rounded-lg border p-4 text-left break-words"
                  onClick={() => setExpenseId(row.id)}
                >
                  {row.code} · {row.category} · {money(row.amount)} ·{" "}
                  {states[row.status]}
                </button>
              ))}
              <Pager
                offset={offset}
                count={expenses.data?.count || 0}
                setOffset={setOffset}
              />
              <ExportButton kind="expenses" search={search} />
            </>
          )
        ) : (
          <p role="alert">没有费用读取权限</p>
        ))}
      {tab === "payments" && allowed && (
        <>
          <PaymentList onOpen={setPayment} />
          <ExportButton kind="payments" search="" />
        </>
      )}
    </div>
  )
}

function Pager({
  offset,
  count,
  setOffset,
}: {
  offset: number
  count: number
  setOffset: (value: number) => void
}) {
  return (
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
        disabled={offset + 10 >= count}
        onClick={() => setOffset(offset + 10)}
      >
        下一页
      </Button>
    </div>
  )
}

function BusinessDetail({
  business,
  busy,
  onConfirm,
  onCreatePayment,
  onBack,
  onOpenPayment,
}: {
  business: BusinessView
  busy: boolean
  onConfirm: () => void
  onCreatePayment: () => void
  onBack: () => void
  onOpenPayment: (payment: PaymentView) => void
}) {
  const { data: context } = useEnterprise()
  return (
    <div className="space-y-4">
      <Button variant="outline" onClick={onBack}>
        返回财务业务列表
      </Button>
      <h2 className="text-xl font-semibold">发货业务财务详情</h2>
      <p>
        {business.shipment_code} · {states[business.status]}
      </p>
      <p>
        来源订单：{business.order_code} · 客户：{business.customer_name}
      </p>
      <section
        className="rounded-lg border p-4 space-y-2"
        data-testid="finance-business-amounts"
      >
        <p>订单金额：{money(business.order_amount)}</p>
        <p>本次发货业务金额：{money(business.amount)}</p>
        <p>实际已收款：{money(business.paid)}</p>
        <p>尚未结清金额：{money(business.outstanding)}</p>
        <p>创建时间：{formatTime(business.created_at)}</p>
        <p>业务确认时间：{formatTime(business.confirmed_at)}</p>
      </section>
      <h3 className="font-semibold">发货对应交易快照</h3>
      {business.lines.map((line, index) => (
        <div
          className="rounded-lg border p-3"
          key={`${line.item_code}-${index}`}
        >
          <p>
            {line.item_code} · {line.item_name} · {decimalText(line.quantity)}{" "}
            {line.unit_name}
          </p>
          <p>
            单价 {money(line.unit_price)} · 本行金额 {money(line.amount)}
          </p>
        </div>
      ))}
      {business.status === "pending" && can(context, "finance.confirm") && (
        <Button disabled={busy} onClick={onConfirm}>
          确认业务财务记录
        </Button>
      )}
      {business.status === "confirmed" && can(context, "finance.payment") && (
        <Button onClick={onCreatePayment}>新建收款</Button>
      )}
      <BusinessFiles
        kind="finance_business"
        objectId={business.id}
        writable={
          business.status === "pending" && can(context, "finance.confirm")
        }
      />
      <PaymentList businessId={business.id} onOpen={onOpenPayment} />
      <FinanceAudit kind="finance_business" objectId={business.id} />
    </div>
  )
}

function PaymentList({
  businessId,
  expenseId,
  onOpen,
}: {
  businessId?: string
  expenseId?: string
  onOpen: (payment: PaymentView) => void
}) {
  const { data: context } = useEnterprise()
  const [offset, setOffset] = useState(0)
  const list = useQuery({
    queryKey: ["finance-payments", businessId, expenseId, offset],
    queryFn: async () =>
      (
        await FinanceService.payments({
          query: {
            business_id: businessId,
            expense_id: expenseId,
            offset,
            limit: 10,
          },
        })
      ).data,
    enabled: can(context, "finance.read"),
  })
  if (!can(context, "finance.read")) return null
  return (
    <section className="space-y-3">
      <h3 className="font-semibold">实际收付款记录</h3>
      {list.error && <p role="alert">{errorText(list.error)}</p>}
      {list.data?.data.map((payment) => (
        <button
          type="button"
          key={payment.id}
          className="w-full rounded-lg border p-3 text-left break-words"
          onClick={() => onOpen(payment)}
        >
          {payment.code} · {payment.direction === "receipt" ? "收款" : "付款"} ·{" "}
          {money(payment.amount)} ·{" "}
          {payment.is_reversed ? "已冲销" : states[payment.status]}
        </button>
      ))}
      {!list.isLoading && !list.error && !list.data?.count && (
        <p>暂无实际收付款记录</p>
      )}
      <Pager
        offset={offset}
        count={list.data?.count || 0}
        setOffset={setOffset}
      />
    </section>
  )
}

function PaymentForm({
  business,
  expense,
  onSaved,
  onCancel,
}: {
  business?: BusinessView
  expense?: ExpenseView
  onSaved: (value: PaymentView) => Promise<void>
  onCancel: () => void
}) {
  const [data, setData] = useState<PaymentCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    business_id: business?.id || null,
    expense_id: expense?.id || null,
    direction: business ? "receipt" : "payment",
    amount: "",
    currency: "CNY",
    paid_on: today(),
    method: "银行转账",
    counterparty: business?.customer_name || expense?.counterparty || "",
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
        setError("")
        try {
          await onSaved(
            (await FinanceService.createPayment({ body: data })).data,
          )
        } catch (error) {
          setError(errorText(error))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">
        {business ? "新建收款草稿" : "新建费用付款草稿"}
      </h1>
      <p>{policy}</p>
      {error && <p role="alert">{error}</p>}
      <p>
        来源：{business ? business.shipment_code : expense?.code}
        ；保存草稿不计入实际收付款，需另行确认。
      </p>
      <TextField
        label="收付款编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="实际收付款金额"
        required
        value={String(data.amount)}
        onChange={(amount) => setData({ ...data, amount })}
      />
      <TextField
        label="收付款日期"
        type="date"
        required
        value={data.paid_on}
        onChange={(paid_on) => setData({ ...data, paid_on })}
      />
      <TextField
        label="收付款方式"
        required
        value={data.method}
        onChange={(method) => setData({ ...data, method })}
      />
      <TextField
        label="收付款往来方"
        required
        value={data.counterparty || ""}
        onChange={(counterparty) => setData({ ...data, counterparty })}
      />
      <TextField
        label="收付款备注"
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      <p>币种：人民币 CNY</p>
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          保存收付款草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑收付款
        </Button>
      </div>
    </form>
  )
}

function PaymentDetail({
  payment,
  onBack,
  onChanged,
}: {
  payment: PaymentView
  onBack: () => void
  onChanged: (value: PaymentView) => Promise<void>
}) {
  const { data: context } = useEnterprise()
  const [reason, setReason] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const act = async (action: "confirm" | "cancel" | "reverse") => {
    if (busy) return
    setBusy(true)
    setError("")
    try {
      await onChanged(
        (
          await FinanceService.paymentAction({
            path: { payment_id: payment.id, action },
            body: { version: payment.version, reason },
          })
        ).data,
      )
    } catch (error) {
      setError(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-4">
      <Button variant="outline" onClick={onBack}>
        返回收付款来源
      </Button>
      <h1 className="text-2xl font-semibold">收付款记录详情</h1>
      <p>{policy}</p>
      <p data-testid="payment-status">
        {payment.code} ·{" "}
        {payment.is_reversed ? "已冲销" : states[payment.status]}
      </p>
      <p>
        方向：{payment.direction === "receipt" ? "收款" : "付款"} · 金额：
        {money(payment.amount)} · 人民币 CNY
      </p>
      <p>
        实际日期：{payment.paid_on} · 方式：{payment.method}
      </p>
      <p>
        往来方：{payment.counterparty} · 备注：{payment.notes || "—"}
      </p>
      {error && <p role="alert">{error}</p>}
      {can(context, "finance.payment") &&
        !payment.reversal_of &&
        !payment.is_reversed && (
          <>
            {payment.status === "draft" && (
              <Button disabled={busy} onClick={() => act("confirm")}>
                {payment.direction === "receipt" ? "确认收款" : "确认付款"}
              </Button>
            )}
            {["draft", "confirmed"].includes(payment.status) && (
              <form
                className="rounded-lg border p-4 space-y-3"
                onSubmit={(e) => {
                  e.preventDefault()
                  act(payment.status === "draft" ? "cancel" : "reverse")
                }}
              >
                <TextField
                  label="收付款操作原因"
                  required
                  value={reason}
                  onChange={setReason}
                />
                <Button type="submit" disabled={busy} variant="outline">
                  {payment.status === "draft" ? "取消收付款草稿" : "冲销收付款"}
                </Button>
              </form>
            )}
          </>
        )}
      <BusinessFiles
        kind="payment"
        objectId={payment.id}
        writable={payment.status === "draft" && can(context, "finance.payment")}
      />
      <FinanceAudit kind="payment" objectId={payment.id} />
    </div>
  )
}

function ExpenseForm({
  onSaved,
  onCancel,
}: {
  onSaved: (value: ExpenseView) => Promise<void>
  onCancel: () => void
}) {
  const options = useQuery({
    queryKey: ["finance-options"],
    queryFn: async () => (await FinanceService.options()).data,
  })
  const [data, setData] = useState<ExpenseCreate>({
    code: "",
    request_id: crypto.randomUUID(),
    category: "",
    occurred_on: today(),
    amount: "",
    currency: "CNY",
    department_id: "",
    counterparty: "",
    notes: "",
    customer_id: null,
    order_id: null,
    work_order_id: null,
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
          await onSaved(
            (await FinanceService.createExpense({ body: data })).data,
          )
        } catch (error) {
          setError(errorText(error))
        } finally {
          setBusy(false)
        }
      }}
    >
      <h1 className="text-2xl font-semibold">新建独立费用</h1>
      <p>{policy}</p>
      <p>费用可独立录入，不强制关联客户、订单或工单。</p>
      {(error || options.error) && (
        <p role="alert">{error || errorText(options.error)}</p>
      )}
      <TextField
        label="费用编号"
        required
        maxLength={50}
        value={data.code}
        onChange={(code) => setData({ ...data, code })}
      />
      <TextField
        label="费用类别"
        required
        value={data.category}
        onChange={(category) => setData({ ...data, category })}
      />
      <TextField
        label="费用发生日期"
        required
        type="date"
        value={data.occurred_on}
        onChange={(occurred_on) => setData({ ...data, occurred_on })}
      />
      <TextField
        label="费用金额"
        required
        value={String(data.amount)}
        onChange={(amount) => setData({ ...data, amount })}
      />
      <Field label="费用所属部门">
        <select
          className={selectClass}
          required
          value={data.department_id}
          onChange={(e) => setData({ ...data, department_id: e.target.value })}
        >
          <option value="">请选择部门</option>
          {options.data?.departments.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
      </Field>
      <TextField
        label="费用往来方"
        required
        value={data.counterparty || ""}
        onChange={(counterparty) => setData({ ...data, counterparty })}
      />
      <TextField
        label="费用说明"
        required
        value={data.notes || ""}
        onChange={(notes) => setData({ ...data, notes })}
      />
      <Field label="可选关联客户">
        <select
          className={selectClass}
          value={data.customer_id || ""}
          onChange={(e) =>
            setData({ ...data, customer_id: e.target.value || null })
          }
        >
          <option value="">不关联客户</option>
          {options.data?.customers.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="可选关联订单">
        <select
          className={selectClass}
          value={data.order_id || ""}
          onChange={(e) =>
            setData({ ...data, order_id: e.target.value || null })
          }
        >
          <option value="">不关联订单</option>
          {options.data?.orders.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="可选关联工单">
        <select
          className={selectClass}
          value={data.work_order_id || ""}
          onChange={(e) =>
            setData({ ...data, work_order_id: e.target.value || null })
          }
        >
          <option value="">不关联工单</option>
          {options.data?.work_orders.map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
      </Field>
      <p>币种：人民币 CNY</p>
      <div className="flex gap-3">
        <Button type="submit" disabled={busy}>
          保存费用草稿
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          取消编辑费用
        </Button>
      </div>
    </form>
  )
}

function ExpenseDetail({
  expense,
  onBack,
  onCreatePayment,
  onChanged,
  onOpenPayment,
}: {
  expense: ExpenseView
  onBack: () => void
  onCreatePayment: () => void
  onChanged: () => Promise<void>
  onOpenPayment: (value: PaymentView) => void
}) {
  const { data: context } = useEnterprise()
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const act = async (action: "confirm" | "cancel") => {
    if (busy) return
    setBusy(true)
    try {
      await FinanceService.expenseAction({
        path: { expense_id: expense.id, action },
        body: { version: expense.version, reason },
      })
      await onChanged()
    } catch (error) {
      setError(errorText(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-4">
      <Button variant="outline" onClick={onBack}>
        返回独立费用列表
      </Button>
      <h2 className="text-xl font-semibold">独立费用详情</h2>
      <p data-testid="expense-status">
        {expense.code} · {states[expense.status]}
      </p>
      <p>
        {expense.category} · 发生日期：{expense.occurred_on}
      </p>
      <p>
        费用金额：{money(expense.amount)} · 往来方：{expense.counterparty}
      </p>
      <p>费用说明：{expense.notes}</p>
      <p>
        客户关联：{expense.customer_id ? "已关联" : "不关联客户"} · 订单关联：
        {expense.order_id ? "已关联" : "不关联订单"} · 工单关联：
        {expense.work_order_id ? "已关联" : "不关联工单"}
      </p>
      {error && <p role="alert">{error}</p>}
      {expense.status === "draft" && can(context, "expenses.confirm") && (
        <Button disabled={busy} onClick={() => act("confirm")}>
          确认费用
        </Button>
      )}
      {expense.status === "draft" && can(context, "expenses.create") && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            act("cancel")
          }}
        >
          <TextField
            label="费用取消原因"
            required
            value={reason}
            onChange={setReason}
          />
          <Button type="submit" variant="outline" disabled={busy}>
            取消费用草稿
          </Button>
        </form>
      )}
      {expense.status === "confirmed" && can(context, "finance.payment") && (
        <Button onClick={onCreatePayment}>新建费用付款</Button>
      )}
      <p data-testid="expense-balances">
        实际已付款：{money(expense.paid)} · 尚未支付：
        {money(expense.outstanding)}
      </p>
      <BusinessFiles
        kind="expense"
        objectId={expense.id}
        writable={expense.status === "draft" && can(context, "expenses.create")}
      />
      <PaymentList expenseId={expense.id} onOpen={onOpenPayment} />
      <FinanceAudit kind="expense" objectId={expense.id} />
    </div>
  )
}

function FinanceAudit({
  kind,
  objectId,
}: {
  kind: "finance_business" | "expense" | "payment"
  objectId: string
}) {
  const entries = useQuery({
    queryKey: ["finance-audit", kind, objectId],
    queryFn: async () =>
      (await FinanceService.audit({ path: { kind, object_id: objectId } }))
        .data,
  })
  const fields: Record<string, string> = {
    status: "状态",
    amount: "金额",
    paid: "实际收付款",
    outstanding: "未结清",
    reason: "操作原因",
    code: "编号",
    category: "费用类别",
    notes: "说明",
    counterparty: "往来方",
    method: "收付款方式",
    filename: "附件名称",
    size: "附件字节数",
  }
  const value = (v: unknown) =>
    v === null || v === undefined || v === ""
      ? "无"
      : states[String(v)] || String(v)
  return (
    <section className="space-y-3">
      <h3 className="font-semibold">财务操作历史</h3>
      {entries.error && <p role="alert">{errorText(entries.error)}</p>}
      {entries.data?.map((event) => (
        <article
          className="rounded-lg border p-3 space-y-2 text-sm break-words"
          key={event.id}
        >
          <p>
            {formatTime(event.occurred_at)} ·{" "}
            {event.result === "success" ? "业务操作成功" : "业务操作失败"}
          </p>
          {Object.entries(event.changes)
            .filter(([key]) => key in fields)
            .map(([key, raw]) => {
              const change = raw as { before: unknown; after: unknown }
              return (
                <p key={key}>
                  {fields[key]}：{value(change.before)} → {value(change.after)}
                </p>
              )
            })}
        </article>
      ))}
    </section>
  )
}

function ExportButton({
  kind,
  search,
  status,
}: {
  kind: Tab
  search: string
  status?: string
}) {
  const { data: context } = useEnterprise()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  if (!can(context, "finance.export")) return null
  return (
    <div className="space-y-2">
      {error && <p role="alert">{error}</p>}
      <Button
        variant="outline"
        disabled={busy}
        onClick={async () => {
          setBusy(true)
          setError("")
          try {
            const result = await FinanceService.exportRows({
              query: {
                kind,
                search,
                status: status
                  ? (status as "pending" | "confirmed" | "cancelled")
                  : undefined,
              },
              responseType: "blob",
            })
            const url = URL.createObjectURL(result.data as Blob)
            const link = document.createElement("a")
            link.href = url
            link.download = `业务财务-${kind}-${today()}.csv`
            link.click()
            setTimeout(() => URL.revokeObjectURL(url), 1000)
          } catch (error) {
            setError(errorText(error))
          } finally {
            setBusy(false)
          }
        }}
      >
        导出授权财务记录CSV
      </Button>
    </div>
  )
}
