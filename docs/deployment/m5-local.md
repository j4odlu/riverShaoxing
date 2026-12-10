# M5 本地操作

沿用m4-local.md启动PostgreSQL/API和前端。根目录手动uv run python scripts/seed_m5.py --confirm-demo，只允许指定本地库，随机密码/原密码合并在.local/demo-accounts.json（不提交/不在报告打印）。迁移backend目录uv run alembic upgrade head，前端frontend目录bun run build。

入口http://localhost:8000/services，客户360 /customers、订单/orders、工作台/workbench。技术人员tech_a/b选择当前授权客户，服务可不绑订单，多产品，草稿保存后上传现场图片及私有文件，再提交；提交后只能有原因补充，可附新凭证。sales_a/b只读授权已提交服务，站内通知需等待现有30秒worker并按当前客户关系鉴权。office当前只能配置内读取，不额外授予财务。

当前M5.1可操作；反馈/实验后续切片开放，勿把未实现项当作可用。所有数据为测试，未部署生产。
