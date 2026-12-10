import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { EnterpriseService, FeedbackService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  can,
  errorText,
  Field,
  selectClass,
  useEnterprise,
} from "@/lib/enterprise"

export function ServiceRouting() {
  const { data: context } = useEnterprise()
  const qc = useQueryClient()
  const [lab, setLab] = useState<string | null>(null)
  const [office, setOffice] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const config = useQuery({
    queryKey: ["service-routing"],
    queryFn: async () => (await FeedbackService.routing()).data,
    enabled: can(context, "organization.manage"),
  })
  const departments = useQuery({
    queryKey: ["service-routing-departments"],
    queryFn: async () =>
      (await EnterpriseService.organization()).data.departments,
    enabled: can(context, "organization.manage"),
  })
  if (!can(context, "organization.manage")) return null
  return (
    <section className="rounded-lg border p-4 space-y-3">
      <h2 className="font-semibold">技术服务协作接收部门</h2>
      <p>测试路由配置仅影响新提交业务；历史任务保留原接收部门。</p>
      {(error || config.error || departments.error) && (
        <p role="alert">
          {error || errorText(config.error || departments.error)}
        </p>
      )}
      <Field label="反馈总经办接收部门">
        <select
          className={selectClass}
          value={office || config.data?.office_department_id || ""}
          onChange={(e) => setOffice(e.target.value)}
        >
          <option value="">请选择部门</option>
          {departments.data?.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="实验室接收部门">
        <select
          className={selectClass}
          value={lab ?? config.data?.lab_department_id ?? ""}
          onChange={(e) => setLab(e.target.value)}
        >
          <option value="">未配置，不开放新申请提交</option>
          {departments.data?.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </Field>
      <Button
        disabled={busy || !(office || config.data?.office_department_id)}
        onClick={async () => {
          setBusy(true)
          setError("")
          try {
            await FeedbackService.saveRouting({
              body: {
                lab_department_id:
                  (lab ?? config.data?.lab_department_id) || null,
                office_department_id:
                  office || config.data!.office_department_id,
              },
            })
            await qc.invalidateQueries({ queryKey: ["service-routing"] })
          } catch (e) {
            setError(errorText(e))
          } finally {
            setBusy(false)
          }
        }}
      >
        保存协作接收部门
      </Button>
    </section>
  )
}
