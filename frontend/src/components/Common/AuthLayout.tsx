import { Appearance } from "@/components/Common/Appearance"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

/* 登录页左栏：沿用仓库默认主题色（不改品牌色），只补充业务说明 */
export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[1.05fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r bg-muted p-12 lg:flex">
        <div className="relative">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary text-lg font-semibold text-primary-foreground">
              协
            </span>
            <div>
              <div className="text-lg font-semibold">企业协同业务系统</div>
              <div className="text-xs text-muted-foreground">
                RiverShaoxing · 绍兴制造企业
              </div>
            </div>
          </div>
          <h2 className="mt-12 text-2xl leading-relaxed font-semibold">
            销售 · 生产 · 仓库 · 财务
            <br />
            技术服务 · 实验室 · 职能管理
          </h2>
          <p className="mt-4 max-w-sm text-sm leading-7 text-muted-foreground">
            客户档案绑定销售与技术服务；订单自动流转生产与仓库；发货与物流回传销售；服务记录与实验报告按归属回传。
          </p>
        </div>
        <div className="relative">
          <div className="flex flex-wrap gap-2">
            {[
              "客户档案",
              "销售订单",
              "生产工单",
              "库存台账",
              "发货物流",
              "业务财务",
              "技术服务",
              "实验报告",
            ].map((t) => (
              <span
                key={t}
                className="rounded-md border bg-background px-2.5 py-1 text-xs text-muted-foreground"
              >
                {t}
              </span>
            ))}
          </div>
          <p className="mt-6 text-xs text-muted-foreground">
            本地演示环境 · 数据为测试数据，不代表真实客户
          </p>
        </div>
      </div>
      <div className="flex flex-col gap-4 p-6 md:p-10">
        <div className="flex justify-end">
          <Appearance />
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-sm">{children}</div>
        </div>
        <Footer />
      </div>
    </div>
  )
}
