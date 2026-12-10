import { createFileRoute } from "@tanstack/react-router"
import { Matters } from "@/components/Enterprise/Matters"

export const Route = createFileRoute("/_layout/matters")({
  component: Matters,
  validateSearch: (
    search: Record<string, unknown>,
  ): { id?: string; new?: boolean; mine?: boolean; kind?: string } => ({
    id: typeof search.id === "string" ? search.id : undefined,
    new: search.new === true || search.new === "true" ? true : undefined,
    mine: search.mine === true || search.mine === "true" ? true : undefined,
    kind: ["administrative", "publicity", "supervision"].includes(
      String(search.kind),
    )
      ? String(search.kind)
      : undefined,
  }),
})
