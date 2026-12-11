# M7.4 实际容量、性能与稳定性验证

2026-12-11。容量执行者仅操作自己新建 `river_perf_245308503d884d49` 与8001端口，没有写river_dev/river_test/既有恢复库、没有改变共享PG服务或主业务代码。本报告记录前测、最小优化后的同场景复测、并发写、真实重启/空闲连接故障及5分钟稳定性；没有以HTTP200替代目标判定。

## 容量与方法

从M6有效custom dump恢复到唯一新库，保留原有少量完整业务；新增数据全标M7_PERF，用PG jsonb_populate_record/generate_series形成合法FK/Numeric/唯一约束的容量快照。它不是数万次真实业务流程证明；A/B真实界面由M7场景执行者另行验证。

|权威对象|实际总量|新增容量/说明|
|---|---:|---|
|customer|5057|含M6原有数据；新数据标M7_PERF|
|catalogitem|5027|含M6原有数据；新数据标M7_PERF|
|salesorder|30102|含M6原有数据；新数据标M7_PERF|
|salesorderline|150118|含M6原有数据；新数据标M7_PERF|
|stockdocument|3192|含M6原有数据；新数据标M7_PERF|
|stockline|300206|含M6原有数据；新数据标M7_PERF|
|stockledger|300214|含M6原有数据；新数据标M7_PERF|
|stockbalance|5009|含M6原有数据；新数据标M7_PERF|
|servicerecord|15034|含M6原有数据；新数据标M7_PERF|
|labrequest|15056|含M6原有数据；新数据标M7_PERF|
|labexecution|15038|含M6原有数据；新数据标M7_PERF|
|labreport|15044|含M6原有数据；新数据标M7_PERF|
|fulfillmenttask|75256|含M6原有数据；新数据标M7_PERF|
|inboxnotice|51104|含M6原有数据；新数据标M7_PERF|
|user|79|含M6原有数据；新数据标M7_PERF|
|employee|85|含M6原有数据；新数据标M7_PERF|
|workorder|10035|另新增10000草稿工单，无虚构生产完成量|

5000新物品各通过60条数量1的合成入库流水得到余额60；3000确认入库单每单100条明细，共300000新流水，库存余额和流水数学相等。30000已确认订单各5明细，数量1、单价100、总额500；各有生产/仓库任务，共60000。15000新服务已提交，15000实验为执行完成状态且各有成功执行容量记录、草稿报告和awaiting_report任务；没有伪造已发布报告或文件。50000新通知指向真实源ID。50个新账号随机当次密码仅存在ignored本地文件，未硬编码生产通用密码。

为检索宽范围数据而使用新建M7_PERF_READ_ALL只读all测试角色：25个不同非超级用户并发，不改原角色或用户绑定。这是临时工程容量配置，不能当正式客户权限矩阵；原岗位/多角色/撤权验收另测。初测阶段财务/发货仅原有57业务来源/65发货单，不能由那轮结果推断三万笔已发货财务；随后已执行下方“履约/财务容量补验”关闭该缺口。

## 环境与仪器

Windows 11 10.0.26300，Intel Core i7-14700K，20物理/28逻辑CPU，RAM 34104643584字节（约31.76GiB）；PostgreSQL18.6独立回环55439，FastAPI/uvicorn单进程，Windows本机开发条件。PG与其他本地测试共享主机，不能推导正式云规格/SLA。psutil 7.2.2经uv临时工具环境使用，不改应用锁；实际包版本和源码摘要留本地运行清单。

仪器仅用于隔离8001/8002：HTTP响应附X-Perf-SQL-Count与隔离库身份；源码外middleware以contextvars计本请求SQL，慢请求保存SQL文本、不保存参数/密码/JWT。API附件根指向该artifact独立副本（最终serve动作），不借负载写开发附件。CPU为host百分比，API CPU为psutil跨核计法可超过100%；记录RSS、host剩余内存及本perf库连接数。

正式前测用25独立actor，每actor持久HTTP client、一个不同账号，轮转15端点，375个采样请求，每端点25样本。端点计时仅HTTP请求/实际源API bundle，剔除工具新建client的CPU开销。登录另测25次（guard未禁用）。没有为达标加入虚假think time或缩数据。客户360为根详情加订单/发货/财务/服务/反馈/实验/报告八个真实API的串行bundle上界，不等于浏览器并行渲染耗时。经营概览只测授权业务投影，不伪造未开发的经营利润驾驶舱。

首次工具草稿曾用flat任务队列及每请求重建client，不能证明25个同时活跃身份；该结果保留draft-flat-load.json及baseline-smoke.json，**不用于正式前后对比**。修正后重测的baseline-actors.json为正式前测。

## 正式前测结果（未优化）

|端点|样本|P50 ms|P95 ms|P99 ms|非200|SQL数|临时P95目标 ms|达标|
|---|---:|---:|---:|---:|---:|---|---:|---|
|workbench|25|1483.6|5032.8|6020.5|0|7|3000|否|
|customers|25|287.0|4457.5|4877.0|0|9|1000|否|
|customer_detail|25|355.7|3015.8|4546.6|0|8|1000|否|
|orders|25|1295.7|4105.9|5288.8|0|49|1000|否|
|order_detail|25|405.2|2715.6|3083.2|0|15|1000|否|
|balances|25|356.8|1942.4|2621.7|0|9|1000|否|
|ledger|25|495.6|2617.4|4054.8|0|9|1000|否|
|production|25|3390.7|6054.4|11699.9|0|308|1000|否|
|dispatch|25|9713.9|17850.4|17943.0|0|95|1000|否|
|finance|25|2403.1|5870.4|6355.1|0|89|1000|否|
|services|25|798.0|4899.1|5090.1|0|10|1000|否|
|reports|25|461.4|3883.0|4399.5|0|8|1000|否|
|history|25|907.1|4103.6|5313.7|0|6|3000|否|
|overview|25|631.8|1906.5|3966.5|0|6|3000|是|
|customer360|25|5048.5|20344.4|20455.0|0|120|3000|否|

正式前测持续39.75秒，375请求错误0；登录P50/P95/P99=56.7/75.1/89.0ms。hostCPU峰34.0%、API RSS峰939319296字节、API CPU峰170.9%、perf连接峰23、host可用内存最低4363223040字节。多数目标未达，不能把HTTP200写成性能通过。

普通1秒/复杂3秒均是用户允许的临时工程目标，不是生产承诺，不因本机未达而擅自放宽。

## 定位及一致性

production列表20行308 SQL、finance89、orders49、dispatch95，是实际序列化/权限查询N+1。dispatch源码先.all()读取全部任务再Python切片；真实EXPLAIN ANALYZE/BUFFERS返回30093行，PG执行56.91ms/Gather Merge，对比前测用户P95 17850ms，主要代价在全量ORM装配、逐行查询和请求争用。订单页面主SQL仅3.94ms/20行，不能仅建索引掩盖N+1。已将SQL/EXPLAIN证据发给主执行者进行最小修复，执行者不越权改核心。

容量生成前恢复了原有有效基线，生成后最初4类对账为0；扩大到7类后仍全0：库存余额/方向流水、订单金额/明细、流水来源和算术、财务分配/来源、发货不超订单、业务收款余额、费用付款余额。原始reconcile-before/after/manual/enriched结果均保留，最终写/稳定性后须再测。

## 可复现命令与边界

Windows本机在脚本所在checkout执行，应用使用主项目最新代码，工具仅允许显式development、指定回环源配置及本脚本产生的river_perf身份：

```powershell
uv run --project E:/River/projects/riverShaoxing python scripts/m7_capacity.py seed --confirm-local
# 用输出目录替换下列 $perfArtifact；不使用现有dev/test/restore库
$perfArtifact = "E:/River/projects/riverShaoxing/.local/performance/<本次river_perf目录>"
uv run --project E:/River/projects/riverShaoxing python scripts/m7_capacity.py enrich --confirm-local --artifact $perfArtifact
uv run --project E:/River/projects/riverShaoxing python scripts/m7_capacity.py migrate --confirm-local --artifact $perfArtifact
uv run --project E:/River/projects/riverShaoxing python scripts/m7_capacity.py serve --confirm-local --artifact $perfArtifact --port 8001
# 另一个终端，25不同actor并发；密码和认证状态不输出、不入Git
uv run --project E:/River/projects/riverShaoxing --with psutil==7.2.2 python scripts/m7_capacity.py load --confirm-local --artifact $perfArtifact --port 8001 --rounds 25
uv run --project E:/River/projects/riverShaoxing python scripts/m7_capacity.py reconcile --confirm-local --artifact $perfArtifact
```

原始目录`.local/performance/river_perf_245308503d884d49`含identity、随机账号（受控）、seed数量、SQL/EXPLAIN、原始采样/资源及对账。只提交脚本与脱敏结论，不提交账号、dump、附件或原始业务快照。初次role.description字段错误导致populate事务回滚，修正后仅续用自己新库，未清理旧数据。enrich仅本次M7_PERF前缀校准单位/模拟时钟并加草稿工单，没有覆盖原有业务。

以下继续记录实际完成的后测与稳定性；Docker/云/实体设备不由本报告假定通过。


## 优化后同场景实测

主执行者最小修改四个真实热点，执行者只重启自己的8001加载主代码：订单批明细/task及GET上下文，生产批源/人/记录/库存文档，财务批金额/收付，发货任务先SQL count/page及批deadline/发货量。未修改容量、角色、25actor协议或临时目标。根全量后端重负载在该窗口暂缓；8000另有正常浏览器B场景，同机背景负载如实保留，不能视为独占云服务器。

|端点|前P95 ms|后P50 ms|后P95 ms|后P99 ms|前→后SQL|后错误/样本|后达标|
|---|---:|---:|---:|---:|---|---|---|
|workbench|5032.8|658.3|747.9|779.2|7→7|0/25|是|
|customers|4457.5|243.9|526.0|698.7|9→9|0/25|是|
|customer_detail|3015.8|249.6|656.5|702.1|8→8|0/25|是|
|orders|4105.9|292.6|489.8|553.6|49→8|0/25|是|
|order_detail|2715.6|250.1|442.1|631.6|15→7|0/25|是|
|balances|1942.4|276.5|566.4|635.8|9→9|0/25|是|
|ledger|2617.4|408.4|718.7|843.0|9→9|0/25|是|
|production|6054.4|300.2|561.3|563.8|308→13|0/25|是|
|dispatch|17850.4|373.2|618.3|749.9|95→10|0/25|是|
|finance|5870.4|286.3|525.6|741.1|89→10|0/25|是|
|services|4899.1|290.1|333.1|434.8|10→10|0/25|是|
|reports|3883.0|326.2|497.6|561.6|8→8|0/25|是|
|history|4103.6|511.5|717.0|717.7|6→6|0/25|是|
|overview|1906.5|520.2|728.3|761.8|6→6|0/25|是|
|customer360|20344.4|2268.5|2605.4|2801.5|120→99|0/25|是|

后测8.01秒、375请求全部200，15条路径临时P95目标全部满足（不是正式性能承诺）。raw after-actors.json；7类全量对账保持0。前后数据相同，随后并发写引入的新M7_STAB数据不混入这轮前后比较。

后测资源：hostCPU峰53.7%，API RSS峰222687232字节，API CPU峰114.6%，数据库连接峰18。


## 并发业务写与实际重启

仅新建M7_STAB专用角色、25新账号及新客户/成品/仓库，保留已有perf/基线角色绑定。每次模拟独立前缀，不删除失败试稿数据。正式成功轮为M7_STAB_6D94195E：

- 25个不同用户同时建立25张1件/100.00订单，全部成功；各新单并发确认，全部成功。
- 该新仓库实际入库10件，首单明确备货就绪；同一订单25个独立草稿同时确认，恰1成功、24个预期409；胜出单25次并发重放全200，库存不再扣减。
- 其余24张不同订单各发1件，共享剩余9库存：恰9成功、15个预期409，无负库存/超发。已发单用当前版本取消被409拒绝。
- 最终专用库存0，10个唯一业务财务来源合计1000.00，不把pending来源称正式收入。7项全量对账继续0。
- 10条pending发货事件在停止/重启**自己8001应用**并启用真实worker后全部processed；实际多收件人产生20个distinct dedupe_key通知。再次重启后仍20/20不增加，10事件仍processed，既有确认发货详情200/confirmed，业务继续。

预期409是被正确拒绝的业务异常，单列于并发断言，不混入普通读负载错误率。第一次并发轮M7_STAB_3509e912的数量/幂等断言全过，但统计脚本以小写随机前缀查服务规范化的大写发货编号，错误计财务0；已修正统一大写，重跑另一整套独立新对象通过。第一轮真实模拟数据和失败统计保留，不删除掩盖。首次重启工具也错误预设每源仅1收件人，发现实际20个通知后改为验证具体recipient/dedupe去重及再次重启不变；没有减少业务权限或伪造收件人数量。

## 5分钟稳定负载（真实执行）

25不同actor、持久连接、启用真实worker，每人最多约1动作/秒，轮转15条真实路径，实际300.31秒、7500请求（每端点500样本），非200为0；不是24小时soak或极限吞吐测试。请求周期内有同机文档/扫描和8000浏览器背景活动，不是独占服务器。

|端点|P50 ms|P95 ms|P99 ms|错误/样本|
|---|---:|---:|---:|---|
|workbench|475.8|695.8|780.2|0/500|
|customers|246.0|424.4|564.8|0/500|
|customer_detail|231.3|405.0|533.3|0/500|
|orders|268.5|471.8|638.8|0/500|
|order_detail|240.4|412.5|547.5|0/500|
|balances|253.7|483.8|608.1|0/500|
|ledger|364.8|557.0|682.9|0/500|
|production|295.3|468.8|634.4|0/500|
|dispatch|314.0|515.0|620.2|0/500|
|finance|277.5|485.5|619.9|0/500|
|services|281.7|499.1|638.5|0/500|
|reports|296.6|491.6|614.9|0/500|
|history|426.7|637.6|778.3|0/500|
|overview|443.6|643.8|742.3|0/500|
|customer360|635.2|824.6|941.6|0/500|

全部临时P95目标满足；hostCPU峰91.6%（含其他进程）、API RSS峰211865600字节、API CPU峰123.4%（跨核）、perf连接峰20，资源原始采样留stability-300s.json。不能从共享Windows工作站结果推算客户云规格或承诺正式SLA。

## 空闲数据库连接故障及修复复验

稳定期结束后，另行使用pg_terminate_backend只中断本脚本perf库5个idle应用连接，没有停止PG服务或影响其他数据库；请求出现[500,200,200]。这是独立故障阶段的真实可用性缺陷，未藏到正常读负载成功率中。主执行者最小修复core/db.py的成熟选项pool_pre_ping=True，不自动重放inflight业务写入。执行者重启自己API加载修复，再结束相同短负载后中断5个idle连接，连续请求[200,200,200]；同场景首请求错误已修。故障原始与复验JSON均保留。

修复后短最终复验after-preping.json：25actor/375请求全部200、临时目标全过，数据已含STAB增量，**不替代同数据before/after比较**；P95：工作台803.1ms、订单504.0、生产478.6、发货任务578.3、财务429.4、历史613.3、客户360串行bundle2586.0。5分钟稳定期在此前最小pool选项修复之前执行，之后用短全路径及故障复验收口，没有谎称又跑一次5分钟。

## 身份防护跨进程恢复

独立perf API使用全新不存在的M7模拟邮箱，前10次失败400、第11次429；仅重启自己API后相同身份/IP仍429，证明限流窗口持久在PostgreSQL而非单进程内存。正常账号仍能登录并读已确认业务。没有禁用guard、信任伪造XFF、重置已有用户权限或清空authThrottle来证明通过。

## 最终一致性和限制

并发写后、稳定期后、空闲连接故障及再次应用重启后，全库7类核对均0：库存余额/方向流水，合成订单明细金额，流水来源/算术，财务分配金额，确认发货不超订单，业务收款余额，独立费用付款余额。两轮STAB数据均保留；实际最终数量见final-restart-proof.json，不把新增模拟对象解释为真实企业交易。

本轮正式容量结果是25个宽范围只读工程角色、单API进程、本机PG/共享硬件和所列数据分布。初测财务/发货规模较小，末节已补至三万关联来源；仍没有大文件并发上传性能结论；真实部门混合权限的业务正确性由原岗位场景及主PG集成回归另证。没有执行24h运行、整台PG断电/主从切换、真实云或实体设备。临时目标不是客户业务量或正式性能承诺。

重跑并发写：`... scripts/m7_capacity.py stability --confirm-local --artifact $perfArtifact --port 8001`，每次新建前缀。启用worker：serve命令加`--worker`；5分钟读稳定：load加`--seconds 300 --rounds 25`；隔离idle断连验证：action=fault，只有全200才退出0。两个护栏实测：未确认、错误8000端口均exit2，未进入数据操作。Ruff/py_compile通过。所有原始密码、身份、SQL日志、容量库和附件副本仅本机ignored目录，未提交。

实际应用/工具包版本：fastapi=0.141.1, sqlalchemy=2.0.51, sqlmodel=0.0.39, psycopg=3.3.4, uvicorn=0.49.0, httpx=0.28.1, PyJWT=2.15.1, anyio=4.14.2；psutil=7.2.2（uv --with临时工具环境，未加入应用锁）。

最终重启后还实际建立一张新M7_STAB订单→确认→在无生产/发货前有原因取消，三步均200（post-restart-write.json），证明不仅可读，原业务写可继续。随后7项核对全0。最终容量及稳定增量总数：customer=5059, catalogitem=5029, salesorder=30153, salesorderline=150169, stockdocument=3292, stockledger=300236, stockbalance=5011, servicerecord=15034, labrequest=15056, labexecution=15038, labreport=15044, fulfillmenttask=75358, inboxnotice=51144, employee=135, "user"=129, financialbusiness=77, shipment=163, workorder=10035。初稿并发数据保留，未把它计为正式通过轮。


## 履约及财务容量补验（关闭初测小样本缺口）

新增显式guarded命令`enrich-fulfillment`，仍仅自己river_perf库内本脚本拥有的M7_PERF源及其子对象，未改M6基线或M7_STAB。没有修改root业务代码、迁移、已有角色或PG配置。构造的是**有完整关联的合成容量快照**，不是三万次实际履约、财务审核、银行收款或outbox通知证明。

30000个PERF订单每单5个1件/100.00明细整单发货，每单500.00，关联30000 Shipment/销售出库单、150000 ShipmentLine/StockLine/方向-1流水、30000确认业务来源、150000分配和30000已确认模拟收款（每单250.00）。5000物品各原60入库后再出30，余额各30.0000，出库before/after链60→30、来源/单据/单位一致。实际新增发货总金额15000000.00、模拟已收7500000.00、未收7500000.00，不称正式会计收入。PERF的60000订单部门task只改received，未假造生产完成；10000生产草稿、未发布草稿报告及零新报告文件保持原边界；未生成假outbox事件凑流程。

|对象|扩展后实际总数（含M6/STAB）|
|---|---:|
|salesorder|30153|
|salesorderline|150169|
|shipment|30163|
|shipmentline|150177|
|stockdocument|33292|
|stockline|450306|
|stockledger|450236|
|stockbalance|5011|
|financialbusiness|30077|
|financialallocation|150083|
|payment|30041|
|fulfillmenttask|75358|

扩展前7类核对均0，扩展后及HTTP再测后全部仍0；财务核对还验证订单/发货/来源一致及allocation明细同源。原超发核对是按订单明细的相关聚合，在15万发货行时出现N²只读开销；仅取消自己perf库该条核对SQL，改为同义的GROUP BY JOIN后实际重跑，不停PG服务、不跳断言。首次容量字段拼写sale_issue已在自己新PERF对象更正为实际sales_issue并修脚本，正式HTTP测量前完成核对，未改任何M6或STAB来源。该错误和取消原始校验的记录留本地，不冒充业务内核缺陷。

同25不同actor、15case×25样本=375请求，不更改临时目标。采样时主执行者确有独立river_test全PG与8000核心浏览器回归并行，属于同机背景负载，未据此放宽标准。

|端点|P50 ms|P95 ms|P99 ms|SQL数|非200/样本|原目标达标|
|---|---:|---:|---:|---|---|---|
|workbench|1203.0|1353.1|1367.9|7|0/25|是|
|customers|178.6|266.0|458.3|9|0/25|是|
|customer_detail|194.6|614.6|632.7|8|0/25|是|
|orders|226.1|429.5|443.2|8|0/25|是|
|order_detail|218.2|364.1|638.9|7|0/25|是|
|balances|221.2|446.0|671.3|9|0/25|是|
|ledger|419.9|652.6|811.9|9|0/25|是|
|production|264.2|577.8|744.5|13|0/25|是|
|dispatch|311.2|587.6|773.4|10|0/25|是|
|finance|346.6|578.8|790.2|10|0/25|是|
|services|289.8|408.2|459.9|10|0/25|是|
|reports|265.5|382.0|427.7|8|0/25|是|
|history|1193.0|1393.1|1488.5|6|0/25|是|
|overview|1043.0|1237.2|1254.6|6|0/25|是|
|customer360|2152.2|2360.5|2701.6|127|0/25|是|

扩展后实测9.23秒，375请求全部200，15条原P95目标全部满足。原始fulfillment-capacity.json/fulfillment-totals.json/fulfillment-load.json及reconcile-fulfillment-final.json保留。未重复声称扩展后又执行五分钟稳定性；上方五分钟对应较早容量，明确分阶段。

扩展库最新只读`pg_database_size`为724342463字节（约690.8MiB），替代初始512MiB作为当前容量空间证据；不是云盘配额或增长承诺，仍需WAL/索引维护/备份/附件/日志余量。此前同数据前后N+1对比仍是baseline-actors/after-actors，不与这次更大财务来源数据混用作百分比提速。

重现扩展：在主checkout运行`python scripts/m7_capacity.py enrich-fulfillment --confirm-local --artifact <自己生成的perf目录>`，脚本拒绝已有PERF发货快照覆盖；之后同load/reconcile命令。独立worktree执行须显式设置`RIVER_PROJECT_ROOT=E:/River/projects/riverShaoxing`导入主应用；MAIN默认脚本所在项目，PG工具可通过RIVER_PG_BIN配置。未建立无业务关联财务表、未缩样本或放宽目标。扩展后自己8001再次停止，原始容量库与证据保留，root8000及共享PG未被停止。
