# M5 分切片真实验证记录

最终结论：三个切片本地模拟验证通过；185项PG、39项Chromium（含setup）全部通过，均0失败/0跳过。前期失败与修复下方保留。不是客户正式验收。

基线42d59c8 / milestone/m4-local，分支codex/m5-service-laboratory，2026-12-10。本地Windows/PostgreSQL18.6:55439，开发与测试库隔离；仅测试数据，非客户正式验收。

## M5.1 技术服务

迁移3b9752de6764。ServiceRecord、Product快照、append-only Supplement；可选订单，执行人/发生时责任/当前责任分别保存返回。提交状态、审计、同源ShippingEvent一个事务；Inbox后台去重并按当前权限读取。草稿只对编辑者可见，提交后原文不可改、补充有原因；只读销售审计不包含历史草稿。共用附件新增SHA-256和大小验证，丢失404、损坏409。

命令uv run python scripts/test_backend.py：167通过、0失败、0跳过，129.52秒，覆盖原162项。独立审查后追加一个有价值的只读grant/草稿全局审计用例，切片重新6通过、0失败、6.37秒；其初稿附件URL拼错造成404，修正真实路径后通过，不降低断言。已有用例补产品变更快照审计。命令均使用river_test真实PG。覆盖并发重复提交、worker去重、事件INSERT触发器失败整笔回滚、当前负责人变更撤权、员工停用、未授权详情/搜索/文件、只读客户grant、原文与追加历史。Starlette弃用警告1项保留。

Chromium m5_1.spec.ts+setup：3通过、0失败、0跳过，31.9秒。真实tech_a手机390独立服务、产品、PNG上传/下载字节一致、草稿编辑、提交、原因补充及新图片；sales_a客户360同源查看及真实worker通知；sales_b详情/API/附件拒绝和搜索0。第二PC远程草稿取消及原因审计。4张手机截图已实际检查，保存在.local，不入Git。

前端Vite+tsc、模块严格mypy、Ruff/Biome、git diff --check通过。uv run python scripts/check_migrations.py新随机PG库、M5.1及M1—M4各节点回退升级和alembic check通过；check_m4_data_upgrade.py从M4.2真实库存来源升级head，尾差1.01和反冲重发/重放继续正确。旧模型fixture改为反射历史字段，未伪造业务余额。

M5.2/3仍未交付；最终全部浏览器回归和M5带数据升级在后续补齐。Docker、云、实体手机、Firefox/WebKit、生产负载/长期运行SLA、备份恢复未执行。


## M5.2 产品问题及客户需求反馈

迁移2d9db4efa7ef；真实反馈/History、持久化接收部门路由；原FulfillmentTask增source/customer/assignee、独立任务order=NULL、source唯一/CHECK，旧接口显式排除新kind。业务状态、任务、history、审计/outbox一事务；不启用12小时或质量责任认定。

全量命令test_backend.py：173通过/0失败/0跳过，126.24秒，原M0—M4与M5.1全部无回归。审查后新增多角色合并分派回归，M5.2切片最终6通过/0失败/0跳过，7.69秒（全项目174项unique）；现有测试更正财务URL，访问真实finance/business/证明403。覆盖同服务两反馈/独立来源、草稿修改/提交/接收/处理退回关闭、重复/并发一任务、重分派旧员工/文件/搜索撤权、停用即时拒绝、源一致、任务INSERT失败整笔回滚、通知INSERT失败状态/去重/重试。最初5项一次通过，新增审查回归后6项通过。

m5_2.spec.ts+setup最终2通过、0失败/跳过，14.7秒（此前首轮2通过15.1秒）；tech_a手机从服务两反馈及PNG、office接收分派、warehouse390开始/进展/结果、office原因退回、再次处理/关闭；真实客户与财务summary直接访问拒绝、未分派反馈拒绝。来源相同两反馈任务不同，重放任务不变；服务关联可查。3张手机截图实际检查保存在.local；构建/tsc/Biome、Ruff/严格mypy通过；check_migrations新库及M5.2到各历史节点回退再升级/check通过。最终API重启复验结果见后续追加。

最后修复后API重启，根执行者复跑m5_2.spec+setup：2通过/0失败/0跳过，14.6秒。


## M5.3 实验及报告

迁移96c024ca6201。独立LabRequest、append-only LabExecution、LabHistory、LabReport顺序版本/revision；复用原FulfillmentTask/Inbox/ShippingEvent/worker/files/audit。实验完成仅awaiting_report，报告有真实文件才能确认，最新confirmed才能新发布；状态/任务/历史/审计/outbox原子，历史版本不能覆盖。客户360同源查询原订单生产、发货/物流、财务及M5；客户筛选复用旧域后端权限。

真实PG：首批7通过14.30秒；独立审查后9通过17.44秒；补取消草稿隐私、确认未发布更正、通知失败后最终M5.3共11通过21.91秒。随后根命令uv run python scripts/test_backend.py全量185通过/0失败/0跳过，147.38秒（原162+M5新增6+6+11）。同时更新既有财务集成用例验证客户360 customer_id筛选/跨销售count0，未新增无意义凑数测试。保留1项Starlette TestClient/httpx弃用警告。

关键场景：独立/多source申请、来源客户产品一致、资料不足退回编辑重提交同任务、接收分派幂等、实验失败追加重试、原始记录不可直接修改、完成不等于报告；无文件拒确认、draft/confirmed报告list/count/详情/申请数组/audit/files对销售隐藏；read/all与work/own不能扩大内部范围；受派不授完整客户/财务；报告确认、发布、重复/并发一event、触发器插入失败完整回滚、Inbox失败但发布业务保持并可重试；v1/v2历史和私有下载、confirmed未发布更正、旧确认版已有新版拒绝新发布；当前客户/实验分派变化撤权、员工停用、只读grant、匿名和猜ID拒绝、损坏/丢失文件409/404。独立审查发现已全部修复并直接只读复核，无已知严重代码阻塞。

uv run python scripts/check_migrations.py：全新随机PG库、M5.3/2/1及M4/M3/M2/M1节点逐次回退再升级、alembic check全通过。check_m4_data_upgrade.py在head继续通过真实旧发货/尾差1.01/反冲重发/库存对账。新增check_m5_data_upgrade.py真实先升级M5.1并经服务函数生成独立服务、产品快照/补充、私有文件和SHA-256、已读Inbox；M5.2经真实反馈服务生成原共享任务/分派/处理历史；升级M5.3后原文/文件字节/已读通知/任务/结果保留，继续退回/处理/关闭，并把升级前pending事件正确送达去重。保留M5.1/2数据的M5.3空实验回退再升级成功；创建真实实验后有损回退明确拒绝。仅删除该唯一临时库和该库关联UUID附件。扩展脚本初稿漏ShippingEvent导入曾失败，补导入后上述最终运行全部PASS，不冒充首次通过。

前端构建/tsc和模块严格mypy、Ruff通过；最终浏览器和格式复验在收尾追加。M5.3首轮浏览器setup通过/2业务失败：报告标题定位重复与退回保存等待，修正level/真实响应同步后3通过51.1秒；稳定性复跑进一步发现invalidate完成后旧setReason清空新输入的真实时序bug，正在修复后再验，不把首次通过当作最终稳定结果。


M5.3界面最终切片复跑：3通过/0失败/0跳过，37.0秒（setup+2有价值业务）。迟到invalidate导致清原因、旧缓存version窗口已修复：服务/反馈/实验保存或动作先写入真实API返回对象缓存，导航/清输入先完成，后台刷新不再修改新交互状态。确定性浏览器测试仅延迟真实audit响应，未改响应payload、鉴权或PG；在业务状态已切换但刷新未结束时输入原因，释放响应后输入保留。截图2张已检查无横溢出。不是依靠延长等待掩盖缺陷，原错误上下文留.local。最终构建Vite+tsc通过，根正在跑全套并加入客户360跨域/三来源实验入口验证。


最终全套浏览器前两轮分别38通过/1失败（3.6分钟）、37通过/2失败（3.5分钟）。首个失败是M1断言客户360仍有5个“尚未开放”，本阶段已替换为真实模块；改成同时检查5个真实业务标题、无占位和财务权限提示，保留客户编辑/停用及跨销售断言，单项+setup 2通过3.0秒。断言首稿漏了“客户”标题前缀，已按实际标题纠正。

另两条失败是重复本地测试数据累积后，M1切换账号/新360用例假定演示客户必在第一页；默认分页正确但原DEMO已被新数据挤出首屏。改用真实授权搜索指定DEMO范围定位，不删除开发业务数据、不放宽越权断言；M1全套+360共13通过20.9秒。错误上下文保存.local。第三轮完整39项重验中，最终结果另追加。

只读当前库校验采用REPEATABLE READ，反馈/实验状态与原task的source/assignee/status一致、已发布报告的确认发布元数据/真实文件checksum完整、库存余额与净流水对账差异0；实际健康与页面HTML请求成功，匿名download401、猜存储路径没有返回报告字节。首稿用默认Accept对SPA页面测200曾失败，补实际浏览器text/html后通过；未以该检查代替浏览器操作。


## 最终综合收尾

最终完整命令：frontend目录PLAYWRIGHT_BASE_URL=http://localhost:8000，bun x playwright test tests/login.spec.ts tests/m1.spec.ts tests/m2.spec.ts tests/m3_1.spec.ts tests/m3_2.spec.ts tests/m3_3.spec.ts tests/m4_1.spec.ts tests/m4_2.spec.ts tests/m4_3.spec.ts tests/m5_1.spec.ts tests/m5_2.spec.ts tests/m5_3.spec.ts tests/m5_360.spec.ts --project=chromium --workers=1 --reporter=line。39通过、0失败、0跳过（3.3分钟，含setup）；原M0—M4选定33项及M5新增6个业务测试通过。后端185通过、0失败、0跳过147.38秒，XML真实tests=185/errors=0/failures=0/skipped=0。没有以历史单次通过替代最后结果。

新360浏览器验证：tech从真实客户/服务/反馈三个入口创建同源实验，service/feedback预选和保存正确；admin查看真实发货与财务查询，tech显示财务无权；原客户基本档案/编辑/停用/部门/角色/账号/改派场景仍通过。PC与390手机截图实际检查，客户360及PDF/任务/历史无横溢出，保存在.local不提交。浏览器测试通过不等于实体手机或客户验收。

最终前端Vite/TypeScript构建通过，严格mypy/Ruff、18个相关页面/路由/spec的Biome和diff-check通过。当前开发库只读一致性实查：15条反馈、33条实验、31个关联共享任务、17个已发布报告版本（本地累计测试数据）；所有源/任务状态/责任人/文件完整，库存对账差异0。健康API、实际HTML入口、匿名下载拒绝和猜存储路径无私有字节均通过。这些数量不是客户经营统计。

M5.1提交7409e9c / milestone/m5-1-local；M5.2 a0dbc6d / milestone/m5-2-local；M5.3最终由milestone/m5-3-local及milestone/m5-local定位。三个切片都有迁移/代码/页面/测试/审查/业务证据；Git不含.env/.local/密码/认证状态/上传文件，父仓库索引不修改，不推送远程。

未执行：Docker/Compose、云部署/云存储、实体手机、生产负载/长期SLA、备份恢复、Firefox/WebKit和所有上游模板E2E。正式服务审批/历史交接、反馈责任与时限、实验参数/样品/标准、报告确认发布与作废制度待客户确认。N+1/全量读取与当前姓名显示技术债保留到M7实际负载/保留策略验证。无已知严重权限/一致性缺陷，不能据此保证无缺陷或生产就绪。
