import { createFileRoute } from "@tanstack/react-router"
import { SystemManagement } from "@/components/Enterprise/SystemManagement"
export const Route = createFileRoute("/_layout/system")({
  component: SystemManagement,
})
