import { createFileRoute } from "@tanstack/react-router"
import { UnifiedQueries } from "@/components/Enterprise/UnifiedQueries"
export const Route = createFileRoute("/_layout/business-query")({
  component: UnifiedQueries,
})
