# M7 运行维护手册（本地已验证，云待验）

2026-12-11。适用于授权运维人员，不是上线授权。沿用现有[Windows启动](local-windows.md)、[一致备份与恢复](m6-recovery.md)、[云部署](m6-cloud-deployment.md)；禁止对开发/生产库运行清库测试。当前迁移head=9ef23b8a4d70。生产运行和客户业务规则仍需验收。

## 启动、健康与停止

本地已初始化后根目录`./start.cmd`或`./start.ps1`。不重新bootstrap、不自动迁移/seed/更新依赖；只复用经进程路径识别的本项目端口，拒绝停止其他项目。控制台Ctrl+C只清理本次启动的前后端，数据库及原先运行的API保留。不可按进程名批量杀Python/PostgreSQL，不能停止宿主机系统数据库服务。

本轮实际执行（2026-12-11）：先验证指定项目pg_ctl status和8000健康，再`./start.ps1 -Check -BackendPort 8000 -FrontendPort 5178`，退出0。脚本复用原PG和根API，只启动自己的隐藏Vite 5178；退出后5178无监听，根8000健康仍200。日志`.local/startup/`。这证明启动检查及自身进程清理，不证明生产常驻、5178继续运行或浏览器跨源完整业务。根API未被重启或停止，PG服务配置未改。

编译后本地入口`http://localhost:8000/login`，API健康`/api/v1/utils/health-check/`；开发Vite入口仅在其控制台运行时可用。API开发启动：backend目录`uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`。数据库若需单独启停，先确认数据目录和端口只属于本项目，再按local-windows.md对`.local/postgres`执行pg_ctl；常规应用停止不停止共享PG。

Linux/Compose只在Docker关卡解除及独立授权环境使用：明确`-f compose.yml -f compose.deploy.yml`，不隐式合并开发override。`docker compose ... up -d`、`ps`、`logs --tail 200 backend`及健康检查分别留证；停止业务用`docker compose ... stop backend`，不使用`down -v`删除卷。镜像标签/摘要、端口/卷/密钥须核对，当前本机没有Docker运行证据。

## 发布升级与迁移

1. 保存当前Git commit/镜像摘要、数据库head、环境配置的受控版本及完整数据库+附件备份；在独立恢复副本证明可恢复。不要将密钥本身写入Git或发布日志。
2. 在隔离验收库升级目标版本并执行`alembic upgrade head`、`alembic current`及必要回归，确认9ef23b8a4d70；对真实旧数据升级不能以空库代替。
3. 经授权维护窗口暂停所有API写入者与worker，保证对应版本/数据快照一致。更新依赖使用锁文件；本地`uv sync --locked`、`bun install --frozen-lockfile`，frontend目录`bun run build`。容器使用固定镜像而非可漂移latest作为版本依据。
4. 在目标环境backend目录执行`uv run alembic upgrade head`；既有`backend/scripts/prestart.sh`会等待数据库、迁移并初始化管理员，但不能因此跳过维护窗口、备份和schema核对。该脚本不是演示数据初始化入口。
5. 启动API/worker，验证健康、普通角色登录、工作台、文件、库存/财务核对、事件重试和关键页面，再开放写入。失败时先关闭受影响业务并保留日志，不手改库存/财务数修补。

## 回滚和恢复

Git checkout只改变代码，不还原数据库、附件和已经发生的业务。优先恢复相容的固定版本镜像/代码与同一份完整一致备份到**新隔离库及附件目录**，核对后授权切换；评估升级后新交易的保留/补录。不能在现有库直接覆盖恢复证明成功。

M7增加User.auth_version与JWT purpose：降到旧代码会丢失旧令牌撤销/用途隔离保护；仅降Alembic或仅git checkout不可视为安全回滚。若必须回退到不具备此保护的版本，先停所有API、准备已评审的相容备份/方案，必要时全局轮换SECRET_KEY使旧JWT失效，并重新登录/测试；不得运行新旧认证代码混用同一SECRET_KEY而假定互认。M5有业务数据时的保护性降级拒绝不得绕过。

本地手动一致备份：根目录`uv run python scripts/backup_restore.py backup --confirm-local`；演练用`exercise --confirm-local`；对已产生的完整包用`restore --confirm-local --backup-dir <实际项目.local/backups目录>`。脚本只指定本地dev源→新river_restore库，不能换连接后冒充生产恢复工具。按manifest校验dump/全部表/附件SHA、源关联、库存/财务、角色、报告及历史；仅备份文件存在不是恢复通过。密钥/PG集群账号单独受控保管，不在业务备份包中。

## 日志、故障与恢复确认

|现象|核查/处理|
|---|---|
|健康失败/端口冲突|先查所属项目进程及本次日志；不杀未知端口/进程；检查数据库和head，回退受影响版本前保留现场|
|SQL连接中断|M7 pool_pre_ping处理断开的idle池连接；不是inflight事务自动重试。业务失败后查源单/request_id再按幂等规则重试，不重复扣库存/付款|
|通知未送达|源业务提交状态、ShippingEvent pending/failed/attempts、worker开关/日志与当前角色检查；持久化事件可重试，不能直接插Inbox伪造成功|
|登录429|当前900秒窗口，账号+IP失败阈值10、IP总1000，注册/恢复等账号+IP阈值5；用户等待Retry-After。不要信任外部XFF绕过，不随意清表或禁guard|
|旧JWT无效/员工离职|核对User/Employee启停、当前角色与auth_version；改密或User版本撤销为预期；Employee停用即时阻止业务，复启后的访问遵循当前权限，不在这里承诺永久撤销全部旧JWT。不要为修复旧链接重新给全局权限|
|文件丢失/损坏|停止相应上传/报告发布，核对业务对象、UUID元数据/大小/SHA和对应备份；只恢复正确私有副本，不把附件目录设公开静态站|
|磁盘/备份失败|监测数据库、附件、WAL、备份、日志占用，通知负责人；不自动删业务历史或未核对备份|

本地日志`.local/startup/`、`.local/postgres.log`，API控制台；Linux容器日志用`docker compose ... logs`及journal。配置访问控制、轮转、保留和告警责任；日志不含密码/JWT/展开.env或完整敏感请求。请求错误率、响应P95、内存、磁盘、数据库连接、worker失败/重试、最近成功备份及最近恢复演练都需监控。不能把提交代码写成已建立24小时运维。

## 密钥、账号与公开入口

管理员使用授权独立账号；员工档案与登录账号分开。正式管理员在受控FIRST_SUPERUSER配置及initial_data流程初始化；随机强口令，禁止复制本地演示账号/通用密码。既有账号的密码不会因修改FIRST_SUPERUSER_PASSWORD自动轮换，必须走授权改密/重置流程并实际验证旧token拒绝。

SECRET_KEY在所有API/worker相同受控配置中同步更新，维护窗口协调重启，旧JWT和密码重置链接会失效；验证新登录、角色和业务。数据库密码更换先确认账号权限/备份，在维护窗口协调数据库与所有API/worker连接设置，不能只改.env或只改PG。密钥泄露按安全事件处置，不打印新值；轮换后核对日志与备份凭据。

生产省略FASTAPI_ENV，`ENABLE_PUBLIC_SIGNUP=false`、`ENABLE_API_DOCS=false`；开发/private不开放，非开发默认关闭公开注册和文档。按正式同域/HTTPS配置FRONTEND_HOST/CORS；API token用途和版本仍由后端验证。确需开放文档由负责人评审，不能直接沿用本地development。管理员也须有业务Employee关联以使用工作台；人事基础表单不能分配角色。

## 计划备份配置模板（本轮未注册/未启用）

客户先确认目标、保留、RPO/RTO、维护窗口、时间/时区、失败通知及恢复负责人。下面02:30仅示例，未代客户确认。不要把本地Windowsguard脚本直接指向云生产库。当前定期自动计划**尚未运行验证**；应先手动恢复验收，再授权启用并复查首次计划执行/失败告警。

Windows本地开发库计划定义示例（只创建内存对象，不注册宿主任务）：

```powershell
$action = New-ScheduledTaskAction -Execute (Get-Command uv.exe).Source -Argument 'run python scripts/backup_restore.py backup --confirm-local' -WorkingDirectory 'E:\River\projects\riverShaoxing'
$trigger = New-ScheduledTaskTrigger -Daily -At '02:30'
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable
$definition = New-ScheduledTask -Action $action -Trigger $trigger -Settings $settings -Description 'RiverShaoxing local simulation backup; customer schedule pending'
# 确认身份权限/时间/保留及恢复后，由授权运维另行Register-ScheduledTask。
```

执行身份必须能读受控配置/PG/附件和写备份目录；不把密码放Task参数或Git，不盲目给管理员权限。启用后还要记录任务上次结果、最新manifest、失败告警与独立恢复；保留删除另有范围和审批，不能通配删除.local。

Linux授权试用环境模板用固定维护脚本`/usr/local/sbin/rivershaoxing-backup`。建议先停该部署的全部backend/worker写入（维护窗口），pg_dump和私有卷打包/校验完成后恢复服务；不能一边文件覆盖删除一边声称数据库快照自动覆盖文件。该Linux维护脚本尚未在授权云环境落地/执行，timer不能直接启用；须先按已验收的Compose项目/卷实现并手动验证，不把本机D:/路径复制进去。systemd定义如下，仅供评审，未执行daemon-reload/enable/start：

```ini
# /etc/systemd/system/rivershaoxing-backup.service
[Unit]
Description=RiverShaoxing consistent database and private-file backup
[Service]
Type=oneshot
User=river-backup
WorkingDirectory=/srv/rivershaoxing
ExecStart=/usr/local/sbin/rivershaoxing-backup
UMask=0077
```

```ini
# /etc/systemd/system/rivershaoxing-backup.timer
[Unit]
Description=Customer-approved RiverShaoxing backup schedule
[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true
Unit=rivershaoxing-backup.service
[Install]
WantedBy=timers.target
```

确认服务器时区后使用该日历；当前本轮未修改时区。脚本必须有单实例锁、失败退出码和恢复服务的trap；保存Git/镜像/head、dump、私有附件包及校验清单，输出写受控journal和备份目录。`river-backup`需经评审获所需Docker/卷访问，Docker权限本身较高，不能把创建账号写成已经隔离完成。云快照或cron成功不代替应用一致恢复。自动清理、异地复制/加密、密钥保管和告警均待授权环境实际验收。
