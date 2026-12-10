import { createFileRoute } from "@tanstack/react-router"
import { DepartmentTasks } from "@/components/Enterprise/DepartmentTasks"
export const Route = createFileRoute("/_layout/warehouse-tasks")({
  validateSearch:(s:Record<string,unknown>):{code?:string}=>({code:typeof s.code==="string"?s.code:undefined}),
  component:()=>{const search=Route.useSearch();return <DepartmentTasks kind="warehouse" initialSearch={search.code}/>},
})
