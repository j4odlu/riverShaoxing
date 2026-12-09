import { createFileRoute } from "@tanstack/react-router"
import { DepartmentTasks } from "@/components/Enterprise/DepartmentTasks"
export const Route = createFileRoute("/_layout/warehouse-tasks")({
  component: () => <DepartmentTasks kind="warehouse" />,
})
