# M6 云部署执行手册（尚未部署）

2026-12-11。这是后续授权执行手册，不是云部署或云存储完成证明。没有购买主机、域名、证书服务、存储、短信服务或执行外网发布。仍采用现有模块化单体和 Docker Compose，不引入 Kubernetes、微服务或新商业依赖。

## 执行前输入

由客户确认云区域、预算、数据存放和使用授权、域名、入口、备份保留与恢复目标、维护人及正式业务权限。确定 Linux 主机及受支持版本后，按 [Docker Engine 官方安装文档](https://docs.docker.com/engine/install/) 和 [Compose 官方安装文档](https://docs.docker.com/compose/install/) 安装匹配组件；Linux 服务器使用 Engine/Compose 插件，不依赖 Windows Docker Desktop。本机 Docker 缺失及手动步骤见 [阻塞记录](m6-docker-blocker.md)。

发布固定 Git commit/镜像标识，保存迁移 head、回滚限制和上一版备份。先完成本地全量回归、独立审查及 [恢复演练](m6-recovery.md)，再做云上隔离验收，不直接导入未授权真实客户数据。本地脚本强制 `river_dev` 和回环地址，不能把它改成任意远程地址直接当生产备份工具。

## 必需配置与持久化

- 沿用仓库 `compose.yml` + `compose.deploy.yml`，显式指定文件以排除 `compose.override.yml` 的热更新及开发端口；后端 Dockerfile 已包含前端构建，不另造前端技术体系。
- 单独准备生产环境文件/secret 存储，随机 `SECRET_KEY`、数据库密码和初始管理员密码，绑定正式 `DOMAIN`、HTTPS `FRONTEND_HOST`。不要复制本地 `.env` 或演示账号文件。生产容器不得设置 `FASTAPI_ENV=development`，不得运行 seed_demo/seed_m2—m6/seed_history 或测试清库脚本。
- 当前数据库卷为 `app-db-data`，PostgreSQL 18 容器挂载 `/var/lib/postgresql`；私有附件现代码在容器 `/app/.local/attachments`，M6部署覆盖已添加独立 `business-attachments:/app/.local/attachments` 卷并声明volume；Adminer设maintenance profile且traefik.enable=false。先核对容器用户读写权限、重建和恢复行为。不能把该目录作为 Web 静态公开目录。
- 本轮尚无 S3 兼容对象存储运行实现。可以先评审云主机私有持久盘方案；如客户要求对象存储，另做后端私有读取、来源鉴权、版本/校验和及数据库一致备份的实际实现与验收，不用仅创建 bucket 冒充已接入。
- 只发布 HTTPS 业务入口，数据库不开放公网，管理工具/代理 dashboard 不公开。按客户授权配置远程运维和最小权限，不把 `compose.override.yml` 的 Adminer、数据库及开发 dashboard 端口映射带上线。
- 当前 30 秒站内 worker 依赖数据库持久化与来源/任务锁，生产应保持启用并监测失败/重试。多进程去重虽已本地验证，云部署仍需真实重启、多进程和时钟验证；不宣称已接入短信、钉钉、企业微信、物流或银行平台。

部署覆盖和 secret 文件由授权执行者在隔离环境具体准备并审查；当前Compose变更仅是待Docker验证的准备配置，不标记生产可用。

## 授权执行及验收顺序

1. 用准备好的配置执行 `docker compose -f compose.yml -f compose.deploy.yml config --quiet`，核对 DNS/HTTPS、端口、卷和 secret 注入；不保存含秘密的展开配置。
2. 构建固定版本镜像，在新的验收数据库/卷运行已有 `backend/scripts/prestart.sh` 迁移及初始化；初始化正式管理员，不自动生成模拟客户或通用测试密码。检查日志、健康状态与 Alembic head。
3. 根据真实授权导入一致的数据库与附件备份，校验文件 manifest、全部表与关键库存/财务/任务关系。云数据库账号/权限和密钥另行配置，应用业务角色随数据保留；先验证隔离入口，不修改现有生产连接。
4. 使用销售、仓库、财务、技术、实验室、总经办及普通受派角色完成关键流程和越权拒绝；对未发布报告、原始资料、财务凭证、下载/导出/审计执行直接 API 检查。PC、手机视口和实体手机分别记录，不混称。
5. 实测数据库、文件卷和 worker 重启恢复；做同来源幂等、并发、通知失败重试及备份恢复。再根据实际数据量验证容量、备份窗口和负载，确认日志不含密码/JWT，配置磁盘、数据库和失败任务监控。
6. 经客户业务和部署验收后切换 DNS/入口；保存旧库/文件与镜像。回退优先切回上一份相容备份及版本；M5有业务数据的降级会主动拒绝，不绕过保护或删除历史行。任何数据库回退都要评估新交易的保留/补录，不把 Git checkout 当数据库回滚。

## 当前未验证

Docker/Compose 镜像运行、云网络与 HTTPS、云私有存储、异地加密备份/恢复、生产账号与权限、实体手机、生产负载、长期通知运行及 SLA 均未完成。本地完整备份恢复只证明指定模拟数据在独立本地库和附件副本可恢复，不能据此宣称正式上线或满足全部云安全要求。
