import { createFileRoute } from "@tanstack/react-router"
import { Reports } from "@/components/Enterprise/Reports"

export const Route = createFileRoute("/_layout/reports")({
  component: Reports,
})
