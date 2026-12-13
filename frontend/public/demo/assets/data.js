/* 企业协同业务系统 · 数据层（演示整合版 v2）
   来源融合：
   - 交互与业务广度：本地演示原型（11 角色 / 14 模块 / 订单状态机 / 12h 超时 / 分类调取 / 规则问答）
   - 字段与治理语义：riverShaoxing M1 真实实现（客户唯一编号、联系人、改派历史 CustomerAssignment、
     指定授权 CustomerGrant、权限点 × 数据范围、事务审计 AuditLog、默认拒绝）
   - 演示环境用 localStorage 持久化；所有读写集中在 scope 系列函数与 save 一层，后端可用时切换 BACKEND = 'api'。
   （本文件不改变任何业务规则，只为演示补齐远端已交付模块的表达能力。） */
(function () {
  'use strict';

  /* 后端开关：'local' = 浏览器 localStorage 演示数据；'api' = 调用真实 FastAPI 后端。
     api 模式下由 window.ERP.api 适配层接管，页面层代码无需改动。 */
  var BACKEND = 'local';

  var KEY = 'sx_erp_db_v2';
  var HOUR = 3600000, DAY = 24 * HOUR;
  var now = function () { return Date.now(); };
  var uid = function (p) { return p + '-' + Math.random().toString(36).slice(2, 8).toUpperCase(); };
  function pad(n) { return n < 10 ? '0' + n : '' + n; }
  function fmt(ts) { if (!ts) return '—'; var d = new Date(ts); return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()); }
  function fmtD(ts) { if (!ts) return '—'; return fmt(ts).slice(0, 10); }
  function money(n) { return '¥' + Number(n || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function hoursBetween(a, b) { return (b - a) / HOUR; }
  function agoH(h) { return now() - h * HOUR; }
  function agoD(d) { return now() - d * DAY; }

  /* ---------- 权限点与数据范围（对齐 riverShaoxing M1 policy.py） ---------- */
  var PERMISSION_POINTS = [
    { k: 'customers.read', label: '客户读取' },
    { k: 'customers.create', label: '客户建档' },
    { k: 'customers.update', label: '客户编辑' },
    { k: 'customers.assign', label: '客户改派' },
    { k: 'organization.manage', label: '组织与授权管理' },
    { k: 'audit.read', label: '审计读取' }
  ];
  var SCOPES = {
    own: { label: '本人负责', desc: '仅本人作为销售或技术负责人的客户' },
    department: { label: '本部门', desc: '仅本人当前部门中作为销售负责人的客户，不含下级部门' },
    granted: { label: '仅被授权', desc: '默认拒绝；只有被单独授权的客户可见' },
    all: { label: '全部', desc: '不限制数据范围' }
  };

  /* ---------- 角色与用户 ---------- */
  var ROLES = {
    sales:      { name: '销售部', short: '销', desc: '客户档案、下单、状态与物流回传', dept: '销售部',
                  perms: ['customers.read', 'customers.create', 'customers.update'], scope: 'own' },
    production: { name: '生产部', short: '产', desc: '材料入库、生产记录、库存', dept: '生产部',
                  perms: [], scope: 'granted' },
    warehouse:  { name: '仓库', short: '仓', desc: '按订单发货、物流记录、超时看板', dept: '仓库',
                  perms: [], scope: 'granted' },
    finance:    { name: '财务部', short: '财', desc: '订单财务、其他费用独立录入', dept: '财务部',
                  perms: [], scope: 'granted' },
    tech:       { name: '技术服务', short: '技', desc: '服务情况、问题反馈、提交实验', dept: '技术服务',
                  perms: ['customers.read'], scope: 'own' },
    lab:        { name: '实验室', short: '实', desc: '实验申请队列、报告回传', dept: '实验室',
                  perms: [], scope: 'granted' },
    pr:         { name: '宣传部', short: '宣', desc: '宣传业务记录', dept: '宣传部',
                  perms: [], scope: 'granted' },
    hr:         { name: '人事', short: '人', desc: '人事业务记录', dept: '人事',
                  perms: [], scope: 'granted' },
    office:     { name: '行政', short: '行', desc: '行政业务记录', dept: '行政',
                  perms: [], scope: 'granted' },
    gm:         { name: '总经办', short: '总', desc: '全量只读、反馈处理、AI 全局分析', dept: '总经办',
                  perms: ['customers.read', 'audit.read'], scope: 'all' },
    root:       { name: '系统管理员', short: '管', desc: '全量读写、系统设置与审计', dept: '总经办',
                  perms: ['customers.read', 'customers.create', 'customers.update', 'customers.assign', 'organization.manage', 'audit.read'],
                  scope: 'all' }
  };
  var ALL_POINTS = PERMISSION_POINTS.map(function (p) { return p.k; });

  /* 演示账号：真实系统为邮箱 + 密码登录（JWT），此处用于演示同一套身份口径 */
  var USERS = [
    { id: 'U01', name: '陈晓雯', role: 'sales', title: '销售主管', dept: '销售部', email: 'sales.a@river.demo', password: 'demo1234', isActive: true },
    { id: 'U02', name: '李伟', role: 'sales', title: '销售代表', dept: '销售部', email: 'sales.b@river.demo', password: 'demo1234', isActive: true },
    { id: 'U03', name: '王芳', role: 'tech', title: '技术服务工程师', dept: '技术服务', email: 'tech.a@river.demo', password: 'demo1234', isActive: true },
    { id: 'U04', name: '赵强', role: 'tech', title: '技术服务工程师', dept: '技术服务', email: 'tech.b@river.demo', password: 'demo1234', isActive: true },
    { id: 'U05', name: '周建国', role: 'production', title: '生产主管', dept: '生产部', email: 'production@river.demo', password: 'demo1234', isActive: true },
    { id: 'U06', name: '孙丽', role: 'warehouse', title: '仓库主管', dept: '仓库', email: 'warehouse@river.demo', password: 'demo1234', isActive: true },
    { id: 'U07', name: '吴敏', role: 'finance', title: '财务专员', dept: '财务部', email: 'finance@river.demo', password: 'demo1234', isActive: true },
    { id: 'U08', name: '郑浩', role: 'lab', title: '实验室主管', dept: '实验室', email: 'lab@river.demo', password: 'demo1234', isActive: true },
    { id: 'U09', name: '冯雪', role: 'pr', title: '宣传专员', dept: '宣传部', email: 'pr@river.demo', password: 'demo1234', isActive: true },
    { id: 'U10', name: '许婷', role: 'hr', title: '人事专员', dept: '人事', email: 'hr@river.demo', password: 'demo1234', isActive: true },
    { id: 'U11', name: '蒋磊', role: 'office', title: '行政专员', dept: '行政', email: 'office@river.demo', password: 'demo1234', isActive: true },
    { id: 'U12', name: '董明', role: 'gm', title: '总经理', dept: '总经办', email: 'gm@river.demo', password: 'demo1234', isActive: true },
    { id: 'U00', name: '系统管理员', role: 'root', title: '超级管理员', dept: '总经办', email: 'admin@river.demo', password: 'demo1234', isActive: true }
  ];
  function user(id) { return USERS.find(function (u) { return u.id === id; }) || { id: id, name: '未知', role: '' }; }
  function userOfRole(role) { return USERS.find(function (u) { return u.role === role; }); }

  /* ---------- 页面与权限矩阵 ----------
     read: 可见模块；write: 可写模块；scope: 数据域说明
     另由 ROLES[role].perms / .scope 表达真实系统的「权限点 × 数据范围」 */
  var ALL = ['home', 'customers', 'orders', 'production', 'warehouse', 'finance', 'services', 'lab', 'deptRecords', 'reminders', 'query', 'ai', 'audit', 'matrix', 'roadmap', 'settings'];
  var PERMS = {
    sales:      { read: ['home', 'customers', 'orders', 'finance', 'services', 'query', 'ai', 'roadmap'], write: ['customers', 'orders', 'services'], scope: '本人绑定客户与订单', nav: ['工作台', '销售业务', '全局能力'] },
    production: { read: ['home', 'orders', 'production', 'query', 'ai', 'roadmap'], write: ['production'], scope: '生产与库存全量、订单需求只读', nav: ['工作台', '生产作业', '全局能力'] },
    warehouse:  { read: ['home', 'orders', 'production', 'warehouse', 'reminders', 'query', 'ai', 'roadmap'], write: ['production', 'warehouse'], scope: '全量订单发货域', nav: ['工作台', '仓库作业', '全局能力'] },
    finance:    { read: ['home', 'orders', 'finance', 'query', 'ai', 'roadmap'], write: ['finance'], scope: '全量财务与费用', nav: ['工作台', '财务', '全局能力'] },
    tech:       { read: ['home', 'customers', 'services', 'query', 'ai', 'roadmap'], write: ['services'], scope: '本人绑定客户的服务/反馈/实验/报告', nav: ['工作台', '技术服务', '全局能力'] },
    lab:        { read: ['home', 'lab', 'query', 'ai', 'roadmap'], write: ['lab'], scope: '实验申请与报告', nav: ['工作台', '实验室', '全局能力'] },
    pr:         { read: ['home', 'deptRecords', 'query', 'ai', 'roadmap'], write: ['deptRecords'], scope: '本部门业务记录', nav: ['工作台', '部门业务', '全局能力'] },
    hr:         { read: ['home', 'deptRecords', 'query', 'ai', 'roadmap'], write: ['deptRecords'], scope: '本部门业务记录', nav: ['工作台', '部门业务', '全局能力'] },
    office:     { read: ['home', 'deptRecords', 'query', 'ai', 'roadmap'], write: ['deptRecords'], scope: '本部门业务记录', nav: ['工作台', '部门业务', '全局能力'] },
    gm:         { read: ALL.filter(function (x) { return x !== 'settings'; }), write: ['feedbacks'], scope: '全量只读 + 反馈处理 + 全局分析', nav: ['工作台', '经营全景', '全局能力'] },
    root:       { read: ALL, write: ALL, scope: '全量读写', nav: ['工作台', '系统管理', '全局能力'] }
  };
  var DEPT_RECORD_ROLES = ['pr', 'hr', 'office'];

  /* ---------- 状态机 ---------- */
  var STATUS = {
    draft:      { label: '草稿', tag: 'gray', step: 0 },
    submitted:  { label: '待审核', tag: 'amber', step: 1 },
    approved:   { label: '已下发', tag: 'blue', step: 2 },
    producing:  { label: '生产中', tag: 'info', step: 3 },
    ready:      { label: '待发货', tag: 'amber', step: 4 },
    shipped:    { label: '已发货', tag: 'blue', step: 5 },
    transit:    { label: '物流在途', tag: 'info', step: 6 },
    signed:     { label: '已签收', tag: 'green', step: 7 },
    completed:  { label: '已完成', tag: 'green', step: 8 },
    cancelled:  { label: '已取消', tag: 'gray', step: -1 },
    hold:       { label: '异常挂起', tag: 'red', step: -1 }
  };
  var FLOW = ['draft', 'submitted', 'approved', 'producing', 'ready', 'shipped', 'transit', 'signed', 'completed'];
  var TRANSITIONS = [
    { from: 'draft', to: 'submitted', label: '提交审核', roles: ['sales', 'root'] },
    { from: 'submitted', to: 'approved', label: '审核通过并下发', roles: ['sales', 'gm', 'root'] },
    { from: 'approved', to: 'producing', label: '转入生产', roles: ['production', 'warehouse', 'root'] },
    { from: 'approved', to: 'ready', label: '备料完成待发货', roles: ['warehouse', 'production', 'root'] },
    { from: 'producing', to: 'ready', label: '生产完成待发货', roles: ['production', 'warehouse', 'root'] },
    { from: 'approved', to: 'hold', label: '异常挂起', roles: ['warehouse', 'production', 'gm', 'root'] },
    { from: 'producing', to: 'hold', label: '异常挂起', roles: ['warehouse', 'production', 'gm', 'root'] },
    { from: 'ready', to: 'hold', label: '异常挂起', roles: ['warehouse', 'gm', 'root'] },
    { from: 'hold', to: 'ready', label: '恢复为待发货', roles: ['warehouse', 'gm', 'root'] },
    { from: 'ready', to: 'shipped', label: '登记发货', roles: ['warehouse', 'root'], action: 'ship' },
    { from: 'approved', to: 'shipped', label: '直接登记发货', roles: ['warehouse', 'root'], action: 'ship' },
    { from: 'shipped', to: 'transit', label: '录入物流轨迹', roles: ['warehouse', 'root'], action: 'logistics' },
    { from: 'transit', to: 'transit', label: '追加物流轨迹', roles: ['warehouse', 'root'], action: 'logistics' },
    { from: 'transit', to: 'signed', label: '确认签收', roles: ['warehouse', 'sales', 'root'], action: 'sign' },
    { from: 'signed', to: 'completed', label: '订单完成并结算', roles: ['finance', 'root'], action: 'settle' },
    { from: 'draft', to: 'cancelled', label: '取消订单', roles: ['sales', 'gm', 'root'] },
    { from: 'submitted', to: 'cancelled', label: '取消订单', roles: ['sales', 'gm', 'root'] }
  ];

  /* ---------- 交付路线图与需求追踪（对齐 riverShaoxing ROADMAP / traceability） ---------- */
  var MILESTONES = [
    { id: 'M0', name: '环境与底座', gate: '官方模板锁定、登录/API/数据库/前后端实际运行、基础测试', status: 'done', note: '已接受（本地验证）' },
    { id: 'M1', name: '组织权限与客户档案', gate: '部门/岗位/员工/角色、客户建档查询改派停用、真实 PostgreSQL 越权测试、事务审计', status: 'done', note: '本地场景验证通过，待客户正式验收' },
    { id: 'M2', name: '产品物料与销售订单', gate: '页面提交订单、确认并跨部门流转，状态与越权验证', status: 'todo', note: '未开始' },
    { id: 'M3', name: '生产与库存', gate: '领退料、完工入库、库存余额/流水/占用、幂等与并发', status: 'todo', note: '未开始' },
    { id: 'M4', name: '发货物流与业务财务', gate: '分批发货、物流轨迹、12h 超时、回传、费用独立录入', status: 'todo', note: '未开始；12h 口径待客户确认' },
    { id: 'M5', name: '技术服务与实验', gate: '服务记录、反馈督办、实验任务、报告版本与回传', status: 'todo', note: '未开始' },
    { id: 'M6', name: '职能与通用能力', gate: '宣传/人事/行政/总经办工作台、通用任务审批、查询导出、响应式', status: 'todo', note: '未开始' },
    { id: 'M7', name: '部署与验收', gate: '云部署、安全、备份恢复、三年历史、性能、客户验收单', status: 'todo', note: '未开始' },
    { id: 'M8', name: 'AI 分析', gate: '只读真实指标、结果溯源、权限过滤、关闭 AI 业务正常', status: 'todo', note: '未开始' }
  ];

  /* status: done=真实已交付  dev=真实开发中  proto=仅原型演示  todo=未开始 */
  var REQS = [
    { id: 'REQ-01', title: '销售建立客户档案，绑定对应销售与技术服务', stage: 'M1', status: 'done', proto: '客户档案（本演示已按真实字段实现）', real: '已交付：唯一编号、联系人、改派历史、指定授权、审计' },
    { id: 'REQ-02', title: '下单后订单及发货需求自动流转生产与仓库', stage: 'M2–M4', status: 'proto', proto: '订单状态机 + 下发通知', real: '未开始' },
    { id: 'REQ-03', title: '记录材料入库、生产、库存、发货与物流', stage: 'M3–M4', status: 'proto', proto: '生产/库存/发货/物流四类台账', real: '未开始' },
    { id: 'REQ-04', title: '仓库按订单发货，超 12 小时未发货提醒', stage: 'M4', status: 'proto', proto: '12/24/36h 分级 + 去重 + 发货闭环', real: '未开始；起算点/工作日历/接收人待确认' },
    { id: 'REQ-05', title: '订单状态与物流自动回传对应销售', stage: 'M4', status: 'proto', proto: '状态回传 + 通知中心', real: '未开始' },
    { id: 'REQ-06', title: '业务数据流转财务，其他费用可单独录入', stage: 'M4', status: 'proto', proto: '订单应收 + 独立费用', real: '未开始' },
    { id: 'REQ-07', title: '技术服务上传服务情况并回传销售', stage: 'M5', status: 'proto', proto: '服务记录 + 回传按钮', real: '未开始' },
    { id: 'REQ-08', title: '产品问题与其他需求反馈至总经办', stage: 'M5–M6', status: 'proto', proto: '反馈提交 + 总经办处理', real: '未开始' },
    { id: 'REQ-09', title: '技术服务提交实验申请', stage: 'M5', status: 'proto', proto: '实验申请表单', real: '未开始' },
    { id: 'REQ-10', title: '实验申请自动流转至实验室', stage: 'M5', status: 'proto', proto: '实验室队列 + 通知', real: '未开始' },
    { id: 'REQ-11', title: '实验室上传报告并回传技术服务与销售', stage: 'M5', status: 'proto', proto: '报告回传（单人单版）', real: '未开始；真实设计含版本与审核' },
    { id: 'REQ-12', title: '支持宣传部、人事部、行政部与总经办', stage: 'M1/M6', status: 'dev', proto: '部门业务记录四部门隔离', real: '十部门/员工/角色/工作台已建；任务与审批未做' },
    { id: 'REQ-13', title: '所有业务数据可分类查询与调取', stage: 'M1/M6/M7', status: 'dev', proto: '13 类数据多维筛选 + CSV', real: '客户查询/分类/分页已交付；其余与导出未做' },
    { id: 'REQ-14', title: '按部门岗位员工设置数据与操作权限', stage: 'M1–M7', status: 'dev', proto: '权限点 × 数据范围（本页可演示）', real: 'RBAC + 默认拒绝 + 越权测试已通过；正式矩阵待客户确认' },
    { id: 'REQ-15', title: 'AI 数据分析', stage: 'M8', status: 'proto', proto: '关键词规则引擎，产出结论/依据/建议', real: '未开始；真实设计为授权只读 + 结果溯源' },
    { id: 'REQ-16', title: '云端部署与云存储', stage: 'M0/M6/M7', status: 'todo', proto: '无', real: 'Docker/Compose 与云部署均未验证' },
    { id: 'REQ-17', title: '至少三年历史业务数据可查', stage: 'M7', status: 'proto', proto: '36 个月窗口 + 归档标记', real: '未开始；设计上不物理删除，用撤销/冲销/版本' },
    { id: 'REQ-18', title: '支持电脑端与手机端访问', stage: 'M1/M6', status: 'dev', proto: '响应式布局 + 抽屉侧栏', real: 'PC 与 390×844 视口通过；实体手机未验证' }
  ];

  /* ---------- 数据库 ---------- */
  var db = null;
  var currentRole = null;

  function blank() {
    return {
      users: USERS, products: [], customers: [], orders: [],
      inbound: [], production: [], inventory: [], shipments: [], logistics: [],
      finance: [], expenses: [], services: [], feedbacks: [], experiments: [], reports: [],
      deptRecords: [], notifications: [], auditLogs: [], scanLogs: [],
      assignments: [], grants: [],
      settings: { reminderHours: 12, windowMonths: 36, silent: false },
      meta: { seededAt: now() }
    };
  }

  function seed() {
    var d = blank();
    d.products = [
      { id: 'P01', name: 'SX-200 高效减水剂', unit: '吨', price: 6800 },
      { id: 'P02', name: 'SX-310 缓凝型母液', unit: '吨', price: 9200 },
      { id: 'P03', name: 'SX-500 聚羧酸粉剂', unit: 'kg', price: 26 },
      { id: 'P04', name: 'SX-TEST 实验样品', unit: '件', price: 0 }
    ];
    d.inventory = [
      { productId: 'P01', qty: 42, at: agoD(2) }, { productId: 'P02', qty: 18, at: agoD(3) },
      { productId: 'P03', qty: 860, at: agoD(1) }, { productId: 'P04', qty: 30, at: agoD(6) }
    ];
    /* 客户档案：字段与 riverShaoxing M1 对齐（编号/分类/联系人/电话/地址/启停/版本） */
    var industries = ['商品混凝土', '预制构件', '外加剂复配', '基建工程'];
    var cbase = [
      ['SX-0001', '绍兴宏基混凝土有限公司', 'U01', 'U03', 'A', '重点客户', '周宏基', '0575-8866 1201', '绍兴市柯桥区滨海工业区'],
      ['SX-0002', '浙江中砼建材集团', 'U01', 'U04', 'A', '战略客户', '沈建国', '0571-8877 3302', '杭州市萧山区宁围街道'],
      ['SX-0003', '杭州湾预制构件厂', 'U02', 'U03', 'B', '复购客户', '李明华', '0574-8833 4410', '宁波市慈溪市杭州湾新区'],
      ['SX-0004', '宁波路桥工程有限公司', 'U02', 'U04', 'B', '', '陈志远', '0574-8811 5508', '宁波市鄞州区首南街道'],
      ['SX-0005', '上虞恒信搅拌站', 'U01', 'U03', 'C', '新客户', '王恒信', '0575-8822 6603', '绍兴市上虞区曹娥街道']
    ];
    cbase.forEach(function (c, i) {
      var createdAt = agoD(420 - i * 37);
      d.customers.push({
        id: 'C' + pad(i + 1), code: c[0], name: c[1], industry: industries[i % industries.length],
        level: c[4], salesId: c[2], techId: c[3], tags: c[5],
        contactName: c[6], phone: c[7], address: c[8],
        isActive: true, version: 1, createdBy: c[2], createdAt: createdAt, updatedAt: createdAt,
        note: '演示客户（虚构企业），绑定销售 ' + user(c[2]).name + '、技术服务 ' + user(c[3]).name
      });
      /* 建档即写入首条归属历史，改派时关闭上一条并追加（同 CustomerAssignment） */
      d.assignments.push({
        id: uid('AS'), customerId: 'C' + pad(i + 1), salesId: c[2], techId: c[3],
        changedBy: c[2], startedAt: createdAt, endedAt: null
      });
    });
    /* 第三条客户：技术服务 U04 非负责人，但被单独授权只读（同 CustomerGrant） */
    d.grants.push({ customerId: 'C3', employeeId: 'U04', access: 'read', grantedBy: 'U00', grantedAt: agoD(9) });
    d.grants.push({ customerId: 'C4', employeeId: 'U06', access: 'read', grantedBy: 'U00', grantedAt: agoD(6) });

    /* 订单：含 3 张超时订单，保证一登录即可验收 12h 提醒 */
    var odefs = [
      { id: 'SO-20261201', c: 'C1', s: 'U01', st: 'completed', h: 290, amt: 136000, items: [{ p: 'P01', q: 20 }] },
      { id: 'SO-20261202', c: 'C2', s: 'U01', st: 'transit', h: 96, amt: 184000, items: [{ p: 'P02', q: 20 }] },
      { id: 'SO-20261203', c: 'C3', s: 'U02', st: 'shipped', h: 72, amt: 52000, items: [{ p: 'P03', q: 2000 }] },
      { id: 'SO-20261204', c: 'C1', s: 'U01', st: 'ready', h: 26, amt: 74800, items: [{ p: 'P01', q: 11 }] },
      { id: 'SO-20261205', c: 'C4', s: 'U02', st: 'approved', h: 40, amt: 46000, items: [{ p: 'P03', q: 1500 }, { p: 'P02', q: 1 }] },
      { id: 'SO-20261206', c: 'C2', s: 'U01', st: 'producing', h: 13, amt: 92000, items: [{ p: 'P02', q: 10 }] },
      { id: 'SO-20261207', c: 'C5', s: 'U01', st: 'submitted', h: 4, amt: 20400, items: [{ p: 'P01', q: 3 }] },
      { id: 'SO-20261130', c: 'C3', s: 'U02', st: 'signed', h: 200, amt: 34000, items: [{ p: 'P03', q: 1200 }] },
      { id: 'SO-20261128', c: 'C1', s: 'U01', st: 'completed', h: 360, amt: 88400, items: [{ p: 'P01', q: 13 }] }
    ];
    odefs.forEach(function (o) {
      var ap = ['draft', 'submitted'].indexOf(o.st) >= 0 ? null : o.h * HOUR;
      d.orders.push({
        id: o.id, customerId: o.c, salesId: o.s, status: o.st,
        createdAt: agoH(o.h + 3), approvedAt: ap === null ? null : agoH(ap / HOUR),
        dueDate: agoH(o.h + 3) + 20 * HOUR,
        amount: o.amt, items: o.items.map(function (it) { return { productId: it.p, qty: it.q, price: (d.products.find(function (p) { return p.id === it.p; }) || {}).price || 0 }; }),
        note: '演示订单', createdBy: o.s
      });
    });

    d.inbound = [
      { id: 'IN-001', productId: 'P01', qty: 30, supplier: '绍兴化工原料', at: agoD(12), by: 'U05' },
      { id: 'IN-002', productId: 'P02', qty: 20, supplier: '杭州母液供应', at: agoD(8), by: 'U05' },
      { id: 'IN-003', productId: 'P03', qty: 1200, supplier: '宁波粉剂厂', at: agoD(3), by: 'U06' }
    ];
    d.production = [
      { id: 'PR-001', orderId: 'SO-20261201', productId: 'P01', qty: 20, status: '完成', at: agoD(10), by: 'U05' },
      { id: 'PR-002', orderId: 'SO-20261202', productId: 'P02', qty: 20, status: '完成', at: agoD(4), by: 'U05' },
      { id: 'PR-003', orderId: 'SO-20261206', productId: 'P02', qty: 10, status: '进行中', at: agoH(10), by: 'U05' }
    ];
    ['SO-20261201', 'SO-20261202', 'SO-20261203', 'SO-20261130', 'SO-20261128'].forEach(function (oid, i) {
      d.shipments.push({ id: 'SH-' + pad(i + 1), orderId: oid, at: agoH(280 - i * 45), by: 'U06', carrier: i % 2 ? '顺丰供应链' : '德邦物流', trackingNo: 'SX' + (2026120000 + i * 137) });
    });
    var sh1 = d.shipments[1];
    d.logistics = [
      { id: 'LG-001', shipmentId: sh1.id, orderId: sh1.orderId, status: '已揽收', location: '绍兴仓', at: agoH(94), by: 'U06' },
      { id: 'LG-002', shipmentId: sh1.id, orderId: sh1.orderId, status: '运输中', location: '杭州中转', at: agoH(60), by: 'U06' },
      { id: 'LG-003', shipmentId: sh1.id, orderId: sh1.orderId, status: '派送中', location: '宁波分拨', at: agoH(20), by: 'U06' }
    ];
    ['SO-20261201', 'SO-20261202', 'SO-20261203', 'SO-20261130', 'SO-20261128'].forEach(function (oid, i) {
      var o = d.orders.find(function (x) { return x.id === oid; });
      d.finance.push({ id: 'FI-' + pad(i + 1), orderId: oid, type: '订单应收', amount: o.amount, at: agoH(280 - i * 45), status: i < 3 ? '已回款' : '待回款', by: 'U07', note: '' });
    });
    d.expenses = [
      { id: 'EX-001', category: '差旅费', amount: 2380, dept: '销售部', at: agoD(9), by: 'U07', note: '客户走访' },
      { id: 'EX-002', category: '物流费', amount: 5600, dept: '仓库', at: agoD(6), by: 'U07', note: '月度干线结算' },
      { id: 'EX-003', category: '宣传费', amount: 12000, dept: '宣传部', at: agoD(22), by: 'U07', note: '展会物料' },
      { id: 'EX-004', category: '办公费', amount: 1680, dept: '行政', at: agoD(2), by: 'U07', note: '' }
    ];
    d.services = [
      { id: 'SV-001', customerId: 'C1', techId: 'U03', salesId: 'U01', content: '现场配合比调试，减水剂掺量由 1.8% 调整至 2.1%，坍落度保持达标。', attachment: '现场服务记录.pdf', at: agoD(15), sentToSales: true },
      { id: 'SV-002', customerId: 'C2', techId: 'U04', salesId: 'U01', content: '母液复配技术交底，提供冬季施工缓凝方案。', attachment: '技术交底.docx', at: agoD(7), sentToSales: true },
      { id: 'SV-003', customerId: 'C3', techId: 'U03', salesId: 'U02', content: '粉剂溶解性现场验证，客户反馈良好。', attachment: '', at: agoD(3), sentToSales: true },
      { id: 'SV-004', customerId: 'C4', techId: 'U04', salesId: 'U02', content: '新批次样品试用跟踪，待客户出具试用结论。', attachment: '试用跟踪表.xlsx', at: agoH(30), sentToSales: false }
    ];
    d.feedbacks = [
      { id: 'FB-001', customerId: 'C1', by: 'U03', type: '产品问题', content: '高温季节保坍时间偏短，约 60 分钟后损失明显。', expect: '希望提供高温型配方或保坍组分建议', urgency: '高', at: agoD(11), status: '处理中' },
      { id: 'FB-002', customerId: 'C2', by: 'U04', type: '其他需求', content: '客户希望提供小批量定制包装便于试拌。', expect: '评估 25kg 小包装可行性', urgency: '中', at: agoD(5), status: '待处理' },
      { id: 'FB-003', customerId: 'C3', by: 'U03', type: '产品问题', content: '粉剂偶有结块，疑与仓储湿度相关。', expect: '出具储运建议', urgency: '中', at: agoD(2), status: '待处理' }
    ];
    d.experiments = [
      { id: 'EP-001', customerId: 'C1', by: 'U03', sample: 'SX-200 批次 1210', purpose: '高温保坍对比实验', at: agoD(9), status: '已出报告' },
      { id: 'EP-002', customerId: 'C2', by: 'U04', sample: 'SX-310 冬季配方', purpose: '缓凝时间验证', at: agoD(4), status: '已出报告' },
      { id: 'EP-003', customerId: 'C4', by: 'U04', sample: 'SX-500 粉剂新批次', purpose: '结块原因与溶解性复测', at: agoH(28), status: '实验中' }
    ];
    d.reports = [
      { id: 'RP-001', experimentId: 'EP-001', file: '高温保坍对比报告.pdf', summary: '掺 2.1% 组 90min 坍落度损失 18mm，优于对照组 45mm，建议推广高温型配方。', at: agoD(2), by: 'U08', sentTo: ['U03', 'U01'] },
      { id: 'RP-002', experimentId: 'EP-002', file: '冬季缓凝验证报告.pdf', summary: '初凝延长 2.4h，满足冬季施工要求，建议客户按 1.9% 掺量使用。', at: agoD(1), by: 'U08', sentTo: ['U04', 'U01'] }
    ];
    d.deptRecords = [
      { id: 'DR-001', dept: '宣传部', category: '展会活动', content: '完成行业展会物料设计与投放', at: agoD(20), by: 'U09' },
      { id: 'DR-002', dept: '人事', category: '招聘', content: '技术服务岗 2 人进入复试', at: agoD(12), by: 'U10' },
      { id: 'DR-003', dept: '行政', category: '资产', content: '完成仓库叉车年度维保', at: agoD(6), by: 'U11' },
      { id: 'DR-004', dept: '总经办', category: '经营会议', content: '月度经营会：要求压降 12 小时超时发货率', at: agoD(4), by: 'U12' },
      { id: 'DR-005', dept: '宣传部', category: '内容', content: '产品技术白皮书初稿完成', at: agoD(2), by: 'U09' }
    ];
    d.auditLogs = [
      { id: 'AU-001', at: agoH(3), by: 'U00', role: 'root', action: 'customer.grant', objectType: 'customer', objectId: 'C3', target: 'SX-0003', field: '指定授权', before: '', after: '赵强（只读）', result: '成功' },
      { id: 'AU-002', at: agoD(1), by: 'U06', role: 'warehouse', action: '登记发货', objectType: 'order', objectId: 'SO-20261203', target: 'SO-20261203', field: '状态', before: '待发货', after: '已发货', result: '成功' },
      { id: 'AU-003', at: agoD(2), by: 'U01', role: 'sales', action: 'customer.create', objectType: 'customer', objectId: 'C5', target: 'SX-0005', field: '客户名称', before: '', after: '上虞恒信搅拌站', result: '成功' },
      { id: 'AU-004', at: agoD(3), by: 'U08', role: 'lab', action: '上传实验报告', objectType: 'report', objectId: 'RP-001', target: 'RP-001', field: '报告文件', before: '', after: '高温保坍对比报告.pdf', result: '成功' }
    ];
    return d;
  }

  function save() { try { localStorage.setItem(KEY, JSON.stringify(db)); } catch (e) { /* file:// 降级 */ } }
  function load() {
    try {
      var raw = localStorage.getItem(KEY);
      if (raw) { db = JSON.parse(raw); return; }
    } catch (e) { }
    db = seed(); save();
  }
  function reset() { db = seed(); save(); }

  /* ---------- 登录与会话（演示账号；真实系统为邮箱 + 密码 + JWT） ---------- */
  function accountByEmail(email) {
    var e = String(email || '').trim().toLowerCase();
    return USERS.find(function (u) { return u.email.toLowerCase() === e; }) || null;
  }
  function login(email, password) {
    var u = accountByEmail(email);
    if (!u) return { ok: false, msg: '账号不存在' };
    if (!u.isActive) return { ok: false, msg: '账号已停用，请联系管理员' };
    if (String(password) !== u.password) return { ok: false, msg: '密码不正确' };
    currentRole = u.role;
    try { sessionStorage.setItem('sx_auth', u.id); sessionStorage.setItem('sx_role', u.role); } catch (e) { }
    audit('登录', u.id, '', u.name + '（' + ROLES[u.role].name + '）', { objectType: 'session', objectId: u.id, field: '', result: '成功' });
    save();
    return { ok: true, user: u };
  }
  function logout() {
    currentRole = null;
    try { sessionStorage.removeItem('sx_auth'); sessionStorage.removeItem('sx_role'); } catch (e) { }
  }
  function currentUser() {
    var id = null;
    try { id = sessionStorage.getItem('sx_auth'); } catch (e) { }
    return id ? USERS.find(function (u) { return u.id === id; }) || null : null;
  }

  /* ---------- 当前角色 ---------- */
  function setRole(role) { currentRole = role; try { sessionStorage.setItem('sx_role', role); } catch (e) { } }
  function getRole() { if (currentRole) return currentRole; try { return sessionStorage.getItem('sx_role') || null; } catch (e) { return null; } }
  function me() { return userOfRole(getRole()) || user('U00'); }
  function canRead(m) { return !!PERMS[getRole()] && PERMS[getRole()].read.indexOf(m) >= 0; }
  function canWrite(m) { return !!PERMS[getRole()] && PERMS[getRole()].write.indexOf(m) >= 0; }
  /* 真实系统的动作授权：同时看权限点与数据范围，缺一即拒绝 */
  function canPoint(point) { var r = ROLES[getRole()]; return !!r && r.perms.indexOf(point) >= 0; }
  function myScope() { var r = ROLES[getRole()]; return r ? r.scope : 'granted'; }

  function audit(action, target, before, after, opt) {
    opt = opt || {};
    db.auditLogs.unshift({
      id: uid('AU'), at: now(), by: me().id, role: getRole(),
      action: action, objectType: opt.objectType || '', objectId: opt.objectId || '', target: target,
      field: opt.field || '', before: before || '', after: after || '', result: opt.result || '成功'
    });
  }
  function notify(to, content, opt) {
    opt = opt || {};
    db.notifications.unshift({
      id: uid('NT'), orderId: opt.orderId || '', level: opt.level || 'info',
      to: to, toRole: opt.toRole || '', content: content, at: now(),
      closed: false, closeReason: '', kind: opt.kind || 'message', read: false
    });
  }

  /* ---------- 数据域：所有读取都经过这里，权限自动生效 ---------- */
  function isManager() { return ['gm', 'root'].indexOf(getRole()) >= 0; }
  function grantsFor(employeeId) {
    return db.grants.filter(function (g) { return g.employeeId === employeeId; });
  }
  function scopeCustomers() {
    var r = getRole(), my = me().id;
    if (isManager() || r === 'production' || r === 'warehouse' || r === 'finance') return db.customers.slice();
    if (r === 'sales') return db.customers.filter(function (c) { return c.salesId === my; });
    if (r === 'tech') {
      var g = grantsFor(my).map(function (x) { return x.customerId; });
      return db.customers.filter(function (c) { return c.techId === my || g.indexOf(c.id) >= 0; });
    }
    /* 其余角色默认拒绝；有单独授权的按授权可见（仅只读） */
    var gid = grantsFor(my).map(function (x) { return x.customerId; });
    if (!gid.length) return [];
    return db.customers.filter(function (c) { return gid.indexOf(c.id) >= 0; });
  }
  function scopeOrders() {
    var r = getRole(), my = me().id;
    if (['warehouse', 'production', 'finance', 'gm', 'root'].indexOf(r) >= 0) return db.orders.slice();
    if (r === 'sales') return db.orders.filter(function (o) { return o.salesId === my; });
    if (r === 'tech') return db.orders.filter(function (o) { var c = customer(o.customerId); return c && c.techId === my; });
    return [];
  }
  function scopeServices() {
    var r = getRole(), my = me().id;
    if (isManager()) return db.services.slice();
    if (r === 'tech') return db.services.filter(function (s) { return s.techId === my; });
    if (r === 'sales') return db.services.filter(function (s) { return s.salesId === my; });
    return [];
  }
  function scopeFeedbacks() {
    var r = getRole(), my = me().id;
    if (isManager()) return db.feedbacks.slice();
    if (r === 'tech') return db.feedbacks.filter(function (f) { return f.by === my; });
    if (r === 'sales') return db.feedbacks.filter(function (f) { var c = customer(f.customerId); return c && c.salesId === my; });
    return [];
  }
  function scopeExperiments() {
    var r = getRole(), my = me().id;
    if (isManager() || r === 'lab') return db.experiments.slice();
    if (r === 'tech') return db.experiments.filter(function (e) { return e.by === my; });
    if (r === 'sales') return db.experiments.filter(function (e) { var c = customer(e.customerId); return c && c.salesId === my; });
    return [];
  }
  function scopeReports() {
    var r = getRole(), my = me().id;
    if (isManager() || r === 'lab') return db.reports.slice();
    if (r === 'tech') return db.reports.filter(function (x) { return (x.sentTo || []).indexOf(my) >= 0; });
    if (r === 'sales') return db.reports.filter(function (x) { return (x.sentTo || []).indexOf(my) >= 0; });
    return [];
  }
  function scopeFinance() {
    if (['finance', 'gm', 'root'].indexOf(getRole()) >= 0) return db.finance.slice();
    if (getRole() === 'sales') return db.finance.filter(function (f) { var o = order(f.orderId); return o && o.salesId === me().id; });
    return [];
  }
  function scopeExpenses() { return ['finance', 'gm', 'root'].indexOf(getRole()) >= 0 ? db.expenses.slice() : []; }
  function scopeDeptRecords() {
    var r = getRole();
    if (isManager()) return db.deptRecords.slice();
    if (DEPT_RECORD_ROLES.indexOf(r) >= 0) return db.deptRecords.filter(function (x) { return x.dept === ROLES[r].dept; });
    return [];
  }
  function scopeNotifications() {
    var r = getRole(), my = me().id;
    return db.notifications.filter(function (n) { return n.to === my || n.to === r || n.toRole === r || (isManager() && n.kind !== 'private'); });
  }

  function customer(id) { return db.customers.find(function (c) { return c.id === id; }); }
  function order(id) { return db.orders.find(function (o) { return o.id === id; }); }
  function shipmentOf(oid) { return db.shipments.find(function (s) { return s.orderId === oid; }); }
  function logisticsOf(oid) { return db.logistics.filter(function (l) { return l.orderId === oid; }).sort(function (a, b) { return a.at - b.at; }); }
  function product(id) { return db.products.find(function (p) { return p.id === id; }) || { name: id, unit: '', price: 0 }; }
  function inWindow(ts) { return ts >= now() - db.settings.windowMonths * 30 * DAY; }
  function archived(ts) { return !inWindow(ts); }

  /* ---------- 客户归属历史与指定授权（对齐 CustomerAssignment / CustomerGrant） ---------- */
  function historyOf(cid) {
    return db.assignments.filter(function (a) { return a.customerId === cid; })
      .sort(function (a, b) { return b.startedAt - a.startedAt; });
  }
  function currentAssignment(cid) {
    return db.assignments.find(function (a) { return a.customerId === cid && !a.endedAt; });
  }
  function grantsOf(cid) {
    return db.grants.filter(function (g) { return g.customerId === cid; })
      .map(function (g) { var u = user(g.employeeId); return { g: g, user: u, role: ROLES[u.role] }; });
  }
  function addGrant(cid, employeeId, access) {
    if (!canPoint('organization.manage')) return { ok: false, msg: '无组织与授权管理权限' };
    var c = customer(cid); if (!c) return { ok: false, msg: '客户不存在' };
    var u = user(employeeId);
    if (!u || !u.isActive) return { ok: false, msg: '员工不存在或已停用' };
    var exists = db.grants.find(function (g) { return g.customerId === cid && g.employeeId === employeeId; });
    if (exists) return { ok: false, msg: '该员工已有授权，可先撤销后再授予' };
    db.grants.push({ customerId: cid, employeeId: employeeId, access: access || 'read', grantedBy: me().id, grantedAt: now() });
    audit('customer.grant', c.code, '', u.name + '（' + (access === 'update' ? '可编辑' : '只读') + '）',
      { objectType: 'customer', objectId: cid, field: '指定授权' });
    save();
    return { ok: true, msg: '已授权 ' + u.name + ' 查看 ' + c.name };
  }
  function revokeGrant(cid, employeeId) {
    if (!canPoint('organization.manage')) return { ok: false, msg: '无组织与授权管理权限' };
    var c = customer(cid); if (!c) return { ok: false, msg: '客户不存在' };
    var idx = -1;
    db.grants.forEach(function (g, i) { if (g.customerId === cid && g.employeeId === employeeId) idx = i; });
    if (idx < 0) return { ok: false, msg: '该授权不存在' };
    var u = user(employeeId);
    db.grants.splice(idx, 1);
    audit('customer.revoke', c.code, u.name, '', { objectType: 'customer', objectId: cid, field: '指定授权' });
    save();
    return { ok: true, msg: '已撤销 ' + u.name + ' 的授权' };
  }
  function reassign(cid, salesId, techId, reason) {
    if (!canPoint('customers.assign')) return { ok: false, msg: '当前角色无客户改派权限' };
    var c = customer(cid); if (!c) return { ok: false, msg: '客户不存在' };
    salesId = salesId || c.salesId; techId = techId || c.techId;
    if (!salesId || !techId) return { ok: false, msg: '销售与技术服务负责人不能为空' };
    if (salesId === c.salesId && techId === c.techId) return { ok: false, msg: '负责人未变化' };
    var before = user(c.salesId).name + ' / ' + user(c.techId).name;
    var cur = currentAssignment(cid);
    if (cur) cur.endedAt = now();
    db.assignments.push({ id: uid('AS'), customerId: cid, salesId: salesId, techId: techId, changedBy: me().id, startedAt: now(), endedAt: null, reason: reason || '' });
    c.salesId = salesId; c.techId = techId;
    c.version = (c.version || 1) + 1;
    c.updatedAt = now();
    audit('customer.assign', c.code, before, user(salesId).name + ' / ' + user(techId).name,
      { objectType: 'customer', objectId: cid, field: '负责人' });
    notify(salesId, '客户改派：' + c.name + ' 已由 ' + user(c.salesId).name + ' 转交给你', { kind: 'flow' });
    notify(techId, '客户改派：' + c.name + ' 的技术服务负责人已变更为你', { kind: 'flow' });
    save();
    return { ok: true, msg: '已改派：销售 ' + user(salesId).name + '、技术服务 ' + user(techId).name };
  }

  /* ---------- 12 小时超时提醒（P3） ---------- */
  function openOrders() {
    return db.orders.filter(function (o) {
      return ['approved', 'producing', 'ready'].indexOf(o.status) >= 0 && o.approvedAt && !shipmentOf(o.id);
    });
  }
  function overdueHours(o) { return hoursBetween(o.approvedAt, now()); }
  function closeRemindersFor(oid, reason) {
    db.notifications.forEach(function (n) {
      if (n.orderId === oid && n.kind === 'reminder' && !n.closed) { n.closed = true; n.closeReason = reason || '已发货，自动关闭'; }
    });
  }
  function runReminderScan() {
    var H = db.settings.reminderHours, hit = 0, sent = 0, skipped = 0, gmLines = [];
    openOrders().forEach(function (o) {
      var h = overdueHours(o), c = customer(o.customerId);
      var level = h >= 36 ? 'critical36' : h >= 24 ? 'critical24' : h >= H ? 'normal12' : null;
      if (!level) { skipped++; return; }
      hit++;
      var already = db.notifications.some(function (n) { return n.orderId === o.id && n.level === level && n.kind === 'reminder'; });
      if (already) { skipped++; return; }
      var title = level === 'normal12' ? '12 小时超时未发货' : level === 'critical24' ? '24 小时严重超时' : '36 小时以上超时（汇总级）';
      var content = title + '：订单 ' + o.id + '（' + (c ? c.name : o.customerId) + '）自下发已 ' + h.toFixed(1) + ' 小时未发货，状态 ' + STATUS[o.status].label + '。';
      var targets = ['U06', o.salesId];
      if (h >= 24) targets.push('U12');
      targets.forEach(function (t) { notify(t, content, { orderId: o.id, level: level, kind: 'reminder', toRole: '' }); sent++; });
      if (h >= 36) gmLines.push(o.id + '（' + h.toFixed(0) + 'h）');
    });
    /* 发货后自动关闭 */
    db.shipments.forEach(function (s) { closeRemindersFor(s.orderId, '已生成发货单，自动关闭'); });
    if (gmLines.length) {
      var dayKey = fmtD(now());
      var exists = db.notifications.some(function (n) { return n.kind === 'digest' && n.level === dayKey; });
      if (!exists) notify('U12', '超时订单每日汇总：' + gmLines.join('、'), { kind: 'digest', level: dayKey });
    }
    db.scanLogs.unshift({ id: uid('SC'), at: now(), hit: hit, sent: sent, skipped: skipped, hours: H });
    if (db.scanLogs.length > 60) db.scanLogs.length = 60;
    save();
    return { hit: hit, sent: sent, skipped: skipped, at: now() };
  }
  function reminderStats() {
    var H = db.settings.reminderHours;
    var list = openOrders().map(function (o) { return { order: o, hours: overdueHours(o), customer: customer(o.customerId) }; })
      .sort(function (a, b) { return b.hours - a.hours; });
    return { all: list, over: list.filter(function (x) { return x.hours >= H; }), critical: list.filter(function (x) { return x.hours >= 24; }), hours: H };
  }

  /* ---------- 状态推进与回传（P2） ---------- */
  function transitionsFor(o) {
    if (!o || !canRead('orders')) return [];
    return TRANSITIONS.filter(function (t) { return t.from === o.status && t.roles.indexOf(getRole()) >= 0; });
  }
  function advance(oid, to, extra) {
    extra = extra || {};
    var o = order(oid); if (!o) return { ok: false, msg: '订单不存在' };
    var t = TRANSITIONS.find(function (x) { return x.from === o.status && x.to === to && x.roles.indexOf(getRole()) >= 0; });
    if (!t) return { ok: false, msg: '当前角色无权执行该状态变更' };
    var before = o.status, c = customer(o.customerId);
    o.status = to; o.updatedAt = now();
    if (to === 'approved' && !o.approvedAt) {
      o.approvedAt = now();
      notify('U05', '新订单已下发生产：' + oid + '，客户 ' + (c ? c.name : ''), { orderId: oid, kind: 'flow' });
      notify('U06', '新订单已下发仓库，请安排发货：' + oid + '，客户 ' + (c ? c.name : ''), { orderId: oid, kind: 'flow' });
    }
    if (t.action === 'ship') {
      var sh = { id: uid('SH'), orderId: oid, at: now(), by: me().id, carrier: extra.carrier || '顺丰供应链', trackingNo: extra.trackingNo || ('SX' + String(now()).slice(-9)) };
      db.shipments.unshift(sh);
      db.logistics.unshift({ id: uid('LG'), shipmentId: sh.id, orderId: oid, status: '已揽收', location: '绍兴仓', at: now(), by: me().id });
      closeRemindersFor(oid, '已生成发货单，自动关闭');
      db.finance.unshift({ id: uid('FI'), orderId: oid, type: '订单应收', amount: o.amount, at: now(), status: '待回款', by: 'U07', note: '由发货流转自动生成' });
      notify(o.salesId, '订单 ' + oid + ' 已发货，运单号 ' + sh.trackingNo + '，财务条目已生成', { orderId: oid, kind: 'backflow' });
    }
    if (t.action === 'logistics') {
      var lastSh = shipmentOf(oid);
      db.logistics.unshift({ id: uid('LG'), shipmentId: lastSh ? lastSh.id : '', orderId: oid, status: extra.status || '运输中', location: extra.location || '在途中转', at: now(), by: me().id });
      notify(o.salesId, '订单 ' + oid + ' 物流更新：' + (extra.status || '运输中') + ' / ' + (extra.location || '在途中转'), { orderId: oid, kind: 'backflow' });
    }
    if (t.action === 'sign') notify(o.salesId, '订单 ' + oid + ' 已签收，可跟进回款', { orderId: oid, kind: 'backflow' });
    if (t.action === 'settle') {
      var fi = db.finance.find(function (f) { return f.orderId === oid; });
      if (fi) fi.status = '已回款';
      notify(o.salesId, '订单 ' + oid + ' 已完成并结算', { orderId: oid, kind: 'backflow' });
    }
    if (to === 'hold') notify('U12', '订单 ' + oid + ' 被 ' + me().name + ' 标记异常挂起，超时计时暂停', { orderId: oid, kind: 'flow' });
    if (t.action !== 'ship' && t.action !== 'logistics' && t.action !== 'sign' && t.action !== 'settle') {
      notify(o.salesId, '订单 ' + oid + ' 状态由「' + STATUS[before].label + '」变更为「' + STATUS[to].label + '」', { orderId: oid, kind: 'backflow' });
    }
    audit('状态变更：' + t.label, oid, STATUS[before].label, STATUS[to].label, { objectType: 'order', objectId: oid, field: '状态' });
    save();
    return { ok: true, msg: '订单 ' + oid + ' → ' + STATUS[to].label, shipment: t.action === 'ship' ? db.shipments[0] : null };
  }

  /* ---------- 指标（P5） ---------- */
  function metrics() {
    var os = scopeOrders(), H = db.settings.reminderHours;
    var shipped = db.orders.filter(function (o) { return shipmentOf(o.id); });
    var overdue = reminderStats().over;
    var receivables = scopeFinance().reduce(function (s, f) { return s + f.amount; }, 0);
    var paid = scopeFinance().filter(function (f) { return f.status === '已回款'; }).reduce(function (s, f) { return s + f.amount; }, 0);
    var totalAmount = os.reduce(function (s, o) { return s + o.amount; }, 0);
    var statusDist = {}; os.forEach(function (o) { statusDist[o.status] = (statusDist[o.status] || 0) + 1; });
    return {
      orders: os.length, customers: scopeCustomers().length, amount: totalAmount,
      shipped: shipped.length, overdue: overdue.length, critical: reminderStats().critical.length,
      services: scopeServices().length, feedbacks: scopeFeedbacks().length,
      experiments: scopeExperiments().length, reports: scopeReports().length,
      receivables: receivables, paid: paid, expenses: scopeExpenses().reduce(function (s, e) { return s + e.amount; }, 0),
      statusDist: statusDist, onTimeRate: db.orders.length ? (1 - overdue.length / Math.max(1, db.orders.filter(function (o) { return o.approvedAt; }).length)) * 100 : 100,
      inventory: db.inventory.reduce(function (s, i) { return s + i.qty; }, 0),
      reminderHours: H
    };
  }

  /* ---------- 导出（P4） ---------- */
  function exportCSV(rows, cols, filename) {
    var esc = function (v) { var s = v === undefined || v === null ? '' : String(v); return '"' + s.replace(/"/g, '""') + '"'; };
    var lines = [cols.map(function (c) { return esc(c.label); }).join(',')];
    rows.forEach(function (r) { lines.push(cols.map(function (c) { return esc(typeof c.get === 'function' ? c.get(r) : r[c.key]); }).join(',')); });
    var blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = filename || 'export.csv';
    document.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    audit('导出数据', filename || 'export.csv', '', rows.length + ' 行', { objectType: 'export' });
    save();
  }

  /* ---------- 后端适配层（占位）：真实后端可用时把 BACKEND 切到 'api' ----------
     对应 riverShaoxing 端点：
       GET  /api/v1/customers/?search=&category=&offset=&limit=
       POST /api/v1/customers/
       PUT  /api/v1/customers/{id}        （body 需带 version，失效返回 409）
       GET  /api/v1/customers/{id}/history
       GET  /api/v1/customers/{id}/grants  PUT/DELETE ...
       GET  /api/v1/customers/{id}/audit
       GET  /api/v1/organization/*        部门/岗位/员工/角色 */
  var api = {
    base: '',          /* 例：http://localhost:8000/api/v1 */
    token: null,
    ready: function () { return BACKEND === 'api' && !!this.base; },
    request: function (method, path, body) {
      var self = this;
      return fetch(self.base + path, {
        method: method,
        headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + (self.token || '') },
        body: body ? JSON.stringify(body) : undefined
      }).then(function (r) {
        if (r.status === 409) throw new Error('数据已被他人修改，请刷新后重试（409）');
        if (r.status === 403) throw new Error('没有此操作权限（403）');
        if (!r.ok) throw new Error('请求失败：' + r.status);
        return r.json();
      });
    }
  };

  /* ---------- 对外接口 ---------- */
  window.ERP = {
    BACKEND: BACKEND, API: api,
    ROLES: ROLES, USERS: USERS, PERMS: PERMS, STATUS: STATUS, FLOW: FLOW, TRANSITIONS: TRANSITIONS,
    DEPT_RECORD_ROLES: DEPT_RECORD_ROLES, ALL: ALL,
    PERMISSION_POINTS: PERMISSION_POINTS, SCOPES: SCOPES, ALL_POINTS: ALL_POINTS,
    MILESTONES: MILESTONES, REQS: REQS,
    HOUR: HOUR, DAY: DAY, now: now, uid: uid, fmt: fmt, fmtD: fmtD, money: money, pad: pad,
    hoursBetween: hoursBetween, agoH: agoH, agoD: agoD, user: user, userOfRole: userOfRole,
    db: function () { return db; }, load: load, save: save, reset: reset,
    setRole: setRole, getRole: getRole, me: me, canRead: canRead, canWrite: canWrite, isManager: isManager,
    canPoint: canPoint, myScope: myScope,
    audit: audit, notify: notify,
    customer: customer, order: order, product: product, shipmentOf: shipmentOf, logisticsOf: logisticsOf,
    inWindow: inWindow, archived: archived,
    scopeCustomers: scopeCustomers, scopeOrders: scopeOrders, scopeServices: scopeServices,
    scopeFeedbacks: scopeFeedbacks, scopeExperiments: scopeExperiments, scopeReports: scopeReports,
    scopeFinance: scopeFinance, scopeExpenses: scopeExpenses, scopeDeptRecords: scopeDeptRecords,
    scopeNotifications: scopeNotifications,
    historyOf: historyOf, currentAssignment: currentAssignment, grantsOf: grantsOf,
    addGrant: addGrant, revokeGrant: revokeGrant, reassign: reassign, grantsFor: grantsFor,
    accountByEmail: accountByEmail, login: login, logout: logout, currentUser: currentUser,
    openOrders: openOrders, overdueHours: overdueHours, runReminderScan: runReminderScan,
    reminderStats: reminderStats, closeRemindersFor: closeRemindersFor,
    transitionsFor: transitionsFor, advance: advance, metrics: metrics, exportCSV: exportCSV
  };
})();
