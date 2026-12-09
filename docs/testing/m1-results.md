# M1 实际交付与测试记录

日期：2026-12-09，Asia/Taipei。分支codex/m1-customers；M0基线62ab067（baseline/m0-local）。本地模拟业务验证通过，未客户正式验收，未部署验证。

## 本次实际实现

十部门初始化与可编辑层级、岗位、员工/账号分离关联、启停及角色；RBAC动作与客户own/department/granted/all范围；客户建档/编辑/启停/搜索/分类/分页、销售与技术归属、历史和指定授权；事务审计；中文首页、个人工作台、客户360和系统管理；未开发导航明确标记。详情及统计均来自真实授权数据库查询。API客户端沿用官方生成机制。

迁移a794719f0ee0，前序fe56fa70289e不变。测试数据手动本地初始化，随机账号凭据及截图/原始报告被Git忽略。

## 后端业务与M0回归

命令（根目录）：`uv run python scripts/test_backend.py`。

- PostgreSQL18.6，127.0.0.1:55439/river_test，独立于river_dev。
- 最终 **91通过、0失败、0跳过**，29.80秒；原模板60项+M1新增31项。
- JUnit：`.local/backend-results.xml`。M1测试代码：`backend/tests/test_m1.py`。
- 覆盖个人/部门/指定客户、跨ID/API、历史/审计读取、搜索/分页/分类/计数、停用员工及账号、角色撤销、提权拒绝、归属变化、重复账号绑定与回滚、重复编号、失效版本、并发编辑一成功一409、授权审计受权人、不同动作范围隔离、越部门新建拒绝。
- M1没有用Mock代替数据库；原模板部分邮件测试仍使用上游Mock。唯一警告为上游Starlette TestClient使用httpx的弃用提示，未增加依赖或降低断言。

## 迁移检查

命令：`uv run python scripts/check_migrations.py`。

在脚本独立创建的随机PostgreSQL空库中依次执行：upgrade head、alembic check、downgrade fe56fa70289e、upgrade head、alembic check。五步全部成功，两次检查均无待生成变更；随后仅删除该随机库。未回退开发库，未清空开发数据。静态类型整理期间曾发现ended_at可空性与迁移不一致，已修正为nullable，最终重新执行以上全流程通过。

## 实际浏览器操作

命令（frontend）：`PLAYWRIGHT_BASE_URL=http://localhost:8000` 环境下执行 `bun x playwright test tests/login.spec.ts tests/m1.spec.ts --project=chromium --workers=1 --reporter=line`。

- 最终 **21通过、0失败、0跳过**，22.0秒。包括原9登录场景+认证setup，以及11项M1场景。
- 实际通过登录表单使用管理员、销售A/B、经理、技术A/B、总经办和仓库账号；不是用注入Token代替角色登录。
- 管理员中文页面建立部门/上级、岗位、账号、角色、员工关联、停用及查看审计；销售建档/编辑/停用，未授权仓库直达拒绝；切换账号无缓存泄露；经理改派后四个新旧责任角色实际登录验证可见性及归属历史。
- Chromium 390×844模拟手机视口实际操作导航、新建、查看详情，并检查无横向溢出。不是实体手机或iOS Safari认证。
- 本地截图：`.local/m1-system-desktop.png`、`.local/m1-customer-desktop.png`、`.local/m1-customer-mobile.png`；已查看检查。操作历史改为中文人员/动作/字段摘要，不向员工展示原始JSON。

首轮17通过/3失败：下拉标签关联及手机导航按钮可访问名称，已修复。后续增加改派闭环时发现确定性404查询重试导致界面长时间加载，改为4xx不重试；测试也明确等待详情URL。重复运行产生多页模拟数据后，旧种子客户不在第一页的用例改为显式搜索编号，保留权限断言，不删除数据或降低测试标准。最终重新执行完整21项通过。

## 构建与审查

- `bun run build`：Vite构建及TypeScript检查通过（2244模块）。新路由先由模板插件生成，再做tsc检查；新API由OpenAPI重新生成SDK。
- `uv run mypy app/modules --follow-imports=silent`：14个源文件通过。
- Ruff检查新增模块、初始化/迁移检查脚本及修改的认证/API文件通过；Biome检查本阶段前端文件通过。
- 独立审查报告见m1-independent-review.md。R1改派动作范围、R2重复账号绑定异常、R3授权审计受权人已修复并有真实PostgreSQL回归，不把本轮自查称为第三方安全审计。
- 权限/异常综合验收：见m1-acceptance.md 20项映射；范围复核没有加入完整CRM、HR、微服务、商业权限服务或新业务引擎。
- 演示初始化防护实测：用禁止库名及非开发端口执行初始化，脚本在任何初始化前拒绝，现有本地凭据文件哈希不变；无生产连接。

## 遗留与验收边界

- 正式角色矩阵、部门子树及跨部门交接、字段分级、客户重名政策待客户确认；当前权限仅为明确标注的测试演示配置。客户正式验收未执行。
- Docker/Compose、云部署、HTTPS、S3、备份恢复、性能、实体手机/其他浏览器及完整上游非登录E2E未执行，不能称部署完成或全部客户需求完成。
- 订单、生产、库存、财务、实验、服务、文件与导出/AI等仍未实现。M1审计记录成功业务变更；失败请求集中安全日志与长期归档尚未建设。
- 本地可访问入口与账号使用方式见docs/deployment/m1-local.md。仅本地提交，不向上游origin或客户GitHub远程发布。
