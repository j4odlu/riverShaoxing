# M6 独立只读审查

2026-12-11。独立Agent直接检查代码、模型、迁移与测试；测试执行另由根/浏览器执行者完成，不是第三方审计。

## M6.1

源事项→共享task→outbox锁序与worker兼容；read/动作交叉、个人/接收部门/显式all、取消未提交草稿隔离、文件与全局审计、当前通知鉴权均已检查。matter强制order/customer为空，不授客户/财务；同事务保存源/任务/历史/审计/事件，没有另造任务引擎。未见严重权限或一致性阻塞。

发现date_to=9999-12-31在加一天时500溢出；改为最大日期不加一天，补真实PG API边界回归，不为此重构业务。后续聚合查询沿同一边界处理。其他切片和最终备份演练仍待对应审查/执行证据。


## M6.2

独立Agent只读检查workbench源scope、授权后search/count/date与notice当前源鉴权；请求cache在Session.info上下文finally清除，不跨请求、不用于mutation权限。HR输入/输出均不含user_id/role_ids，保存保留原账号/角色并锁Employee。未发现P1。

两处待办准确性P2已修复并用真实PG复验：报告todo限定当前最新version，旧confirmed报告不再列待发布；生产库存todo交叉production.read/work_filter和可处理工单状态，按work_order_id直达production，不能处理的角色不再列待办。M6.2共8项PG通过。该审查是项目独立审查轮次，不是第三方审计。


## M6.3 与部署/恢复独立复核

第二位独立Agent审查服务/实验批量序列化：根对象仍先经原scope，原始执行只按internal_ids取，报告按report_filter取，文件count只计已授权报告；没有发现新原始资料泄露。历史作者另只读复核同样边界。

备份脚本同一个REPEATABLE READ快照覆盖表摘要/附件元数据/pg_dump；新随机恢复库不接受覆盖目标；独立附件目录、恢复后全表完整行摘要、角色实际登录及文件字节/正反访问/库存财务任务语义检查，未发现覆盖开发库路径。

部署准备两项P2已修复：Adminer labels混用映射/列表改为全列表并用现有PyYAML解析；.dockerignore增加.env/.local/与Playwright认证状态排除，防止秘密进入构建上下文/缓存。只做语法和路径核对，未运行Docker。

浏览器发现重复初始化共享演示角色扩权，根修复为seed_m5每key精确角色名、seed_m6只规范本身命名测试角色；独立Agent复读确认普通shared及已知销售role均不能被tech身份扩大服务权限。PG新增真实补充API403断言。当前审查范围无未解决P1/P2；本地模拟和独立项目审查不是第三方安全审计或生产验收。
