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
