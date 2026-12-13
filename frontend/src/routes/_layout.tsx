import { createFileRoute, Link, Outlet, redirect, useRouterState } from "@tanstack/react-router"
import { Bell, Search } from "lucide-react"

import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

const TITLES: Record<string, string> = {
  "/": "企业首页",
  "/workbench": "个人工作台",
  "/customers": "客户管理",
  "/catalog": "产品及物料",
  "/orders": "销售订单",
  "/production-tasks": "生产需求",
  "/production": "生产工单",
  "/warehouse-tasks": "仓储管理",
  "/inventory": "库存台账",
  "/shipments": "发货物流",
  "/dispatch-tasks": "待发货及提醒",
  "/finance": "业务财务",
  "/services": "技术服务",
  "/feedback": "反馈与总经办",
  "/laboratory": "实验室",
  "/matters": "部门协作",
  "/personnel": "人事基础",
  "/business-query": "业务查询",
  "/reports": "数据报表",
  "/system": "系统管理",
}

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
      })
    }
  },
})

function Layout() {
  /* 演示环境标识：VITE_DEMO_BANNER=0 时关闭（正式部署使用） */
  const demoBanner = import.meta.env.VITE_DEMO_BANNER !== "0"
  const pathname = useRouterState({ select: (s) => s.location.pathname })
  const title = TITLES[pathname] ?? "企业经营管理系统"

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        {demoBanner && (
          <div className="bg-muted px-4 py-1.5 text-center text-[11px] tracking-wide text-muted-foreground">
            演示环境 · 当前页面数据为测试数据，不代表真实业务；正式上线以生产库与客户验收为准。
          </div>
        )}
        <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-3 border-b bg-background/85 px-4 backdrop-blur supports-[backdrop-filter]:bg-background/70">
          <SidebarTrigger className="-ml-1 text-muted-foreground" />
          <div className="flex min-w-0 items-center gap-1.5 text-sm">
            <span className="text-muted-foreground">企业经营管理系统</span>
            <span className="text-muted-foreground/50">/</span>
            <span className="truncate font-medium">{title}</span>
          </div>
          <div className="ml-auto flex items-center gap-1">
            <Link
              to="/business-query"
              className="flex items-center gap-1.5 rounded-lg border bg-card px-2.5 py-1.5 text-xs text-muted-foreground shadow-xs transition-colors hover:text-foreground"
            >
              <Search className="size-3.5" />
              检索
            </Link>
            <Link
              to="/workbench"
              className="flex size-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
              aria-label="通知中心"
            >
              <Bell className="size-4" />
            </Link>
          </div>
        </header>
        <main className="flex-1 p-6 md:p-8">
          <div className="mx-auto max-w-[1320px]">
            <Outlet />
          </div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}
