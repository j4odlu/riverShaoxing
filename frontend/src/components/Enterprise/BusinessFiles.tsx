import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { BusinessFilesService } from "@/client"
import { Button } from "@/components/ui/button"
import { errorText, formatTime } from "@/lib/enterprise"

export function BusinessFiles({
  kind,
  objectId,
  writable,
}: {
  kind:
    | "catalog_item"
    | "sales_order"
    | "stock_document"
    | "production_record"
    | "shipment"
    | "logistics"
    | "finance_business"
    | "expense"
    | "payment"
    | "matter"
    | "lab_request"
    | "lab_execution"
    | "lab_report"
    | "feedback"
    | "service_record"
    | "service_supplement"
  objectId: string
  writable: boolean
}) {
  const queryClient = useQueryClient()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const files = useQuery({
    queryKey: ["business-files", kind, objectId],
    queryFn: async () =>
      (
        await BusinessFilesService.listFiles({
          path: { kind, object_id: objectId },
        })
      ).data,
  })
  return (
    <section className="border rounded-lg p-4 space-y-3">
      <h2 className="font-semibold">业务附件</h2>
      <p className="text-sm text-muted-foreground">
        私有附件，单个不超过10MB（当前测试限制）；格式、业务状态及权限由服务器校验。
        {(kind === "service_record" || kind === "service_supplement") &&
          " 服务现场支持MP4/WebM视频。"}
      </p>
      {(error || files.error) && (
        <p role="alert">{error || errorText(files.error)}</p>
      )}
      {writable && (
        <label className="grid gap-2 text-sm">
          上传附件
          <input
            type="file"
            disabled={busy}
            accept={
              kind === "lab_report"
                ? ".pdf,.png,.jpg,.jpeg,.webp,.xlsx,.docx"
                : `.pdf,.png,.jpg,.jpeg,.webp,.txt,.csv,.xlsx,.docx${kind === "service_record" || kind === "service_supplement" ? ",.mp4,.webm" : ""}`
            }
            onChange={async (e) => {
              const input = e.currentTarget
              const file = input.files?.[0]
              if (!file || busy) return
              setBusy(true)
              setError("")
              try {
                await BusinessFilesService.upload({
                  path: { kind, object_id: objectId },
                  body: { file },
                })
                await queryClient.invalidateQueries({
                  queryKey: ["business-files", kind, objectId],
                })
              } catch (err) {
                setError(errorText(err))
              } finally {
                setBusy(false)
                input.value = ""
              }
            }}
          />
        </label>
      )}
      {files.data?.map((file) => (
        <div key={file.id} className="flex flex-wrap gap-3 items-center">
          <span className="min-w-0 max-w-full break-all">
            {file.filename} · {new Intl.NumberFormat("zh-CN").format(file.size)}{" "}
            字节 · {formatTime(file.created_at)}
          </span>
          <Button
            variant="outline"
            className="h-auto max-w-full whitespace-normal break-all text-left"
            onClick={async () => {
              try {
                const result = await BusinessFilesService.download({
                  path: { attachment_id: file.id! },
                  responseType: "blob",
                })
                const url = URL.createObjectURL(result.data as Blob)
                const a = document.createElement("a")
                a.href = url
                a.download = file.filename
                a.click()
                setTimeout(() => URL.revokeObjectURL(url), 1000)
              } catch (err) {
                setError(errorText(err))
              }
            }}
          >
            下载{file.filename}
          </Button>
        </div>
      ))}
      {!files.isLoading && !files.data?.length && <p>暂无附件</p>}
    </section>
  )
}
