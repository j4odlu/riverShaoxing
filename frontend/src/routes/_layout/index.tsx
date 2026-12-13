import { createFileRoute } from "@tanstack/react-router"
import { Home } from "@/components/Enterprise/Home"

export const Route = createFileRoute("/_layout/")({
  component: Home,
})
