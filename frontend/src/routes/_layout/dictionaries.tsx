import { createFileRoute } from "@tanstack/react-router"
import { CatalogDictionaries } from "@/components/Enterprise/Catalog"
export const Route = createFileRoute("/_layout/dictionaries")({
  component: CatalogDictionaries,
})
