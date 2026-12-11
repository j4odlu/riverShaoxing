# M7 私有源码备份与实际恢复

2026-12-11。用户M7第十七节明确允许同步现有授权私有仓库；没有创建公开仓库、PR、发布版本或操作生产。origin仍为https://github.com/j4odlu/riverShaoxing.git，main保持原样。API及gh元数据实际核实private、push/admin权限；远程原main和codex/m2-orders均在83456f5（M1），因此不能把陈旧remote-tracking分支当M6已备份。

## 实际私有同步

本机git ls-remote经github.com:443两次连接超时，curl同目标也超时；api.github.com实际可用。没有为修复网络修改宿主代理、DNS、全局Git或公开项目。

使用已授权gh身份，通过GitHub Git Database API把本地新增树/提交逐项备份到同一私有仓库：固定M1远程祖先，只提交Git已跟踪对象；保留author/committer原时间和正文；**每次远程返回tree SHA、commit SHA必须与本地完全相等**才继续。工具GitHub.create_commit不支持原作者时间字段，故此段用gh API完成；分支创建/带expected_sha的快进由GitHub连接器完成。没有用重新打包新历史或只上传最新文件冒充原提交备份。

首轮19个本地M2至M7新增提交均SHA匹配，根四个修复commit f9f1d4d、03ccb5f、a41a7c4、feed601已在新私有codex/m7-acceptance分支，并通过独立GET分支SHA复核。最终验收材料同样按对象SHA校验再快进此分支，milestone/m7-local指向最终本地验收版本；实际完整SHA保存在本机同步结果及远程该ref。既有main、旧开发分支、他人提交不强推覆盖；本轮没有触发master部署或手动Actions。

最终先验证分支目标再创建/复核标签，不把仅存在未引用Git对象当已备份。Git协议当前仍不通，后续网络恢复可正常fetch该分支/标签；本轮没有擅自切换origin或设置SSH密钥。

## 本地bundle实际恢复

首轮已执行`git bundle create .local/source-backups/m7-code-feed601/source.bundle --all`、bundle verify、克隆到全新recovered、git fsck --full。恢复HEAD=feed601ecfe22f3bc8dbe7a17ac7908d2fd6ba08，tree=fe5a6d97e9fea623e8abe8f9c461fdcdabd967c9，与源完全一致。bundle7260768字节，SHA256=45e13eb3b71e9f098854bf5f9138689da9a935837885c6a0a76a878f34b180f7。

最终里程碑后另在.local/source-backups/m7-final/重建全refs bundle，克隆到新recovered并实际检出文件，核对HEAD/tree/里程碑标签，fsck和git工作区状态。最终result.json记录bundle SHA、字节数及目标SHA，属于ignored本地证据；首轮与最终不能混称同一个文件摘要。恢复只新建目录，不删除/覆盖原工程；全refs包含本地阶段历史而不是忽略的业务数据。

实际恢复方式：在新的空目标路径`git clone --branch codex/m7-acceptance <实际source.bundle> <新恢复目录>`，复核`git rev-parse HEAD`及`git fsck --full`。运行还须依受控手册配置环境/数据库/依赖，源码克隆不自带账号密钥或数据库。

## 私密检查及界限

.env、任何层级实际.env.local、.local、随机账号、认证状态、数据库dump、业务附件不纳入提交或远程。最终所有拟提交源码（含M7新文件）detect-secrets1.5.0扫描32提示/21文件，逐项为revision/hash、模板占位或测试常量；项目基线以来历史diff扫描0，私密路径没有在项目历史中增加。不是对官方全部历史/未知密钥不存在的保证，不运行外部密钥验证。

数据库/附件备份与源码bundle分开：[m7-recovery.md](m7-recovery.md)。不会上传该包、SQL日志、测试凭据、业务附件/容量库或环境到GitHub。GitHub仓库私有不自动等于客户数据可以上传，本轮仅程序、测试夹具和脱敏聚合证明。


最终跟踪路径检查发现官方模板历史的frontend/.env仍被跟踪（仅VITE_API_URL与MAILCATCHER_HOST两项公开localhost地址，无密码/凭据）。已保留本机文件、从Git索引移除，增加frontend/.env.example；最终树不含任何实际.env。该文件早在官方及远程M1历史中存在，未重写共享历史来伪装从未存在，也未把本机新增环境密钥纳入备份。原有根.env/.local/认证私密路径检查与内容扫描结论不因此改成存在真实密钥泄露。
