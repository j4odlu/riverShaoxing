import { createFileRoute } from "@tanstack/react-router"
import { Customers } from "@/components/Enterprise/Customers"
export const Route = createFileRoute("/_layout/customers")({
  component: Customers,
  validateSearch: (search: Record<string, unknown>): { id?: string } => ({
    id: typeof search.id === "string" ? search.id : undefined,
  }),
})
