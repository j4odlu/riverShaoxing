import { createFileRoute } from "@tanstack/react-router"
import { Services } from "@/components/Enterprise/Services"

export const Route = createFileRoute("/_layout/services")({
  component: Services,
  validateSearch: (
    search: Record<string, unknown>,
  ): { id?: string; customer_id?: string; order_id?: string } => ({
    id: typeof search.id === "string" ? search.id : undefined,
    customer_id:
      typeof search.customer_id === "string" ? search.customer_id : undefined,
    order_id: typeof search.order_id === "string" ? search.order_id : undefined,
  }),
})
