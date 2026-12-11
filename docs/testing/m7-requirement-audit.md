# M7.1 客户原始需求审计

2026-12-11。基线 `16f96f6 / milestone/m6-local`。本报告为独立需求审查：直接检查原始全文、实际模型/路由/前端及测试案例和M0—M6证据；本编写者没有运行清库测试、没有写业务数据库，也不将历史报告当作本轮重跑。M7新增执行结果由主执行者在最终验收记录中补充。本报告不是第三方安全审计或客户签字。

## 依据和编号

权威原文：[project-brief.md](../requirements/project-brief.md)第三节的18项，结合其第八至十二节的展开要求；执行方法为development-directive.md和最新M7指令。M7指令的18个审计主题重新拆分/合并了原条目，不代表可以重编号旧REQ。例如M7主题16是AI，原REQ-15才是AI；云与历史在原文是REQ-16、REQ-17两个独立项。保留原REQ ID，避免历史证据错接。

“已实现”“本地测试通过”“业务规则待确认”“环境待验证”“正式验收通过”“未实现”是独立维度。以下所有条目均**没有客户正式验收通过**证据。M6历史总数204PG/46选定Chromium是基线已执行记录，不是本审查新运行的数量。

## 原始要求到实际证据

代码根：后端 `backend/app/modules/`，前端业务组件 `frontend/src/components/Enterprise/`；下表的模块名指该目录中的models/service/router/policy，具体API均加`/api/v1`。数据库名为SQLModel实际表，不以最初建议对象名充当已存在表。

|原REQ及原始业务要求|实际功能和前端入口|后端实现与数据库权威对象|可复核测试/历史证据|当前状态与边界|
|---|---|---|---|---|
|01 销售建立客户，绑定销售及技术|`/customers`、客户360、基本资料/分类/联系人/启停、改派历史|customers.router `/customers/`与history；service.save；Customer、CustomerAssignment、CustomerGrant，关联Employee|test_m1.py、m1.spec.ts、m1-acceptance、test_m6_history|已实现/本地通过；正式归属、交接和授权矩阵D待确认；联系人单字段而非复杂CRM|
|02 下单及发货需求流转生产仓库|`/orders`→`/production-tasks`、`/warehouse-tasks`→实际生产/发货|sales.service.confirm及department-tasks.receive；SalesOrder、SalesOrderLine、FulfillmentTask、OrderRouting|test_m2.py、m2.spec.ts；test_m3_2/3、test_m4_1|已实现/本地通过；确认/接收不等于实际产出或发货，取消规则D|
|03 材料入库、生产、库存、发货物流记录|`/inventory`、`/production`、`/shipments`及订单履约|inventory.apply_movement、production.service、shipping.service/logistics；Warehouse、StockDocument/Line/Balance/Ledger、WorkOrder、ProductionRecord、Shipment/Line、Tracking|test_m3_1/2/3、test_m4_1/2与对应浏览器；M6恢复对账|已实现轻量链/本地通过；原文展开中的预留/调拨/盘点/退货制度未建，后续里程碑明确暂缓，须记录D/E而非称完整WMS|
|04 仓库按订单发货，12小时提醒|`/dispatch-tasks`、`/shipments`、站内通知|shipping.dispatch：ready/scan_once；DispatchDeadline、ShippingEvent、InboxNotice，原FulfillmentTask|test_m4_2.py临界/重启/重试/去重、m4_2.spec.ts|已实现临时策略/本地通过；明确备货就绪起12自然小时，正式起点、暂停、对象和升级D待确认|
|05 订单物流状态回传销售|`/orders`履约和物流、客户360、`/workbench`通知直达|shipping.router fulfillment、logistics、dispatch；Tracking历史、InboxNotice、当前order/customer scope|test_m4_1/2、m4_1/2.spec、m5_360、test_m6_2|已实现/本地通过；物流为人工登记，不是外部承运商自动追踪|
|06 财务业务流转及独立费用|`/finance`业务/费用/收付款/导出|finance.service源同步与确认/payment、router CSV；FinancialBusiness、FinancialAllocation、Expense、Payment，关联Shipment|test_m4_3.py、m4_3.spec、check_m4_data_upgrade及M6恢复|已实现业务财务/本地通过；不等于正式会计收入、银行实收或总账，税价/确认/退款D|
|07 技术服务上传并回传销售|`/services`、客户360→服务，图片/资料/补充和通知|service_records.save_record/submit/supplement、notifications；ServiceRecord、ServiceProduct、ServiceSupplement、BusinessAttachment、InboxNotice|test_m5_1.py、m5_1.spec、test_m6_performance|核心已实现/本地通过；M7补MP4/WebM私有服务视频，真实PG及三引擎上传/字节下载通过；历史姓名说明见R02|
|08 产品问题及其他需求到总经办|`/feedback`、服务→反馈、总经办接收/分派/关闭|feedback.service与policy；BusinessFeedback、FeedbackHistory、ServiceRouting、同源FulfillmentTask|test_m5_2.py、m5_2.spec.ts，重分派及私有草稿测试|已实现/本地通过；反馈分类/时限D；不是完整QMS|
|09 技术人员提交实验申请|`/laboratory`及客户/服务/反馈入口|laboratory.service.save_request与lab_filter；LabRequest，客户/产品快照、可选service_id/feedback_id|test_m5_3.py、m5_3.spec、m5_360|已实现/本地通过；样品制度/类型/参数D，不包含专业LIMS|
|10 自动流转实验室|申请提交→工作台/实验室任务，接收、退回、分派、执行|laboratory.service状态转换；LabRequest、LabHistory、LabExecution、FulfillmentTask(kind=laboratory)、ServiceRouting|test_m5_3.py任务幂等/回滚、m5_3.spec|已实现/本地通过；实验接收路由可配置，不凭任务开放完整客户/财务|
|11 报告上传并回传销售/技术|`/laboratory?report_id=…`、客户360/通知，确认/发布/版本下载|laboratory.reports及report_filter；LabReport、LabHistory、BusinessAttachment、ShippingEvent/InboxNotice|test_m5_3.py多角色/草稿文件/新版本，m5_3.spec；m6_history.spec|已实现/本地通过；未发布/原始资料隔离；负责人确认制度、签章/作废D|
|12 宣传/人事/行政/总经办|`/matters`三类事项、`/personnel`、`/system`及已有反馈|matters.service/policy、organization.personnel→原save_employee；DepartmentMatter、MatterHistory、MatterRouting、Employee/Department/Position、原task/files/audit|test_m6_1/2、m6_1/2.spec|已实现最小协作/本地通过；部门功能明确暂定演示，不把菜单当OA/HRM已完成|
|13 所有业务数据分类调取|`/business-query`、原列表及客户360，日期/分类/状态/客户/产品/人员/编号|workbench.queries固定16域SQL投影，router授权后count/page，原域policy；无第二业务库表|test_m6_2/history/performance、m6_2/history.spec；原财务CSV|已实现范围本地通过；真实规模性能由M7新测；没有虚构通用导出和经营收入驾驶舱|
|14 部门岗位员工数据/操作权限|按角色的导航/动作；系统管理、指定客户grant；文件/价格/审计/通知同后端|organization.require/customer_filter，原域scope；EmployeeRole、Role、CustomerGrant及当前责任关系|test_m1/2/4/5/6多角色、停用、撤角色、直接ID/搜索/count/文件/导出；M6恢复15角色|已实现/本地通过；正式矩阵D。当前department是精确本部门，不自动含下级；见R03|
|15 AI分析|导航未开放，核心业务独立运行|没有业务AI端点、模型或数据权限实现|无AI业务验收；不能把研发使用AI当功能通过|未实现，明确M8；不在M7扩展|
|16 云部署及云存储|已有部署覆盖、私有本地UUID文件及独立恢复脚本；尚无云运行入口|files.router ROOT文件系统、BusinessAttachment；compose部署volume；backup_restore与m6_recovery_verify；无S3驱动|M6实际50表6246行134附件恢复；仅Compose YAML解析，不是容器/云测试|部分基础实现；Docker/云/HTTPS/真实云私有存储环境待验。云持久盘或对象存储选择须客户预算/授权，不能称S3已支持|
|17 至少三年历史查询|`/business-query`和来源页面，2023—2026四年模拟链、报告/文件|原权威表日期过滤，无自动三年删除；seed_history仅本地模拟导入，保留原时钟manifest|test_m6_history.py两项、m6_history.spec、126实际演练断言、恢复全表摘要|已实现/小数据本地通过；不是生产规模性能或连续三年运行证明；姓名保留界限R02|
|18 PC和手机访问|响应式React业务页面，PC录入/管理、手机查询/服务图片/事项/报告|现有React/TS routes与真实API，未建立独立App|M6选定46Chromium（含390视口），M7多引擎新执行须另记|PC/模拟视口本地通过；真实Android/iPhone/微信及其他引擎M6尚未验，不混同实体|

## 实际缺口与补充任务

|ID/级别|原文/源码证据|影响与处理边界|状态/责任|
|---|---|---|---|
|R01 P1候选需求遗漏|原文8.7及12.3明确视频；files/router.py ALLOWED没有视频扩展|服务图片通过不代表视频通过；最小视频类型/容量/保留和安全验证应由主执行者补充或明确延期，不能静默删除原要求|已最小修复并验证：服务记录/补充支持MP4/WebM，10MB明确测试限制；报告仍禁止视频；test_m7_files与三引擎B通过。正式容量、保留及杀毒制度待确认|
|R02 P2历史展示|ServiceRecord存发生时Employee UUID但无姓名快照；service_views实时Employee.name，Services标签“发生时销售”|身份关联保留，改名后姓名随当前档案变；建议明确“姓名按当前档案显示，原姓名未留存”。不得给旧记录伪造发生时姓名；未来冻结规则须单独定义|已修正文案：保留责任身份ID，明确姓名按当前档案显示/未留存旧名不能还原；不伪造回填历史。三引擎B及218PG通过，正式未来冻结规则待确认|
|R03 D部门边界|Department.parent_id存在；customer_filter department仅相同department_id|不会因父子树意外扩权，当前是保守精确部门；客户须明确下级/继承/跨部门规则。原REQ未正式确认父部门必含子树，不能按“缺陷”自作决定|待客户矩阵确认；M7必须测明确拒绝/当前范围|
|R04 P1上线环境门槛|Docker/真实云/HTTPS/实体设备、M6缺真实容量结果|原REQ-16尚未验收，不得用本地恢复掩盖；本轮性能/多浏览器/部署实际结果由执行者收口|项目负责人/授权部署执行者；未具备条件保持阻塞|
|R05 D/E展开列表|原文8.4提到占用/调拨/盘点/销售退货；M3/M4明确暂缓完整预留/退货退款|原始扩大列表不能被遗忘，但当前里程碑禁止未经确认扩范围；确认具体业务并排期，不称完整仓储系统交付|待客户确认；不是当前危险操作开放许可|

## 对现有矩阵的审计结论

原18REQ原文编号保持正确，AI、云、历史、实体设备等主要边界已分开。需修正/补充：REQ-07附件视频缺口；REQ-14精确部门与子树待确认；历史姓名不是发生时冻结姓名；M6.2附录“17来源”应统一为实际16来源。既有M0—M6分阶段报告中的“未完成”是当时状态，不能覆盖当前最终节，也不能把当时运行数量当M7新结果。

客户原文中的对象名是候选清单，不要求机械建Product/Material或每部门任务表；CatalogItem及共享task是有依据的最小实现。未见需要因需求审计重做技术路线或建设完整OA/HRM/LIMS的理由。任何完整M7/生产交付结论仍须本轮实际性能、安全、场景、部署及客户确认的证据，不按百分比平均掩盖阻塞。


## M7实际复验追加（主执行者）

根本轮从实际源码/数据库重跑218真实PG，46原核心Chromium及Chrome/Firefox/WebKit各A/B共6项全部通过，0失败/0跳过。R01视频和R02误导姓名文案已按上表最小关闭，R03精确部门边界及R05预留/退货等业务规则仍D，不能因测试通过擅自扩权或新增经营制度。

容量最终已扩到三万订单及三万发货/财务来源、十五万各类明细、四十五万库存流水；同库真实测量而非Mock，详性能报告。2023—2026历史功能在原核心浏览器及218PG中再次验证；容量历史检索另有并发测量。51表7739行170私有附件真实新恢复，全表数量/摘要匹配，2741数据/权限断言通过，恢复后又成功继续办理有权限隔离的订单业务。它仍不是云恢复或生产级RPO/RTO证明。

REQ-15未实现、REQ-16云/S3未执行，实体Android/iPhone、Edge和真实Safari未验证；正式客户验收0项。最新权威结果与上线门槛见m7-results及m7-launch-gates，旧表内M6当时状态作为历史事实保留。
