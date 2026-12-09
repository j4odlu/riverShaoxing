# M1 独立只读审查

日期：2026-12-09（Asia/Taipei）。本次由独立审查 Agent 直接读取工作区代码、迁移与权限策略；未改业务代码、未运行数据库写入或自动化测试，不属于第三方安全审计或客户验收。代码正由另一个开发会话持续修改，以下是审查时的发现，最终修复须以实际回归结果为准。

## 范围与分工

- 对应 REQ-01 客户归属与历史、REQ-14 操作及数据权限；检查组织/客户/审计模块、认证依赖和增量迁移。
- 业务开发会话独占 backend/frontend/scripts、迁移、数据库、运行测试及需求矩阵。本会话整合长期规范并只读审查，避免同时编辑核心文件或清理 river_test。
- M0 的 60 项后端、10 项登录浏览器测试来自 m0-results.md 历史记录；本轮未重跑，不能代替 M1 权限测试。Docker/Compose 仍未验证。

## 发现及修复验收要求

|编号|等级|位置及触发|影响|最小修复及回归要求|状态|
|---|---|---|---|---|---|
|R1|P1|backend/app/modules/customers/service.py，save 的 changed_owner 分支，仅 require(customers.assign)|多角色 update/all + assign/own 可以改派非自己客户，绕过改派动作的数据范围|已有客户改派另用 accessible(..., customers.assign) 或同等过滤；PostgreSQL 验证允许更新但禁止改派的组合，拒绝后客户、历史和审计均无变更|已修复；test_assignment_scope_is_independent_of_update_scope 验证拒绝后客户/历史/审计不变|
|R2|P2|backend/app/modules/organization/service.py，save_employee 中 session.flush() 不在 commit 的 IntegrityError 处理内|同一 User 绑定第二员工触发唯一约束，产生未处理异常/500|flush、角色替换、审计、提交同一异常边界，rollback 并返回409；真实 PostgreSQL 验证原关联、角色及审计不部分变更|已修复；test_duplicate_account_link_returns_conflict_and_rolls_back 验证409及回滚|
|R3|P2|backend/app/modules/customers/router.py，grant/revoke 审计，及 audit/service.py 的差异过滤|默认 read 新授权 changes 为空；升级/撤销时不变 employee_id 被过滤，无法识别受权员工|新建 before={}；所有授权动作固定保存受权员工ID；测试新建、升级、撤销均能还原受权人和前后权限|已修复；test_grant_audit_identifies_recipient_for_create_upgrade_and_revoke 验证三种动作及受权人|

## 本轮治理检查

- `git diff --check -- AGENTS.md PROJECT_TRUTH.md ROADMAP.md DECISION_LOG.md DOCUMENT_INDEX.md`：通过，无差异错误；仅 Git 行尾转换提示。
- `Get-FileHash -Algorithm SHA256` 比对用户附件与 development-directive.md：两者均为 `CFD39D25B26E354BF9D5BB4D1EEA6A0AF1A9FA8EB1EF7D71D500CB6FC89E8639`，原文副本一致。
- `uv run python -` 检查上述五份治理文档的本地 Markdown 链接：无失效链接。
- 治理提交：`3ac33d0`，仅含六份规范文件，未包含其他会话的业务变更。
- 业务测试：本轮通过/失败/跳过均无计数，原因是未执行；由独占数据库的业务会话执行并记录。上述发现尚无修复复验结论。

修复后由业务开发会话更新本表状态并链接具体命令、用例和运行结果；发现不得只凭代码总结关闭。

## 业务开发会话复验

以上R1—R3已修复，使用 `uv run python scripts/test_backend.py` 真实PostgreSQL全套回归91项通过（包括原60项）。具体测试名见上表，[实际证据](m1-results.md)。修复和复验由业务开发会话执行，不改写原独立审查会话“未执行测试”的事实。
