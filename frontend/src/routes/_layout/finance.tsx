import { createFileRoute } from "@tanstack/react-router"
import { Finance } from "@/components/Enterprise/Finance"

export const Route = createFileRoute("/_layout/finance")({
  component: Finance,
  validateSearch: (
    s: Record<string, unknown>,
  ): { id?: string; tab?: "business" | "expenses" | "payments" } => ({
    id: typeof s.id === "string" ? s.id : undefined,
    tab: s.tab === "expenses" || s.tab === "payments" ? s.tab : "business",
  }),
})
