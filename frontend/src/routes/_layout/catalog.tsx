import { createFileRoute } from "@tanstack/react-router"
import { Catalog } from "@/components/Enterprise/Catalog"
export const Route = createFileRoute("/_layout/catalog")({ component: Catalog })
