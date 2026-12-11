# RiverShaoxing 企业经营管理系统

沿用官方Full Stack FastAPI Template 0.12.0。客户/统一物品订单、轻量生产数量库存、发货人工物流及业务财务、技术服务反馈实验报告、最小部门事项与统一工作台已实现。M7本地综合验收通过；完整M7、客户正式验收与生产部署未全部通过，AI/M8尚未实现。

- [M7真实结果](docs/testing/m7-results.md)、[15项交付](docs/testing/m7-acceptance.md)、[上线关卡](docs/testing/m7-launch-gates.md)、[缺陷及遗留](docs/testing/m7-defects.md)
- [客户试用说明](docs/deployment/m6-trial-guide.md)、[演示步骤](docs/deployment/m7-demo-script.md)、[问题登记](docs/deployment/m7-issue-register.md)、[规则待确认](docs/deployment/m6-business-confirmation.md)
- [Windows启动](docs/deployment/local-windows.md)、[运维升级回滚](docs/deployment/m7-operations.md)、[实际数据库附件恢复](docs/deployment/m7-recovery.md)、[私有源码备份恢复](docs/deployment/m7-source-backup.md)
- [Docker缺失及手动操作](docs/deployment/m6-docker-blocker.md)、[云部署准备](docs/deployment/m6-cloud-deployment.md)
- [事实](PROJECT_TRUTH.md)、[18REQ矩阵](docs/requirements/traceability.md)、[路线图](ROADMAP.md)、[索引](DOCUMENT_INDEX.md)、[上游原说明](README.upstream.md)与MIT LICENSE

当前codex/m7-acceptance，以milestone/m7-local定位最终本地验收部分；基线16f96f6/milestone/m6-local，迁移head9ef23b8a4d70。218真实PG、46旧核心Chromium和三引擎6同客户A/B通过；真实容量及恢复结果有独立报告，不以自动化代客户验收。

本机入口[登录](http://localhost:8000/login)、[工作台](http://localhost:8000/workbench)、[统一查询](http://localhost:8000/business-query)、[客户](http://localhost:8000/customers)。订单/orders、库存/inventory、生产/production、发货/shipments、财务/finance、服务/services、反馈/feedback、实验/laboratory、事项/matters、人事/personnel及系统/system连接真实业务API。

按start.ps1与本地手册启动，不公开本机development服务。随机15角色账号只在忽略的.local/demo-accounts.json由本机授权操作者查看；不要在聊天、文档、截图或远程提交中贴密码。仅本地需初始化时手动 `uv run python scripts/seed_m6.py --confirm-demo`，重复不重置已有密码；不在生产自动生成测试数据。

根 `uv run python scripts/test_backend.py` 只用独立river_test，会清测试用户/模板Item，不能指向开发/生产。`bun install --frozen-lockfile`，frontend目录`bun run build`。M7浏览器先运行 `bun x playwright test --config playwright.m7.config.ts --project chrome --project firefox --project webkit -g 场景A`，再相同命令-g 场景B续同源；实际引擎/实体差别见验证报告。

当前Docker/Compose未安装；真实云/HTTPS/S3、实体手机及客户正式制度未验/未确认。定时异地备份仅操作材料，未注册启用；不声明24小时运维、完整OA/HRM/MES/LIMS、外部物流/银行或正式会计收入。
