import { createFileRoute } from "@tanstack/react-router"
import { Inventory } from "@/components/Enterprise/Inventory"
export const Route = createFileRoute("/_layout/inventory")({
  component: Inventory,
  validateSearch: (s: Record<string, unknown>): { id?: string } => ({
    id: typeof s.id === "string" ? s.id : undefined,
  }),
})
