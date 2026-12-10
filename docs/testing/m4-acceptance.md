# M4 40项本地业务验收映射

2026-12-10。真实PostgreSQL本地测试及真实Chromium操作，不是客户正式验收。测试规则见m4-rules；完整命令与结果见m4-results。

|项|实际验证|证据|
|---|---|---|
|1|20件订单首批确认发12|test_m4_1.test_twenty_units_partial_fulfillment_replay_and_reversal；m4_1.spec|
|2|库存20→8|同上，Decimal与真实余额|
|3|已发12、待发8|同上，订单履约API和销售页面|
|4|重放确认仍库存8|同上，浏览器重放真实UI请求|
|5|剩余8时发9拒绝|同上；浏览器额外验证首次发21拒绝|
|6|次批确认8|同上|
|7|库存8→0|同上|
|8|订单履约完整20|同上|
|9|再发1拒绝|同上|
|10|每批关联唯一库存单及销售出库流水|同上；m4_1两条流水各1|
|11|所有正反流水对账0|M4.1及完整浏览器库存对账；带数据升级脚本|
|12|两个订单各12竞争20，仅一成功|test_two_orders_compete_for_actual_inventory|
|13|同订单两单12并发仅一成功；末批同单并发重放200/200只扣一次|test_same_order_competing_shipments_and_duplicate_confirm|
|14|事件或财务明细写入失败，单据/余额/流水/履约/财务原子回滚|test_shipping_event_failure_rolls_back_stock_document_fulfillment；test_finance_insert_failure_rolls_back_shipping_stock_and_event|
|15|旧取消接口不能取消已发货或冲销后有历史订单|test_twenty_units_partial_fulfillment_replay_and_reversal|
|16|未交物流且未财务确认的末批冲销恢复库存/待发|M4.1；m4_1多明细确认/冲销；已交物流或财务确认拒绝|
|17|重复确认不重复生成财务业务，shipment_id唯一|test_financial_1200_800_split_receipts_and_real_balances；带数据升级重放|
|18|仓库登记多个运单/时间/状态/附件|test_tracking_multi_waybill_history_permissions_and_handoff_guard；m4_2.spec|
|19|对应销售从订单/发货详情查询物流|同上，真实销售登录|
|20|其他销售查询物流/凭证404|同上及附件直读|
|21|12小时前1微秒不提醒|test_twelve_hour_boundary_restart_and_dedupe|
|22|恰好12小时持久化站内提醒|同上，受控UTC时钟|
|23|重复及双worker只生成一次；100失败记录不饿死有效事件|test_failed_notification_retry_and_multi_worker_no_duplicates；test_poison_batch_does_not_starve_new_events_or_locked_orders|
|24|全部发货后不再错误提醒；合法冲销恢复原时限|test_completed_tasks_stop_and_reverse_restores_original_deadline|
|25|新Python进程/新Engine从原DB恢复待处理deadline|test_twelve_hour_boundary_restart_and_dedupe；实际API重启后worker仍运行|
|26|首批待财务1200元|test_financial_1200_800_split_receipts_and_real_balances；m4_3.spec|
|27|次批待财务800元|同上|
|28|两笔合计2000元|同上，金额及收款余额|
|29|pending/confirmed业务状态与会计收入明确区分|FinancialBusiness.policy、前端测试制度提示、API/审计|
|30|分500+700及800收款，确认才计入、余额0；并发收款限额|同上；test_competing_receipts_cap_and_append_only_payment_reversal|
|31|123.45费用可完全不关联客户/订单并确认付款|test_independent_expense_payment_precision_and_authorized_export；m4_3.spec|
|32|拒绝NaN/负数/超精度；3×0.335三批累计1.01且冲销重发仍一致|test_partition_rounding_tail_and_reissue_after_last_reversal；check_m4_data_upgrade.py|
|33|销售/仓库无财务详情/统计/CSV/凭证；费用只读无付款；多角色动作范围不能绕过|test_financial_sensitive_paths_audit_attachments_and_export_scope；最后两项只读与多角色范围PG；m4_3直读拒绝|
|34|实际登录销售、生产、仓库、财务|m4_3.spec完整真实登录/切换缓存|
|35|同一订单生产20/实际入库→12+8发货→两运单→财务1200/800→分次收款|m4_3.spec完整链，不依赖模拟库存完成量|
|36|销售查看真实生产/入库/已发/待发/物流/财务状态计数|m3_3/m4_1/m4_2/m4_3浏览器；价格及付款明细独立授权|
|37|操作人/时间/源单/状态及原因、物流更正/自动取消、财务源/付款冲销可追溯|业务audit/私有凭证与logistics history；test_tracking_change_reason_and_auto_cancel_audit|
|38|PC及390手机视口主要录入/查询/确认/通知/费用正常|M4三个spec与截图；不是实体手机|
|39|全新库/逐阶段回退升级/带旧数据升级后继续发货|check_migrations.py；check_m4_data_upgrade.py，临时库均清理|
|40|M0—M3既有137项包含在最终162项中全部通过|m4-results；33项选定完整Chromium回归|

补充：付款审计失败会回滚付款确认和余额；财务确认与发货冲销并发只允许一方成功；通知投递失败可重试，客户改派后原通知收件人无继续读取权。当前只站内通知及人工物流，无外部平台集成、正式财务/退货/退款/预留规则。未运行上游所有E2E或实体/负载/部署测试。
