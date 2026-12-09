# M3 独立源码审查及修复证据

审查方式：独立审查Agent m3_review直接只读代码与测试；未修改代码、未写数据库、未运行测试。主开发会话独占代码与PostgreSQL测试库，执行修复及实际回归；这不是第三方安全审计。

## M1/M2依赖快速审查

统一CatalogItem、销售交易快照、Decimal数量、权限范围、订单行锁、部门任务唯一约束与私有附件可复用；没有发现阻塞M3的既有严重缺陷。增补基础单位被交易/库存引用后禁止语义变更、创建工单时接收M2生产任务，防止取消来源后孤立工单。未重建公共系统。

## M3发现与关闭

|发现|修复|实际证据|
|---|---|---|
|全局审计新增工单类型会绕过对象范围|work_order和production_record按work_filter过滤|test_source_type_constraints_audit_scope_and_disabled_warehouse：无生产权限的audit.read财务无法读取相关日志|
|领料可误传original_issue_id，影响退料依赖|输入类型验证；领料禁止、退料必填；依赖查询限定material_return|同上测试，错误类型原单关联422|
|新领退料与停仓检查竞态|工单锁后锁仓库，再检查启用状态；成品申请同样|test_warehouse_disable_serializes_with_pending_material_request：真实PG锁竞争，停用提交后申请422，无草稿写入|
|FG并发重复确认遇ORM旧缓存|锁单据使用populate_existing；库存锁仓库刷新状态|test_parallel_finished_receipts_cap_and_replay：同单并发200/200且只入一次；两单12+12仅一成功|
|跨仓草稿FK KEY SHARE与物品FOR UPDATE可能死锁|物品排序锁改FOR NO KEY UPDATE，仍保护属性更新并兼容外键|test_cross_warehouse_draft_fk_and_sorted_inventory_locks_are_compatible：未提交另一仓草稿持FK锁，双物品实际确认成功，无等待死锁|

最终复核：工单内合格+不合格计划上限、有效入库<=合格完成、确认/冲销计数与库存事务、订单进度白名单、生产记录附件和审计授权无新增阻塞问题。PG触发器分别制造流水写入及生产记录写入失败，余额/计数/单据/审计回滚后可正常重试。

## 保留的非阻塞事项

员工选择器返回内部人员选择信息；部分页面查询存在N+1，未做负载性能验证；人员显示名称取当前档案而非历史姓名快照（原始actor/executor UUID保留）。生产纠错/返工、正式权限/批次/计量/库存预留及成本策略待客户确认。无已知严重一致性或权限缺陷并不等于生产上线验收。
