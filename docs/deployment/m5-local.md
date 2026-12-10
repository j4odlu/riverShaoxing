# M5 本地操作

沿用m4-local.md启动PostgreSQL/API和前端。根目录手动uv run python scripts/seed_m5.py --confirm-demo，只允许指定本地库，随机密码/原密码合并在.local/demo-accounts.json（不提交/不在报告打印）。迁移backend目录uv run alembic upgrade head，前端frontend目录bun run build。

入口http://localhost:8000/services，客户360 /customers、订单/orders、工作台/workbench。技术人员tech_a/b选择当前授权客户，服务可不绑订单，多产品，草稿保存后上传现场图片及私有文件，再提交；提交后只能有原因补充，可附新凭证。sales_a/b只读授权已提交服务，站内通知需等待现有30秒worker并按当前客户关系鉴权。office当前只能配置内读取，不额外授予财务。

当前M5.1可操作；反馈/实验后续切片开放，勿把未实现项当作可用。所有数据为测试，未部署生产。


M5.2入口/feedback；tech从服务或独立创建反馈、草稿附件、提交。office总经办在“我的待处理任务”接收，按部门/启用员工分派；warehouse/production/lab等受派员工在工作台/反馈任务中处理，写进展及结果；office可有原因退回或关闭。管理员/system配置反馈接收部门，历史任务不会随路由配置更改。没有完整客户/财务权限的受派员工只看任务必要字段，不能借此打开客户档案。
