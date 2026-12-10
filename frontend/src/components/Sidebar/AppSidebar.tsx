import { Home, Users } from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { can, useEnterprise } from "@/lib/enterprise"
import { type Item, Main } from "./Main"
import { User } from "./User"

const baseItems: Item[] = [
  { icon: Home, title: "首页", path: "/" },
  { icon: Home, title: "个人工作台", path: "/workbench" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { data: context } = useEnterprise()
  const items: Item[] = [
    ...baseItems,
    {
      icon: Users,
      title: "客户管理",
      path: "/customers",
      disabled: !can(context, "customers.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "产品及物料",
      path: "/catalog",
      disabled: !can(context, "catalog.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "销售管理",
      path: "/orders",
      disabled: !can(context, "orders.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "生产管理",
      path: "/production-tasks",
      disabled: !can(context, "tasks.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "仓储管理",
      path: "/warehouse-tasks",
      disabled: !can(context, "tasks.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "库存台账",
      path: "/inventory",
      disabled: !can(context, "inventory.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "生产工单",
      path: "/production",
      disabled: !can(context, "production.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "发货物流",
      path: "/shipments",
      disabled: !can(context, "shipments.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "待发货及提醒",
      path: "/dispatch-tasks",
      disabled: !can(context, "dispatch.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "业务财务",
      path: "/finance",
      disabled: !can(context, "finance.read") && !can(context, "expenses.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "技术服务",
      path: "/services",
      disabled: !can(context, "services.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "反馈与总经办",
      path: "/feedback",
      disabled: !can(context, "feedback.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "实验室",
      path: "/laboratory",
      disabled: !can(context, "lab.read"),
      unavailable: false,
    },
    {
      icon: Users,
      title: "部门协作（演示）",
      path: "/matters",
      disabled: !can(context, "matters.read"),
      unavailable: false,
    },
    {icon:Users,title:"统一业务查询",path:"/business-query",unavailable:false},
    {icon:Users,title:"人事基础（演示）",path:"/personnel",disabled:!can(context,"people.read"),unavailable:false},
    ...["数据报表"].map((title) => ({
      icon: Users,
      title,
      path: "",
      disabled: true,
      unavailable: true,
    })),
    {
      icon: Users,
      title: "系统管理",
      path: "/system",
      disabled: !can(context, "organization.manage"),
      unavailable: false,
    },
  ]

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
