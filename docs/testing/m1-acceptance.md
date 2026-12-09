# M1 验收追踪

本表为本地模拟业务场景验证，不是客户正式签字验收。环境及计数见 [实际结果](m1-results.md)。所有权限和客户业务测试均使用真实 PostgreSQL。

|编号|用户验收场景|实现位置|自动化及实际操作证据|
|---|---|---|---|
|M1-01|建立部门、上下级、岗位、员工|organization 模块；SystemManagement 页面|test_admin_organization_accounts_employee_and_roles；test_department_hierarchy_cycle_rejected；管理员中文页面端到端|
|M1-02|员工关联账号并分配角色|organization/models、service；系统员工表单|上述集成测试及管理员浏览器操作；重复账号关联409与回滚测试|
|M1-03|销售建立客户|customers/service；客户表单|test_sales_can_create_and_bind_customer；销售A中文建档|
|M1-04|绑定销售与技术服务|Customer/CustomerAssignment|建档绑定与经理页面改派场景|
|M1-05|销售A查看自己客户|policy.customer_filter|list/search/statistics 参数测试；sales_a 页面|
|M1-06|销售A不能访问B客户|同一查询过滤器及accessible|test_modified_object_id_cannot_bypass_scope；列表与搜索场景|
|M1-07|经理按部门范围访问|department 范围|manager参数测试；test_department_manager_cannot_read_other_department；经理页面|
|M1-08|技术服务仅查看分配客户|own 范围|tech_a/tech_b参数测试及真实登录详情|
|M1-09|仓库不能读完整档案|默认拒绝|warehouse/lab/finance 参数测试；仓库页面直达拒绝|
|M1-10|负责人变更权限同步变化|客户行锁+历史+实时数据过滤|test_reassignment_changes_access_and_preserves_history；经理改派后4个角色实际登录|
|M1-11|归属历史保留|CustomerAssignment|上述集成测试及中文历史页面|
|M1-12|停用员工已有令牌不能业务操作|统一get_current_user|test_employee_disabled_blocks_existing_token_and_preserves_customer；管理员界面停用员工|
|M1-13|普通员工不能提升权限|require及官方超级管理员依赖|test_regular_employee_cannot_elevate_permissions；角色撤销即时生效|
|M1-14|直接API无法绕过范围|accessible/require|跨ID GET/PUT/history/audit；非授权组织/角色/授权接口403|
|M1-15|搜索、分页、统计不泄露|同一SQL条件构造|test_list_search_pagination_and_statistics_scope 六角色；分类、非法分页；浏览器搜索/账号切换|
|M1-16|关键审计且普通人不可改删|audit/service；客户和系统审计|test_audit_is_readonly_and_has_business_changes_without_secrets；授权创建/升级/撤销受权人追溯；角色变更审计|
|M1-17|中文界面完成操作|Enterprise组件；系统/客户/工作台路由|Playwright 管理员/销售/经理/技术/总经办/仓库实际登录操作；截图人工检查|
|M1-18|M0无新增回归|原有backend/tests与login.spec|原60后端测试；原9登录场景+setup，断言仅随中文文案更新|
|M1-19|PC及手机主要页面|响应式Sidebar/表单/详情|Chromium桌面；390×844视口下手机导航、录入、详情、无横向溢出；不是实体手机/全浏览器认证|
|M1-20|全新库迁移|a794719f0ee0；check_migrations.py|随机一次性PostgreSQL库从空到head、alembic check、回退M0再升级与一致性检查|

补充：test_assignment_scope_is_independent_of_update_scope验证不同角色的编辑/改派范围不能混用且拒绝后客户、历史、审计不变；test_create_respects_department_scope验证新建范围；test_concurrent_edit_only_one_version_is_committed验证并发编辑只有一次提交且另一请求409。

尚未客户正式确认：角色数据范围、部门子树、跨部门交接、敏感字段分级。没有将M2—M8业务、Docker或云部署计入本阶段通过范围。
