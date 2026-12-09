# M2 独立审查及复验

2026-12-09，基线83456f5，分支codex/m2-orders。按AGENTS.md由独立审查Agent读取当前代码，未修改文件、未运行写库测试；实际运行证据由主开发会话提供，不能称第三方安全审计。

## M1快速审查

确认详情/历史/审计经accessible，列表/搜索/计数共用customer_filter；改派在同一事务更新归属及历史；停用账号/员工、角色变化在后续受保护请求生效；模型与增量迁移一致。可以直接复用Customer FK及M1范围策略，无需重建组织权限。M1基线实际重跑91项通过。

非阻塞技术债：选人接口目前返回全部员工基本标识，后续按场景最小化；历史审计只存账号ID，账号删除后姓名无快照；均未为此做大规模重构。

## 发现与关闭证据

|编号|等级|发现|修复|真实PostgreSQL回归|
|---|---|---|---|---|
|M2-R1|P2|草稿头修改code后，build_lines查询在IntegrityError边界外触发autoflush，编号重复可能500|build_lines使用no_autoflush，所有首次写入flush及后续明细/审计/提交位于同一异常处理，失败rollback并409|test_duplicate_order_edit_rolls_back_header_lines_and_audit：订单头/版本/明细/审计不变|
|M2-R2|P2|价格写入及附件追加仅检查全局orders.price，组合update/all+price/own可能越过价格范围|新建校验目标客户价格范围；编辑及上传另校验当前订单价格范围|test_price_scope_applies_to_writes_uploads_and_creation：普通读取200，但pricing/更新/上传/新建越范围404|

独立复审确认两项修复到位，未发现新的阻塞问题；核对了明确白名单响应、独立价格/审计/附件鉴权、全局审计范围、Decimal金额、快照冻结、任务唯一约束及订单锁顺序，没有提前库存或正式应收业务。审查时119项通过由主会话实际执行，复审Agent未冒称复跑；之后主会话补充取消/接收并发回归，最终120项通过。详见[m2-results.md](m2-results.md)。
