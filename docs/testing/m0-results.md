# M0 实际验证记录

日期：2026-12-09（Asia/Taipei）；目录 E:/River/projects/riverShaoxing；纯本地虚构测试数据。

## 环境检查

Windows 11 Pro for Workstations 10.0.26300；Git 可用；系统 Python 3.13.15，模板要求 >=3.14，uv 0.12.15 安装隔离 CPython 3.14.7；Node 26.13.0，npm 12.0.2，Bun 1.3.11；PostgreSQL 工具 18.6。Docker 命令不存在。目录初始为空、属于 E:/River 父仓库忽略路径，已克隆为独立项目仓库；未改父仓库或其他子项目。

## 官方模板检查

`git ls-remote --tags` 获取官方发布标签，固定 0.12.0 / 84c5a9e11a9e58262599e3d772f5386924e02ca7。本地 LICENSE 为 MIT；锁定依赖、现有功能和需扩展功能见 template-baseline.md。未发布到客户 GitHub 远程。

## 执行结果

|操作|实际结果|
|---|---|
|uv sync --locked|成功，79 个包安装，uv.lock 未改|
|bun install --frozen-lockfile|成功，390 个包，bun.lock 未改|
|bootstrap_local.py|独立集群 127.0.0.1:55439 启动；river_dev/river_test 创建；随机本地凭据|
|开发库 Alembic upgrade head + initial_data|五个原始迁移通过，管理员初始化通过|
|后端首轮 Pytest|58 通过、2 失败：Windows GBK 读取 UTF-8 邮件模板失败|
|修复 app/utils.py 显式 UTF-8 后全量重跑|60 通过、0 失败，3.96s，真实 PostgreSQL；JUnit .local/backend-results.xml|
|前端 tsc + Vite build|通过，2243 个模块，构建输出 backend/app/frontend|
|Ruff check 新增脚本与 utils.py|通过|
|uvicorn / 健康 API|真实服务启动，健康检查返回 true；根页面 HTTP 200|
|Playwright 首轮 127.0.0.1 页面|setup 登录超时，9 项未运行；页面调用模板配置 localhost API 跨源|
|Playwright 修正为 localhost 同源|10 通过、0 失败，13.9s（含认证 setup）；验证输入、成功/错误登录、退出、保护页和无效 token|

后端测试警告：Starlette TestClient 使用 httpx 的弃用提示；构建前测试出现前端目录尚不存在警告。FastAPI CLI 还遇到 GBK 控制台无法输出表情，改用 uvicorn 正常运行。普通非浏览器 GET /login 不含导航 Accept 头返回404是 FastAPI frontend 的内容协商行为，真实导航以浏览器为准。

## 未验证与验收边界

Docker Compose、云部署、HTTPS、S3、备份恢复、手机端、三年历史、业务权限、并发库存、业务财务、其他全量前端 E2E 均未验证。60 项是模板基础测试，部分外部邮件使用 Mock；不代表企业需求完成或客户已验收。M0 仍待 Compose 和完整部署门槛，M1—M8 尚未交付。
