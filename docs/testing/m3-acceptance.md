# M3 20项本地模拟业务验收

不是客户正式验收。实际测试数量/命令/环境/失败修复见m3-results.md。以下全部使用真实PostgreSQL，主操作另用真实Chromium及手机视口完成。

|项|场景与实际结果|自动化证据|
|---|---|---|
|1|原料初始100由初始化单据确认，另入50后150|test_m3_3.test_required_numeric_inventory_production_closure|
|2|由已确认订单明细创建成品20工单，下达|同上；m3_2.spec.ts/m3_3.spec.ts实际页面|
|3|领30，150→120|同上|
|4|重放创建及重复确认仍120|同上；test_m3_2重复确认|
|5|关联原领料退5，120→125|同上；m3_2.spec.ts|
|6|分批合格12+8=20，未入库时成品仍0|同上；m3_3.spec.ts|
|7|首批成品入12，库存12|同上|
|8|再入8，库存20|同上|
|9|入库重复确认仍20；同单并发200/200仅入一次|test_parallel_finished_receipts_cap_and_replay；浏览器重放UI请求|
|10|超过合格完成可入库额度返回409|test_required_numeric_inventory_production_closure；两笔12竞争20仅一成功|
|11|原料125时申请126确认409，无扣减|test_required_numeric_inventory_production_closure|
|12|原领30退5后再退26拒绝，余额不变|同上|
|13|两笔70竞争100，仅一笔成功，余30不负|test_m3_2.test_competing_material_issue_and_cannot_cancel_with_stock_history|
|14|PG触发器人为失败，库存/流水/状态/工单计数/审计回滚，重试成功|test_reconcile_detects_real_corruption_and_database_failure_rollback；test_finished_receipt_database_failure_rolls_back_all；test_production_record_insert_failure_rolls_back_cumulative_and_audit|
|15|全部正反流水合计=余额，差异0；手工构造差异99/100可被发现|test_m3_1对账；test_required_numeric_inventory_production_closure；三个M3浏览器spec|
|16|销售不能读库存/生产，生产不能确认库存，仓库不能登记生产/访问完整客户或价格，财务audit.read无生产授权看不到工单日志；附件同样鉴权|M1/M2权限回归；test_warehouse_scope_disable_and_unit_guard；test_records_validation_bad_quantity_permissions_and_private_files；test_source_type_constraints_audit_scope_and_disabled_warehouse|
|17|授权销售查看工单真实计划20/合格20/入库20；其他销售404、仓库403|test_required_numeric_inventory_production_closure；m3_3.spec.ts销售页面|
|18|有库存或生产记录的工单取消409，无记录删除接口；草稿可取消并保护来源|test_m3_2取消测试；test_required_numeric_inventory_production_closure|
|19|成品入库8冲销后20→12，工单入库20→12，原合格记录20和反向流水保留，对账0；已生产原领料拒绝直接冲销|同上；m3_1.spec.ts普通入库冲销|
|20|M0/M1/M2现有120项在最终137项中全部通过，原浏览器回归包含在29项中|m3-results.md最终命令|

额外验证：非法数值/精度、合格与不合格累计限额、部分完成/已完成、私有附件、受控停仓竞态、跨仓多物品外键锁兼容、源关联类型和全局审计隔离、全新库/逐阶段回退升级。手机仅浏览器视口，不是实体手机验证。
