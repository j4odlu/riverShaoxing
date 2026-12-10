# M5 本地操作

当前三个M5切片均已开放；以下按业务顺序说明。本地模拟不等于客户正式验收。

沿用m4-local.md启动PostgreSQL/API和前端。根目录手动uv run python scripts/seed_m5.py --confirm-demo，只允许指定本地库，随机密码/原密码合并在.local/demo-accounts.json（不提交/不在报告打印）。迁移backend目录uv run alembic upgrade head，前端frontend目录bun run build。

入口http://localhost:8000/services，客户360 /customers、订单/orders、工作台/workbench。技术人员tech_a/b选择当前授权客户，服务可不绑订单，多产品，草稿保存后上传现场图片及私有文件，再提交；提交后只能有原因补充，可附新凭证。sales_a/b只读授权已提交服务，站内通知需等待现有30秒worker并按当前客户关系鉴权。office当前只能配置内读取，不额外授予财务。

M5.1服务操作如上，反馈及实验按下述章节操作。所有数据为测试，未部署生产。


M5.2入口/feedback；tech从服务或独立创建反馈、草稿附件、提交。office总经办在“我的待处理任务”接收，按部门/启用员工分派；warehouse/production/lab等受派员工在工作台/反馈任务中处理，写进展及结果；office可有原因退回或关闭。管理员/system配置反馈接收部门，历史任务不会随路由配置更改。没有完整客户/财务权限的受派员工只看任务必要字段，不能借此打开客户档案。


## M5.3 实验操作

入口http://localhost:8000/laboratory，通知可直达report_id对应的同源申请。tech_a从客户/服务/反馈发起或独立新建，填写样品/目的/要求/日期和产品，草稿附图片后提交。lab_manager接收，资料不足有原因退回；tech编辑补齐后重新提交，原任务不重复。lab_manager分派lab员工及计划日期；lab开始执行，保存通用过程/数据/结果/结论，可附原始资料；失败后追加重试记录，成功再“完成实验执行”，此时仅待报告。

lab填写报告元数据，上传真实PDF/docx/xlsx/必要图片。lab_manager先确认、再发布；sales_a/tech_a从站内通知、客户360或实验列表查看和下载，不能读取未发布报告或内部原始资料。已确认/发布的错误报告基于最新版本填写更正原因创建新版，保留旧版文件；旧确认版有新版后不能再发布。原报告不会被普通上传覆盖。

测试账号：tech_a/tech_b、sales_a/sales_b、office、lab、lab_manager、warehouse、admin等均在忽略文件.local/demo-accounts.json本机查看。只有首次创建生成随机密码，重复seed保留旧密码；脚本不会在生产环境或应用启动时自动运行。不要复制账号到生产或公开文件。正式报告负责人和权限矩阵仍需客户确认。

管理员/system可维护总经办与实验室接收部门；角色权限界面已有中文lab动作。客户360可按原模块权限查询订单/生产、发货物流、业务财务、服务、反馈、实验及已发布报告，未授权角色不显示敏感金额。

后端回归：根目录uv run python scripts/test_backend.py（仅river_test）。迁移：check_migrations.py；M4旧数据：check_m4_data_upgrade.py；M5.1/2历史、私有文件/已读Inbox/待处理事件及升级后处理：check_m5_data_upgrade.py。后者创建唯一临时库并只清理该库关联的UUID文件，不清理开发附件。
