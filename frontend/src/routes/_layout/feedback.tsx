import { createFileRoute } from "@tanstack/react-router"
import { Feedback } from "@/components/Enterprise/Feedback"

export const Route = createFileRoute("/_layout/feedback")({
  component: Feedback,
  validateSearch: (
    search: Record<string, unknown>,
  ): {
    id?: string
    mine?: boolean
    new?: boolean
    customer_id?: string
    service_id?: string
    order_id?: string
  } => ({
    mine: search.mine === true || search.mine === "true" ? true : undefined,
    id: typeof search.id === "string" ? search.id : undefined,
    new: search.new === true || search.new === "true" ? true : undefined,
    customer_id:
      typeof search.customer_id === "string" ? search.customer_id : undefined,
    service_id:
      typeof search.service_id === "string" ? search.service_id : undefined,
    order_id: typeof search.order_id === "string" ? search.order_id : undefined,
  }),
})
