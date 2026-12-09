import { createFileRoute } from "@tanstack/react-router"
import { Workbench } from "@/components/Enterprise/Workbench"
export const Route = createFileRoute("/_layout/")({
  component: () => <Workbench home />,
})
