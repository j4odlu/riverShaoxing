# M6 系统整合及试用规则

依据原始REQ-12/13/14/16/17/18及m6-directive.md。行政、宣传、督办及人员使用安排均是D暂定演示功能；没有把部门未明确需求当正式制度，不扩ERP/MES/CRM/LIMS/OA/HRM，不开发M8。

## M6.1 最小部门事项

DepartmentMatter同一权威记录、MatterHistory追加历史、MatterRouting持久化接收部门；复用原FulfillmentTask(kind=matter，customer/order均NULL)、ShippingEvent/Inbox/30秒worker、私有文件及审计。行政/宣传/督办只以kind及配置部门区分，不建立三套任务体系；总经办原客户反馈仍沿原模块，宣传不建设运营平台。

员工当前账号自动确定creator，无payload伪造；草稿编辑或有原因取消，提交后原文/原附件保留。submitted_at为空的取消草稿仍私有。提交→部门接收（当前处理人）→处理进展→真实结果完成，原task状态同步；相同提交/接收/完成幂等、rowlock+版本防并发覆盖，状态/任务/历史/审计/outbox一个事务。收到后可在同接收部门有原因改派，处理权限逐对象校验，不授客户/价格/财务/人事敏感权限。

D：read/own看到本人创建或受派事项，read/department另看当前接收部门已提交事项，read/all须显式配置。create/update/submit仅本人记录；work/own只允许当前受派，read/all与work/own不合成全操作。接收者需拥有处理功能，普通员工不自行提升权限。只有授权草稿编制或received/processing阶段可追加私有凭证；普通人员不能改审计/历史。日期为可选明确请求完成日，按北京时间过日显示超时；不默认12小时、不自动升级/扣库存/生成财务。

状态及合法操作：draft可edit/submit/cancel；submitted可由接收部门receive；received可start/progress/complete/assign；processing可progress/complete/assign；completed/cancelled只读。未开放的已提交撤销/完成结果纠错不得通过删数据库解决，正式规则待客户确认。

业务通知明确显示提交、接收、改派、完成回传；仅站内，未发送企业微信/钉钉/短信。源记录权限变化、人员停用后消息/附件仍重新鉴权。

M6.2—M6.4的实际规则与验证将在对应切片追加；已知Docker缺失单列，不假定任何云部署完成。


M6.2/3整合规则：固定来源只读SQL投影，无业务副本；当前源权限先于全部筛选/计数/分页；已办表示本人处理/接收记录而非经营完成。人事仅基本Employee和启停，无账号角色字段。仅最新报告列确认/发布待办，生产库存待办按原生产读scope及工单状态直达工单。演示初始化只能变更自己按账号类别定义的测试角色，不能因某人持有其他角色就扩大共享角色。

历史数据明确模拟导入，仅本次唯一前缀源/所属子记录改变年份，原时间在manifest。小样本四年通过不等于生产性能/正式导入授权。M6后冻结非必要新功能，M7验证客户规则/部署/真实设备，M8不提前实施。
