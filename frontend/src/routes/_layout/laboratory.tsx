import { createFileRoute } from "@tanstack/react-router"
import { Laboratory } from "@/components/Enterprise/Laboratory"

export const Route = createFileRoute("/_layout/laboratory")({
  component: Laboratory,
  validateSearch: (
    search: Record<string, unknown>,
  ): {
    id?: string
    report_id?: string
    new?: boolean
    customer_id?: string
    service_id?: string
    feedback_id?: string
    mine?: boolean
  } => ({
    id: typeof search.id === "string" ? search.id : undefined,
    report_id:
      typeof search.report_id === "string" ? search.report_id : undefined,
    new: search.new === true || search.new === "true" ? true : undefined,
    customer_id:
      typeof search.customer_id === "string" ? search.customer_id : undefined,
    service_id:
      typeof search.service_id === "string" ? search.service_id : undefined,
    feedback_id:
      typeof search.feedback_id === "string" ? search.feedback_id : undefined,
    mine: search.mine === true || search.mine === "true" ? true : undefined,
  }),
})
