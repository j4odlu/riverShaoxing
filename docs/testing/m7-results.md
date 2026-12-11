# M7 本地综合审计及试运行准备结果

2026-12-11（北京时间）。基线16f96f6 / milestone/m6-local；当前codex/m7-acceptance。M7本地可执行部分完成；完整M7、真实客户试运行及生产交付没有全部通过。保留官方模板0.12.0，未重选技术、重建权限或开展M8。客户正式验收0项。

## 实际完成及闭环

原18REQ完整独立审查见[m7-requirement-audit.md](m7-requirement-audit.md)，原编号不按M7主题重排。源码、安全、依赖和局部查询分别见[m7-security-review.md](m7-security-review.md)、[依赖许可](../architecture/m7-dependencies.md)、[查询复核](m7-query-review.md)。审查Agent直接看源码/测试/证据；参与实现的附件及生产/财务优化由根另轮复读，未冒称第三方审计。

真实UI场景A用同一新客户：客户绑定→20件订单→接收→工单→原料150入、领30退5→合格20→入库12+8→发货12+8→人工物流→业务来源1200+800、分次收款500+700及800、独立费用123.45并付款→销售/经理查询。原料余额125、成品0，库存核对无差异。

场景B续同一客户：服务PNG及真实短MP4上传/逐字节下载→销售回传→服务关联反馈→总经办分派/仓库处理/关闭→实验申请/接收分派/模拟执行记录→PDF报告上传/确认/发布→当前销售/技术通知及文件下载→客户360同源查询。sales_b不能读客户/视频；任务没有开放完整价格/客户。不是预造API数据后只打开页面。三引擎均完成A/B，详[m7-browser-business.md](m7-browser-business.md)。

C异常由218真实PG覆盖：客户改派/员工停用/撤角色/多角色/旧链接与通知/文件/导出/计数、草稿与发布、超量/不足/重复/事务失败回滚及冲销。D受控12小时由test_m4_2实际新进程、两扫描器、失败重试/公平与去重、完成停止再次通过：到期前1微秒无提醒，到期提醒，随后重复不新增；不是等待实际12小时，也不是生产计时制度已确认。E 2023—2026历史API/浏览器重跑，时间导入明确测试，不冒充持续运营三年。

## 实际执行数量

|检查及命令|通过/失败/跳过|证据及界限|
|---|---|---|
|根 `uv run python scripts/test_backend.py`|218 / 0 / 0，240.22秒|.local/m7-final-backend-218.log；真实独立river_test。基线204+本轮14，不加总重复定向|
|frontend原核心Playwright选定16个spec，chromium workers1|46 / 0 / 0，4.8分钟|.local/m7-core-browser.log；login/M1/M2/M3/M4/M5/360/M6/历史，非模板所有E2E|
|M7 config，chrome/firefox/webkit，先-g 场景A，再-g 场景B|6 / 0 / 0，A2.2/B3.7分钟|各3；.local/m7-A-engines.log、m7-B-engines-final.log；Chrome158/Firefox153/WebKit26.5|
|`uv run python scripts/check_migrations.py`|全新升级及所有阶段回退/再升级/check通过|.local/m7-migrations.log；M7 head9ef23b8a4d70；开发原M6业务已升级保留|
|`bun install --frozen-lockfile`；frontend `bun run build`|安装锁一致、Vite及TypeScript通过|.local/m7-frozen-install.log、m7-final-build.log|
|auth/deps/login/users及modules严格mypy；本轮Python Ruff；8前端文件Biome|全部通过|.local/m7-final-mypy.log、m7-final-ruff.log、m7-final-biome.log|
|`pwsh -NoProfile -File ./start.ps1 -Check`|实际本机启动检查通过|复用本项目PG/API；仅清理本次Vite，未停止未知进程|
|容量同库同25actor前/后，各375采样场景|各0错误；前不达标，修复后15目标全过|生产308→13 SQL、财务89→10、订单49→8、发货95→10；详性能表|
|后续30k发货/财务扩展，25actor×15case|375 / 0，9.23秒，15临时目标全过|总30163发货/30077财务来源/450236流水；7类对账0|
|5分钟25actor稳定期|7500 / 0，300.31秒|早于财务扩展/pool_pre_ping最终修改；不冒称扩展后又跑5分钟。360是8真实API串行bundle，采样不是原始HTTP包计数|
|真实并发发货/重放/库存竞争|符合预期；7类核对0|25次同单确认1成功24预期409；重放25次200不重复；其他订单9成功15预期409/库存0|
|真实应用重启与idle连接故障|重启20条/20唯一通知不重复；故障修复后3/3请求200|修复前断5个idle出现500，pool_pre_ping后无该首请求失败；非整台PG断电|
|数据库及附件恢复|51表7739行170附件；2741 / 0断言|全表数量/摘要匹配、SHA/角色/源/报告/库存财务核对；详恢复报告|
|恢复副本继续订单业务|14API核对全过，额外状态/内容断言通过|订单确认重放无重复task、取消、越权404、字节一致/库存0差异/财务总额不变|

性能分布、P50/P95/P99、SQL、CPU/RSS/连接、初稿工具问题和前后失败保留在[m7-performance.md](m7-performance.md)。约5000客户/物品、3万订单/15万明细、1.5万服务/实验、7.5万task/5.1万通知、扩展后45万流水与3万财务来源均在隔离真实PG。合成容量快照不是三万次完整UI业务或银行收款；不是云SLA、24小时稳定性或真实经营负载承诺。当前库约690.8MiB，附件性能不由小文件推导。

## 失败与修正的真实记录

初轮全量215通过/1失败：旧实验测试把文本取名.pdf，被新内容验证拒绝；改真实.txt类型，保留原内容/权限断言后定向及最终全量通过。早期安全定向8/1，HTTPX编码控制字符为%01；增加解码后控制字符检查，随后全部通过。原217全量及后补账号保护2定向不叠加计入最终218。

浏览器早期脚本两处等待/锁定字段错误修正；实际发现反馈开始处理异步清空新文字、390长文件名溢出，均修复后在三引擎严格复验。未删除失败/调试数据来伪造成功，详情见浏览器文档。容量前测实际未达标→局部N+1修复→同数据通过；idle断连首500→修复→相同故障通过。性能工具早期flat身份、字段拼写/只读N²核对问题按性能文档留证。

## 安全结果与未执行

pip-audit2.10.1复扫79Python依赖0已知漏洞；Bun1.3.11仍79公告/20包，按构建、邮件开发、SSR及Node前提记录P2，未伪报清零。Bandit1.9.4最终扩大为整个backend/app含迁移：17325LOC、38 LOW全为B101 assert、0中/高；此前排除迁移/静态的15420LOC/36 LOW是较早窄范围。detect-secrets1.5.0对含M7新文件的源码扫描32提示/21文件，逐项为迁移/固定hash、示例占位或测试字面量；项目历史diff扫描0，不是未知密钥不存在保证。私密路径未入项目历史。

审查范围内未发现未解决已知P0/P1代码缺陷；[缺陷表](m7-defects.md)保留关闭与P2/P3。Docker/Compose命令仍不存在；WSL/虚拟化可用不等于安装Docker。容器启动/重启/迁移/文件持久化/容器恢复/健康未执行。真实云、HTTPS、公网/可信代理、S3驱动/对象存储、实体Android/iPhone/微信、Edge和真实macOS Safari未验证。无外部扫描、付费、生产数据/环境操作；SMTP/外部物流/银行也无真实联调。

正式权限/部门子树、库存生产/预留/退货退款、12小时与暂停/升级、税价/财务确认、报告制度、各职能需求均D待确认。自动化通过不替客户验收。完整15项交付映射和上线关卡见[m7-acceptance.md](m7-acceptance.md)、[m7-launch-gates.md](m7-launch-gates.md)。

## 版本与入口

最终源码检查还将官方原有仅公开本机地址的frontend/.env移出跟踪，保留本机配置并新增.env.example；没有改写旧模板历史或泄露真实凭据。当前Git树不含实际.env，另有小型环境隔离提交。

修复commit：f9f1d4d（权限/认证）、03ccb5f（附件/UI）、a41a7c4（容量/查询/连接）、feed601（依赖）。最终文档交付由milestone/m7-local定位，仅表示本地验收部分；源备份及私有远程核验见[m7-source-backup.md](../deployment/m7-source-backup.md)。

本机入口 http://localhost:8000/login ，工作台/workbench、客户/customers、统一查询/business-query、订单/orders、生产/production、库存/inventory、发货/shipments、财务/finance、服务/services、反馈/feedback、实验/laboratory、事项/matters。随机15角色账号只在忽略的.local/demo-accounts.json本机受控查看，不在报告贴密码。

复用[试用说明](../deployment/m6-trial-guide.md)、[规则确认](../deployment/m6-business-confirmation.md)，增加[演示步骤](../deployment/m7-demo-script.md)、[问题登记](../deployment/m7-issue-register.md)、[运维](../deployment/m7-operations.md)。下一步先解除Docker/云/HTTPS/实体及客户制度门槛并试运行；核心非必要功能继续冻结，本轮未开始M8。
