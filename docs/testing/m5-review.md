# M5 独立只读审查

2026-12-10，独立Agent直接查看源码/模型/权限/迁移与测试；主执行者运行PG和浏览器。非第三方审计。

## M5.1

复用审查：M4暂无阻塞；服务/报告不得伪造订单，任务最小扩展；M5技术团队范围不影响订单财务；任务只授业务白名单；报告/原始资料/草稿的列表数量/附件/审计/通知须状态过滤；source客户一致、原子outbox、锁顺序。

服务代码审查未见P1；发现草稿产品替换前后关联未落审计，已将产品快照加入service.save，PG断言通过。建议补仅read+audit角色草稿防泄漏、CustomerGrant.read只读文件及动作拒绝，已增真实PG第6项通过。主执行者复核其余customer→service→event锁、当前权限通知和M4支路隔离；后续M5.2/3继续审查，不能提前称整个M5完成。


## M5.2

独立Agent只读发现分派要求同一角色含read+work与全项目多角色合并不一致；改分别验证两个权限，增分离角色员工合法分派处理且无客户权限的PG回归。发现隔离测试财务URL不存在，改真实/finance/business/并实际验证403。重分派当前范围、原任务接口排除feedback、新任务order=NULL隔离销售取消、草稿审计、同事务history/task/outbox未发现严重阻塞。主执行者6项PG复验通过；审查不替代执行证据。


## M5.3及综合收口

独立Agent提出并直接复验三项修复：

1. P1：lab.read/all客户侧角色+lab.work/own使internal_filter全量，改为read对象范围AND实际staff职责范围。PG新增两个不同受派对象，只有本任务可读raw/draft，另源列表count/详情/附件/全局审计均隐藏。
2. P1：feedback/lab仅判断status!=draft，未提交即取消后正文及反馈附件被只读销售访问。改为submitted_at非空或当前update范围；PG覆盖取消草稿列表/count/详情/下载拒绝、已提交取消的实验历史可查。
3. 流程缺陷：confirmed报告不可编辑又不能新版本，改为基于最新confirmed或published+原因派生；旧确认版有新版时不能发生发布转换，原动作幂等返回仍保留。PG和浏览器覆盖未错误发布而直接更正。

上述修复独立只读复验到位，原复现场景已由主执行者真实PG验证。M5保持统一Customer/CatalogItem、FulfillmentTask、Inbox/outbox/worker/files/audit，无已知严重权限或一致性阻塞，不是第三方审计。已完成动作重放可200原结果，不能把旧版本所有请求说成都拒绝。

综合范围审查：未扩成CRM/QMS/LIMS或通用流程。保留N+1/全量读取和历史姓名非快照的性能/显示债务，M7再按实际负载和保留需求验证；Docker/云/实体手机/备份恢复未执行，正式权限和实验报告制度待客户确认。最终执行证据见m5-results，独立审查不替代真实运行。
