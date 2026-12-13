import {
  AlarmClock,
  Boxes,
  Building2,
  ChartColumn,
  ClipboardList,
  Factory,
  FlaskConical,
  Home,
  LayoutDashboard,
  MessageSquareWarning,
  Package,
  Search,
  Settings,
  ShoppingCart,
  Truck,
  UserCog,
  Users,
  Wallet,
  Warehouse,
  Wrench,
} from "lucide-react"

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

const GROUP_MINE = "我的工作"
const GROUP_SALES = "客户与销售"
const GROUP_PROD = "生产与库存"
const GROUP_SHIP = "发货与财务"
const GROUP_SERVICE = "服务与协同"
const GROUP_SYSTEM = "查询与系统"

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { data: context } = useEnterprise()

  const items: Item[] = [
    { icon: Home, title: "首页", path: "/", group: GROUP_MINE },
    {
      icon: LayoutDashboard,
      title: "个人工作台",
      path: "/workbench",
      group: GROUP_MINE,
    },
    {
      icon: Users,
      title: "客户管理",
      path: "/customers",
      group: GROUP_SALES,
      disabled: !can(context, "customers.read"),
      unavailable: false,
    },
    {
      icon: Package,
      title: "产品及物料",
      path: "/catalog",
      group: GROUP_SALES,
      disabled: !can(context, "catalog.read"),
      unavailable: false,
    },
    {
      icon: ShoppingCart,
      title: "销售管理",
      path: "/orders",
      group: GROUP_SALES,
      disabled: !can(context, "orders.read"),
      unavailable: false,
    },
    {
      icon: Factory,
      title: "生产管理",
      path: "/production-tasks",
      group: GROUP_PROD,
      disabled: !can(context, "tasks.read"),
      unavailable: false,
    },
    {
      icon: ClipboardList,
      title: "生产工单",
      path: "/production",
      group: GROUP_PROD,
      disabled: !can(context, "production.read"),
      unavailable: false,
    },
    {
      icon: Warehouse,
      title: "仓储管理",
      path: "/warehouse-tasks",
      group: GROUP_PROD,
      disabled: !can(context, "tasks.read"),
      unavailable: false,
    },
    {
      icon: Boxes,
      title: "库存台账",
      path: "/inventory",
      group: GROUP_PROD,
      disabled: !can(context, "inventory.read"),
      unavailable: false,
    },
    {
      icon: Truck,
      title: "发货物流",
      path: "/shipments",
      group: GROUP_SHIP,
      disabled: !can(context, "shipments.read"),
      unavailable: false,
    },
    {
      icon: AlarmClock,
      title: "待发货及提醒",
      path: "/dispatch-tasks",
      group: GROUP_SHIP,
      disabled: !can(context, "dispatch.read"),
      unavailable: false,
    },
    {
      icon: Wallet,
      title: "业务财务",
      path: "/finance",
      group: GROUP_SHIP,
      disabled: !can(context, "finance.read") && !can(context, "expenses.read"),
      unavailable: false,
    },
    {
      icon: Wrench,
      title: "技术服务",
      path: "/services",
      group: GROUP_SERVICE,
      disabled: !can(context, "services.read"),
      unavailable: false,
    },
    {
      icon: MessageSquareWarning,
      title: "反馈与总经办",
      path: "/feedback",
      group: GROUP_SERVICE,
      disabled: !can(context, "feedback.read"),
      unavailable: false,
    },
    {
      icon: FlaskConical,
      title: "实验室",
      path: "/laboratory",
      group: GROUP_SERVICE,
      disabled: !can(context, "lab.read"),
      unavailable: false,
    },
    {
      icon: Building2,
      title: "部门协作（演示）",
      path: "/matters",
      group: GROUP_SERVICE,
      disabled: !can(context, "matters.read"),
      unavailable: false,
    },
    {
      icon: UserCog,
      title: "人事基础（演示）",
      path: "/personnel",
      group: GROUP_SERVICE,
      disabled: !can(context, "people.read"),
      unavailable: false,
    },
    {
      icon: Search,
      title: "统一业务查询",
      path: "/business-query",
      group: GROUP_SYSTEM,
      unavailable: false,
    },
    {
      icon: ChartColumn,
      title: "数据报表",
      path: "",
      group: GROUP_SYSTEM,
      disabled: true,
      unavailable: true,
    },
    {
      icon: Settings,
      title: "系统管理",
      path: "/system",
      group: GROUP_SYSTEM,
      disabled: !can(context, "organization.manage"),
      unavailable: false,
    },
  ]

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:items-center group-data-[collapsible=icon]:px-0">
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
