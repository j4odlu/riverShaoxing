import { createFileRoute } from "@tanstack/react-router"
import { Orders } from "@/components/Enterprise/Orders"
export const Route = createFileRoute("/_layout/orders")({
  component: Orders,
  validateSearch: (s: Record<string, unknown>): { id?: string } => ({
    id: typeof s.id === "string" ? s.id : undefined,
  }),
})
