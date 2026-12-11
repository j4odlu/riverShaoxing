# M7 综合源码与安全独立审查

2026-12-11，接受的基线16f96f6/milestone/m6-local。独立Agent直接读源码、迁移/既有测试与扫描结果；初审不操作业务数据库、不运行清库测试、不修改核心代码。后续经根明确分工，在独立worktree实现附件及生产/财务批量读取修复，由根另轮直接复读及执行PG；这些实现不冒称本Agent独立审查。最后本Agent独立复读根的auth/audit/orders/dispatch修复及运行证据。不是第三方安全审计，不承诺没有未知漏洞。根执行者负责缺陷修复及真实PostgreSQL/浏览器回归，修复复验另追加。

## 范围与方法

实际检查认证/用户API、core配置/密码/JWT、组织角色和客户/订单/库存/生产/发货/财务/服务/实验/事项policy、全局audit及文件authorize、workbench投影、通知当前来源权限、前端认证缓存/React渲染、Compose/Dockerfile/忽略规则。应用保持FastAPI模块化单体，客户/物品/订单/台账各自一份权威模型；未发现新增商业权限服务/工作流。固定16来源SQL投影不是另一套业务数据库。跨域少量函数内import用于避免初始化循环，未据此进行全项目重构；架构没有以菜单数量代替功能证明。

成熟免费扫描工具实际执行结果、版本/命令及许可证见[m7-dependencies.md](../architecture/m7-dependencies.md)。Bandit检测到37个低风险assert提示，无中高；不是应用安全全部通过。pip-audit与Bun公告按可达路径及使用环境人工分级，未扫描外部系统。

## 发现与修复跟踪

|编号/等级|基线事实、影响|必要修正/验收|
|---|---|---|
|SEC-01 P1|organization/router.py全局`/enterprise/audit`仅过滤订单/库存/发货/财务/服务/实验/事项，缺customer根日志过滤。audit.read+customers.read/own角色可经审计changes读其他客户联系人/电话/地址，绕过详情范围|客户根按当前customer_filter过滤（grant/revoke/assign均同customer kind）；撤权后旧日志不可见；组织账号/员工/角色/路由仅组织管理员，未知kind默认拒绝；根PG回归|
|SEC-02 P1上线门槛|login.py无失败尝试限流/退避，密码Argon2昂贵；共享多实例不得仅内存计数|最小持久化失败窗口、账号/IP维度策略、429/重试说明，禁止相信未受信代理XFF；实际PG验证失败/成功/过期/并发与重启|
|SEC-03 P1凭据恢复|8天JWT仅sub/exp，修改/重置密码后旧token仍有效；停用及角色撤销本身每次DB校验有效，不混为角色撤权漏洞|最小用户认证版本/失效机制，改密/重置后旧JWT拒绝，保留现有模板认证；真实PG回归|
|SEC-04 P2部署|main.py docs/OpenAPI无生产访问策略开关；private API仅development启用，已有隔离|生产默认关闭文档，开发生成SDK/测试继续可用；实际非development路由检查；公开文档本身不等于越权|
|SEC-05 P2附件|upload基线仅扩展名、10MB及UUID落盘，无格式内容签名。可伪装图片/PDF；octet-stream附件下载已降低直接浏览器执行风险，不夸大为RCE|最小类型签名/容器格式验证、报告类型边界；不把头部签名当杀毒，完整性SHA只证明字节一致；按原客户视频要求处理受控格式，不扩LIMS|
|SEC-06 P1/P2依赖|5Python包25公告记录、22JS包97公告记录；包含重复及开发链、需前提的不可达路径|仅安全相关最小版本修复/回归；按实际路径保留不能修复或不适用项，不用忽略所有公告获取绿灯|

当前表是发现时事实，不能在根修复前标已关闭。历史姓名显示是追溯准确性/业务规则问题，不能编造旧姓名；由根单列检查。

## 安全边界核对

- 认证：Argon2主散列、bcrypt兼容升级，JWT限定HS256，不接收客户端算法/远程JWK；数据库实时检查User.is_active和Employee.is_active。前端logout/login清React Query缓存，Bearer在localStorage，存在任何XSS时有token窃取影响，因此不能以CSRF适用性低代替XSS审查。
- RBAC：require检查动作；主要对象访问scope与读/写交叉；多角色read/all不自动扩lab内部work/own；受派任务白名单不授完整客户/价格；GET缓存仅Session.info上下文finally清除。正式矩阵仍D。department现为同一部门，不包含递归子树；原客户未确认子树继承，不能擅自扩大范围。
- 撤权：通知读按当前source重新鉴权，文件下载每次authorize、报告draft/原始资料走内部scope；客户改派及角色撤销必须沿所有历史入口即时失效。SEC-01是该原则发现的缺口。审计只有写入业务服务，无普通修改/删除API。
- SQL注入：检查SQLModel/SQLAlchemy绑定表达式、ilike转义及固定UNION来源，未见把用户过滤参数拼入SQL text/表名；原始SQL迁移/本地恢复使用标识符引用。搜索通配符转义差异属于检索语义，不能直接认定SQL注入。
- XSS：React文本插值/表单默认转义，检索未发现业务页面dangerouslySetInnerHTML/innerHTML/eval。下载用FileResponse filename和application/octet-stream，文件不是Web静态目录；邮件模板Jinja2 Template默认未开autoescape是需限制上下文/后续加固的P2，没有发现当前页面执行链。
- CSRF：当前API要求显式Authorization Bearer，未用认证cookie，跨站表单不能自动带localStorage token；CORS仅FRONTEND_HOST明确来源。未来切cookie认证必须重新评估CSRF，不能沿用本结论。HTTPS、代理和实际部署CORS仍需环境验证。
- 文件：业务对象UUID和服务器生成文件UUID，basename净化而非客户端路径存储；read最多10MB+1拒绝空/超限；失败回滚清理本次文件；下载先当前源鉴权再大小/SHA完整性；已确认/发布报告不可追加覆盖，纠正用新版本。未发现公开整个附件目录；原始执行资料不随已发布报告公开。无现有员工敏感附件域，不冒称已验不存在的模块。
- 密钥/初始化：.env/.local/auth不进Git和Docker上下文，初始化管理员由环境密码且非development拒绝changethis；不输出密码/访问token到审计。部分API错误仍英文，正常400/404避免SQL细节；异常500需生产日志权限控制。开发private创建用户仅development注册，绝不能对公网部署development配置。
- 数据与事务：Decimal/Numeric、来源唯一约束、余额唯一键、source锁/余额锁、业务/audit/outbox同事务；重点PG并发/失败由根执行，不以静态结论代替。报告冻结/前版关联及客户归属历史模型保留，不因负责人离职物理删除历史。
- 部署与限制：M6 .dockerignore排除环境秘密/备份/认证状态，附件持久卷、Adminer maintenance+禁代理；本轮环境仍须确认Docker，容器/HTTPS/云/实体未测不能宣布生产可用。库备份不包含集群账号与JWT secret，需分开保管。

## 遗留与验收边界

公开注册在开发环境保留模板验证，现生产默认关闭；明确配置允许时新账号仍无员工/角色业务权限。邮箱新账号通知模板包含初始密码，不写审计日志，但正式交付宜采用受控临时凭据/用户改密流程，SMTP与邮件原文不能纳入公开日志。此轮未新增付费组件或云扫描，不对公网目标做渗透攻击，也未运行真实客户资料。

本页P1需要根修复并补实际数据库测试后方可关闭；外部部署与客户制度继续上线阻塞，不能用代码提交或静态扫描清零替代正式验收。


## 最终独立复审与扫描（当前状态）

根新实现已直接复读，不仅依据汇报：

- SEC-01代码关闭：audit_kind_filter固定已知种类、客户按当前customer_filter、任务额外tasks.read、组织/账号/员工/角色/路由仅organization.manage；未来kind对普通角色默认false。旧对象撤权和角色撤销实际PG回归见.local/m7-audit-test.log及m7-security-target.log。
- SEC-02核心已修：PG AuthThrottle哈希key、DB时钟/窗口、并发upsert和持久化、账户-IP失败窗口、IP上限、成功清pair、恢复/重置/注册也限流，不信任请求XFF自报地址；代理可信边界仍属真实部署验收。复读发现超IP上限仍为随机账号造新pair行的资源边界P2；根已修为IP先预留、超限立即commit/429，不创建pair，最后复读及PG证据见末段。
- SEC-03代码关闭：access带purpose和auth_version，合法UUID后查User当前版本；旧ver0仅兼容未改密用户。密码修改/管理员改密/恢复锁用户行并递增；恢复token专属purpose、当前version锁后重验，单次成功后旧链接失效。bcrypt旧散列升级也锁行重新验证，避免并发改密被旧hash覆盖。客户端改密退出旧会话。
- SEC-04代码关闭：create_app每实例按环境启private router，避免先导入development路由后生产实例缓存泄露；生产默认关docs/OpenAPI/signup，CORS仍精确来源，Jinja邮件autoescape生效。
- SEC-05实现来自本Agentworktree，不能自称独立：根已另轮复读并执行files4项PG。真实MP4/WebM服务视频、报告禁视频、基本类型检查/ZIP边界、控制字符/UUID路径、nosniff、SHA/权限仍保留；头部检查不是杀毒或完整文件真实性鉴定。样本签名、历史名称等边界详根需求/缺陷报告。
- SEC-06 Python已实际复扫79包0已知漏洞；Bun仍79公告/20包，按邮件开发/构建/Node适配/SSR反序列化前提列P2，不夸大为当前可利用，也不伪报清零；完整命令/版本和剩余处理在依赖报告。

独立核对实际日志：.local/m7-security-target.log九点[100%]（auth4/audit1/files4），.local/m7-batch-final.log三点[100%]，.local/m7-query-target.log39点[100%]，均无失败；由根执行，不是本Agent再次测试，不与最终全量数量重复累加。审查Agent只执行静态/依赖扫描和元数据清单，未运行数据库写测试。

根新增orders批量line/tasks仍在order_filter授权分页后装配，OrderView/LineView不含价格，价格另独立入口；dispatch改SQL count/offset/limit，仍同task_condition，deadline批取当前分页任务，fulfillment_for_orders仅当前授权来源聚合confirmed/reversed且输出数量白名单。原业务状态/写入锁未改，未发现本次优化新增范围泄露。生产/财务优化本Agent参与实现，独立复核责任属于根。

截至最终复读未发现未解决P0/P1权限/认证问题；P2限流资源防护已按末段关闭，开发链安全更新、正式权限/部门子树、真实代理/HTTPS/容器、云/设备及客户制度仍分别记录。真实容量前后结果由性能执行Agent留证，375请求25用户/0错误/P95达临时目标的完整数据以根性能报告为准，不在安全报告凭空推算。


### 限流资源P2最终关闭

最后独立直接复读auth_guard.py及新增test_ip_throttle_does_not_grow_account_rows_after_limit：计数列表按IP→账户-IP固定锁序；IP超限即持久提交并429返回，后续随机身份不再创建账户桶。PG回归设置IP上限2，先2次失败再3个不同用户名请求均429，AuthThrottle严格只有IP+2pair三行。根实际执行.local/m7-auth-files-final-target.log为16项定向通过（auth5+lab11），该新用例由根运行、审查者仅核对源码及日志；不重复计入后续全量。

create_app的private路由按每个实例环境条件注册，生产实例真实POST/private/users返回404的PG用例也已核对，不用全局development router缓存解释为生产关闭。原报告的限流资源P2至此关闭；其他Bun开发构建链P2继续保留。最终实际全量218项PG通过、0失败（.local/m7-final-backend-218.log，240.22秒），核心Chromium46项通过；不与前述定向数量重复累加。前轮实验原始文本误以.pdf命名的测试夹具已按真实类型改.txt，保留原字节和权限断言，不放宽新内容验证。


### 最终恢复继续业务及账号历史保护复核

最后只读检查scripts/m7_recovery_continue.py：必须显式--confirm-local；result文件resolve后限项目BACKUPS，状态passed、目标库名严格river_restore_加16位hex；附件resolve后必须为证据同目录独立attachments。configuration继续验证原本机dev连接，然后仅将数据库切到该恢复库，关闭worker、检查app engine目标并改文件根为独立副本。脚本不DROP/覆盖dev/test，不接受任意目标名。恢复副本里创建明确M7_RESTORE_模拟客户和订单、写私有文本附件、重复确认恰2任务、无实绩取消、跨销售读/下载404、审计存在、库存差异0及未发货不改财务，所有业务变更只在恢复副本。状态失败会留failed，不把异常当成功。

已直接核对实际result与continue-result：.local/backups/20261211T133916Z_bc858dcc3d/river_restore_6fe763e53c8544ad，恢复51表7739行170附件，2741条数据/权限断言全部通过；随后continue-result passed，14项API状态核对均true，额外字节/状态/余额检查也实际执行。新写入之后副本不再与原快照逐行完全相同，这是继续业务验证预期，不把恢复前全表摘要一致混称为继续写入后仍完全相同。审查者未运行该写库脚本。

users.py的delete_user_me及管理员delete_user均新增Employee.user_id关联查询，发现绑定即409，提示停用账号/员工保留历史，且发生在删除账号/模板Item之前；仍保留原超级管理员自删保护和管理员依赖。未发现这次保护引入业务历史删除或权限扩大。最终218PG记录与核心46Chromium结果由根执行；本轮恢复及账号保护检查未发现新增严重风险。

Git远程private/ADMIN身份已由根核实，github.com:443实际连接超时。根后续已通过Git Database API逐树/提交校验相同SHA完成原历史对象备份，并创建/独立GET复核私有M7分支；不再将API备份写成未完成，Git传输本身仍受当前网络阻塞。本地bundle也实际克隆恢复，详情m7-source-backup；本Agent未执行同步，不把根运行证据当自己再次独立测试。部署/云、真实设备、客户业务制度和保留的开发链P2继续按上线清单处理，安全复核不替代这些门槛。


根最终扩大静态扫描范围补充：整个backend/app含迁移重扫17325LOC、38 LOW全B101、0中高（Bandit1.9.4），区别于先前排除迁移/静态15420LOC、36LOW。最终源码含新文件detect-secrets32提示/21文件均revision/hash/示例或测试常量，项目历史diff扫描0；不把扫描器低风险/零公告当作未知风险保证。命令及各边界在m7-results/依赖报告。
