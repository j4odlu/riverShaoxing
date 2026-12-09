# RiverShaoxing 开发规范

先读 `E:/River/agents/GLOBAL.md`、本文件、PROJECT_TRUTH.md 和 DOCUMENT_INDEX.md。

- 客户原始指令保存在 docs/requirements/project-brief.md；需求变化必须追踪，不能把推测写成已确认规则。
- 固定 FastAPI 官方模板 0.12.0 / 84c5a9e11a9e58262599e3d772f5386924e02ca7；模块化单体、PostgreSQL、React/TypeScript，不自行换技术路线。
- 按实际里程碑创建业务域；API、服务、模型分工清楚。保留 Alembic 历史，通过迁移修改数据库。
- 金额/精确数量用 Decimal/Numeric。库存流水、余额、幂等和单据变化在同一事务内；库存、财务、权限必须使用真实 PostgreSQL 集成测试。
- 权限在后端执行，默认拒绝；角色、部门、岗位分离；附件、导出、AI 查询必须沿用业务数据权限。
- 未确认库存核算、生产模式、财务节点、权限矩阵、超时策略时只记录待确认或明确的测试假设。
- 测试命令：根目录 `uv run python scripts/test_backend.py`（仅独立 river_test）。模板测试会删除全部用户/Item，不得指向开发或生产数据库。
- 前端：`bun install --frozen-lockfile`，`cd frontend; bun run build`；端到端使用 Playwright。
- `.env`、`.local/`、认证状态、客户数据、密钥不提交。开发测试接口不允许公开部署。上线前完成备份恢复、权限、安全、业务验收。
- 不改父仓库索引，不强制 checkout/reset/clean，不覆盖其他项目工作。没有用户授权不发布、不操作生产、不付费。
- 不伪造测试结果；更新事实、路线图、需求矩阵、决策和测试证据。自动化通过不等于客户验收。
- 每次交付按本次目标、实际完成、文件变更、测试结果、项目状态、待确认、下一步七项汇报。
