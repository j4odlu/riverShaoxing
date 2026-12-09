# RiverShaoxing 企业经营管理系统

面向中国中小制造企业，采用已固定的 FastAPI 官方模板构建。M1已提供可操作的中文客户档案、组织员工、角色与数据范围、审计和个人工作台。已通过本地模拟业务测试，尚未客户正式验收；订单/库存等后续业务及生产部署未完成。

- [M1本地启动、账号与测试](docs/deployment/m1-local.md)
- [M1实际验证记录](docs/testing/m1-results.md)
- [项目核心事实](PROJECT_TRUTH.md)
- [需求追踪矩阵](docs/requirements/traceability.md)
- [开发路线图](ROADMAP.md)
- [文档索引](DOCUMENT_INDEX.md)
- [上游原始说明](README.upstream.md)

技术基线：Full Stack FastAPI Template 0.12.0，提交 84c5a9e11a9e58262599e3d772f5386924e02ca7，保留 MIT LICENSE。开发分支 codex/m1-customers；M0回退标签 baseline/m0-local（62ab067）。尚未配置客户 GitHub 仓库或发布。

本地演示入口：http://localhost:8000 。账号 admin@example.com，随机密码在本机忽略的 .env。本地进程停止后按启动文档重新启动。

客户入口：http://localhost:8000/customers 。管理员组织入口：http://localhost:8000/system 。其他随机测试账号在本地忽略的 .local/demo-accounts.json，演示权限配置尚待客户确认。
