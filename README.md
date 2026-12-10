# RiverShaoxing 企业经营管理系统

面向中国中小制造企业，沿用 Full Stack FastAPI Template 0.12.0。M1—M5已实现本地可操作业务：客户/组织权限、统一物品/订单、轻量生产/数量库存、分批发货/人工物流/站内提醒/业务财务，以及技术服务、总经办反馈和实验申请/报告回传。仅本地模拟验证，尚未客户正式验收或生产部署。

- [M5本地升级、随机测试账号与操作](docs/deployment/m5-local.md)
- [M5实际测试和未执行项目](docs/testing/m5-results.md)
- [M5 40项验收追踪](docs/testing/m5-acceptance.md)
- [M5业务规则及待确认](docs/business/m5-rules.md)
- [M5独立审查](docs/testing/m5-review.md)
- [Windows本地启动](docs/deployment/local-windows.md)、[M4操作与库存财务说明](docs/deployment/m4-local.md)
- [项目事实](PROJECT_TRUTH.md)、[需求矩阵](docs/requirements/traceability.md)、[路线图](ROADMAP.md)、[文档索引](DOCUMENT_INDEX.md)
- [上游原始说明](README.upstream.md)及MIT LICENSE保留。

当前分支codex/m5-service-laboratory；M4接受基线42d59c8/milestone/m4-local；M5.1 7409e9c、M5.2 a0dbc6d，M5最终以milestone/m5-local定位。官方技术基线84c5a9e11a9e58262599e3d772f5386924e02ca7未重新初始化。本轮仅本地提交，未推送。

本地入口[登录](http://localhost:8000/login)、[客户360](http://localhost:8000/customers)、[工作台](http://localhost:8000/workbench)、[技术服务](http://localhost:8000/services)、[反馈与总经办](http://localhost:8000/feedback)、[实验申请及报告](http://localhost:8000/laboratory)。物品/catalog、订单/orders、库存/inventory、生产/production、发货/shipments、财务/finance和管理员/system继续沿用。

本机手动 `uv run python scripts/seed_m5.py --confirm-demo` 初始化测试角色/路由/随机账号，凭据仅保存在忽略的.local/demo-accounts.json；不会在生产或应用启动自动生成。管理员密码仅本机.env保存，不硬编码通用密码。当前全部演示业务标记为测试数据。后端测试必须用根目录 `uv run python scripts/test_backend.py`，仅独立river_test，禁止指向开发或生产数据库。

Docker/Compose、云部署/云存储、实体手机、生产负载、备份恢复和正式业务/权限制度继续待验证与确认，不以本地自动化通过替代客户验收。
