import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import {
  EnterpriseService,
  type MatterRoutingInput,
  MattersService,
} from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  selectClass,
  useEnterprise,
} from "@/lib/enterprise"
export function MatterRouting() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [kind, setKind] = useState<MatterRoutingInput["kind"]>("administrative")
  const [department, setDepartment] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const config = useQuery({
    queryKey: ["matter-routing"],
    queryFn: async () => (await MattersService.routing()).data,
    enabled: can(context, "organization.manage"),
  })
  const org = useQuery({
    queryKey: ["organization"],
    queryFn: async () => (await EnterpriseService.organization()).data,
    enabled: can(context, "organization.manage"),
  })
  if (!can(context, "organization.manage")) return null
  return (
    <section className="rounded-lg border p-4 space-y-3">
      <h2 className="font-semibold">暂定演示事项接收部门配置</h2>
      <p>行政、宣传及督办共用原任务；只影响新提交事项，非正式客户制度。</p>
      {(error || config.error || org.error) && (
        <p role="alert">{error || errorText(config.error || org.error)}</p>
      )}
      <Field label="协作演示类型">
        <select
          className={selectClass}
          value={kind}
          onChange={(e) => {
            setKind(e.target.value as MatterRoutingInput["kind"])
            setDepartment("")
          }}
        >
          <option value="administrative">行政事项</option>
          <option value="publicity">宣传协作</option>
          <option value="supervision">总经办督办</option>
        </select>
      </Field>
      <Field label="事项接收部门">
        <select
          className={selectClass}
          value={
            department ||
            config.data?.find((r) => r.kind === kind)?.department_id ||
            ""
          }
          onChange={(e) => setDepartment(e.target.value)}
        >
          <option value="">请选择</option>
          {org.data?.departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Button
        disabled={
          busy ||
          !(
            department ||
            config.data?.find((r) => r.kind === kind)?.department_id
          )
        }
        onClick={async () => {
          setBusy(true)
          setError("")
          try {
            await MattersService.saveRouting({
              body: {
                kind,
                department_id:
                  department ||
                  config.data!.find((r) => r.kind === kind)!.department_id,
              },
            })
            await qc.invalidateQueries({ queryKey: ["matter-routing"] })
          } catch (e) {
            setError(errorText(e))
          } finally {
            setBusy(false)
          }
        }}
      >
        保存事项接收部门
      </Button>
    </section>
  )
}
