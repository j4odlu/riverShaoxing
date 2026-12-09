import { createFileRoute } from "@tanstack/react-router"
import { Production } from "@/components/Enterprise/Production"
export const Route = createFileRoute("/_layout/production")({
  component: Production,
  validateSearch: (s: Record<string, unknown>): { id?: string } => ({
    id: typeof s.id === "string" ? s.id : undefined,
  }),
})
