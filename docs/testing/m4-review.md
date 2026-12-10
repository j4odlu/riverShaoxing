# M1—M4 综合审查及修复

2026-12-10。独立Agent m3_review只读实际源码/模型/迁移/测试与文档；未改文件、未写库或执行测试。主会话修复并运行真实PG/浏览器，浏览器协作Agent独占前端测试文件与页面，不争用river_test。这不是第三方安全审计。

|发现/约束|修复|实际回归|
|---|---|---|
|库存未知kind默认正方向/入库权限不适合销售扩展|sales_issue显式负方向和独立权限，未知类型拒绝|M4.1扣12+8、跨单竞争、回滚|
|原取消仅依赖部门received|发货与取消共享订单锁；旧接口增加confirmed/reversed出库历史guard|发货后及合法冲销后仍拒绝原取消|
|新审计/附件可能旁路|shipment/logistics/deadline/finance/expense/payment按独立对象范围；价格白名单|M4.1/2/3角色、附件、全局审计与CSV|
|只读客户grant未识别shipments.read|只读动作集合显式扩展，写入仍要求update grant|只读发货/财务授权及操作拒绝|
|granted起草选项泄露无权操作订单|无可操作仓库/部门即默认空选项|test_read_only_customer_grant_and_denied_creation_options|
|失败前100事件饥饿及被锁订单卡整轮|attempts公平次序，候选和逐job订单SKIP LOCKED；来源→工作行锁|100poison+1有效事件、锁住源订单、双worker/失败重试|
|物流reason和自动取消未落物流历史|reason进入审计；源冲销同事务写logistics.auto_cancel|test_tracking_change_reason_and_auto_cancel_audit|
|分批金额重复舍入尾差|按累计数量分配源快照金额；逆序源冲销，最后批对齐|3×0.335=1.01，冲销末批重发仍1.01|
|仅费用查询扩大到付款明细/凭证|finance.read独立门槛；全局审计及文件同过滤|test_expense_read_does_not_grant_payment_details_files_or_audit|
|多角色读own、付款all可绕过来源读范围|payment_source费用分支先finance.read对象范围，再finance.payment锁定范围|test_payment_actions_intersect_read_scope_across_multiple_roles创建/确认/冲销全部404|
|仅空库检查不能证明财务回填|新增带真实旧源的一次性PG升级脚本|check_m4_data_upgrade.py实际PASS，3有效+1冲销、尾差/继续发货/幂等/对账|

最终独立只读结论：未发现已知严重库存/金额一致性、权限或事务阻塞；修复作用由实际运行测试另外取证。主数据统一、当前客户归属、订单冻结快照、生产/实际库存、分批履约、物流交接不可擦除、提醒持久化/重试、公平调度、财务源唯一及收付冲销关系已综合核对。未新建微服务/通用事件引擎/大型调度平台或会计系统。

非阻塞债务：若干N+1和全量后切片查询；人员显示名取当前档案（原actor UUID保留）；生产记录纠错/返工、不合格补产、正式退货/退款/剩余取消、预留及财务/权限矩阵待确认。最迟相关正式试用/上线前完成规则及影响评估；查询性能在M7生产负载验证前处理。Docker/云/对象存储备份恢复/实体手机/负载未验，不能据本地自动化宣称生产可用。
