import type { AuditLog } from "@/client"
import { formatTime } from "@/lib/enterprise"
import { decimalText } from "@/lib/sales"

const actions: Record<string, string> = {
  "finance.receive": "接收发货财务业务",
  "finance.confirm": "确认业务财务（非会计凭证）",
  "finance.source.reverse": "冲销来源财务业务",
  "expense.create": "录入费用",
  "expense.confirm": "确认费用",
  "expense.cancel": "取消费用草稿",
  "payment.create": "登记收付款草稿",
  "payment.confirm": "确认实际收付款记录",
  "payment.cancel": "取消收付款草稿",
  "payment.reverse": "追加收付款冲销记录",
  "shipment.create": "起草发货",
  "shipment.confirm": "确认发货并销售出库",
  "shipment.cancel": "取消发货草稿",
  "shipment.reverse": "冲销发货",
  "production.create": "建立生产工单",
  "production.release": "下达生产工单",
  "production.cancel": "取消生产工单",
  "production.record": "登记实际生产",
  "production.material.request": "申请生产领退料",
  "production.receipt.request": "申请成品入库",
  "stock.confirm": "确认实际库存变动",
  "stock.reverse": "冲销实际库存变动",
  "stock.draft": "保存库存草稿",
  "warehouse.save": "保存仓库",
  "order.create": "建立订单",
  "order.update": "修改草稿订单",
  "order.confirm": "确认订单并下达任务",
  "order.cancel": "取消订单",
  "task.receive": "接收部门任务",
  "catalog.save": "保存物品",
  "catalog.dictionary.save": "保存分类或单位",
  "orders.routing.save": "保存任务部门配置",
  "attachment.upload": "上传业务附件",
  "customer.create": "建立客户",
  "customer.update": "修改客户",
  "customer.assign": "变更负责人",
  "customer.grant": "授予客户访问权限",
  "customer.revoke": "撤销客户访问权限",
  "employee.save": "保存员工及角色",
  "employee.disable": "停用员工",
  "role.permissions.save": "保存角色权限",
  "department.save": "保存部门",
  "position.save": "保存岗位",
  "account.create": "建立登录账号",
}
const fields: Record<string, string> = {
  amount: "金额",
  currency: "币种",
  policy: "测试制度",
  direction: "收付款方向",
  reversal_of: "冲销原记录",
  order_code: "来源订单",
  planned_quantity: "计划数量",
  completed_quantity: "累计合格数量",
  good_quantity: "本次合格数量",
  rejected_quantity: "本次不合格数量",
  reason: "操作原因",
  source: "业务来源",
  quantity: "数量",
  kind: "业务类型",
  lines: "订单明细",
  status: "状态",
  cancel_reason: "取消原因",
  recipient: "收货人",
  recipient_phone: "收货电话",
  delivery_address: "收货地址",
  order_date: "下单日期",
  delivery_date: "计划交付日期",
  customer_name: "客户名称",
  total_amount: "订单金额",
  specification: "规格型号",
  is_sellable: "允许销售",
  is_production: "参与生产",
  is_stocked: "参与库存",
  filename: "附件名称",
  name: "名称",
  code: "编号",
  category: "客户分类",
  contact_name: "联系人",
  phone: "联系电话",
  address: "联系地址",
  sales_employee_id: "销售负责人",
  technical_employee_id: "技术服务负责人",
  is_active: "状态",
  notes: "备注",
  parent_id: "上级部门",
  department_id: "所属部门",
  position_id: "所属岗位",
  user_id: "关联账号",
  role_ids: "员工角色",
  permissions: "角色权限",
  customer_scope: "客户数据范围",
  access: "指定授权级别",
  email: "登录邮箱",
  full_name: "账号姓名",
}
const values: Record<string, string> = {
  released: "已下达",
  in_progress: "生产中",
  partial: "部分完成",
  completed: "已完成",
  material_issue: "生产领料",
  material_return: "生产退料",
  finished_receipt: "完工入库",
  "catalog.read": "查看物品",
  "catalog.manage": "管理物品分类单位",
  "orders.read": "查看订单",
  "orders.create": "建立订单",
  "orders.update": "编辑草稿订单",
  "orders.confirm": "确认订单",
  "orders.cancel": "取消订单",
  "orders.price": "访问订单价格",
  "tasks.read": "查看本部门任务",
  "tasks.receive": "接收本部门任务",
  draft: "草稿",
  confirmed: "已确认",
  cancelled: "已取消",
  pending: "待接收",
  received: "已接收",
  own: "本人负责客户",
  department: "本部门销售负责客户",
  granted: "仅指定授权客户",
  all: "全部客户",
  read: "查看",
  update: "查看及编辑",
  "customers.read": "查看客户",
  "customers.create": "建立客户",
  "customers.update": "编辑客户",
  "customers.assign": "变更负责人",
  "organization.manage": "管理组织与角色",
  "audit.read": "查看全局审计",
}
const display = (value: unknown): string =>
  value === null || value === undefined || value === ""
    ? "无"
    : typeof value === "boolean"
      ? value
        ? "启用"
        : "停用"
      : Array.isArray(value)
        ? value.map(display).join("、") || "无"
        : typeof value === "object" && "item_code" in value
          ? `${String(value.item_code)} ${String((value as Record<string, unknown>).item_name)} · 数量 ${decimalText(String((value as Record<string, unknown>).quantity))} ${String((value as Record<string, unknown>).unit_name)} · 单价 ¥${decimalText(String((value as Record<string, unknown>).unit_price))} · 金额 ¥${decimalText(String((value as Record<string, unknown>).amount))}`
          : values[String(value)] || String(value)

export function AuditSummary({
  event,
  actorName,
  resolve,
}: {
  event: AuditLog
  actorName?: string
  resolve?: (field: string, value: unknown) => string | undefined
}) {
  return (
    <div className="rounded-md border p-3 space-y-2">
      <p className="font-medium">
        {actions[event.action] || event.action} · {event.object_code} ·{" "}
        {event.result === "success" ? "成功" : "失败"}
      </p>
      <p className="text-sm text-muted-foreground">
        {formatTime(event.occurred_at)} · 操作人：{actorName || "历史账号"}
      </p>
      <ul className="space-y-1 text-sm break-words">
        {Object.entries(event.changes)
          .filter(([key]) => key in fields)
          .map(([key, raw]) => {
            const change = raw as { before: unknown; after: unknown }
            return (
              <li key={key}>
                {fields[key]}：
                {resolve?.(key, change.before) || display(change.before)} →{" "}
                {resolve?.(key, change.after) || display(change.after)}
              </li>
            )
          })}
      </ul>
      {(event.changes._context as { employee_id?: string } | undefined)
        ?.employee_id && (
        <p className="text-sm">
          受权员工：
          {resolve?.(
            "employee_id",
            (event.changes._context as { employee_id: string }).employee_id,
          ) || "历史员工"}
        </p>
      )}
    </div>
  )
}
