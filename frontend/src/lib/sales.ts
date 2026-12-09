export const orderStatus: Record<string, string> = {
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
}
export const taskStatus: Record<string, string> = {
  pending: "待接收",
  received: "已接收",
  cancelled: "已取消",
}
export const taskKind: Record<string, string> = {
  production: "生产任务",
  warehouse: "仓库备货任务",
}
export const pricingNotice =
  "测试规则：人民币单价、不计算税额；逐行四舍五入至分再汇总。不是正式应收或收入确认。"
// Format the server's exact decimal strings without binary floating point rounding.
export function decimalText(value: string | number | undefined) {
  if (value === undefined) return "—"
  const [whole, fraction] = String(value).split(".")
  return (
    whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",") +
    (fraction ? `.${fraction}` : "")
  )
}
