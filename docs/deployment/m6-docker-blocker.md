# M6 Docker 验证阻塞及手动解除步骤

2026-12-11。状态：环境缺失，Compose 部署验证未执行；不阻塞本地业务开发，正式部署前必须解除。

本轮实际只读检查：`Get-Command docker`、`Get-Command docker-compose` 均无结果。以下常见位置均不存在：

- `C:/Program Files/Docker/Docker/resources/bin/docker.exe`
- `C:/Program Files/Docker/Docker/Docker Desktop.exe`
- `C:/ProgramData/DockerDesktop/version-bin/docker.exe`
- `C:/Program Files/Docker/Docker/resources/cli-plugins/docker-compose.exe`
- `C:/ProgramData/Docker/cli-plugins/docker-compose.exe`
- `%USERPROFILE%/.docker/cli-plugins/docker-compose.exe`
- `%LOCALAPPDATA%/Programs/DockerDesktop/Docker Desktop.exe`
- `D:/Program Files/Docker/Docker/resources/bin/docker.exe`

这证明所查入口不存在，不宣称穷尽所有自定义安装目录。没有安装软件、改变 Windows 功能、WSL/BIOS/虚拟化、防火墙或重启电脑。

## 用户/管理员手动步骤

1. 阅读并核对当前 [Docker Desktop Windows 官方安装要求](https://docs.docker.com/desktop/setup/install/windows-install/)。选择适合本机的受支持 Windows/虚拟化后端；WSL 路径先运行 `wsl --version` 核对。官方当前要求 WSL 至少 2.1.5，硬件虚拟化等要求以该页为准。涉及启用 Windows 功能、安装/更新 WSL、BIOS 或重启时，由本机管理员执行。
2. 从上述官方页面下载安装包，核对官方校验信息，使用安装向导安装并启动 Docker Desktop；不要从不明镜像站下载。官方提供每用户和所有用户安装方式，权限要求依安装方式而不同。[安装步骤与权限说明](https://docs.docker.com/desktop/setup/install/windows-install/)
3. 核对客户适用的许可。官方对较大企业及部分组织的商业使用有付费条款，不能假定所有客户都免费；本轮没有购买、接受付费订阅或代客户接受条款。[官方许可说明](https://docs.docker.com/desktop/setup/install/windows-install/)
4. 新开 PowerShell，运行 `docker version`、`docker info`、`docker compose version`，记录实际 client/server/Compose 版本。Docker Desktop 包含 Compose；不另装旧版 `docker-compose` 来掩盖缺失。[Compose 安装方式](https://docs.docker.com/compose/install/)
5. 回项目后先准备独立验收配置/卷/端口和随机密钥，再执行下述检查。当前 8000/55439 为本地业务入口，不能不检查端口就启动覆盖式环境。

## 解除阻塞后的验收

现有 `compose.yml` 是基础配置，`compose.override.yml` 是开发热更新和公开开发端口配置，`compose.deploy.yml` 是部署覆盖。不可把开发 override 直接作为生产配置。

```powershell
docker compose -f compose.yml -f compose.deploy.yml config --quiet
docker compose -f compose.yml -f compose.deploy.yml build
# 仅在准备好的独立验收数据库/卷及授权环境执行
docker compose -f compose.yml -f compose.deploy.yml run --rm backend bash scripts/prestart.sh
docker compose -f compose.yml -f compose.deploy.yml up -d
docker compose -f compose.yml -f compose.deploy.yml ps
```

上述命令本轮未执行；不得直接对已有生产卷运行迁移。部署覆盖现已声明私有附件持久卷 `business-attachments:/app/.local/attachments`，Adminer仅维护profile且禁止代理暴露。配置尚无Docker运行证据，验收前仍需核对独立卷、密钥和正确origin，实测重建后文件保留。详见 [云部署手册](m6-cloud-deployment.md)。`config --quiet` 只验证配置，不将展开后的含密钥配置写入日志。

必须实测镜像构建、健康检查/迁移、登录及关键业务、私有文件下载、刷新深层前端路由、worker 重启恢复/多 worker 去重、容器重建后的数据库与附件保留、备份恢复和反向代理/HTTPS。最后用授权 PC 和实体手机访问并记录结果。没有实际通过前继续标记未验证；不运行 `down -v` 或无范围清理命令证明重建。


## M7再次实际检查（2026-12-11）

Windows 11 Pro for Workstations，10.0.26300（WSL报告26300.10248），x64；32GiB物理内存、HypervisorPresent=true。实际`wsl --version`退出0：WSL3.0.5.0，内核6.18.58.1-1。只读检查，没有启用Windows功能、修改BIOS、安装软件或重启电脑。

`Get-Command docker,docker-compose`仍无结果；再次核对Docker Desktop与Compose常见位置均不存在。当前阻塞是缺Docker运行时，并非已经证明WSL缺失。由用户/本机管理员按上面的官方安装入口确认本机构建受支持、许可与安装方式，安装并启动Docker Desktop，再返回`docker version`、`docker info`及`docker compose version`结果；不要重复安装已存在的WSL。

M7未执行镜像构建、新容器数据库、迁移、登录/健康、附件卷、worker重启/去重、容器重建和容器内恢复等部署项目。源码现在排除根/嵌套.env、认证状态和本机编译产物，Docker前端构建以同域为空API地址为默认；这只是准备修复，必须在Docker实际运行后验收，不以静态YAML解析冒充通过。云和HTTPS状态仍未验证。
