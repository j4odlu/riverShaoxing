# Windows 本地运行

这是开发验证环境，不是生产部署说明。当前系统没有 Docker，Compose 尚未验收。

## 全新检出

要求 Git、uv、Bun、PostgreSQL 18 的 bin 工具。Node.js 已验证 26.13.0。无需修改已有数据库服务。

在项目根目录执行（bootstrap 遇到现有 .env 或集群会拒绝覆盖）：

```powershell
uv sync --locked
bun.cmd install --frozen-lockfile
python scripts/bootstrap_local.py --pg-bin D:/PostgreSQL/18/bin
cd backend
uv run alembic upgrade head
uv run python app/initial_data.py
cd ../frontend
bun.cmd run build
cd ../backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

访问 http://localhost:8000，API 文档 http://localhost:8000/docs。初始化账号 admin@example.com；密码在根目录被 Git 忽略的 .env 内查看，不将密码复制到文档。模板首页、Item、账号管理是示例，不是企业业务模块。

前端示例在frontend/.env.example，需要时复制到被忽略的frontend/.env；本机保留的VITE_API_URL=http://localhost:8000；务必使用 localhost:8000 访问，127.0.0.1 页面调用 localhost API 是跨源请求。部署构建应以实际同域设置覆盖 VITE_API_URL，不把 localhost 构建发布到云。

PowerShell 输出为 GBK 时 `fastapi dev` CLI 的表情字符可能无法编码，因此本说明使用 uvicorn。邮件模板文件已显式以 UTF-8 读取。

## 日常启动和停止

已初始化的本机环境可直接双击根目录 `start.cmd`，或在 PowerShell 执行 `./start.cmd`。脚本依次检查/启动本项目数据库、后端和 Vite，显示 http://localhost:5173；已有本项目服务会复用，不自动安装依赖、迁移或生成数据。新启动的前后端由此控制台管理，保持窗口打开，按 Ctrl+C 停止；原先已运行的服务和数据库保持运行。日志在忽略的 `.local/startup/`，数据库日志仍为 `.local/postgres.log`。首次初始化仍按上面的“全新检出”执行。

高级参数由 `start.ps1` 接收：`-PgBin` 指定 PostgreSQL 工具目录，`-BackendPort` / `-FrontendPort` 指定备用端口；`-Check` 完成就绪检查后退出并清理本次新启动的前后端，适合启动验证。脚本仅允许本地 `55439/river_dev`，端口被其他项目占用会报错，不停止现有进程。关闭控制台窗口可能绕过正常清理，建议使用 Ctrl+C。

已初始化环境不要再次 bootstrap。启动本项目自己的集群：

```powershell
& D:/PostgreSQL/18/bin/pg_ctl.exe -D E:/River/projects/riverShaoxing/.local/postgres -l E:/River/projects/riverShaoxing/.local/postgres.log -w start
```

随后执行后端 uvicorn 命令；关闭应用终端用 Ctrl+C。停止集群：

```powershell
& D:/PostgreSQL/18/bin/pg_ctl.exe -D E:/River/projects/riverShaoxing/.local/postgres -m fast -w stop
```

仅操作上述路径，不停止系统 postgresql-x64-18 服务。独立端口 55439，scram 认证，只监听回环。

## 验证

```powershell
# 项目根目录；仅在 .env 指向独立开发库时执行
uv run python scripts/test_backend.py
uv run ruff check scripts/bootstrap_local.py scripts/test_backend.py backend/app/utils.py
cd frontend
bun.cmd run build
bun.cmd x playwright install chromium
$env:PLAYWRIGHT_BASE_URL='http://localhost:8000'
bun.cmd x playwright test tests/login.spec.ts --project=chromium --workers=1 --reporter=line
```

后端测试自动迁移 river_test 并在结束清理该库测试用户/Item，不触碰 river_dev。JUnit 在 .local/backend-results.xml。前端登录测试需运行开发服务和已初始化管理员；认证缓存/报告均被忽略。其他上游 E2E 尚未全部运行，部分依赖邮件捕获服务。

如需邮件验证，可另开终端运行 `uv run --no-project --with aiosmtpd==1.4.6 python -m aiosmtpd -n -l localhost:11025`（本地测试接收器，不向外发信；不是生产依赖）。当前 Pytest 对部分邮件调用使用上游 Mock，不能证明邮件实际交付。

## 上线前门槛（未执行）

安装/选择允许使用的 Docker 运行环境并验证 Compose；固定容器镜像；配置非开发模式，确保 /private 不可用；评估注册入口；配置 HTTPS、私有对象存储、真实角色权限、数据库/文件备份恢复、日志、保留策略和实际业务验收。现有 Compose 来自官方，未经本机运行，不直接当成生产配置。
