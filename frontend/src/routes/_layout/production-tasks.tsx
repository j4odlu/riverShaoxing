import { createFileRoute } from "@tanstack/react-router"
import { DepartmentTasks } from "@/components/Enterprise/DepartmentTasks"
export const Route = createFileRoute("/_layout/production-tasks")({
  validateSearch:(s:Record<string,unknown>):{code?:string}=>({code:typeof s.code==="string"?s.code:undefined}),
  component:()=>{const search=Route.useSearch();return <DepartmentTasks kind="production" initialSearch={search.code}/>},
})
