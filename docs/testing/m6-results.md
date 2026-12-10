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

固定SQL读投影复用17类来源的现行scope，SQL侧授权后过滤/计数/分页，无业务副本表。工作台todo/done/overdue/unread/recent与原单入口、通知中心未读筛选及分页；基本人事复用Employee，仅基本字段和启停，不允许账号角色配置。来源日期、客户/产品/人员/分类/状态/编号筛选均由后端执行；投影不含价格/原始实验数据/内部报告摘要。

`uv run python scripts/test_backend.py tests/test_m6_2.py -q`：8通过/0失败/0跳过。新增角色撤销即时生效、HR停用且原角色保留、role_ids注入422/角色管理403、跨客户聚合搜索/count、未发布报告隔离、通知offset及已读count、当前最新报告todo和生产库存正确入口等。第一次命令错误地传backend/tests路径（runner已切backend）未收集测试，纠正为tests路径；不计作通过。

全量`uv run python scripts/test_backend.py`：200通过/0失败/0跳过，157.44秒（M5 185 + M6.1 7 + M6.2 8）。此时尚未收集后加的M6.3性能/历史测试，最终全量后另追加。

实际Chromium `m6_2.spec.ts`：4通过/0失败/0跳过，21.4秒（setup+3业务）；工作台待办→真实事项详情→完成→已办，通知未读/已读/offset10，多维授权订单查询/敏感字段白名单、仓库无财务报告、人事新增换部门岗位启停及直接API拒绝。390×844三张截图已查看，无横向溢出。首轮失败为URL同源对象附带kind参数导致严格全串比较不符，改为匹配真实对象ID后通过，没有降低业务状态/权限断言。Vite+TypeScript build、窄范围Biome、后端modules mypy通过。
