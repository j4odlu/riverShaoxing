# M7 生产与财务局部批量查询

2026-12-11。实现Agent未连接或写入perf/dev/test数据库，未运行清库测试；根显式复制、独立复读和执行真实PG/同负载性能测量。实现者自查不称独立审查。

## 优化前

性能执行Agent向根提供容量库smoke：生产20条308 SELECT、财务20条89 SELECT。这里是执行者提供的实际结果转录，完整375请求/25用户baseline、硬件及响应时间见根性能报告，不冒称实现Agent测量。

production.works每行work_view重复manage范围/owner/部门/源行/源单/记录查询，每记录查员工、每库存单查明细。options每候选sum已分配量。finance.business每行查Shipment/Order/确认收款/分配；expenses每行人名部门和付款；payments每行查冲销；summary加载全量授权对象后逐个取付款。

## 修改边界

生产仍先原work_filter/count/分页，再按根IDs批取资料：可管理工单允许其全部单据，其他角色仅warehouse_filter仓库内单据，保持原规则。StockLine/生产记录/人名/部门/来源固定批次；WorkView不返回价格。options分配量按候选行一次group sum。未改inventory/router，无新权威来源或业务写入口。

财务分页仍先原business/expense/payment过滤，再批取原关联；确认收付SUM按reversal_of正负号，与旧confirmed_paid语义相同，未确认不计。普通费用只读仍paid/outstanding，不授付款明细。summary在原授权子查询内SQL SUM，不加载所有行、不逐个付款。仅GET请求read_context，不改业务锁/状态/金额精度或mutation授权。

## 实际验证状态

两个router严格mypy及Ruff、diff检查通过。新增test_m7_batch_queries.py两项待根执行的真实PG：5工单及库存单据分页1→10查询次数稳定、无价格/销售403；5批发货/业务/收款+5独立费用/付款+一次冲销，分页查询不逐行增加，汇总应确认2000、收款400、未收1600、费用50、已付25，仓库财务API403。

实现Agent没有运行数据库测试，不能先写PG通过或性能目标达成。根用相同容量负载测优化后SQL/P50/P95/P99/错误率与对账，再追加证据。原权限/异常/并发/事务及浏览器回归也由根收口。


## 根执行者独立复读与真实复验

根直接检查生产/财务优化实现后复制到主分支；没有把实现Agent的自查当独立审查。真实PG `test_m7_batch_queries.py` 三项全过，新增订单/发货批次测试仍验证每页授权范围及无价格白名单。最终全量218项通过，原事务、冲销、多角色及字段权限无新增回归；46项原核心Chromium和三引擎六项同源A/B完整流程全过。

同库同25个持续actor的375场景前后对比：生产308→13 SQL、财务89→10、订单49→8、发货任务95→10；响应和资源完整数据见[m7-performance.md](m7-performance.md)。发货任务先数据库count/page再批装，避免把三万来源全部载入内存。客户360八真实API串行bundle仍有99次SQL，此轮已达临时3秒目标，保留后续真实试用观测，不为清零查询数重构业务。
