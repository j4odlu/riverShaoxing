import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { useState } from "react"
import { FinanceService, ShippingService } from "@/client"
import { Button } from "@/components/ui/button"
import { can, errorText, useEnterprise } from "@/lib/enterprise"
import { decimalText } from "@/lib/sales"
import { Logistics } from "./Logistics"

export function CustomerTransactions({ customerId }: { customerId: string }) {
  const { data: context } = useEnterprise()
  const [shippingOffset, setShippingOffset] = useState(0)
  const [financeOffset, setFinanceOffset] = useState(0)
  const [expanded, setExpanded] = useState("")
  const shipping = useQuery({
    queryKey: ["customer-shipments", customerId, shippingOffset],
    queryFn: async () =>
      (
        await ShippingService.shipments({
          query: { customer_id: customerId, offset: shippingOffset, limit: 5 },
        })
      ).data,
    enabled: can(context, "shipments.read"),
  })
  const finance = useQuery({
    queryKey: ["customer-finance", customerId, financeOffset],
    queryFn: async () =>
      (
        await FinanceService.businessRecords({
          query: { customer_id: customerId, offset: financeOffset, limit: 5 },
        })
      ).data,
    enabled: can(context, "finance.read"),
  })
  return (
    <>
      <section className="rounded-lg border p-4 space-y-3">
        <h2 className="font-semibold">客户发货及物流</h2>
        {!can(context, "shipments.read") ? (
          <p>没有发货及物流查询权限</p>
        ) : (
          <>
            {shipping.error && <p role="alert">{errorText(shipping.error)}</p>}
            {shipping.data?.data.map((s) => (
              <div className="border-b pb-3 space-y-2" key={s.id}>
                <Link
                  className="underline"
                  to="/shipments"
                  search={{ id: s.id }}
                >
                  {s.code} · {s.shipping_date}
                </Link>
                <Button
                  variant="outline"
                  onClick={() => setExpanded(expanded === s.id ? "" : s.id)}
                >
                  查询此发货物流
                </Button>
                {expanded === s.id && <Logistics shipmentId={s.id} />}
              </div>
            ))}
            {!shipping.isLoading &&
              !shipping.data?.count &&
              !shipping.error && <p>暂无授权发货记录</p>}
            <div className="flex flex-wrap gap-3">
              <Button
                variant="outline"
                disabled={!shippingOffset}
                onClick={() => setShippingOffset(shippingOffset - 5)}
              >
                上一页发货
              </Button>
              <Button
                variant="outline"
                disabled={shippingOffset + 5 >= (shipping.data?.count || 0)}
                onClick={() => setShippingOffset(shippingOffset + 5)}
              >
                下一页发货
              </Button>
            </div>
          </>
        )}
      </section>
      <section className="rounded-lg border p-4 space-y-3">
        <h2 className="font-semibold">客户授权业务财务</h2>
        {!can(context, "finance.read") ? (
          <p>没有业务财务金额查询权限</p>
        ) : (
          <>
            {finance.error && <p role="alert">{errorText(finance.error)}</p>}
            {finance.data?.data.map((b) => (
              <div className="border-b pb-3 space-y-2" key={b.id}>
                <Link
                  className="underline"
                  to="/finance"
                  search={{ id: b.id, tab: "business" }}
                >
                  {b.order_code} / {b.shipment_code}
                </Link>
                <p>
                  发货来源 ¥{decimalText(b.amount)} · 已收 ¥
                  {decimalText(b.paid)} · 待收 ¥{decimalText(b.outstanding)}
                </p>
              </div>
            ))}
            {!finance.isLoading && !finance.data?.count && !finance.error && (
              <p>暂无授权业务财务记录</p>
            )}
            <p className="text-sm text-muted-foreground">
              业务财务与正式会计收入分别管理。
            </p>
            <div className="flex flex-wrap gap-3">
              <Button
                variant="outline"
                disabled={!financeOffset}
                onClick={() => setFinanceOffset(financeOffset - 5)}
              >
                上一页财务
              </Button>
              <Button
                variant="outline"
                disabled={financeOffset + 5 >= (finance.data?.count || 0)}
                onClick={() => setFinanceOffset(financeOffset + 5)}
              >
                下一页财务
              </Button>
            </div>
          </>
        )}
      </section>
    </>
  )
}
