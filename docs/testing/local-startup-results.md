# Windows 一键启动验证

日期：2026-12-09（Asia/Taipei）。本次为本地开发运行辅助能力（B），支持 REQ-18 页面访问验证；不增加客户业务规则，不改变 M0—M8 或需求矩阵的验收状态，也不代表 REQ-16 云部署完成。

## 实现与范围

- 根目录 `start.cmd` 调用 Windows PowerShell 的 `start.ps1`，无需改变全局执行策略。支持从其他工作目录调用。
- 顺序检查本地 PostgreSQL 集群、FastAPI 和 Vite；检查本项目监听进程及 HTTP 就绪状态，已有服务直接复用。新进程仅绑定回环地址，日志写入被忽略的 `.local/startup/`。
- 数据库限定本地 `55439/river_dev`；不安装依赖、不自动迁移、不初始化账号或演示数据，不清理测试库。数据库启动后保留运行。
- 正常运行保留一个控制台；finally 只清理本次创建的前后端进程树。`-Check` 在就绪后进入同一清理路径。原有进程不在清理列表中。
- 本轮单独检查参数/路径引用、端口归属、退出码及进程清理，不称第三方审计。沿用现有 uv/Bun/PostgreSQL，无新增依赖。

## 实际执行

|检查|命令/场景|结果|
|---|---|---|
|PowerShell 语法|Windows PowerShell Parser.ParseFile(start.ps1)|通过，无解析错误|
|已有服务复用|`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./start.ps1 -Check`|通过；数据库55439、后端8000、Vite5173复用，显示Ready|
|新启动前后端|`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ./start.ps1 -BackendPort 18000 -FrontendPort 15173 -Check`|通过；实际新建FastAPI/Vite，健康API与Vite客户端HTTP检查通过，然后清理进程树|
|占用端口拒绝|Python socket监听随机备用端口，项目父目录调用脚本并传入该BackendPort|退出1，提示其他/无法识别进程；原socket仍保留|
|数据库边界|子进程环境DATABASE_URL指向本地river_test|退出1，只提示要求river_dev，不打印凭据|
|CMD入口|`cmd.exe /d /c "start.cmd -Check < nul"`|退出0，完成服务复用与就绪检查|
|CMD错误码|`cmd.exe /d /c "start.cmd -BackendPort 5173 -Check < nul"`|退出1，参数端口冲突未被pause掩盖|
|进程隔离|测试后查询监听端口|18000/15173无残留；原55439/8000/5173进程PID仍为4800/12832/28644|
|差异检查|`git diff --check`|通过，仅Git行尾转换提示|

## 未执行与边界

- 为保持另一个开发对话的数据库和服务运行，未停止现有集群，因此本轮未实际执行“数据库停止后启动”分支；该分支沿用既有本地文档的pg_ctl命令。
- 未手工双击资源管理器或交互验证Ctrl+C；工具TTY创建被运行环境拒绝（Access is denied）。已通过CMD非交互入口与`-Check`实际验证就绪、错误码和同一finally清理路径。直接关闭窗口可能绕过清理，使用说明要求Ctrl+C。
- 未运行后端业务测试、迁移、前端构建或业务E2E：本次未改业务代码，也不并发占用/清理river_test。M2历史测试记录仍以m2-results.md为准。
- 冷启动依赖已经完成首次环境初始化；缺失依赖或.env会明确报错并引导到本地启动文档。Docker/Compose、生产及云部署不在本次范围。
