import { createFileRoute } from "@tanstack/react-router"
import { Personnel } from "@/components/Enterprise/Personnel"
export const Route = createFileRoute("/_layout/personnel")({
  component: Personnel,
})
