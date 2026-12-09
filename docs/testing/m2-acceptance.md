# M2 20项验收追踪

本地虚构测试数据，模拟业务场景验证；不代表客户正式验收。PostgreSQL集成及浏览器真实角色登录，结果见[m2-results.md](m2-results.md)。

|编号|场景|实现|证据|
|---|---|---|---|
|M2-01|建立产品/原材料|catalog模块、Catalog页面|test_create_unified_product_raw_material_and_duplicate_code；管理员中文页面|
|M2-02|重复物品编号拒绝|唯一约束+大写规范|同上，409|
|M2-03|停用物品不能新选及确认|catalog与sales.build_lines|test_disabled_or_not_sellable_item_cannot_order_or_confirm；页面仅列启用可销售|
|M2-04|授权客户下单|复用客户权限查询|test_customer_related_orders_and_sales_scope；销售真实录入|
|M2-05|多产品明细|SalesOrder/Line、OrderForm|test_order_multiple_lines_decimal_rounding_and_draft_edit；两产品浏览器订单|
|M2-06|数量金额精确|Decimal/Numeric、逐行ROUND_HALF_UP|3×0.105=0.32，2.5×12.34=30.85，总额31.17；前后端均验证|
|M2-07|非法数量金额拒绝|严格输入及金额上限|8个参数场景（负/零数量/NaN/Infinity/精度/范围）；总额注入/溢出拒绝|
|M2-08|草稿可修改|行锁、版本、头明细同事务|草稿编辑及失效版本、重复编号回滚；中文编辑页面|
|M2-09|确认生成部门任务|confirm_order+OrderRouting|test_confirm_creates_two_tasks_idempotently_and_freezes_snapshots；生产/仓库实际接收|
|M2-10|重复确认不重复任务|订单锁+唯一约束|test_repeated_create_and_concurrent_confirm_are_idempotent；并发确认2项任务|
|M2-11|本部门接收授权任务|tasks.read/receive+department|两部门参数集成与真实登录接收；跨部门接收404|
|M2-12|非授权不可读订单|order_filter/accessible_order|跨销售详情/搜索/列表/按客户查询；浏览器B访问A订单404|
|M2-13|敏感价格不泄露|白名单OrderView/TaskView、独立价格接口|test_department_tasks_do_not_leak_prices_customer_or_full_order；价格/审计/文件范围组合回归|
|M2-14|客户档案关联订单|RelatedOrders+同范围查询|test_customer_related_orders_and_sales_scope；浏览器从订单进入客户并看到关联单据|
|M2-15|主数据修改不改已确认订单|客户/物品/规格/单位快照|物品改名规格、客户改名改派后快照不变；新旧负责人权限变化|
|M2-16|取消同步关闭任务|cancel_order；已接收禁止直接取消|pending任务全部cancelled、不得接收、不得再次确认；中文取消；cancel/receive真实并发互斥|
|M2-17|业务异常全部回滚|统一事务、rollback|真实PG触发器拒绝第二任务插入，确认409且草稿/无任务/无确认审计；编号冲突回滚|
|M2-18|创建修改确认取消审计|audit模块同事务复用|订单审计API与中文页面；取消重放仅一条取消日志|
|M2-19|PC/移动主要操作|响应式现有表单/导航|PC分类单位、物品及附件、两产品下单/接收/回传；390×844手机新建确认及生产接收，无横向溢出|
|M2-20|M0/M1无回归|原测试保留|原91后端+29新增=120；原21浏览器+5新增=26；仅将M1未开放计数从6改为5，因为销售订单现已接入|

补充：订单/物品私有附件真实上传与下载、跨销售/仓库下载拒绝、确认后追加拒绝；字典CRUD/筛选；并发创建仅一个订单；新/旧订单价格写入及附件授权一致。未使用虚构库存、生产完成量或物流证明通过。
