import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"

export type Item = {
  icon: LucideIcon
  title: string
  path: string
  group?: string
  disabled?: boolean
  unavailable?: boolean
}

interface MainProps {
  items: Item[]
}

export function Main({ items }: MainProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const router = useRouterState()
  const currentPath = router.location.pathname

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  /* 按 group 连续分组渲染：同一 group 的相邻项归入一个分组标题下 */
  const groups: { title?: string; items: Item[] }[] = []
  for (const item of items) {
    const last = groups[groups.length - 1]
    if (last && last.title === item.group) {
      last.items.push(item)
    } else {
      groups.push({ title: item.group, items: [item] })
    }
  }

  return (
    <>
      {groups.map((group, groupIndex) => (
        <SidebarGroup key={group.title ?? `group-${groupIndex}`}>
          {group.title ? (
            <SidebarGroupLabel className="h-6 text-[11px] tracking-wide text-sidebar-foreground/60">
              {group.title}
            </SidebarGroupLabel>
          ) : null}
          <SidebarGroupContent>
            <SidebarMenu>
              {group.items.map((item) => {
                if (item.disabled)
                  return (
                    <SidebarMenuItem key={item.title}>
                      <SidebarMenuButton
                        disabled
                        tooltip={item.title}
                        className="h-7"
                      >
                        <item.icon />
                        <span>
                          {item.title}（{item.unavailable ? "未开放" : "无权限"}）
                        </span>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  )
                const isActive = currentPath === item.path

                return (
                  <SidebarMenuItem key={item.title}>
                    <SidebarMenuButton
                      tooltip={item.title}
                      isActive={isActive}
                      asChild
                      className="h-7"
                    >
                      <RouterLink to={item.path} onClick={handleMenuClick}>
                        <item.icon />
                        <span>{item.title}</span>
                      </RouterLink>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                )
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      ))}
    </>
  )
}
