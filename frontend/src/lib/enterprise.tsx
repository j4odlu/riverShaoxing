import { useQuery } from "@tanstack/react-query"
import { AxiosError } from "axios"
import { cloneElement, type ReactElement, useId } from "react"
import { EnterpriseService } from "@/client"
import { Input } from "@/components/ui/input"

export const useEnterprise = () =>
  useQuery({
    queryKey: ["enterprise-context"],
    queryFn: async () => (await EnterpriseService.context()).data,
  })
export const formatTime = (value?: string | null) =>
  value
    ? new Intl.DateTimeFormat("zh-CN", {
        timeZone: "Asia/Shanghai",
        dateStyle: "medium",
        timeStyle: "short",
        hour12: false,
      }).format(new Date(value))
    : "—"
export const can = (
  context: ReturnType<typeof useEnterprise>["data"],
  permission: string,
) => Boolean(context?.is_admin || context?.permissions.includes(permission))
export function errorText(error: unknown): string {
  if (error instanceof AxiosError) {
    const detail = error.response?.data?.detail
    return typeof detail === "string"
      ? detail
      : "填写内容无效或操作失败，请检查后重试"
  }
  return error instanceof Error ? error.message : "操作失败"
}
export function Field({
  label,
  children,
}: {
  label: string
  children: ReactElement<{ id?: string }>
}) {
  const id = useId()
  return (
    <div className="grid gap-1 text-sm">
      <label htmlFor={id}>{label}</label>
      {cloneElement(children, { id })}
    </div>
  )
}
export function TextField({
  label,
  value,
  onChange,
  required = false,
  type = "text",
  maxLength = 500,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  required?: boolean
  type?: string
  maxLength?: number
}) {
  return (
    <Field label={label}>
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        required={required}
        type={type}
        maxLength={maxLength}
      />
    </Field>
  )
}
export const selectClass =
  "w-full rounded-md border bg-background px-3 py-2 text-sm"
