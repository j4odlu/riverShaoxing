# RiverShaoxing 企业经营管理系统

面向中国中小制造企业，采用已固定的 FastAPI 官方模板构建。M2已提供统一产品/物料、销售订单与精确金额、确认/取消、生产和仓库任务、私有附件，沿用M1中文客户/组织/权限/审计。已通过本地模拟闭环，实际生产/库存/发货/财务及正式部署尚未完成。

- [M2本地升级、账号与操作](docs/deployment/m2-local.md)
- [M2实际验证记录](docs/testing/m2-results.md)
- [项目核心事实](PROJECT_TRUTH.md)
- [需求追踪矩阵](docs/requirements/traceability.md)
- [开发路线图](ROADMAP.md)
- [文档索引](DOCUMENT_INDEX.md)
- [上游原始说明](README.upstream.md)

技术基线：Full Stack FastAPI Template 0.12.0，提交 84c5a9e11a9e58262599e3d772f5386924e02ca7，保留 MIT LICENSE。开发分支 codex/m2-orders；M0回退标签 baseline/m0-local（62ab067）。当前origin为项目GitHub仓库；本轮仅本地提交。

本地演示入口：http://localhost:8000 。账号 admin@example.com，随机密码在本机忽略的 .env。本地进程停止后按启动文档重新启动。

客户入口：http://localhost:8000/customers 。管理员组织入口：http://localhost:8000/system 。其他随机测试账号在本地忽略的 .local/demo-accounts.json，演示权限配置尚待客户确认。

物品：http://localhost:8000/catalog ；订单：http://localhost:8000/orders ；部门任务：/production-tasks、/warehouse-tasks。M1回退基线83456f5 / milestone/m1-local。
