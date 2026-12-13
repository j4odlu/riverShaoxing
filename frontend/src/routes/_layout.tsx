import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { Footer } from "@/components/Common/Footer"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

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
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        {demoBanner && (
          <div className="border-b bg-muted px-4 py-1.5 text-center text-xs text-muted-foreground">
            演示环境 · 当前页面数据为测试数据，不代表真实业务；正式上线以生产库与客户验收为准。
          </div>
        )}
        <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-2 border-b px-4">
          <SidebarTrigger className="-ml-1 text-muted-foreground" />
        </header>
        <main className="flex-1 p-6 md:p-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
        <Footer />
      </SidebarInset>
    </SidebarProvider>
  )
}
