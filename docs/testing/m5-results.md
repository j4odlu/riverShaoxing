# M5 分切片真实验证记录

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
