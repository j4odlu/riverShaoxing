import { createFileRoute } from "@tanstack/react-router"
import { DispatchTasks } from "@/components/Enterprise/DispatchTasks"

export const Route = createFileRoute("/_layout/dispatch-tasks")({
  component: DispatchTasks,
})
