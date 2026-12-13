import { Appearance } from "@/components/Common/Appearance"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[1.05fr_1fr]">
      {/* 品牌区：统一登录界面的视觉入口（需求文档 十一 · 统一设计） */}
      <div className="relative hidden flex-col justify-between overflow-hidden bg-[#111c33] p-12 text-[#cdd7ea] lg:flex">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(55% 55% at 12% 18%, rgba(30,79,216,.55) 0%, transparent 62%), radial-gradient(45% 45% at 88% 88%, rgba(23,58,168,.5) 0%, transparent 60%)",
          }}
        />
        <div className="relative">
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#1e4fd8] text-lg font-semibold text-white">
              协
            </span>
            <div>
              <div className="text-lg font-semibold text-white">
                企业协同业务系统
              </div>
              <div className="text-xs text-[#8793a5]">
                RiverShaoxing · 绍兴制造企业
              </div>
            </div>
          </div>
          <h2 className="mt-12 text-2xl leading-relaxed font-semibold text-white">
            销售 · 生产 · 仓库 · 财务
            <br />
            技术服务 · 实验室 · 职能管理
          </h2>
          <p className="mt-4 max-w-sm text-sm leading-7 text-[#a9b7cf]">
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
                className="rounded-md border border-white/10 bg-white/5 px-2.5 py-1 text-xs"
              >
                {t}
              </span>
            ))}
          </div>
          <p className="mt-6 text-xs text-[#6b7d9c]">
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
