# M6 实际验证记录

2026-12-11，基线f56d418 / milestone/m5-local，分支codex/m6-trial-readiness。本地模拟数据，非客户正式验收。部署/实体手机边界不因本地通过而省略。

## 基线

工作区干净、Git提交/标签一致，未重新初始化或改选技术；固定FastAPI Template0.12.0。实际uv run python scripts/test_backend.py：185通过/0失败/0跳过，169.80秒。PostgreSQL18独立55439，开发/测试隔离。

## M6.1 最小部门协作

迁移7a2989c3fa3a。三个演示事项类型复用共享task/Inbox/worker/files/audit，非三套流程。根target真实PG6通过/0失败/0跳过，11.44秒。首稿通知事件预期数误写4，按实际submit/receive/complete三个业务触发纠正为3，仍校验真实完成回传/去重，无虚构测试。覆盖行政真实处理结果、宣传/督办同任务、私有草稿取消、actor伪造、列表/search/count/附件隔离、多角色read与work动作范围、员工停用、并发提交一task、task INSERT失败回滚、Inbox INSERT失败后重试。

新随机库及M6.1/M5/M4/M3/M2/M1节点回退再升级/alembic check通过。浏览器首轮2通过1失败，原因是已生成的事项完成通知仅显示通用业务更新，无法辨识完成结果；已补kind动态前缀中文业务状态，待最终复验。全量191PG结果及浏览器结果后续追加。

M6.2统一工作台、M6.3历史/移动及最终M6.4演练未完成，不能仅以M5基线备份说新增M6数据已验证。

M6.1最终：全量191通过/0失败/0跳过，209.35秒，原185无回归；Chromium m6_1.spec.ts+setup 3通过/0失败/0跳过，16.3秒。行政390图片字节核对/结果通知，宣传及督办PC同task闭环；三张手机截图已检查。构建Vite/tsc/Biome通过。

独立审查后新增最大合法日期边界回归，M6.1最终7项PG全部通过（全项目192项unique；上述191全量在新增边界前执行），无语义降低。审查见m6-review.md。


## M6.2 统一工作台与查询（2026-12-11）

固定SQL读投影复用16类来源的现行scope，SQL侧授权后过滤/计数/分页，无业务副本表。工作台todo/done/overdue/unread/recent与原单入口、通知中心未读筛选及分页；基本人事复用Employee，仅基本字段和启停，不允许账号角色配置。来源日期、客户/产品/人员/分类/状态/编号筛选均由后端执行；投影不含价格/原始实验数据/内部报告摘要。

`uv run python scripts/test_backend.py tests/test_m6_2.py -q`：8通过/0失败/0跳过。新增角色撤销即时生效、HR停用且原角色保留、role_ids注入422/角色管理403、跨客户聚合搜索/count、未发布报告隔离、通知offset及已读count、当前最新报告todo和生产库存正确入口等。第一次命令错误地传backend/tests路径（runner已切backend）未收集测试，纠正为tests路径；不计作通过。

全量`uv run python scripts/test_backend.py`：200通过/0失败/0跳过，157.44秒（M5 185 + M6.1 7 + M6.2 8）。此时尚未收集后加的M6.3性能/历史测试，最终全量后另追加。

实际Chromium `m6_2.spec.ts`：4通过/0失败/0跳过，21.4秒（setup+3业务）；工作台待办→真实事项详情→完成→已办，通知未读/已读/offset10，多维授权订单查询/敏感字段白名单、仓库无财务报告、人事新增换部门岗位启停及直接API拒绝。390×844三张截图已查看，无横向溢出。首轮失败为URL同源对象附带kind参数导致严格全串比较不符，改为匹配真实对象ID后通过，没有降低业务状态/权限断言。Vite+TypeScript build、窄范围Biome、后端modules mypy通过。


## M6.3 历史、移动与查询次数

最终历史脚本在开发库完整生成2023/24/25/26四年模拟链：126条实际业务/权限断言通过，0失败；另一次旧完整前缀122条复验通过，早期调试残留不计通过。具体对象/金额/库存数、模拟时间及原值见m6-history.md，最终manifest在.local/history/4354361ba4。根独占执行`test_m6_history.py`两项真实PG通过；历史脚本没有操作river_test。

仅对实际列表N+1改为按已授权根ID批量装配，服务客户/人员/产品/补录和实验申请历史/原始执行/报告/附件数量保留原权限。`test_m6_performance.py`真实PG一项通过，验证limit1对limit10查询次数不随行数增大并保留销售原始资料拒绝。首次缺少lab_manager测试header，第二次报告列表常量59次SELECT仍超本轮门槛，修复GET内重复role/scope读取后通过，没有通过调高阈值证明性能。

对真实开发模拟数据的只读计数（`.local/m6-query-counts.json`）：服务10→10、实验申请16→16、报告8→8、统一业务查询6→6（limit1→10）。这只证明选定路径的N+1修复，不证明真实规模性能。

历史浏览器切片setup+2业务3通过/0失败/0跳过，20.7秒：四年9类来源日期、生产库存回工单、销售390已发布PDF字节一致、未发布报告/API/文件与跨客户拒绝。最终全回归另记。

第一次全46浏览器：37通过/9失败/0跳过，4.3分钟。6项M1客户入口及1项M2物品入口因常用链接与侧栏同名；恢复“进入…”文案。M2旧工作台订单link断言改为新真实UX“最近业务→搜索→business-entry→来源详情”，权限与状态断言保留。M5服务销售可补充是真实权限错误：重复seed_m6时旧seed_m5按tech账号扩大所有关联角色，污染新增共享事项角色。修复为每账号类别精确角色名单；seed_m6只规范自己命名的测试角色；实际手动seed修复本地测试配置，现场API销售仅services.read。新增两次seed、任意共享role及tech同时持有销售role的PG回归并要求真实supplements/add返回403，独立审查复核通过。没有用隐藏按钮代替后端权限修复。


最终后端（权限修复及新增重复初始化回归后）：`uv run python scripts/test_backend.py`，真实river_test，204通过/0失败/0跳过，170.28秒；185原基线+M6.1七项+M6.2九项+历史两项+N+1一项。Starlette/httpx一条弃用警告，无业务失败。重复初始化新增测试首轮因漏填request_id得到422，补齐合法输入再要求真实403，9项定向通过，随后上述全量204通过。

最终迁移：`uv run python scripts/check_migrations.py`退出0，全新随机库到head，M6.1/M5.3/5.2/5.1/M4.3/4.2/4.1/M3.3/3.2/3.1/M2/M1回退再升级及全部alembic check通过；无新upgrade差异，临时库仅按创建的唯一名删除。最终head仍7a2989c3fa3a。没有为只读整合制造额外业务表。

`bun install --frozen-lockfile`实际检查439安装/515包，无变更；Vite+tsc构建通过。业务modules及演示初始化mypy、改动Python Ruff通过；窄Biome首次因根编辑CRLF格式不符，格式化后通过。不以全仓自动修复扩散修改。


最终核心Chromium：46通过/0失败/0跳过，4.4分钟。命令：frontend目录，`$env:PLAYWRIGHT_BASE_URL="http://localhost:8000"; bun x playwright test tests/login.spec.ts tests/m1.spec.ts tests/m2.spec.ts tests/m3_1.spec.ts tests/m3_2.spec.ts tests/m3_3.spec.ts tests/m4_1.spec.ts tests/m4_2.spec.ts tests/m4_3.spec.ts tests/m5_1.spec.ts tests/m5_2.spec.ts tests/m5_3.spec.ts tests/m5_360.spec.ts tests/m6_1.spec.ts tests/m6_2.spec.ts tests/m6_history.spec.ts --project=chromium --workers=1 --reporter=line`（含setup）。完整本地日志.local/m6-browser-final.log。已验证PC与390×844手机视口，特别重新验证销售服务补充及上传均隐藏且直接API403。实体手机/Firefox/WebKit/生产负载未执行；其余模板注册/密码恢复/用户设置等非本轮选定端到端未以46项冒充全浏览器套件，后端原185核心全回归已执行。

历史浏览器可复现性收口：HISTORY_MANIFEST优先，否则自动选择本地最近四年完整passed清单；缺数据明确要求手动seed，不自动造业务/不skip。仅测试发现逻辑修改后，定向setup+2业务3通过/0失败/0跳过，20.3秒（.local/m6-history-browser-final.log），不重复加进46项unique统计。


## M6.4 最终备份恢复与部署准备

`uv run python scripts/backup_restore.py exercise --confirm-local`退出0：50表6246行134附件从一致快照恢复新独立库river_restore_16982a5752f34651，全部表完整行摘要一致；2188条实际数据/权限断言通过、0失败，库存difference0、1868来源、15角色实际登录/工作台、5类附件内容与正反访问通过。当前M6最终备份为.local/backups/20261210T191730Z_312a6f3b49，验证脚本SHA记录在manifest，独立Agent已只读核对证据。不是2188个pytest，详见m6-recovery.md。

Docker/Compose命令及所查常见路径不存在；未安装/改宿主机，未执行容器/云/HTTPS/实体。compose.deploy补私有附件卷与Adminer维护隔离；Dockerfile锁定bun install；.dockerignore排除.env/.local/认证状态。现有PyYAML safe_load实际解析两份Compose成功，私密路径排除文本核对通过；这不是docker compose config/build/up运行证明。具体用户手动解除步骤m6-docker-blocker.md，国内云执行说明m6-cloud-deployment.md。客户试用和业务确认材料已提供，未代客户确认D规则。

## 最终数量与未执行

|项目|通过|失败|跳过/未执行|
|---|---:|---:|---|
|真实PostgreSQL后端pytest（全量）|204|0|0跳过|
|Chromium核心PC/390手机（含setup）|46|0|0跳过|
|历史发现逻辑改动后定向复验|3|0|0；与上述unique重叠，不加总|
|跨年度实际业务演练断言|126|0|不是pytest数量|
|最终恢复数据/权限断言|2188|0|验证器内0；不是pytest数量|
|新库/逐阶段迁移及模型check、构建/类型、mypy/Ruff/窄Biome|实际通过|0|不伪造统一用例数|
|Docker/Compose运行、云/HTTPS/云存储、实体手机、Firefox/WebKit、生产规模/长期运行、客户正式验收|未执行|—|环境或授权/真实规模未具备；已知门槛见m6-known-issues.md|

`.local/`为本机原始日志、截图、清单、备份及恢复库线索，全部忽略不提交。提交的是可重跑脚本、测试和脱敏证据说明；生产数据及正式发布不在授权范围。M6本地可执行交付收口后冻结非必要新功能，下一阶段M7。
