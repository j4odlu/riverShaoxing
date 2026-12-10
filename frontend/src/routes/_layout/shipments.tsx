import { createFileRoute } from "@tanstack/react-router"
import { Shipping } from "@/components/Enterprise/Shipping"

export const Route = createFileRoute("/_layout/shipments")({
  component: Shipping,
  validateSearch: (s: Record<string, unknown>): { id?: string } => ({
    id: typeof s.id === "string" ? s.id : undefined,
  }),
})
