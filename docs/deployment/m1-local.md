# M1 本地使用及验证

本项目仍为本地开发验证，未上线。沿用 [M0 启动说明](local-windows.md)，不需重新初始化。

## 升级已有环境

```powershell
cd E:/River/projects/riverShaoxing/backend
uv run alembic upgrade head
cd ..
uv run python scripts/seed_demo.py --confirm-demo
cd frontend
bun.cmd install --frozen-lockfile
bun.cmd run build
cd ../backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

端口已有本项目服务时先在对应终端Ctrl+C，再重新启动。不要终止其他项目进程。开发数据库为独立的127.0.0.1:55439/river_dev，测试库为river_test，不连接已有PostgreSQL Windows服务。

## 页面与账号

- 登录：http://localhost:8000/login
- 首页：http://localhost:8000/
- 工作台：http://localhost:8000/workbench
- 客户：http://localhost:8000/customers
- 系统：http://localhost:8000/system

管理员 admin@example.com 的随机密码在根 .env；其他测试账号在被Git忽略的 `.local/demo-accounts.json`，包含 office、manager、sales_a、sales_b、tech_a、tech_b、warehouse、lab、finance。邮箱均为 `角色键@demo.example.com`。请本地查看密码，不发送到公共仓库或文档。首次运行随机生成各自密码，重复初始化保留已有账号/角色/客户，不重置密码；遗失凭据时使用管理员的账号维护能力重设，不写统一密码。

初始化必须手动传 --confirm-demo，并在任何建账号/连库操作前校验development模式、回环地址、55439端口及river_dev/river_test库名。应用启动和正式迁移不自动插入演示人员及客户；初始化不会在真实生产库运行。部门来自已明确要求的十个部门，员工、岗位、角色和客户均标明测试。

## 验证命令

```powershell
# 根目录；真实PostgreSQL业务与原有模板回归
uv run python scripts/test_backend.py
# 全新临时数据库迁移、回退/再升级及模型一致性；仅删除脚本自建随机库
uv run python scripts/check_migrations.py
cd backend
uv run mypy app/modules --follow-imports=silent
cd ../frontend
bun.cmd run build
$env:PLAYWRIGHT_BASE_URL='http://localhost:8000'
bun.cmd x playwright test tests/login.spec.ts tests/m1.spec.ts --project=chromium --workers=1 --reporter=line
```

后端测试清理的只是river_test，不能直接把上游pytest指向river_dev。浏览器测试使用本地演示账号，在river_dev产生带测试标记的组织、人员及客户，不清空开发库。凭据、浏览器认证状态、截图和测试原始产物均不提交；`.local/backend-results.xml`及`.local/m1-*.png`为当前本地证据。

前端生成客户端沿用OpenAPI生成器；后端API改变后运行项目 scripts/generate-client.sh，Windows可在根目录运行 `uv run python scripts/generate_client.py`。不能手工修改生成的SDK。构建先通过Vite生成新路由表，再进行tsc检查，确保全新检出包含新增页面。

M0回退标签baseline/m0-local（62ab067）。数据库回退会移除M1表，仅在一次性库验证过；实际回退前须备份，不能仅切换Git版本后让旧版本写新结构。Docker、云存储、HTTPS和备份恢复仍未验证，正式部署前补齐。
