/* 企业协同业务系统 · 交互层
   对应提示词包 P0~P6：全部功能模块可点击、可录入、可流转、可回传、可查询、可分析 */
(function () {
  'use strict';
  var E = window.ERP;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function h(s) { return String(s === undefined || s === null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
  function escAttr(s) { return h(s); }
  var S = { page: 'home', tab: {}, filter: {}, queryRows: null, aiAnswer: null, aiQ: '' };

  var NAV = [
    { k: 'home', label: '工作台', g: 0, c: '台' },
    { k: 'customers', label: '客户档案', g: 1, c: '客' },
    { k: 'orders', label: '订单管理', g: 1, c: '订' },
    { k: 'production', label: '生产作业', g: 1, c: '产' },
    { k: 'warehouse', label: '发货与物流', g: 1, c: '仓' },
    { k: 'finance', label: '财务与费用', g: 1, c: '财' },
    { k: 'services', label: '技术服务', g: 1, c: '技' },
    { k: 'lab', label: '实验室', g: 1, c: '实' },
    { k: 'deptRecords', label: '部门业务记录', g: 1, c: '部' },
    { k: 'reminders', label: '超时看板', g: 2, c: '警' },
    { k: 'query', label: '分类调取', g: 2, c: '查' },
    { k: 'ai', label: 'AI 数据分析', g: 2, c: '析' },
    { k: 'matrix', label: '权限矩阵', g: 2, c: '权' },
    { k: 'roadmap', label: '交付路线图', g: 2, c: '图' },
    { k: 'audit', label: '审计日志', g: 2, c: '志' },
    { k: 'settings', label: '系统设置', g: 2, c: '设' }
  ];
  var GTITLES = ['工作台', '业务模块', '全局能力'];

  /* ---------------- 通用组件 ---------------- */
  function toast(msg, type) {
    var d = document.createElement('div'); d.className = 'toast ' + (type || ''); d.textContent = msg;
    $('#toast-root').appendChild(d);
    setTimeout(function () { d.style.opacity = '0'; d.style.transition = 'opacity .25s'; setTimeout(function () { d.remove(); }, 260); }, 2600);
  }
  function modal(title, body, foot, wide) {
    $('#modal-root').innerHTML = '<div class="mask" data-act="close-modal"><div class="modal' + (wide ? ' wide' : '') + '" data-stop="1">' +
      '<div class="modal-head"><h3>' + h(title) + '</h3><button class="x" data-act="close-modal">×</button></div>' +
      '<div class="modal-body">' + body + '</div>' +
      '<div class="modal-foot">' + (foot || '<button class="btn sec" data-act="close-modal">关闭</button>') + '</div></div></div>';
  }
  function closeModal() { $('#modal-root').innerHTML = ''; }
  function drawer(title, body) {
    $('#drawer-root').innerHTML = '<div class="drawer-mask" data-act="close-drawer"></div><div class="drawer">' +
      '<div class="drawer-head"><h3>' + h(title) + '</h3><button class="x" data-act="close-drawer">×</button></div>' +
      '<div class="drawer-body">' + body + '</div></div>';
  }
  function closeDrawer() { $('#drawer-root').innerHTML = ''; }
  function fld(label, name, type, value, opts) {
    opts = opts || {};
    var req = opts.req ? ' req' : '', v = value === undefined || value === null ? '' : value;
    var inner;
    if (type === 'select') {
      inner = '<select name="' + name + '" ' + (opts.attr || '') + '>' + (opts.options || []).map(function (o) {
        var val = typeof o === 'object' ? o.v : o, lb = typeof o === 'object' ? o.l : o;
        return '<option value="' + escAttr(val) + '"' + (String(val) === String(v) ? ' selected' : '') + '>' + h(lb) + '</option>';
      }).join('') + '</select>';
    } else if (type === 'textarea') {
      inner = '<textarea name="' + name + '" placeholder="' + escAttr(opts.ph || '') + '" ' + (opts.attr || '') + '>' + h(v) + '</textarea>';
    } else {
      inner = '<input type="' + (type || 'text') + '" name="' + name + '" value="' + escAttr(v) + '" placeholder="' + escAttr(opts.ph || '') + '" ' + (opts.attr || '') + '>';
    }
    return '<div class="fld' + (opts.full ? ' full' : '') + '"><label class="' + req + '">' + h(label) + '</label>' + inner + '</div>';
  }
  function tagOf(st) { var s = E.STATUS[st] || { label: st, tag: 'gray' }; return '<span class="tag ' + s.tag + '">' + h(s.label) + '</span>'; }
  function badge(text, cls) { return '<span class="tag ' + (cls || 'gray') + '">' + h(text) + '</span>'; }
  function uName(id) { return E.user(id).name; }
  function cName(id) { var c = E.customer(id); return c ? c.name : id; }
  function table(cols, rows, empty) {
    if (!rows.length) return '<div class="empty"><b>暂无数据</b>' + h(empty || '当前权限范围内没有符合条件的记录') + '</div>';
    return '<div class="tw"><table class="tb"><thead><tr>' + cols.map(function (c) { return '<th>' + h(c.label) + '</th>'; }).join('') + '</tr></thead><tbody>' +
      rows.map(function (r) { return '<tr>' + cols.map(function (c) { return '<td class="' + (c.cls || '') + '">' + (c.render ? c.render(r) : h(r[c.key])) + '</td>'; }).join('') + '</tr>'; }).join('') +
      '</tbody></table></div>';
  }
  function stat(label, value, sub, alert) {
    return '<div class="stat' + (alert ? ' alert' : '') + '"><div class="st-l">' + h(label) + '</div><div class="st-v">' + h(value) + '</div><div class="st-s">' + h(sub || '') + '</div></div>';
  }
  function head(title, desc, actions) {
    return '<div class="page-head"><div class="ph-txt"><h2>' + h(title) + '</h2><p>' + h(desc) + '</p></div><div class="ph-actions">' + (actions || '') + '</div></div>';
  }
  function card(title, body, right, flush, sub) {
    return '<div class="card"><div class="card-head"><h3>' + h(title) + '</h3>' + (sub ? '<span class="ch-sub">' + h(sub) + '</span>' : '') + '<div class="ch-right">' + (right || '') + '</div></div><div class="card-body' + (flush ? ' flush' : '') + '">' + body + '</div></div>';
  }
  function tabs(page, keys, labels) {
    var cur = S.tab[page] || keys[0];
    return '<div class="seg" style="margin-bottom:14px">' + keys.map(function (k, i) {
      return '<button class="' + (cur === k ? 'on' : '') + '" data-act="tab" data-id="' + page + '" data-val="' + k + '">' + h(labels[i]) + '</button>';
    }).join('') + '</div>';
  }
  function curTab(page, keys) { return S.tab[page] && keys.indexOf(S.tab[page]) >= 0 ? S.tab[page] : keys[0]; }
  function btn(label, act, id, val, cls) { return '<button class="btn ' + (cls || 'sec') + ' sm" data-act="' + act + '"' + (id ? ' data-id="' + escAttr(id) + '"' : '') + (val ? ' data-val="' + escAttr(val) + '"' : '') + '>' + h(label) + '</button>'; }
  function lk(label, act, id, val) { return '<span class="lk" data-act="' + act + '"' + (id ? ' data-id="' + escAttr(id) + '"' : '') + (val ? ' data-val="' + escAttr(val) + '"' : '') + '>' + h(label) + '</span>'; }
  function opts(arr, ph) { return (ph ? [{ v: '', l: ph }] : []).concat(arr); }

  /* ---------------- 导航与渲染 ---------------- */
  function renderNav() {
    var role = E.getRole(), p = E.PERMS[role]; if (!p) return;
    var groups = [[], [], []];
    NAV.forEach(function (n) { if (p.read.indexOf(n.k) >= 0) groups[n.g].push(n); });
    var titles = p.nav || GTITLES;
    var html = '';
    groups.forEach(function (g, gi) {
      if (!g.length) return;
      html += '<div class="nav-group">' + h(titles[gi] || GTITLES[gi]) + '</div>';
      g.forEach(function (n) {
        var b = n.k === 'reminders' ? E.reminderStats().over.length : 0;
        html += '<button class="nav-item ' + (S.page === n.k ? 'active' : '') + '" data-act="nav" data-id="' + n.k + '">' +
          '<span class="ni-ic" style="display:flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:6px;background:rgba(15,158,148,.10);color:var(--brand);font-size:11px;font-weight:600;flex:none">' + n.c + '</span>' +
          h(n.label) + (b ? '<i class="ni-badge">' + b + '</i>' : '') + '</button>';
      });
    });
    $('#nav-list').innerHTML = html;
    var u = E.me();
    $('#side-avatar').textContent = E.ROLES[role].short;
    $('#side-name').textContent = u.name;
    $('#side-role').textContent = E.ROLES[role].name + ' · ' + u.title;
    $('#crumb-dept').textContent = E.ROLES[role].name;
    var nv = NAV.find(function (x) { return x.k === S.page; });
    $('#crumb-page').textContent = nv ? nv.label : '首页';
    $('#role-select').innerHTML = Object.keys(E.ROLES).map(function (r) {
      return '<option value="' + r + '"' + (r === role ? ' selected' : '') + '>' + h(E.ROLES[r].name) + '</option>';
    }).join('');
    updateNotifyDot();
  }
  function updateNotifyDot() {
    var unread = E.scopeNotifications().filter(function (n) { return !n.closed && !n.read; }).length;
    $('#notify-dot').classList.toggle('hidden', unread === 0);
  }
  function render() {
    renderNav();
    var v = $('#view');
    if (!E.canRead(S.page)) {
      v.innerHTML = head(NAV.find(function (x) { return x.k === S.page; }).label, '权限受限') +
        '<div class="no-perm"><b>当前角色无权访问该模块</b>按部门权限矩阵，' + h(E.ROLES[E.getRole()].name) + ' 不开放此模块。<br>可用顶部「角色」切换后验收其他部门。</div>';
      return;
    }
    var fn = PAGES[S.page] || PAGES.home;
    v.innerHTML = fn();
    if (S.page === 'ai' && S.aiAnswer) { /* ai 内容已在渲染函数内处理 */ }
  }
  function go(page) {
    S.page = page; closeModal(); closeDrawer(); render();
    try { if (location.hash !== '#' + page) history.replaceState(null, '', '#' + page); } catch (e) { }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ---------------- 各页面 ---------------- */
  var PAGES = {};

  PAGES.home = function () {
    var m = E.metrics(), role = E.getRole(), rn = E.ROLES[role];
    var st = '';
    if (role === 'sales') st = stat('我的客户', m.customers, '绑定客户档案数') + stat('我的订单', m.orders, '权限范围内') + stat('订单金额', E.money(m.amount), '近 3 年累计') + stat('待跟进回款', E.money(m.receivables - m.paid), '财务回传口径');
    else if (role === 'warehouse') st = stat('待发货订单', E.openOrders().length, '已下发未发货') + stat('12h 超时', m.overdue, '需立即处理', true) + stat('发货单', E.db().shipments.length, '累计') + stat('库存合计', m.inventory, '各物料数量');
    else if (role === 'finance') st = stat('应收合计', E.money(m.receivables), '订单流转生成') + stat('已回款', E.money(m.paid), '结算完成') + stat('其他费用', E.money(m.expenses), '独立录入') + stat('待回款', E.money(m.receivables - m.paid), '跟进中');
    else if (role === 'tech') st = stat('服务记录', m.services, '我负责的客户') + stat('问题反馈', m.feedbacks, '提交总经办') + stat('实验申请', m.experiments, '含在途') + stat('回传报告', m.reports, '实验室回传');
    else if (role === 'lab') st = stat('实验申请', E.db().experiments.length, '队列') + stat('待出报告', E.db().experiments.filter(function (e) { return e.status !== '已出报告'; }).length, '进行中') + stat('已出报告', E.db().reports.length, '回传技术服务+销售') + stat('客户数', E.db().customers.length, '关联客户');
    else if (role === 'production') st = stat('生产记录', E.db().production.length, '累计') + stat('入库记录', E.db().inbound.length, '材料入库') + stat('库存合计', m.inventory, '各物料数量') + stat('订单需求', m.orders, '只读');
    else st = stat('订单总数', E.db().orders.length, '全量') + stat('客户总数', E.db().customers.length, '全量') + stat('12h 超时', m.overdue, '重点关注', true) + stat('订单金额', E.money(E.db().orders.reduce(function (s, o) { return s + o.amount; }, 0)), '全量累计');

    var over = E.reminderStats().over.slice(0, 5);
    var remindHtml = over.length ? over.map(function (x) {
      return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(x.order.id) + ' · ' + h(x.customer ? x.customer.name : '') + ' ' + badge(x.hours >= 24 ? '严重超时' : '超时', 'red') + '</div>' +
        '<div class="li-d">起算 ' + E.fmt(x.order.approvedAt) + ' · 已 ' + x.hours.toFixed(1) + ' 小时 · ' + E.STATUS[x.order.status].label + ' · 销售 ' + h(uName(x.order.salesId)) + '</div></div>' +
        '<div class="li-r">' + btn('查看', 'order-detail', x.order.id) + '</div></div>';
    }).join('') : '<div class="empty"><b>暂无超时订单</b>所有已下发订单均在 ' + E.db().settings.reminderHours + ' 小时内完成发货</div>';

    var notes = E.scopeNotifications().slice(0, 6);
    var noteHtml = notes.length ? notes.map(function (n) {
      return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(n.content) + '</div><div class="li-d">' + E.fmt(n.at) + ' · ' + h(n.kind === 'reminder' ? '超时提醒' : n.kind === 'backflow' ? '状态回传' : n.kind === 'flow' ? '流程通知' : n.kind === 'digest' ? '汇总' : '通知') + (n.closed ? ' · 已关闭' : '') + '</div></div></div>';
    }).join('') : '<div class="empty">暂无通知</div>';

    var logs = E.db().auditLogs.slice(0, 5);
    var logHtml = logs.map(function (a) {
      return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(a.action) + ' · ' + h(a.target) + '</div><div class="li-d">' + h(uName(a.by)) + '（' + h(E.ROLES[a.role] ? E.ROLES[a.role].name : a.role) + '） · ' + E.fmt(a.at) + (a.after ? ' · ' + h(a.before) + ' → ' + h(a.after) : '') + '</div></div></div>';
    }).join('');

    return head('工作台', rn.name + ' · ' + rn.desc + '　|　数据域：' + E.PERMS[role].scope,
      btn('立即巡检超时', 'scan', null, null, 'ghost')) +
      '<div class="stats">' + st + '</div>' +
      '<div class="grid-2">' +
      card('12 小时超时提醒', remindHtml + '<div class="divider"></div><div class="hint">起算点：订单「审核通过并下发仓库」；分级 12h 提醒仓库+销售、24h 升级总经办、36h+ 每日汇总。发货后自动关闭。</div>',
        E.canRead('reminders') ? btn('超时看板', 'nav', 'reminders') : '', true) +
      card('最新通知与回传', noteHtml, btn('通知中心', 'notify'), true) +
      '</div>' +
      card('最近操作（审计日志只增不改不删）', logHtml, E.canRead('audit') ? btn('全部日志', 'nav', 'audit') : '', true) +
      '<div class="note-box">当前为前端交互演示系统：数据存于本机浏览器 localStorage，接口与云端实现一致。顶部「角色」可切换 11 种部门身份，用于逐部门验收权限矩阵与数据流转。</div>';
  };

  PAGES.customers = function () {
    var canCreate = E.canPoint('customers.create');
    var canUpdate = E.canPoint('customers.update');
    var canAssign = E.canPoint('customers.assign');
    var kw = (S.filter.custKw || '').toLowerCase();
    var st = S.filter.custActive || '';
    var rows = E.scopeCustomers().filter(function (c) {
      if (st === 'on' && !c.isActive) return false;
      if (st === 'off' && c.isActive) return false;
      return !kw || (c.code + c.name + c.industry + (c.contactName || '') + (c.tags || '')).toLowerCase().indexOf(kw) >= 0;
    });
    var cols = [
      { label: '客户编号', key: 'code', cls: 'mono', render: function (c) { return lk(c.code, 'customer-detail', c.id); } },
      { label: '客户名称', key: 'name', render: function (c) { return h(c.name) + (c.tags ? ' ' + badge(c.tags, 'blue') : ''); } },
      { label: '分类', key: 'industry' },
      { label: '联系人', key: 'contactName', render: function (c) { return h(c.contactName || '—') + (c.phone ? '<div class="muted mono" style="font-size:11px">' + h(c.phone) + '</div>' : ''); } },
      { label: '负责人（销售 / 技术服务）', key: 'salesId', render: function (c) { return h(uName(c.salesId)) + '<div class="muted" style="font-size:11px">' + h(uName(c.techId)) + '</div>'; } },
      { label: '状态', key: 'isActive', render: function (c) { return c.isActive ? badge('启用', 'green') : badge('停用', 'gray'); } },
      { label: '建档时间', key: 'createdAt', cls: 'num', render: function (c) { return h(E.fmtD(c.createdAt)) + (E.archived(c.createdAt) ? ' ' + badge('归档', 'gray') : ''); } },
      { label: '操作', key: 'x', render: function (c) {
        var html = btn('详情', 'customer-detail', c.id);
        if (canUpdate) html += ' ' + btn('编辑', 'customer-edit', c.id);
        if (canAssign) html += ' ' + btn('改派', 'customer-reassign', c.id);
        if (canUpdate) html += ' ' + btn(c.isActive ? '停用' : '启用', 'customer-toggle', c.id, null, c.isActive ? 'danger' : 'sec');
        return html;
      } }
    ];
    var scopeInfo = '数据范围：' + h(E.SCOPES[E.myScope()].label) + '（' + h(E.ROLES[E.getRole()].name) + '）';
    return head('客户档案', '字段与真实系统 M1 对齐：唯一编号、联系人、销售/技术服务绑定、归属历史、指定授权；' + scopeInfo,
      badge('真实已交付 · M1', 'green') + ' ' + (canCreate ? btn('新建客户档案', 'customer-new') : '') + btn('导出', 'export-customers', null, null, 'sec')) +
      '<div class="card"><div class="card-body"><div class="filters">' +
      '<div class="fld"><label>关键词</label><input data-f="custKw" value="' + escAttr(S.filter.custKw || '') + '" placeholder="编号 / 名称 / 分类 / 联系人"></div>' +
      '<div class="fld"><label>状态</label><select data-f="custActive">' +
      '<option value="">全部状态</option><option value="on"' + (st === 'on' ? ' selected' : '') + '>启用</option><option value="off"' + (st === 'off' ? ' selected' : '') + '>停用</option>' +
      '</select></div></div></div></div>' +
      card('客户列表（' + rows.length + '）', table(cols, rows), '', true);
  };

  PAGES.orders = function () {
    var f = S.filter;
    var rows = E.scopeOrders().filter(function (o) {
      if (f.ordStatus && o.status !== f.ordStatus) return false;
      if (f.ordCustomer && o.customerId !== f.ordCustomer) return false;
      if (f.ordKw && (o.id + cName(o.customerId)).toLowerCase().indexOf(String(f.ordKw).toLowerCase()) < 0) return false;
      if (f.ordFrom && o.createdAt < new Date(f.ordFrom + 'T00:00:00').getTime()) return false;
      if (f.ordTo && o.createdAt > new Date(f.ordTo + 'T23:59:59').getTime()) return false;
      return true;
    }).sort(function (a, b) { return b.createdAt - a.createdAt; });
    var custOpts = opts(E.scopeCustomers().map(function (c) { return { v: c.id, l: c.name }; }), '全部客户');
    var stOpts = opts(Object.keys(E.STATUS).map(function (k) { return { v: k, l: E.STATUS[k].label }; }), '全部状态');
    var cols = [
      { label: '订单号', key: 'id', cls: 'mono', render: function (o) { return lk(o.id, 'order-detail', o.id); } },
      { label: '客户', key: 'customerId', render: function (o) { return h(cName(o.customerId)); } },
      { label: '销售', key: 'salesId', render: function (o) { return h(uName(o.salesId)); } },
      { label: '金额', key: 'amount', cls: 'num', render: function (o) { return h(E.money(o.amount)); } },
      { label: '状态', key: 'status', render: function (o) { return tagOf(o.status); } },
      { label: '下发时间', key: 'approvedAt', cls: 'num', render: function (o) { return o.approvedAt ? h(E.fmt(o.approvedAt)) : '<span class="muted">—</span>'; } },
      { label: '超时', key: 'od', render: function (o) {
        if (!o.approvedAt || E.shipmentOf(o.id) || ['approved', 'producing', 'ready'].indexOf(o.status) < 0) return '<span class="muted">—</span>';
        var hr = E.overdueHours(o); return hr >= E.db().settings.reminderHours ? badge(hr.toFixed(1) + 'h 超时', 'red') : badge(hr.toFixed(1) + 'h', 'amber');
      } },
      { label: '操作', key: 'x', render: function (o) { return btn('详情 / 流转', 'order-detail', o.id); } }
    ];
    var filterHtml = '<div class="filters">' +
      fld('关键词', 'x', 'text', f.ordKw || '', { ph: '订单号 / 客户', attr: 'data-f="ordKw"' }) +
      fld('客户', 'x', 'select', f.ordCustomer || '', { options: custOpts, attr: 'data-f="ordCustomer"' }) +
      fld('状态', 'x', 'select', f.ordStatus || '', { options: stOpts, attr: 'data-f="ordStatus"' }) +
      fld('起始日期', 'x', 'date', f.ordFrom || '', { attr: 'data-f="ordFrom"' }) +
      fld('截止日期', 'x', 'date', f.ordTo || '', { attr: 'data-f="ordTo"' }) +
      '<button class="btn sec" data-act="clear-filter" data-val="ord">重置</button></div>';
    return head('订单管理', '销售下单 → 自动流转生产与仓库；状态与物流每次变更均回传销售（R2 / R5）',
      (E.canWrite('orders') ? btn('新建订单', 'order-new') : '') + btn('导出', 'export-orders', null, null, 'sec')) +
      '<div class="card"><div class="card-body">' + filterHtml + '</div></div>' +
      card('订单列表（' + rows.length + '）', table(cols, rows), '', true) +
      '<div class="note-box">订单状态机：草稿 → 待审核 → 已下发 → 生产中 → 待发货 → 已发货 → 物流在途 → 已签收 → 已完成；分支：已取消 / 异常挂起（挂起期间暂停超时计时）。点击订单可推进状态、查看回传与物流轨迹。</div>';
  };

  PAGES.production = function () {
    var keys = ['inbound', 'production', 'inventory'], labels = ['材料入库', '生产记录', '库存'];
    var t = curTab('production', keys), can = E.canWrite('production');
    var body = '', actions = '';
    if (t === 'inbound') {
      actions = can ? btn('登记材料入库', 'inbound-new') : '';
      body = table([
        { label: '入库单号', key: 'id', cls: 'mono' },
        { label: '物料', key: 'productId', render: function (r) { return h(E.product(r.productId).name); } },
        { label: '数量', key: 'qty', cls: 'num', render: function (r) { return h(r.qty + ' ' + E.product(r.productId).unit); } },
        { label: '供应商', key: 'supplier' },
        { label: '入库时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.db().inbound.slice().sort(function (a, b) { return b.at - a.at; }));
    } else if (t === 'production') {
      actions = can ? btn('新增生产记录', 'prod-new') : '';
      body = table([
        { label: '生产单号', key: 'id', cls: 'mono' },
        { label: '关联订单', key: 'orderId', cls: 'mono', render: function (r) { return lk(r.orderId, 'order-detail', r.orderId); } },
        { label: '产品', key: 'productId', render: function (r) { return h(E.product(r.productId).name); } },
        { label: '数量', key: 'qty', cls: 'num' },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '完成' ? 'green' : 'amber'); } },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '负责人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.db().production.slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      body = table([
        { label: '物料编码', key: 'productId', cls: 'mono' },
        { label: '物料名称', key: 'productId', render: function (r) { return h(E.product(r.productId).name); } },
        { label: '单价', key: 'productId', cls: 'num', render: function (r) { return h(E.money(E.product(r.productId).price)); } },
        { label: '当前库存', key: 'qty', cls: 'num', render: function (r) { return h(r.qty + ' ' + E.product(r.productId).unit); } },
        { label: '更新时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作', key: 'x', render: function (r) { return can ? btn('盘点调整', 'inv-adjust', r.productId) : ''; } }
      ], E.db().inventory);
    }
    return head('生产作业', '材料入库 / 生产记录 / 库存，一条链路可追溯（R3）', actions) +
      tabs('production', keys, labels) + card(labels[keys.indexOf(t)], body, '', true);
  };

  PAGES.warehouse = function () {
    var keys = ['pending', 'shipments', 'logistics'], labels = ['待发货订单', '发货单', '物流记录'];
    var t = curTab('warehouse', keys), can = E.canWrite('warehouse');
    var body = '', actions = '';
    if (t === 'pending') {
      var pend = E.openOrders().sort(function (a, b) { return (a.approvedAt || 0) - (b.approvedAt || 0); });
      body = table([
        { label: '订单号', key: 'id', cls: 'mono', render: function (o) { return lk(o.id, 'order-detail', o.id); } },
        { label: '客户', key: 'customerId', render: function (o) { return h(cName(o.customerId)); } },
        { label: '状态', key: 'status', render: function (o) { return tagOf(o.status); } },
        { label: '下发时间', key: 'approvedAt', cls: 'num', render: function (o) { return h(E.fmt(o.approvedAt)); } },
        { label: '已等待', key: 'h', render: function (o) { var hr = E.overdueHours(o); return hr >= E.db().settings.reminderHours ? badge(hr.toFixed(1) + 'h 超时', 'red') : badge(hr.toFixed(1) + 'h', 'amber'); } },
        { label: '对应销售', key: 'salesId', render: function (o) { return h(uName(o.salesId)); } },
        { label: '操作', key: 'x', render: function (o) { return (can ? btn('登记发货', 'ship-open', o.id) : '') + ' ' + btn('详情', 'order-detail', o.id); } }
      ], pend, '当前没有待发货订单');
    } else if (t === 'shipments') {
      body = table([
        { label: '发货单号', key: 'id', cls: 'mono' },
        { label: '关联订单', key: 'orderId', cls: 'mono', render: function (r) { return lk(r.orderId, 'order-detail', r.orderId); } },
        { label: '客户', key: 'orderId', render: function (r) { var o = E.order(r.orderId); return h(o ? cName(o.customerId) : ''); } },
        { label: '承运商', key: 'carrier' },
        { label: '运单号', key: 'trackingNo', cls: 'mono' },
        { label: '发货时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.db().shipments.slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      actions = can ? btn('追加物流轨迹', 'logistics-new') : '';
      body = table([
        { label: '轨迹编号', key: 'id', cls: 'mono' },
        { label: '关联订单', key: 'orderId', cls: 'mono', render: function (r) { return lk(r.orderId, 'order-detail', r.orderId); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已签收' ? 'green' : 'info'); } },
        { label: '位置', key: 'location' },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '录入人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.db().logistics.slice().sort(function (a, b) { return b.at - a.at; }));
    }
    return head('发货与物流', '仓库按订单发货 + 12 小时超时提醒；物流状态自动回传销售（R3 / R4 / R5）', actions) +
      tabs('warehouse', keys, labels) + card(labels[keys.indexOf(t)], body, '', true);
  };

  PAGES.finance = function () {
    var keys = ['orders', 'expenses'], labels = ['订单财务数据', '其他费用（独立录入）'];
    var t = curTab('finance', keys), can = E.canWrite('finance');
    var m = E.metrics(), body = '', actions = '';
    if (t === 'orders') {
      body = '<div class="stats" style="margin-bottom:16px">' + stat('应收合计', E.money(m.receivables), '订单流转生成') + stat('已回款', E.money(m.paid), '结算完成') + stat('待回款', E.money(m.receivables - m.paid), '跟进中') + '</div>';
      body += table([
        { label: '财务条目', key: 'id', cls: 'mono' },
        { label: '关联订单', key: 'orderId', cls: 'mono', render: function (r) { return lk(r.orderId, 'order-detail', r.orderId); } },
        { label: '客户', key: 'orderId', render: function (r) { var o = E.order(r.orderId); return h(o ? cName(o.customerId) : ''); } },
        { label: '类型', key: 'type' },
        { label: '金额', key: 'amount', cls: 'num', render: function (r) { return h(E.money(r.amount)); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已回款' ? 'green' : 'amber'); } },
        { label: '生成时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作', key: 'x', render: function (r) { return can && r.status !== '已回款' ? btn('确认回款', 'pay', r.id) : ''; } }
      ], E.scopeFinance().slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      actions = can ? btn('录入其他费用', 'expense-new') : '';
      body = table([
        { label: '费用单号', key: 'id', cls: 'mono' },
        { label: '费用类型', key: 'category', render: function (r) { return badge(r.category, 'blue'); } },
        { label: '金额', key: 'amount', cls: 'num', render: function (r) { return h(E.money(r.amount)); } },
        { label: '归属部门', key: 'dept' },
        { label: '发生日期', key: 'at', cls: 'num', render: function (r) { return h(E.fmtD(r.at)); } },
        { label: '备注', key: 'note' },
        { label: '录入人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.scopeExpenses().slice().sort(function (a, b) { return b.at - a.at; }));
    }
    return head('财务与费用', '订单数据自动流转财务；其他费用可独立录入、不依赖订单（R6）', actions) +
      tabs('finance', keys, labels) + card(labels[keys.indexOf(t)], body, '', false);
  };

  PAGES.services = function () {
    var keys = ['svc', 'fb', 'exp', 'rpt'], labels = ['服务情况上传', '产品问题 / 需求反馈', '实验申请', '实验报告回传'];
    var t = curTab('services', keys), can = E.canWrite('services'), isTech = E.getRole() === 'tech';
    var body = '', actions = '';
    if (t === 'svc') {
      actions = can ? btn('上传服务情况', 'service-new') : '';
      body = table([
        { label: '记录编号', key: 'id', cls: 'mono' },
        { label: '客户', key: 'customerId', render: function (r) { return h(cName(r.customerId)); } },
        { label: '技术服务', key: 'techId', render: function (r) { return h(uName(r.techId)); } },
        { label: '服务内容', key: 'content', render: function (r) { return '<span title="' + escAttr(r.content) + '">' + h(String(r.content).slice(0, 34)) + (String(r.content).length > 34 ? '…' : '') + '</span>'; } },
        { label: '附件', key: 'attachment', render: function (r) { return r.attachment ? badge(r.attachment, 'blue') : '<span class="muted">—</span>'; } },
        { label: '回传销售', key: 'salesId', render: function (r) { return r.sentToSales ? badge('已回传 ' + uName(r.salesId), 'green') : badge('待回传', 'amber'); } },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作', key: 'x', render: function (r) { return (!r.sentToSales && isTech) ? btn('回传销售', 'service-send', r.id) : ''; } }
      ], E.scopeServices().slice().sort(function (a, b) { return b.at - a.at; }));
    } else if (t === 'fb') {
      actions = can ? btn('提交反馈至总经办', 'feedback-new') : '';
      body = table([
        { label: '反馈编号', key: 'id', cls: 'mono' },
        { label: '客户', key: 'customerId', render: function (r) { return h(cName(r.customerId)); } },
        { label: '类型', key: 'type', render: function (r) { return badge(r.type, r.type === '产品问题' ? 'red' : 'info'); } },
        { label: '内容', key: 'content', render: function (r) { return '<span title="' + escAttr(r.content) + '">' + h(String(r.content).slice(0, 32)) + '…</span>'; } },
        { label: '紧急度', key: 'urgency', render: function (r) { return badge(r.urgency, r.urgency === '高' ? 'red' : 'amber'); } },
        { label: '提交至', key: 'x', render: function () { return badge('总经办', 'blue'); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已处理' ? 'green' : 'amber'); } },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmtD(r.at)); } },
        { label: '操作', key: 'y', render: function (r) { return (E.getRole() === 'gm' || E.getRole() === 'root') && r.status !== '已处理' ? btn('处理', 'feedback-handle', r.id) : ''; } }
      ], E.scopeFeedbacks().slice().sort(function (a, b) { return b.at - a.at; }));
    } else if (t === 'exp') {
      actions = can ? btn('提交实验申请', 'experiment-new') : '';
      body = table([
        { label: '实验编号', key: 'id', cls: 'mono' },
        { label: '客户', key: 'customerId', render: function (r) { return h(cName(r.customerId)); } },
        { label: '样品', key: 'sample' },
        { label: '实验目的', key: 'purpose' },
        { label: '提交至', key: 'x', render: function () { return badge('实验室', 'blue'); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已出报告' ? 'green' : 'amber'); } },
        { label: '提交人', key: 'by', render: function (r) { return h(uName(r.by)); } },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmtD(r.at)); } }
      ], E.scopeExperiments().slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      body = table([
        { label: '报告编号', key: 'id', cls: 'mono' },
        { label: '关联实验', key: 'experimentId', cls: 'mono' },
        { label: '报告文件', key: 'file', render: function (r) { return badge(r.file, 'blue'); } },
        { label: '结论摘要', key: 'summary', render: function (r) { return '<span title="' + escAttr(r.summary) + '">' + h(String(r.summary).slice(0, 38)) + '…</span>'; } },
        { label: '回传对象', key: 'sentTo', render: function (r) { return h((r.sentTo || []).map(uName).join(' + ')); } },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmtD(r.at)); } }
      ], E.scopeReports().slice().sort(function (a, b) { return b.at - a.at; }));
    }
    return head('技术服务', '服务情况回传对应客户的销售；产品问题/需求提交总经办；实验提交实验室（R7 / R8）', actions) +
      tabs('services', keys, labels) + card(labels[keys.indexOf(t)], body, '', true);
  };

  PAGES.lab = function () {
    var keys = ['queue', 'reports'], labels = ['实验申请队列', '报告管理'];
    var t = curTab('lab', keys), can = E.canWrite('lab');
    var body = '', actions = '';
    if (t === 'queue') {
      body = table([
        { label: '实验编号', key: 'id', cls: 'mono' },
        { label: '客户', key: 'customerId', render: function (r) { return h(cName(r.customerId)); } },
        { label: '样品', key: 'sample' },
        { label: '实验目的', key: 'purpose' },
        { label: '提交技术服务', key: 'by', render: function (r) { return h(uName(r.by)); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已出报告' ? 'green' : 'amber'); } },
        { label: '提交时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作', key: 'x', render: function (r) { return (can && r.status !== '已出报告') ? btn('上传报告', 'report-new', r.id) : ''; } }
      ], E.scopeExperiments().slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      actions = can ? btn('上传实验报告', 'report-new') : '';
      body = table([
        { label: '报告编号', key: 'id', cls: 'mono' },
        { label: '关联实验', key: 'experimentId', cls: 'mono' },
        { label: '报告文件', key: 'file', render: function (r) { return badge(r.file, 'blue'); } },
        { label: '结论摘要', key: 'summary' },
        { label: '回传技术服务 + 销售', key: 'sentTo', render: function (r) { return h((r.sentTo || []).map(uName).join(' + ')); } },
        { label: '上传时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } }
      ], E.scopeReports().slice().sort(function (a, b) { return b.at - a.at; }));
    }
    return head('实验室', '接收技术服务提交的实验，报告自动回传技术服务与对应客户的销售（R8）', actions) +
      tabs('lab', keys, labels) + card(labels[keys.indexOf(t)], body, '', true);
  };

  PAGES.deptRecords = function () {
    var isGm = E.getRole() === 'gm' || E.getRole() === 'root';
    var keys = isGm ? ['records', 'feedbacks'] : ['records'], labels = isGm ? ['部门业务记录', '反馈处理（总经办）'] : ['部门业务记录'];
    var t = curTab('deptRecords', keys), can = E.canWrite('deptRecords');
    var body = '', actions = '';
    if (t === 'feedbacks') {
      body = table([
        { label: '反馈编号', key: 'id', cls: 'mono' },
        { label: '客户', key: 'customerId', render: function (r) { return h(cName(r.customerId)); } },
        { label: '类型', key: 'type', render: function (r) { return badge(r.type, r.type === '产品问题' ? 'red' : 'info'); } },
        { label: '内容', key: 'content' },
        { label: '期望', key: 'expect' },
        { label: '紧急度', key: 'urgency', render: function (r) { return badge(r.urgency, r.urgency === '高' ? 'red' : 'amber'); } },
        { label: '状态', key: 'status', render: function (r) { return badge(r.status, r.status === '已处理' ? 'green' : 'amber'); } },
        { label: '操作', key: 'x', render: function (r) { return r.status !== '已处理' ? btn('标记已处理', 'feedback-handle', r.id) : ''; } }
      ], E.db().feedbacks.slice().sort(function (a, b) { return b.at - a.at; }));
    } else {
      actions = can ? btn('新增业务记录', 'deptrec-new') : '';
      body = table([
        { label: '记录编号', key: 'id', cls: 'mono' },
        { label: '部门', key: 'dept', render: function (r) { return badge(r.dept, 'blue'); } },
        { label: '分类', key: 'category' },
        { label: '内容', key: 'content' },
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '录入人', key: 'by', render: function (r) { return h(uName(r.by)); } }
      ], E.scopeDeptRecords().slice().sort(function (a, b) { return b.at - a.at; }));
    }
    return head('部门业务记录', '宣传部 / 人事 / 行政 / 总经办各自的数据域，按部门与分类隔离（R9）', actions) +
      tabs('deptRecords', keys, labels) + card(labels[keys.indexOf(t)], body, '', true);
  };

  PAGES.reminders = function () {
    var rs = E.reminderStats(), m = E.metrics();
    var rows = rs.all.map(function (x) { return x; });
    var nt = E.db().notifications.filter(function (n) { return n.kind === 'reminder'; }).slice(0, 30);
    var scan = E.db().scanLogs.slice(0, 6);
    return head('12 小时超时看板', '起算点：订单「审核通过并下发仓库」；分级提醒、去重关闭、发货自动闭环（R4 / P3）',
      btn('立即巡检', 'scan', null, null, 'ghost')) +
      '<div class="stats">' + stat('待发货订单', rs.all.length, '已下发未发货') + stat('12h 超时', rs.over.length, '触发提醒', true) + stat('24h 严重超时', rs.critical.length, '升级总经办', true) + stat('提醒记录', nt.length, '含已关闭') + '</div>' +
      card('超时明细（按等待时长排序）', table([
        { label: '订单号', key: 'id', cls: 'mono', render: function (x) { return lk(x.order.id, 'order-detail', x.order.id); } },
        { label: '客户', key: 'c', render: function (x) { return h(x.customer ? x.customer.name : ''); } },
        { label: '状态', key: 's', render: function (x) { return tagOf(x.order.status); } },
        { label: '下发时间', key: 'a', cls: 'num', render: function (x) { return h(E.fmt(x.order.approvedAt)); } },
        { label: '已等待', key: 'h', cls: 'num', render: function (x) { return h(x.hours.toFixed(1) + ' h'); } },
        { label: '提醒级别', key: 'lv', render: function (x) { return x.hours >= 36 ? badge('36h+ 汇总级', 'red') : x.hours >= 24 ? badge('24h 严重', 'red') : x.hours >= rs.hours ? badge('12h 提醒', 'amber') : badge('未超时', 'green'); } },
        { label: '责任销售', key: 's2', render: function (x) { return h(uName(x.order.salesId)); } },
        { label: '操作', key: 'x', render: function (x) { return E.canWrite('warehouse') ? btn('登记发货', 'ship-open', x.order.id) : ''; } }
      ], rows, '当前没有待发货订单'), '', true) +
      '<div class="grid-2">' +
      card('提醒记录（去重键：订单 + 级别）', nt.length ? nt.map(function (n) {
        return '<div class="list-item"><div class="li-b"><div class="li-t">' + badge(n.level === 'normal12' ? '12h' : n.level === 'critical24' ? '24h' : '36h+', 'red') + ' ' + h(n.content) + '</div><div class="li-d">推送给 ' + h(uName(n.to)) + ' · ' + E.fmt(n.at) + (n.closed ? ' · 已关闭（' + h(n.closeReason) + '）' : ' · 生效中') + '</div></div></div>';
      }).join('') : '<div class="empty">暂无提醒记录</div>', '', true) +
      card('巡检日志', scan.length ? scan.map(function (s) {
        return '<div class="list-item"><div class="li-b"><div class="li-t">巡检完成 · 命中 ' + s.hit + ' / 发送 ' + s.sent + ' / 跳过 ' + s.skipped + '</div><div class="li-d">' + E.fmt(s.at) + ' · 口径 ' + s.hours + ' 小时</div></div></div>';
      }).join('') : '<div class="empty">尚无巡检记录</div>', '', true) +
      '</div>' +
      '<div class="note-box warn">演示环境每 60 秒执行一次巡检（等价于云端每小时自动化任务），口径仍为 12 小时。分级：12h 通知仓库负责人 + 对应销售；24h 升级总经办；36h+ 每日汇总不逐单轰炸；生成发货单后自动关闭该订单全部提醒。</div>';
  };

  PAGES.query = function () {
    var types = [
      { v: 'orders', l: '订单' }, { v: 'customers', l: '客户档案' }, { v: 'services', l: '技术服务记录' },
      { v: 'shipments', l: '发货单' }, { v: 'logistics', l: '物流记录' }, { v: 'finance', l: '财务条目' },
      { v: 'expenses', l: '其他费用' }, { v: 'feedbacks', l: '产品问题/需求反馈' }, { v: 'experiments', l: '实验申请' },
      { v: 'reports', l: '实验报告' }, { v: 'deptRecords', l: '部门业务记录' }, { v: 'notifications', l: '通知/回传' }, { v: 'auditLogs', l: '审计日志' }
    ];
    var f = S.filter;
    var custOpts = opts(E.scopeCustomers().map(function (c) { return { v: c.id, l: c.name }; }), '全部客户');
    var deptOpts = opts(['销售部', '生产部', '仓库', '财务部', '技术服务', '实验室', '宣传部', '人事', '行政', '总经办'], '全部部门');
    var fc = '<div class="filters">' +
      fld('数据类型', 'x', 'select', f.qType || 'orders', { options: types, attr: 'data-f="qType"' }) +
      fld('客户', 'x', 'select', f.qCustomer || '', { options: custOpts, attr: 'data-f="qCustomer"' }) +
      fld('部门', 'x', 'select', f.qDept || '', { options: deptOpts, attr: 'data-f="qDept"' }) +
      fld('起始日期', 'x', 'date', f.qFrom || '', { attr: 'data-f="qFrom"' }) +
      fld('截止日期', 'x', 'date', f.qTo || '', { attr: 'data-f="qTo"' }) +
      fld('关键词', 'x', 'text', f.qKw || '', { ph: '编号 / 内容', attr: 'data-f="qKw"' }) +
      '<button class="btn" data-act="query-run">筛选</button><button class="btn sec" data-act="clear-filter" data-val="q">重置</button></div>';
    var res = S.queryRows;
    var resultHtml = res ? card('筛选结果（' + res.rows.length + ' 行）', (res.denied ? '<div class="note-box danger" style="margin-bottom:12px">按部门权限矩阵，' + h(res.denied) + ' 无权调取「' + h((types.find(function (t) { return t.v === (S.filter.qType || 'orders'); }) || {}).l) + '」数据。切换角色后可继续验收。</div>' : '') + table(res.cols, res.rows, '无符合条件的记录，可放宽条件重试'),
      btn('导出 CSV', 'query-export', null, null, 'sec'), true) :
      '<div class="note-box">选择数据类型与筛选条件后点击「筛选」。所有结果先按当前角色权限矩阵过滤，再进行条件筛选；导出动作写入审计日志。默认查询窗口为最近 36 个月，更早数据标注「归档」。</div>';
    return head('分类调取', '按客户 / 订单 / 时间 / 部门 / 状态 / 关键词多维组合筛选，结果按权限隔离并可导出（R10 / R12）') +
      '<div class="card"><div class="card-body">' + fc + '</div></div>' + resultHtml;
  };

  PAGES.ai = function () {
    var m = E.metrics();
    var bars = Object.keys(m.statusDist).map(function (k) {
      var v = m.statusDist[k], pct = Math.round(v / Math.max(1, m.orders) * 100);
      return '<div class="bar-row"><span>' + h(E.STATUS[k] ? E.STATUS[k].label : k) + '</span><div class="bar-bg"><div class="bar-fi" style="width:' + pct + '%"></div></div><span class="bv">' + v + ' 单</span></div>';
    }).join('') || '<div class="empty">当前角色无订单数据</div>';
    var kpis = '<div class="stats">' +
      stat('可见订单', m.orders, E.PERMS[E.getRole()].scope) +
      stat('订单金额', E.money(m.amount), '权限范围内') +
      stat('发货及时率', m.onTimeRate.toFixed(1) + '%', '1 - 超时/已下发') +
      stat('超时订单', m.overdue, '12h 口径', true) + '</div>';
    var chips = ['分析上月发货超时原因', '查客户近 3 年订单与服务汇总', '本月费用结构', '产品问题 TOP', '实验转化率', '回款情况'];
    var ans = S.aiAnswer ? '<div class="ai-answer">' +
      '<div class="ai-sec"><h4>结论</h4><p>' + h(S.aiAnswer.conclusion) + '</p></div>' +
      '<div class="ai-sec"><h4>数据依据</h4><p>' + h(S.aiAnswer.basis) + '</p></div>' +
      '<div class="ai-sec"><h4>可执行建议</h4><p>' + h(S.aiAnswer.advice) + '</p></div></div>' : '';
    return head('AI 数据分析', '固定看板 + 自然语言问数，输出结论 / 依据 / 建议三段式；严格按当前角色数据域裁剪（R11）') +
      kpis +
      '<div class="grid-2">' +
      card('订单状态分布', '<div class="bars">' + bars + '</div>', '', false, '按当前角色可见订单统计') +
      card('能力说明', '<div class="hint">分析全部基于本机真实业务数据计算，不臆造数字；无数据时明确返回「当前权限范围内无相关数据」。问数记录提问人、角色、时间与命中范围，写入审计日志。用不同角色问同一问题，结果会随权限裁剪。</div>', '', false) +
      '</div>' +
      '<div class="card ai-box"><div class="card-head"><h3>自然语言问数</h3><span class="ch-sub">试试下面的快捷问题</span></div><div class="card-body">' +
      '<div class="ai-ask"><input id="ai-q" value="' + escAttr(S.aiQ || '') + '" placeholder="例如：分析上月发货超时原因 / 查某客户近 3 年汇总"><button class="btn" data-act="ai-ask">分析</button></div>' +
      '<div class="chips">' + chips.map(function (c) { return '<button class="chip" data-act="ai-chip" data-val="' + escAttr(c) + '">' + h(c) + '</button>'; }).join('') + '</div>' + ans + '</div></div>';
  };

  PAGES.audit = function () {
    var rows = E.db().auditLogs;
    return head('审计日志', '字段与真实系统 AuditLog 对齐：账号、时间、动作、对象类型/编号、字段前后值、结果；只增不改不删',
      badge('真实已交付 · M1', 'green') + ' ' + btn('导出', 'export-audit', null, null, 'sec')) +
      card('操作记录（' + rows.length + '）', table([
        { label: '时间', key: 'at', cls: 'num', render: function (r) { return h(E.fmt(r.at)); } },
        { label: '操作人', key: 'by', render: function (r) { return h(uName(r.by)) + '<div class="muted" style="font-size:11px">' + h(E.user(r.by).email || '') + '</div>'; } },
        { label: '角色', key: 'role', render: function (r) { return badge(E.ROLES[r.role] ? E.ROLES[r.role].name : r.role, 'blue'); } },
        { label: '动作', key: 'action' },
        { label: '对象', key: 'target', render: function (r) { return '<span class="mono">' + h(r.objectType || '—') + '</span>' + (r.objectId ? '<div class="muted mono" style="font-size:11px">' + h(String(r.objectId).slice(0, 12)) + '</div>' : ''); } },
        { label: '字段', key: 'field' },
        { label: '变更前', key: 'before' },
        { label: '变更后', key: 'after' },
        { label: '结果', key: 'result', render: function (r) { return badge(r.result || '成功', (r.result || '成功') === '成功' ? 'green' : 'red'); } }
      ], rows), '', true);
  };

  PAGES.settings = function () {
    var s = E.db().settings;
    var pm = Object.keys(E.ROLES).map(function (r) {
      return '<div class="perm-cell"><b>' + h(E.ROLES[r].name) + '</b><p>数据域：' + h(E.PERMS[r].scope) + '<br>可写模块：' + h(E.PERMS[r].write.join('、') || '无') + '</p></div>';
    }).join('');
    return head('系统设置', '口径配置、权限矩阵复核与演示数据管理（仅系统管理员）') +
      '<div class="grid-2">' +
      card('业务口径', '<div data-form="settings">' +
        fld('超时提醒阈值（小时）', 'reminderHours', 'number', s.reminderHours, { req: true }) +
        fld('在线可查窗口（月）', 'windowMonths', 'number', s.windowMonths, { req: true }) +
        '</div><div class="divider"></div>' + btn('保存口径', 'submit-form', 'settings', null, '') , '', false) +
      card('数据管理', '<div class="hint">重置将恢复到初始演示数据（含 3 张超时订单，便于验收 12 小时提醒）。当前共 ' + E.db().orders.length + ' 张订单、' + E.db().auditLogs.length + ' 条审计日志。</div><div class="divider"></div>' +
        btn('立即巡检提醒', 'scan', null, null, 'sec') + ' ' + btn('重置演示数据', 'reset-data', null, null, 'danger'), '', false) +
      '</div>' +
      card('部门权限矩阵（10 + 1 角色）', '<div class="perm-grid">' + pm + '</div>', '', false) +
      '<div class="note-box">云端正式部署时，本页对应 cloud-service 的角色与 RLS 策略配置；当前演示环境在浏览器本地实现同等隔离逻辑。</div>';
  };

  /* ---------------- 权限矩阵（对齐 riverShaoxing M1：权限点 × 数据范围） ---------------- */
  PAGES.matrix = function () {
    var head_ = '<tr><th>角色</th>' + E.PERMISSION_POINTS.map(function (p) { return '<th class="mx-th">' + h(p.label) + '</th>'; }).join('') + '<th>数据范围</th></tr>';
    var body = Object.keys(E.ROLES).map(function (r) {
      var role = E.ROLES[r];
      var cells = E.PERMISSION_POINTS.map(function (p) {
        return role.perms.indexOf(p.k) >= 0 ? '<td class="mx-on">✓</td>' : '<td class="mx-off">—</td>';
      }).join('');
      return '<tr class="' + (r === E.getRole() ? 'mx-current' : '') + '"><td><b>' + h(role.name) + '</b><div class="muted" style="font-size:11px">' + h(role.dept) + '</div></td>' +
        cells + '<td>' + badge(E.SCOPES[role.scope].label, role.scope === 'all' ? 'amber' : role.scope === 'granted' ? 'gray' : 'blue') + '</td></tr>';
    }).join('');
    var legend = Object.keys(E.SCOPES).map(function (k) {
      return '<div class="perm-cell"><b>' + h(E.SCOPES[k].label) + '</b><p>' + h(E.SCOPES[k].desc) + '</p></div>';
    }).join('');
    return head('权限矩阵', '真实系统是「权限点 × 数据范围」双条件：缺任一即拒绝；后端每次请求实时查库，JWT 内不固化权限',
      badge('真实已交付 · M1', 'green')) +
      card('动作权限矩阵（当前角色高亮）', '<div class="tw"><table class="tb mx-table"><thead>' + head_ + '</thead><tbody>' + body + '</tbody></table></div>' +
        '<div class="note-box" style="margin-top:14px">默认拒绝：没有对应权限点的角色，任何客户数据都不可见；指定客户授权只是「对象范围」的补充，不能替代动作权限（只读授权不会自动获得编辑）。</div>', '', true) +
      card('四种数据范围', '<div class="perm-grid">' + legend + '</div>', '', false) +
      '<div class="note-box warn">当前矩阵是本地测试策略（对齐 m1-rules.md），<b>不是客户已确认的正式权限方案</b>；正式角色、部门子树、跨部门交接与字段分级仍待客户确认。</div>';
  };

  /* ---------------- 交付路线图（对齐 ROADMAP + 需求追踪矩阵） ---------------- */
  PAGES.roadmap = function () {
    var stMap = {
      done: { label: '真实已交付', cls: 'green' },
      dev: { label: '真实开发中', cls: 'blue' },
      proto: { label: '仅原型演示', cls: 'amber' },
      todo: { label: '未开始', cls: 'gray' }
    };
    var ms = E.MILESTONES.map(function (m) {
      var done = m.status === 'done';
      return '<div class="ms-card ' + (done ? 'on' : '') + '"><div class="ms-id">' + h(m.id) + '</div>' +
        '<div class="ms-body"><b>' + h(m.name) + '</b>' + (done ? badge('已完成', 'green') : badge('未开始', 'gray')) +
        '<p>' + h(m.gate) + '</p><small>' + h(m.note) + '</small></div></div>';
    }).join('');
    var rows = E.REQS.map(function (q) {
      var s = stMap[q.status];
      return '<tr><td class="mono">' + h(q.id) + '</td><td>' + h(q.title) + '</td><td class="mono">' + h(q.stage) + '</td>' +
        '<td>' + badge(s.label, s.cls) + '</td><td>' + h(q.proto) + '</td><td class="muted">' + h(q.real) + '</td></tr>';
    }).join('');
    var realCount = E.REQS.filter(function (q) { return q.status === 'done'; }).length;
    return head('交付路线图', 'M0–M8 共 9 个里程碑；18 条客户需求逐条标注「真实已交付 / 开发中 / 仅原型 / 未开始」，不把原型当成品',
      badge('真实已交付 ' + realCount + ' / 18', 'green')) +
      '<div class="ms-list">' + ms + '</div>' +
      card('需求追踪矩阵（18 条）', '<div class="tw"><table class="tb"><thead><tr><th>需求</th><th>客户原始需求</th><th>阶段</th><th>真实状态</th><th>本演示覆盖</th><th>真实系统说明</th></tr></thead><tbody>' + rows + '</tbody></table></div>', '', true) +
      '<div class="note-box">本演示的 14 个业务模块可点可录，用来确认流程与交互；真实系统目前只交付了 M1（组织权限 + 客户档案），其余按里程碑推进。演示数据全部虚构，不代表真实客户。</div>';
  };

  /* ---------------- 详情抽屉 ---------------- */
  function orderDetail(oid) {
    var o = E.order(oid); if (!o) return;
    var c = E.customer(o.customerId), sh = E.shipmentOf(oid), lg = E.logisticsOf(oid), tr = E.transitionsFor(o);
    var flow = '<div class="flow">' + E.FLOW.map(function (k, i) {
      var cls = E.FLOW.indexOf(o.status) === i ? 'on' : (E.FLOW.indexOf(o.status) > i && E.FLOW.indexOf(o.status) >= 0 ? 'done' : '');
      return (i ? '<span class="fa">›</span>' : '') + '<span class="fs ' + cls + '">' + h(E.STATUS[k].label) + '</span>';
    }).join('') + '</div>';
    var items = (o.items || []).map(function (it) { return '<li>' + h(E.product(it.productId).name) + ' × ' + it.qty + ' ' + h(E.product(it.productId).unit) + '　' + E.money(it.qty * it.price) + '</li>'; }).join('');
    var body =
      '<div class="kv" style="margin-bottom:16px"><dt>订单号</dt><dd class="mono">' + h(o.id) + '</dd>' +
      '<dt>客户</dt><dd>' + h(c ? c.name : '') + '</dd>' +
      '<dt>绑定销售</dt><dd>' + h(uName(o.salesId)) + '</dd>' +
      '<dt>绑定技术服务</dt><dd>' + h(c ? uName(c.techId) : '') + '</dd>' +
      '<dt>订单金额</dt><dd>' + h(E.money(o.amount)) + '</dd>' +
      '<dt>当前状态</dt><dd>' + tagOf(o.status) + '</dd>' +
      '<dt>下单时间</dt><dd>' + h(E.fmt(o.createdAt)) + '</dd>' +
      '<dt>下发时间</dt><dd>' + h(o.approvedAt ? E.fmt(o.approvedAt) : '—') + '</dd>' +
      '<dt>要求发货</dt><dd>' + h(E.fmt(o.dueDate)) + '</dd></div>' +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:10px">状态机</h4>' + flow +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">订单明细</h4><ul style="padding-left:18px;font-size:13px;line-height:1.9">' + (items || '<li>无明细</li>') + '</ul>' +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:10px">可执行流转</h4>' +
      (tr.length ? '<div style="display:flex;gap:8px;flex-wrap:wrap">' + tr.map(function (t) {
        return btn(t.label, 'advance', o.id + '|' + t.to, null, t.to === 'hold' || t.to === 'cancelled' ? 'sec' : '');
      }).join('') + '</div>' : '<div class="hint">当前角色（' + h(E.ROLES[E.getRole()].name) + '）在此状态下无可执行流转动作。切换角色后可继续推进。</div>') +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:10px">发货与物流</h4>' +
      (sh ? '<div class="kv"><dt>发货单</dt><dd class="mono">' + h(sh.id) + '</dd><dt>承运商</dt><dd>' + h(sh.carrier) + '</dd><dt>运单号</dt><dd class="mono">' + h(sh.trackingNo) + '</dd><dt>发货时间</dt><dd>' + h(E.fmt(sh.at)) + '</dd></div>' : '<div class="hint">尚未发货' + (o.approvedAt ? '，已等待 ' + E.overdueHours(o).toFixed(1) + ' 小时' : '') + '</div>') +
      (lg.length ? '<div class="tl" style="margin-top:14px">' + lg.map(function (l) { return '<div class="tl-item done"><div class="tl-t">' + h(l.status) + ' · ' + h(l.location) + '</div><div class="tl-d">' + E.fmt(l.at) + ' · ' + h(uName(l.by)) + '</div></div>'; }).join('') + '</div>' : '') +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:10px">回传与提醒记录</h4>' +
      (function () {
        var ns = E.db().notifications.filter(function (n) { return n.orderId === oid; }).slice(0, 12);
        return ns.length ? '<div class="tl">' + ns.map(function (n) {
          return '<div class="tl-item done"><div class="tl-t">' + h(n.content) + '</div><div class="tl-d">' + E.fmt(n.at) + ' · 推送给 ' + h(uName(n.to)) + (n.closed ? ' · 已关闭' : '') + '</div></div>';
        }).join('') + '</div>' : '<div class="hint">暂无回传记录</div>';
      })();
    drawer('订单详情 · ' + oid, body);
  }
  function customerDetail(cid) {
    var c = E.customer(cid); if (!c) return;
    var os = E.scopeOrders().filter(function (o) { return o.customerId === cid; });
    var sv = E.db().services.filter(function (s) { return s.customerId === cid; });
    var rp = E.db().reports.filter(function (r) { var e = E.db().experiments.find(function (x) { return x.id === r.experimentId; }); return e && e.customerId === cid; });
    var hist = E.historyOf(cid), grants = E.grantsOf(cid), canGrant = E.canPoint('organization.manage');
    var histHtml = hist.length ? hist.map(function (a) {
      return '<div class="tl-item done"><div class="tl-t">' + h(uName(a.salesId)) + ' / ' + h(uName(a.techId)) +
        (a.endedAt ? ' ' + badge('已结束', 'gray') : ' ' + badge('生效中', 'green')) + '</div>' +
        '<div class="tl-d">' + E.fmt(a.startedAt) + (a.endedAt ? ' → ' + E.fmt(a.endedAt) : ' 至今') + ' · 变更人 ' + h(uName(a.changedBy)) + '</div></div>';
    }).join('') : '<div class="hint">暂无归属历史</div>';
    var grantHtml = grants.length ? grants.map(function (x) {
      return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(x.user.name) + ' ' + badge(x.role ? x.role.name : '', 'blue') + ' ' + badge(x.g.access === 'update' ? '可编辑' : '只读', x.g.access === 'update' ? 'amber' : 'gray') + '</div>' +
        '<div class="li-d">授权人 ' + h(uName(x.g.grantedBy)) + ' · ' + E.fmtD(x.g.grantedAt) + '</div></div>' +
        '<div class="li-r">' + (canGrant ? btn('撤销', 'grant-revoke', cid + '|' + x.g.employeeId, null, 'sec') : '') + '</div></div>';
    }).join('') : '<div class="hint">暂无单独授权（默认按负责人与部门判断）</div>';
    var candidates = E.USERS.filter(function (u) { return u.isActive && u.role !== 'root' && !grants.some(function (g) { return g.g.employeeId === u.id; }); });
    var body = '<div class="kv" style="margin-bottom:16px"><dt>客户编号</dt><dd class="mono">' + h(c.code) + '</dd>' +
      '<dt>客户名称</dt><dd>' + h(c.name) + '</dd><dt>分类</dt><dd>' + h(c.industry) + '</dd>' +
      '<dt>等级</dt><dd>' + h(c.level) + ' 级</dd><dt>标签</dt><dd>' + h(c.tags || '—') + '</dd>' +
      '<dt>联系人</dt><dd>' + h(c.contactName || '—') + '</dd>' +
      '<dt>电话</dt><dd class="mono">' + h(c.phone || '—') + '</dd>' +
      '<dt>地址</dt><dd>' + h(c.address || '—') + '</dd>' +
      '<dt>状态</dt><dd>' + (c.isActive ? badge('启用', 'green') : badge('停用', 'gray')) + '</dd>' +
      '<dt>负责人</dt><dd>' + h(uName(c.salesId)) + '（销售） / ' + h(uName(c.techId)) + '（技术服务）</dd>' +
      '<dt>数据版本</dt><dd class="mono">v' + h(c.version) + '</dd>' +
      '<dt>建档时间</dt><dd>' + h(E.fmt(c.createdAt)) + '</dd></div>' +
      '<div class="note-box">客户绑定的销售与技术服务员是所有回传（服务情况、状态物流、实验报告）的唯一路由依据；负责人变更会关闭上一条历史并追加新记录，不覆盖历史。</div>' +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">负责人变更历史（' + hist.length + '）</h4><div class="tl">' + histHtml + '</div>' +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">指定客户授权（' + grants.length + '）</h4>' + grantHtml +
      (canGrant ? '<div class="divider"></div><div class="filters"><div class="fld"><label>授权员工</label><select id="grant-emp">' +
        candidates.map(function (u) { return '<option value="' + u.id + '">' + h(u.name + '（' + E.ROLES[u.role].name + '）') + '</option>'; }).join('') +
        '</select></div><div class="fld"><label>权限</label><select id="grant-access"><option value="read">只读</option><option value="update">可编辑</option></select></div></div>' +
        '<div style="margin-top:10px">' + btn('授予该员工访问权', 'grant-add', cid) + '</div>' : '') +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">关联订单（' + os.length + '）</h4>' +
      (os.length ? os.map(function (o) { return '<div class="list-item"><div class="li-b"><div class="li-t">' + lk(o.id, 'order-detail', o.id) + ' ' + tagOf(o.status) + '</div><div class="li-d">' + E.money(o.amount) + ' · ' + E.fmtD(o.createdAt) + '</div></div></div>'; }).join('') : '<div class="hint">暂无</div>') +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">技术服务记录（' + sv.length + '）</h4>' +
      (sv.length ? sv.map(function (s) { return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(s.content.slice(0, 40)) + '</div><div class="li-d">' + E.fmtD(s.at) + ' · ' + h(uName(s.techId)) + (s.sentToSales ? ' · 已回传销售' : '') + '</div></div></div>'; }).join('') : '<div class="hint">暂无</div>') +
      '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">实验报告（' + rp.length + '）</h4>' +
      (rp.length ? rp.map(function (r) { return '<div class="list-item"><div class="li-b"><div class="li-t">' + h(r.file) + '</div><div class="li-d">' + h(r.summary.slice(0, 46)) + '…</div></div></div>'; }).join('') : '<div class="hint">暂无</div>');
    drawer('客户档案 · ' + c.name, body);
  }
  function notifyDrawer() {
    var ns = E.scopeNotifications();
    var body = '<div class="hint" style="margin-bottom:12px">共 ' + ns.length + ' 条，未读 ' + ns.filter(function (n) { return !n.read; }).length + ' 条。通知对象由客户/订单绑定的责任人解析，不群发全员。</div>' +
      (ns.length ? ns.map(function (n) {
        return '<div class="list-item"><div class="li-b"><div class="li-t">' + (n.kind === 'reminder' ? badge('超时提醒', 'red') : n.kind === 'backflow' ? badge('状态回传', 'green') : n.kind === 'flow' ? badge('流程通知', 'blue') : badge('通知', 'gray')) + ' ' + h(n.content) + '</div>' +
          '<div class="li-d">' + E.fmt(n.at) + (n.closed ? ' · 已关闭：' + h(n.closeReason) : '') + (n.orderId ? ' · 订单 ' + h(n.orderId) : '') + '</div></div>' +
          '<div class="li-r">' + (n.orderId ? btn('订单', 'order-detail', n.orderId) : '') + '</div></div>';
      }).join('') : '<div class="empty">暂无通知</div>');
    drawer('通知中心', body + '<div class="divider"></div>' + btn('全部标记已读', 'read-all', null, null, 'sec'));
  }

  /* ---------------- 表单 ---------------- */
  function formHtml(key, body, extra) {
    return '<div data-form="' + key + '">' + body + '</div>' + (extra || '');
  }
  function saveBtn(key, label) { return '<button class="btn" data-act="submit-form" data-id="' + key + '">' + h(label || '保存') + '</button>'; }
  function footFor(key, label) { return '<button class="btn sec" data-act="close-modal">取消</button>' + saveBtn(key, label); }
  function val(form, name) { var el = $('[name="' + name + '"]', form); return el ? el.value.trim() : ''; }
  function custOpts() { return E.scopeCustomers().map(function (c) { return { v: c.id, l: c.name }; }); }
  function salesOpts() { return E.USERS.filter(function (u) { return u.role === 'sales'; }).map(function (u) { return { v: u.id, l: u.name + '（销售）' }; }); }
  function techOpts() { return E.USERS.filter(function (u) { return u.role === 'tech'; }).map(function (u) { return { v: u.id, l: u.name + '（技术服务）' }; }); }

  var FORMS = {
    customer: function (c) {
      var canAssign = E.canPoint('customers.assign');
      var ownerAttr = canAssign ? '' : 'disabled';
      return { title: c ? '编辑客户档案' : '新建客户档案',
        body: formHtml('customer', '<div class="form-grid">' +
          fld('客户编号', 'code', 'text', c ? c.code : '', { req: true, ph: '如 SX-0006（字母/数字/下划线/连字符，保存自动大写）' }) +
          fld('客户名称', 'name', 'text', c ? c.name : '', { req: true, full: true }) +
          fld('分类', 'industry', 'select', c ? c.industry : '', { options: ['商品混凝土', '预制构件', '外加剂复配', '基建工程', '其他'] }) +
          fld('客户等级', 'level', 'select', c ? c.level : 'B', { options: ['A', 'B', 'C'] }) +
          fld('联系人', 'contactName', 'text', c ? c.contactName : '') +
          fld('联系电话', 'phone', 'text', c ? c.phone : '', { ph: '区号-电话' }) +
          fld('地址', 'address', 'text', c ? c.address : '', { full: true }) +
          fld('绑定销售', 'salesId', 'select', c ? c.salesId : '', { options: salesOpts(), req: true, attr: ownerAttr }) +
          fld('绑定技术服务员', 'techId', 'select', c ? c.techId : '', { options: techOpts(), req: true, attr: ownerAttr }) +
          fld('状态', 'isActive', 'select', (c ? c.isActive : true) ? '1' : '0', { options: [{ v: '1', l: '启用' }, { v: '0', l: '停用' }] }) +
          fld('标签', 'tags', 'text', c ? c.tags : '', { ph: '重点客户 / 复购客户' }) +
          fld('建档日期', 'createdAt', 'date', E.fmtD(c ? c.createdAt : E.now())) +
          fld('备注', 'note', 'textarea', c ? c.note : '', { full: true }) + '</div>' +
          (c ? '<input type="hidden" name="version" value="' + c.version + '">' : '') +
          '<div class="hint" style="margin-top:12px">绑定关系决定服务情况、订单状态物流、实验报告的回传对象。' +
          (canAssign ? '修改负责人会写入归属历史，不会覆盖旧记录。' : '当前角色无改派权限，负责人字段只读。') + '</div>'),
        foot: footFor('customer') };
    },
    order: function () {
      var prodOpts = E.db().products.map(function (p) { return { v: p.id, l: p.name + '（' + E.money(p.price) + '/' + p.unit + '）' }; });
      return { title: '新建订单',
        body: formHtml('order', '<div class="form-grid">' +
          fld('客户', 'customerId', 'select', '', { options: custOpts(), req: true, full: true }) +
          fld('要求发货日期', 'dueDate', 'date', E.fmtD(E.now() + E.DAY)) +
          fld('备注', 'note', 'text', '', { ph: '选填' }) + '</div>' +
          '<div class="divider"></div><h4 style="font-size:13px;margin-bottom:8px">订单明细</h4>' +
          '<div id="item-rows"><div class="form-grid item-row">' +
          fld('产品', 'productId', 'select', '', { options: prodOpts }) + fld('数量', 'qty', 'number', 1) + '</div></div>' +
          '<button class="btn sec sm" data-act="add-item-row" style="margin-top:8px">+ 添加明细行</button>' +
          '<div class="hint" style="margin-top:12px">提交后订单为「待审核」；审核通过并下发时自动流转生产部与仓库，并开始 12 小时超时计时。</div>'),
        foot: footFor('order') };
    },
    inbound: function () {
      return { title: '登记材料入库', body: formHtml('inbound', '<div class="form-grid">' +
        fld('物料', 'productId', 'select', '', { options: E.db().products.map(function (p) { return { v: p.id, l: p.name }; }), req: true }) +
        fld('数量', 'qty', 'number', 1, { req: true }) +
        fld('供应商', 'supplier', 'text', '', { req: true }) + '</div><div class="hint" style="margin-top:12px">保存后同步增加库存数量。</div>'), foot: footFor('inbound') };
    },
    prod: function () {
      return { title: '新增生产记录', body: formHtml('prod', '<div class="form-grid">' +
        fld('关联订单', 'orderId', 'select', '', { options: E.db().orders.map(function (o) { return { v: o.id, l: o.id + ' · ' + cName(o.customerId) }; }), req: true }) +
        fld('产品', 'productId', 'select', '', { options: E.db().products.map(function (p) { return { v: p.id, l: p.name }; }), req: true }) +
        fld('数量', 'qty', 'number', 1, { req: true }) +
        fld('状态', 'status', 'select', '进行中', { options: ['进行中', '完成'] }) + '</div>'), foot: footFor('prod') };
    },
    inv: function (pid) {
      var inv = E.db().inventory.find(function (i) { return i.productId === pid; });
      return { title: '库存盘点调整 · ' + E.product(pid).name, body: formHtml('inv', '<div class="form-grid">' +
        fld('调整后数量', 'qty', 'number', inv ? inv.qty : 0, { req: true }) + '</div>' +
        '<input type="hidden" name="productId" value="' + escAttr(pid) + '">'), foot: footFor('inv') };
    },
    ship: function (oid) {
      return { title: '登记发货 · ' + oid, body: formHtml('ship', '<div class="form-grid">' +
        fld('承运商', 'carrier', 'select', '顺丰供应链', { options: ['顺丰供应链', '德邦物流', '自有车队', '中通快运'] }) +
        fld('运单号', 'trackingNo', 'text', 'SX' + String(E.now()).slice(-9), { req: true }) + '</div>' +
        '<input type="hidden" name="orderId" value="' + escAttr(oid) + '">' +
        '<div class="note-box" style="margin-top:12px">发货将同时：生成发货单 + 首条物流记录 + 关闭该订单全部超时提醒 + 生成订单应收财务条目 + 回传对应销售。</div>'), foot: footFor('ship', '确认发货') };
    },
    logistics: function () {
      var shipped = E.db().orders.filter(function (o) { return ['shipped', 'transit'].indexOf(o.status) >= 0; });
      return { title: '追加物流轨迹', body: formHtml('logistics', '<div class="form-grid">' +
        fld('订单', 'orderId', 'select', '', { options: shipped.map(function (o) { return { v: o.id, l: o.id + ' · ' + cName(o.customerId) }; }), req: true }) +
        fld('状态', 'status', 'select', '运输中', { options: ['已揽收', '运输中', '派送中', '已签收'] }) +
        fld('位置', 'location', 'text', '杭州中转', { req: true }) + '</div>' +
        '<div class="hint" style="margin-top:12px">保存后自动回传该订单对应销售。</div>'), foot: footFor('logistics') };
    },
    expense: function () {
      return { title: '录入其他费用（独立录入）', body: formHtml('expense', '<div class="form-grid">' +
        fld('费用类型', 'category', 'select', '差旅费', { options: ['差旅费', '物流费', '宣传费', '办公费', '招待费', '其他'] }) +
        fld('金额', 'amount', 'number', '', { req: true }) +
        fld('归属部门', 'dept', 'select', '行政', { options: ['销售部', '生产部', '仓库', '财务部', '技术服务', '实验室', '宣传部', '人事', '行政', '总经办'] }) +
        fld('发生日期', 'at', 'date', E.fmtD(E.now())) +
        fld('备注', 'note', 'text', '', { full: true }) + '</div>' +
        '<div class="hint" style="margin-top:12px">其他费用不依赖订单，可单独录入（R6）。</div>'), foot: footFor('expense') };
    },
    service: function () {
      return { title: '上传技术服务情况', body: formHtml('service', '<div class="form-grid">' +
        fld('客户', 'customerId', 'select', '', { options: custOpts(), req: true, full: true }) +
        fld('服务内容', 'content', 'textarea', '', { req: true, full: true }) +
        fld('附件名称', 'attachment', 'text', '', { ph: '如：现场服务记录.pdf' }) +
        fld('回传销售', 'send', 'select', 'yes', { options: [{ v: 'yes', l: '立即回传对应销售' }, { v: 'no', l: '暂存，稍后回传' }] }) + '</div>' +
        '<div class="hint" style="margin-top:12px">回传对象自动取客户档案中绑定的销售，不允许手写收件人。</div>'), foot: footFor('service') };
    },
    feedback: function () {
      return { title: '提交产品问题 / 其他需求反馈（至总经办）', body: formHtml('feedback', '<div class="form-grid">' +
        fld('客户', 'customerId', 'select', '', { options: custOpts(), req: true }) +
        fld('类型', 'type', 'select', '产品问题', { options: ['产品问题', '其他需求'] }) +
        fld('紧急度', 'urgency', 'select', '中', { options: ['高', '中', '低'] }) +
        fld('问题 / 需求内容', 'content', 'textarea', '', { req: true, full: true }) +
        fld('期望', 'expect', 'text', '', { full: true }) + '</div>' +
        '<div class="hint" style="margin-top:12px">提交后自动通知总经办，可在「部门业务记录 → 反馈处理」中处理。</div>'), foot: footFor('feedback', '提交总经办') };
    },
    experiment: function () {
      return { title: '提交实验申请（至实验室）', body: formHtml('experiment', '<div class="form-grid">' +
        fld('客户', 'customerId', 'select', '', { options: custOpts(), req: true }) +
        fld('样品', 'sample', 'text', '', { req: true, ph: '如：SX-200 批次 1215' }) +
        fld('实验目的', 'purpose', 'textarea', '', { req: true, full: true }) + '</div>' +
        '<div class="hint" style="margin-top:12px">提交后进入实验室队列，由实验室上传报告并回传技术服务 + 销售。</div>'), foot: footFor('experiment') };
    },
    report: function (eid) {
      var eps = E.db().experiments.filter(function (e) { return e.status !== '已出报告' || e.id === eid; });
      return { title: '上传实验报告', body: formHtml('report', '<div class="form-grid">' +
        fld('关联实验', 'experimentId', 'select', eid || '', { options: eps.map(function (e) { return { v: e.id, l: e.id + ' · ' + e.purpose }; }), req: true, full: true }) +
        fld('报告文件名', 'file', 'text', '', { req: true, ph: '如：高温保坍对比报告.pdf' }) +
        fld('结论摘要', 'summary', 'textarea', '', { req: true, full: true }) + '</div>' +
        '<div class="note-box" style="margin-top:12px">报告将自动回传该客户绑定的技术服务员与销售（R8）。</div>'), foot: footFor('report') };
    },
    deptrec: function () {
      var depts = E.getRole() === 'root' || E.getRole() === 'gm' ? ['宣传部', '人事', '行政', '总经办'] : [E.ROLES[E.getRole()].dept];
      return { title: '新增部门业务记录', body: formHtml('deptrec', '<div class="form-grid">' +
        fld('部门', 'dept', 'select', depts[0], { options: depts }) +
        fld('分类', 'category', 'select', '工作记录', { options: ['工作记录', '展会活动', '招聘', '资产', '经营会议', '内容', '其他'] }) +
        fld('内容', 'content', 'textarea', '', { req: true, full: true }) + '</div>'), foot: footFor('deptrec') };
    }
    ,
    reassign: function (cid) {
      var c = E.customer(cid);
      return { title: '客户改派 · ' + (c ? c.code : ''),
        body: formHtml('reassign', '<div class="form-grid">' +
          fld('客户', 'customerName', 'text', c ? c.name : '', { attr: 'disabled', full: true }) +
          fld('销售负责人', 'salesId', 'select', c ? c.salesId : '', { options: salesOpts(), req: true }) +
          fld('技术服务负责人', 'techId', 'select', c ? c.techId : '', { options: techOpts(), req: true }) +
          fld('改派原因', 'reason', 'text', '', { ph: '如：客户移交 / 人员离职', full: true }) + '</div>' +
          '<input type="hidden" name="customerId" value="' + escAttr(cid) + '">' +
          '<div class="note-box" style="margin-top:12px">改派会关闭当前归属记录并追加一条新的，历史保留、不影响已有订单与回传记录的归属快照。</div>'),
        foot: footFor('reassign', '确认改派') };
    }
  };
  function openForm(key, arg) {
    var f = FORMS[key](arg);
    modal(f.title, f.body, f.foot);
  }

  var SUBMIT = {
    customer: function (v, form) {
      if (!v.name || !v.code || !v.salesId || !v.techId) return '请填写客户编号、名称、销售与技术服务员';
      var code = String(v.code).trim().toUpperCase();
      if (!/^[A-Z0-9_-]+$/.test(code)) return '客户编号只能用字母、数字、下划线或连字符';
      var dup = E.db().customers.some(function (x) { return x.code.toUpperCase() === code && x.id !== form.dataset.edit; });
      if (dup) return '客户编号已存在，请更换';
      var id = form.dataset.edit;
      if (id) {
        var c = E.customer(id); if (!c) return '客户不存在';
        if (Number(v.version) !== Number(c.version)) return '数据已被他人修改，请刷新后重试（版本冲突 409）';
        var ownerChanged = c.salesId !== v.salesId || c.techId !== v.techId;
        if (ownerChanged && !E.canPoint('customers.assign')) return '当前角色无权改派负责人';
        var before = c.name;
        if (ownerChanged) {
          var cur = E.currentAssignment(id);
          if (cur) cur.endedAt = E.now();
          E.db().assignments.push({ id: E.uid('AS'), customerId: id, salesId: v.salesId, techId: v.techId, changedBy: E.me().id, startedAt: E.now(), endedAt: null, reason: '编辑客户档案时调整' });
          E.notify(v.salesId, '客户改派：' + v.name + ' 已转交给你', { kind: 'flow' });
        }
        Object.assign(c, { code: code, name: v.name, industry: v.industry, level: v.level, salesId: v.salesId, techId: v.techId, contactName: v.contactName, phone: v.phone, address: v.address, isActive: v.isActive === '1', tags: v.tags, note: v.note });
        c.version = (c.version || 1) + 1;
        c.updatedAt = E.now();
        E.audit('customer.update', code, before, v.name, { objectType: 'customer', objectId: id, field: ownerChanged ? '负责人及资料' : '客户资料' });
      } else {
        var cid = E.uid('C');
        var created = (v.createdAt ? new Date(v.createdAt + 'T09:00:00').getTime() : NaN) || E.now();
        E.db().customers.push({ id: cid, code: code, name: v.name, industry: v.industry, level: v.level, salesId: v.salesId, techId: v.techId, contactName: v.contactName, phone: v.phone, address: v.address, isActive: v.isActive === '1', tags: v.tags, note: v.note, version: 1, createdBy: E.me().id, createdAt: created, updatedAt: created });
        E.db().assignments.push({ id: E.uid('AS'), customerId: cid, salesId: v.salesId, techId: v.techId, changedBy: E.me().id, startedAt: created, endedAt: null });
        E.audit('customer.create', code, '', v.name, { objectType: 'customer', objectId: cid, field: '客户名称' });
        E.notify(v.salesId, '新建客户档案 ' + v.name + '，已绑定销售 ' + uName(v.salesId) + '、技术服务 ' + uName(v.techId), { kind: 'flow' });
      }
      E.save(); return '客户档案已保存';
    },
    order: function (v, form) {
      var rows = $$('.item-row', form), items = [], amount = 0;
      rows.forEach(function (r) {
        var pid = $('[name="productId"]', r).value, q = Number($('[name="qty"]', r).value || 0);
        if (pid && q > 0) { var p = E.product(pid); items.push({ productId: pid, qty: q, price: p.price }); amount += q * p.price; }
      });
      if (!v.customerId || !items.length) return '请选择客户并至少填写一条有效明细';
      var c = E.customer(v.customerId), oid = 'SO-' + E.fmtD(E.now()).replace(/-/g, '') + '-' + Math.random().toString(36).slice(2, 5).toUpperCase();
      E.db().orders.unshift({ id: oid, customerId: v.customerId, salesId: c.salesId, status: 'draft',
        createdAt: E.now(), approvedAt: null, dueDate: new Date(v.dueDate + 'T18:00:00').getTime() || E.now() + E.DAY,
        amount: amount, items: items, note: v.note, createdBy: E.me().id });
      E.audit('新建订单', oid, '', '草稿');
      E.notify(c.salesId, '新订单 ' + oid + ' 已创建（草稿），客户 ' + c.name + '，金额 ' + E.money(amount), { orderId: oid, kind: 'flow' });
      E.save(); return '订单 ' + oid + ' 已创建（草稿）';
    },
    inbound: function (v) {
      if (!v.qty || Number(v.qty) <= 0 || !v.supplier) return '请填写数量与供应商';
      var id = E.uid('IN');
      E.db().inbound.unshift({ id: id, productId: v.productId, qty: Number(v.qty), supplier: v.supplier, at: E.now(), by: E.me().id });
      var inv = E.db().inventory.find(function (i) { return i.productId === v.productId; });
      if (inv) { inv.qty += Number(v.qty); inv.at = E.now(); }
      E.audit('材料入库', id, '', E.product(v.productId).name + ' × ' + v.qty);
      E.save(); return '入库已登记，库存同步更新';
    },
    prod: function (v) {
      if (!v.qty) return '请填写数量';
      var id = E.uid('PR');
      E.db().production.unshift({ id: id, orderId: v.orderId, productId: v.productId, qty: Number(v.qty), status: v.status, at: E.now(), by: E.me().id });
      E.audit('新增生产记录', id, '', v.orderId); E.save(); return '生产记录已保存';
    },
    inv: function (v) {
      var inv = E.db().inventory.find(function (i) { return i.productId === v.productId; });
      if (!inv) return '库存项不存在';
      var before = inv.qty; inv.qty = Number(v.qty); inv.at = E.now();
      E.audit('库存盘点调整', v.productId, String(before), String(inv.qty)); E.save(); return '库存已调整';
    },
    ship: function (v) {
      var o = E.order(v.orderId); if (!o) return '订单不存在';
      var t = E.TRANSITIONS.find(function (x) { return x.from === o.status && x.to === 'shipped' && x.roles.indexOf(E.getRole()) >= 0; });
      if (!t) return '当前订单状态不允许直接发货';
      var r = E.advance(o.id, 'shipped', { carrier: v.carrier, trackingNo: v.trackingNo });
      return r.ok ? r.msg : r.msg;
    },
    logistics: function (v) {
      var o = E.order(v.orderId); if (!o) return '订单不存在';
      var t = E.TRANSITIONS.find(function (x) { return x.from === o.status && x.to === 'transit' && x.roles.indexOf(E.getRole()) >= 0; });
      if (!t) return '该订单当前状态不能追加轨迹（需为已发货或在途）';
      var r = E.advance(o.id, 'transit', { status: v.status, location: v.location });
      return r.ok ? '物流轨迹已录入并回传销售' : r.msg;
    },
    expense: function (v) {
      if (!v.amount || Number(v.amount) <= 0) return '请填写有效金额';
      var id = E.uid('EX');
      E.db().expenses.unshift({ id: id, category: v.category, amount: Number(v.amount), dept: v.dept, at: new Date(v.at + 'T09:00:00').getTime() || E.now(), note: v.note, by: E.me().id });
      E.audit('录入其他费用', id, '', v.category + ' ' + E.money(v.amount)); E.save(); return '其他费用已录入（不关联订单）';
    },
    service: function (v) {
      var c = E.customer(v.customerId); if (!c) return '请选择客户';
      if (!v.content) return '请填写服务内容';
      var id = E.uid('SV');
      E.db().services.unshift({ id: id, customerId: c.id, techId: E.me().role === 'tech' ? E.me().id : c.techId, salesId: c.salesId, content: v.content, attachment: v.attachment, at: E.now(), sentToSales: v.send === 'yes' });
      if (v.send === 'yes') E.notify(c.salesId, '技术服务情况回传：客户 ' + c.name + '，' + v.content.slice(0, 30) + '…', { kind: 'backflow' });
      E.audit('上传服务情况', id, '', c.name); E.save(); return v.send === 'yes' ? '服务情况已上传并回传销售 ' + uName(c.salesId) : '服务情况已暂存';
    },
    feedback: function (v) {
      var c = E.customer(v.customerId); if (!c || !v.content) return '请填写客户与内容';
      var id = E.uid('FB');
      E.db().feedbacks.unshift({ id: id, customerId: c.id, by: E.me().id, type: v.type, content: v.content, expect: v.expect, urgency: v.urgency, at: E.now(), status: '待处理' });
      E.notify('U12', '新反馈提交总经办：' + v.type + '（' + c.name + '）' + v.content.slice(0, 30), { kind: 'flow' });
      E.audit('提交反馈至总经办', id, '', v.type); E.save(); return '已提交总经办';
    },
    experiment: function (v) {
      var c = E.customer(v.customerId); if (!c || !v.sample || !v.purpose) return '请填写完整';
      var id = E.uid('EP');
      E.db().experiments.unshift({ id: id, customerId: c.id, by: E.me().id, sample: v.sample, purpose: v.purpose, at: E.now(), status: '实验中' });
      E.notify('U08', '新实验申请：' + id + '（' + c.name + '）' + v.purpose, { kind: 'flow' });
      E.audit('提交实验申请', id, '', c.name); E.save(); return '实验已提交实验室';
    },
    report: function (v) {
      var ep = E.db().experiments.find(function (e) { return e.id === v.experimentId; });
      if (!ep || !v.file || !v.summary) return '请填写完整';
      var c = E.customer(ep.customerId), id = E.uid('RP');
      var sentTo = [ep.by, c.salesId];
      E.db().reports.unshift({ id: id, experimentId: ep.id, file: v.file, summary: v.summary, at: E.now(), by: E.me().id, sentTo: sentTo });
      ep.status = '已出报告';
      sentTo.forEach(function (t) { E.notify(t, '实验报告回传：' + v.file + '（客户 ' + c.name + '）' + v.summary.slice(0, 24) + '…', { kind: 'backflow' }); });
      E.audit('上传实验报告', id, '', v.file); E.save(); return '报告已上传，回传 ' + sentTo.map(uName).join(' + ');
    },
    deptrec: function (v) {
      if (!v.content) return '请填写内容';
      var id = E.uid('DR');
      E.db().deptRecords.unshift({ id: id, dept: v.dept, category: v.category, content: v.content, at: E.now(), by: E.me().id });
      E.audit('新增部门业务记录', id, '', v.dept + '/' + v.category); E.save(); return '业务记录已保存';
    },
    reassign: function (v) {
      if (!v.salesId || !v.techId) return '请选择销售与技术服务负责人';
      var r = E.reassign(v.customerId, v.salesId, v.techId, v.reason);
      if (!r.ok) return '不能改派：' + String(r.msg).slice(0, 22);
      return r.msg;
    },
    settings: function (v) {
      var s = E.db().settings, before = s.reminderHours;
      s.reminderHours = Math.max(1, Number(v.reminderHours) || 12);
      s.windowMonths = Math.max(1, Number(v.windowMonths) || 36);
      E.audit('调整业务口径', 'settings', before + 'h', s.reminderHours + 'h');
      E.save(); return '口径已保存：' + s.reminderHours + ' 小时 / ' + s.windowMonths + ' 个月';
    }
  };

  /* ---------------- 分类调取 ---------------- */
  var QDEF = {
    orders: { get: E.scopeOrders, cols: [['id', '订单号'], ['customerId', '客户'], ['salesId', '销售'], ['status', '状态'], ['amount', '金额'], ['createdAt', '下单时间']], cust: 'customerId', at: 'createdAt', text: ['id', 'note'] },
    customers: { get: E.scopeCustomers, cols: [['id', '编号'], ['name', '客户名称'], ['industry', '行业'], ['level', '等级'], ['salesId', '绑定销售'], ['techId', '绑定技术服务'], ['createdAt', '建档时间']], cust: 'id', at: 'createdAt', text: ['name', 'tags'] },
    services: { get: E.scopeServices, cols: [['id', '编号'], ['customerId', '客户'], ['techId', '技术服务'], ['content', '服务内容'], ['sentToSales', '回传销售'], ['at', '时间']], cust: 'customerId', at: 'at', text: ['content'] },
    shipments: { get: function () { return E.db().shipments; }, cols: [['id', '发货单'], ['orderId', '订单'], ['carrier', '承运商'], ['trackingNo', '运单号'], ['at', '发货时间']], cust: null, at: 'at', text: ['trackingNo'] },
    logistics: { get: function () { return E.db().logistics; }, cols: [['id', '编号'], ['orderId', '订单'], ['status', '状态'], ['location', '位置'], ['at', '时间']], cust: null, at: 'at', text: ['location'] },
    finance: { get: E.scopeFinance, cols: [['id', '编号'], ['orderId', '订单'], ['type', '类型'], ['amount', '金额'], ['status', '状态'], ['at', '时间']], cust: null, at: 'at', text: ['note'] },
    expenses: { get: E.scopeExpenses, cols: [['id', '编号'], ['category', '类型'], ['amount', '金额'], ['dept', '部门'], ['at', '日期'], ['note', '备注']], cust: null, at: 'at', text: ['note'], dept: 'dept' },
    feedbacks: { get: E.scopeFeedbacks, cols: [['id', '编号'], ['customerId', '客户'], ['type', '类型'], ['content', '内容'], ['urgency', '紧急度'], ['status', '状态'], ['at', '时间']], cust: 'customerId', at: 'at', text: ['content'] },
    experiments: { get: E.scopeExperiments, cols: [['id', '编号'], ['customerId', '客户'], ['sample', '样品'], ['purpose', '目的'], ['status', '状态'], ['at', '时间']], cust: 'customerId', at: 'at', text: ['purpose'] },
    reports: { get: E.scopeReports, cols: [['id', '编号'], ['experimentId', '实验'], ['file', '报告'], ['summary', '摘要'], ['at', '时间']], cust: null, at: 'at', text: ['summary'] },
    deptRecords: { get: E.scopeDeptRecords, cols: [['id', '编号'], ['dept', '部门'], ['category', '分类'], ['content', '内容'], ['at', '时间']], cust: null, at: 'at', text: ['content'], dept: 'dept' },
    notifications: { get: E.scopeNotifications, cols: [['id', '编号'], ['kind', '类型'], ['content', '内容'], ['closed', '已关闭'], ['at', '时间']], cust: null, at: 'at', text: ['content'] },
    auditLogs: { get: function () { return E.canRead('audit') ? E.db().auditLogs : []; }, cols: [['at', '时间'], ['by', '操作人'], ['action', '动作'], ['target', '对象'], ['after', '变更后']], cust: null, at: 'at', text: ['action'] }
  };
  var QTYPE_PERM = { orders: 'orders', shipments: 'warehouse', logistics: 'warehouse', finance: 'finance', expenses: 'finance', auditLogs: 'audit' };
  function runQuery(exportMode) {
    var f = S.filter, type = f.qType || 'orders', def = QDEF[type] || QDEF.orders;
    if (QTYPE_PERM[type] && !E.canRead(QTYPE_PERM[type])) {
      S.queryRows = { rows: [], cols: [], type: type, denied: E.ROLES[E.getRole()].name };
      if (!exportMode) return;
    }
    var src = (S.queryRows && S.queryRows.denied) ? [] : def.get();
    var rows = src.filter(function (r) {
      if (f.qCustomer && def.cust && r[def.cust] !== f.qCustomer) return false;
      if (f.qDept && def.dept && r[def.dept] !== f.qDept) return false;
      if (f.qFrom && r[def.at] < new Date(f.qFrom + 'T00:00:00').getTime()) return false;
      if (f.qTo && r[def.at] > new Date(f.qTo + 'T23:59:59').getTime()) return false;
      if (f.qStatus && r.status && String(r.status) !== f.qStatus) return false;
      if (f.qKw) {
        var txt = def.text.map(function (k) { return r[k]; }).join(' ') + ' ' + (r.id || '');
        if (String(txt).toLowerCase().indexOf(String(f.qKw).toLowerCase()) < 0) return false;
      }
      if (!E.inWindow(r[def.at]) && f.qArchived !== 'yes') return false;
      return true;
    });
    var cols = def.cols.map(function (c) {
      var k = c[0];
      return { label: c[1], render: function (r) {
        var v = r[k];
        if (k === 'status') return tagOf(v);
        if (k === 'sentToSales' || k === 'closed') return v ? badge('是', 'green') : badge('否', 'amber');
        if (k === 'by' || k === 'salesId' || k === 'techId') return h(uName(v));
        if (k === 'customerId' || (k === 'id' && type === 'customers')) return k === 'customerId' ? h(cName(v)) : h(v);
        if (k === 'at' || k === 'createdAt') return h(E.fmt(v)) + (E.archived(v) ? ' ' + badge('归档', 'gray') : '');
        if (k === 'amount') return h(E.money(v));
        if (k === 'kind') return badge(v === 'reminder' ? '超时提醒' : v === 'backflow' ? '状态回传' : v === 'flow' ? '流程通知' : '通知', 'blue');
        return h(String(v === undefined || v === null ? '' : v).slice(0, 60));
      }, get: function (r) { return r[k]; } };
    });
    var res = { rows: rows, cols: cols, type: type };
    if (exportMode) {
      if (!rows.length) { toast('没有可导出的数据', 'warn'); return; }
      E.exportCSV(rows, def.cols.map(function (c) { return { label: c[1], get: function (r) {
        var v = r[c[0]];
        if (c[0] === 'at' || c[0] === 'createdAt') return E.fmt(v);
        if (c[0] === 'amount') return Number(v);
        if (c[0] === 'by' || c[0] === 'salesId' || c[0] === 'techId') return uName(v);
        if (c[0] === 'customerId') return cName(v);
        return v === undefined || v === null ? '' : (typeof v === 'object' ? JSON.stringify(v) : v);
      } }; }), type + '_' + E.fmtD(E.now()) + '.csv');
      toast('已导出 ' + rows.length + ' 行 CSV', 'ok');
    } else S.queryRows = res;
  }

  /* ---------------- AI 问数引擎 ---------------- */
  function answerAI(q) {
    var m = E.metrics(), role = E.getRole(), d = E.db();
    var scopeNote = '权限范围：' + E.ROLES[role].name + '（' + E.PERMS[role].scope + '）；查询窗口：最近 ' + d.settings.windowMonths + ' 个月。';
    var Q = String(q || '');
    if (/超时|及时率|发货慢|延误/.test(Q)) {
      var rs = E.reminderStats();
      var lines = rs.over.slice(0, 5).map(function (x) { return x.order.id + '（' + (x.customer ? x.customer.name : '') + '，' + x.hours.toFixed(1) + 'h，' + E.STATUS[x.order.status].label + '）'; });
      return {
        conclusion: rs.over.length ? '当前有 ' + rs.over.length + ' 张订单超过 ' + rs.hours + ' 小时未发货，其中 ' + rs.critical.length + ' 张达到 24 小时严重超时。' : '当前无 12 小时超时未发货订单，发货及时率 ' + m.onTimeRate.toFixed(1) + '%。',
        basis: scopeNote + '\n已下发订单 ' + d.orders.filter(function (o) { return o.approvedAt; }).length + ' 张，发货及时率 ' + m.onTimeRate.toFixed(1) + '%。\n超时明细：' + (lines.join('；') || '无') + '。\n起算口径：审核通过并下发仓库时间。',
        advice: rs.over.length ? '优先处理 ' + (rs.over[0] ? rs.over[0].order.id : '') + '；仓库在「待发货订单」登记发货后，提醒自动关闭并回传销售。建议对 24h 以上订单由总经办介入协调产能。' : '保持现有节奏，建议每周复查巡检日志与超时率趋势。'
      };
    }
    if (/客户|订单汇总|近三年|近 3 年|3 年/.test(Q)) {
      var cs = E.scopeCustomers(), os = E.scopeOrders();
      var top = cs.map(function (c) { return { n: c.name, a: os.filter(function (o) { return o.customerId === c.id; }).reduce(function (s, o) { return s + o.amount; }, 0) }; }).sort(function (a, b) { return b.a - a.a; }).slice(0, 3);
      return {
        conclusion: '权限范围内共 ' + cs.length + ' 个客户、' + os.length + ' 张订单，合计金额 ' + E.money(m.amount) + '。' + (top.length ? '贡献最高：' + top[0].n + '（' + E.money(top[0].a) + '）。' : '当前权限范围内无客户数据。'),
        basis: scopeNote + '\n客户金额 TOP3：' + (top.map(function (x) { return x.n + ' ' + E.money(x.a); }).join('；') || '无') + '。\n服务记录 ' + m.services + ' 条，实验报告 ' + m.reports + ' 份，回款 ' + E.money(m.paid) + '。',
        advice: top.length ? '建议对 ' + top[0].n + ' 保持技术服务回访节奏，并把产品问题反馈与实验报告关联到该客户档案，形成完整服务闭环。' : '当前角色数据域不含客户维度，可切换销售或总经办角色查看。'
      };
    }
    if (/费用|成本|支出/.test(Q)) {
      var ex = E.scopeExpenses(), by = {};
      ex.forEach(function (e) { by[e.category] = (by[e.category] || 0) + e.amount; });
      var topCat = Object.keys(by).sort(function (a, b) { return by[b] - by[a]; })[0];
      return {
        conclusion: ex.length ? '其他费用合计 ' + E.money(m.expenses) + '，占比最高为' + topCat + '（' + E.money(by[topCat]) + '，' + Math.round(by[topCat] / m.expenses * 100) + '%）。' : '当前权限范围内无其他费用数据。',
        basis: scopeNote + '\n费用条目 ' + ex.length + ' 条：' + (Object.keys(by).map(function (k) { return k + ' ' + E.money(by[k]); }).join('；') || '无') + '。',
        advice: ex.length ? '建议将' + topCat + '与对应订单/部门做对照分析，并在「分类调取」按部门+时间导出复核。' : '切换到财务部或总经办角色可查看全量费用结构。'
      };
    }
    if (/问题|反馈|投诉/.test(Q)) {
      var fb = E.scopeFeedbacks(), cnt = {};
      fb.forEach(function (f) { cnt[f.type] = (cnt[f.type] || 0) + 1; });
      var hi = fb.filter(function (f) { return f.urgency === '高'; });
      return {
        conclusion: fb.length ? '权限范围内共 ' + fb.length + ' 条反馈，其中高紧急度 ' + hi.length + ' 条，待处理 ' + fb.filter(function (f) { return f.status !== '已处理'; }).length + ' 条。' : '当前权限范围内无反馈数据。',
        basis: scopeNote + '\n分类：' + (Object.keys(cnt).map(function (k) { return k + ' ' + cnt[k] + ' 条'; }).join('；') || '无') + '。\nTOP 内容：' + (fb.slice(0, 3).map(function (f) { return f.content.slice(0, 20); }).join('；') || '无') + '。',
        advice: hi.length ? '优先处理高紧急度问题并在总经办「反馈处理」中闭环；涉及产品配方的建议同步提交实验申请，由实验室报告回传技术服务与销售。' : '保持反馈→实验→报告闭环。'
      };
    }
    if (/实验|报告|转化/.test(Q)) {
      var eps = E.scopeExperiments(), rps = E.scopeReports();
      var rate = eps.length ? Math.round(rps.length / eps.length * 100) : 0;
      return {
        conclusion: '实验申请 ' + eps.length + ' 项，已回传报告 ' + rps.length + ' 份，转化率约 ' + rate + '%。',
        basis: scopeNote + '\n待出报告 ' + eps.filter(function (e) { return e.status !== '已出报告'; }).length + ' 项；报告均按客户绑定关系回传技术服务 + 销售。',
        advice: '对待出报告的实验，实验室可在「实验申请队列」直接上传报告；上传后自动更新实验状态并生成回传通知。'
      };
    }
    if (/回款|应收|财务/.test(Q)) {
      return {
        conclusion: '应收合计 ' + E.money(m.receivables) + '，已回款 ' + E.money(m.paid) + '，待回款 ' + E.money(m.receivables - m.paid) + '。',
        basis: scopeNote + '\n财务条目 ' + E.scopeFinance().length + ' 条，由发货流转自动生成；其他费用独立录入，不与订单混算。',
        advice: (m.receivables - m.paid) > 0 ? '对待回款条目，财务部可在「订单财务数据」确认回款；销售侧可在工作台查看本人订单的回款状态。' : '回款已全部结清。'
      };
    }
    if (/库存|入库|生产/.test(Q)) {
      return {
        conclusion: '库存合计 ' + m.inventory + '（各物料数量之和），材料入库 ' + d.inbound.length + ' 条，生产记录 ' + d.production.length + ' 条。',
        basis: scopeNote + '\n物料数 ' + d.inventory.length + ' 种；' + d.inventory.map(function (i) { return E.product(i.productId).name.split(' ')[0] + ' ' + i.qty; }).join('；') + '。',
        advice: '入库与生产记录均可通过「生产作业」补录并同步更新库存；库存偏低时建议提前安排材料入库，避免影响 12 小时发货口径。'
      };
    }
    return {
      conclusion: '已按当前角色数据域完成检索：可见订单 ' + m.orders + ' 张、客户 ' + m.customers + ' 个、服务记录 ' + m.services + ' 条、超时订单 ' + m.overdue + ' 张。',
      basis: scopeNote + '\n订单金额 ' + E.money(m.amount) + '；发货及时率 ' + m.onTimeRate.toFixed(1) + '%；其他费用 ' + E.money(m.expenses) + '；实验报告 ' + m.reports + ' 份。\n（未匹配到特定分析意图，返回权限范围内概览）',
      advice: '可尝试快捷问题：分析上月发货超时原因、查客户近 3 年订单与服务汇总、本月费用结构、产品问题 TOP、实验转化率、回款情况。'
    };
  }

  /* ---------------- 动作 ---------------- */
  var A = {
    nav: function (el, id) { go(id); },
    tab: function (el, id, v) { S.tab[id] = v; render(); },
    'close-modal': function () { closeModal(); },
    'close-drawer': closeDrawer,
    'clear-filter': function (el, id, v) {
      Object.keys(S.filter).forEach(function (k) { if (k.indexOf(v) === 0) delete S.filter[k]; });
      if (v === 'q') S.queryRows = null;
      render();
    },
    'submit-form': function (el, key) {
      var form = $('[data-form="' + key + '"]'); if (!form) return;
      var v = {}; $$('[name]', form).forEach(function (i) { v[i.name] = i.value.trim ? i.value.trim() : i.value; });
      var fn = SUBMIT[key]; if (!fn) return;
      var msg = fn(v, form);
      if (typeof msg === 'string' && /请|不允许|不存在|不能|无权/.test(msg) && msg.length < 40) { toast(msg, 'err'); return; }
      closeModal(); toast(msg || '已保存', 'ok'); E.runReminderScan(); render();
    },
    'add-item-row': function () {
      var wrap = $('#item-rows'), div = document.createElement('div');
      div.className = 'form-grid item-row';
      div.innerHTML = fld('产品', 'productId', 'select', '', { options: E.db().products.map(function (p) { return { v: p.id, l: p.name }; }) }) + fld('数量', 'qty', 'number', 1);
      wrap.appendChild(div);
    },
    'order-detail': function (el, id) { orderDetail(id); },
    'customer-detail': function (el, id) { customerDetail(id); },
    'customer-new': function () { openForm('customer'); },
    'customer-edit': function (el, id) {
      openForm('customer', E.customer(id));
      var f = $('[data-form="customer"]'); if (f) f.dataset.edit = id;
    },
    'customer-reassign': function (el, id) { openForm('reassign', id); },
    'customer-toggle': function (el, id) {
      var c = E.customer(id); if (!c) return;
      if (!E.canPoint('customers.update')) { toast('当前角色无客户编辑权限', 'err'); return; }
      c.isActive = !c.isActive; c.version = (c.version || 1) + 1; c.updatedAt = E.now();
      E.audit(c.isActive ? 'customer.enable' : 'customer.disable', c.code, c.isActive ? '停用' : '启用', c.isActive ? '启用' : '停用', { objectType: 'customer', objectId: id, field: '状态' });
      E.save(); toast(c.name + ' 已' + (c.isActive ? '启用' : '停用'), 'ok'); render();
    },
    'grant-add': function (el, cid) {
      var emp = $('#grant-emp'), acc = $('#grant-access');
      if (!emp) return;
      var r = E.addGrant(cid, emp.value, acc ? acc.value : 'read');
      toast(r.msg, r.ok ? 'ok' : 'err');
      if (r.ok) { customerDetail(cid); render(); }
    },
    'grant-revoke': function (el, idv) {
      var p = String(idv).split('|');
      var r = E.revokeGrant(p[0], p[1]);
      toast(r.msg, r.ok ? 'ok' : 'err');
      if (r.ok) { customerDetail(p[0]); render(); }
    },
    logout: function () { E.logout(); location.reload(); },
    'order-new': function () { openForm('order'); },
    'inbound-new': function () { openForm('inbound'); },
    'prod-new': function () { openForm('prod'); },
    'inv-adjust': function (el, id) { openForm('inv', id); },
    'ship-open': function (el, id) { openForm('ship', id); },
    'logistics-new': function () { openForm('logistics'); },
    'expense-new': function () { openForm('expense'); },
    'service-new': function () { openForm('service'); },
    'feedback-new': function () { openForm('feedback'); },
    'experiment-new': function () { openForm('experiment'); },
    'report-new': function (el, id) { openForm('report', id); },
    'deptrec-new': function () { openForm('deptrec'); },
    advance: function (el, idv) {
      var p = idv.split('|'), o = E.order(p[0]);
      var t = E.TRANSITIONS.find(function (x) { return x.from === o.status && x.to === p[1] && x.roles.indexOf(E.getRole()) >= 0; });
      if (t && t.action === 'ship') { openForm('ship', p[0]); return; }
      if (t && t.action === 'logistics') { openForm('logistics'); var f = $('[data-form="logistics"]'); if (f) $('[name="orderId"]', f).value = p[0]; return; }
      var r = E.advance(p[0], p[1]);
      toast(r.msg, r.ok ? 'ok' : 'err');
      E.runReminderScan(); closeDrawer(); render();
      if (r.ok) orderDetail(p[0]);
    },
    pay: function (el, id) {
      var f = E.db().finance.find(function (x) { return x.id === id; });
      if (f) { f.status = '已回款'; E.audit('确认回款', id, '待回款', '已回款'); E.save(); toast('回款已确认', 'ok'); render(); }
    },
    'service-send': function (el, id) {
      var s = E.db().services.find(function (x) { return x.id === id; });
      if (s) { s.sentToSales = true; E.notify(s.salesId, '技术服务情况回传：' + cName(s.customerId) + '，' + s.content.slice(0, 30) + '…', { kind: 'backflow' }); E.audit('回传服务情况至销售', id, '待回传', '已回传'); E.save(); toast('已回传销售 ' + uName(s.salesId), 'ok'); render(); }
    },
    'feedback-handle': function (el, id) {
      var f = E.db().feedbacks.find(function (x) { return x.id === id; });
      if (f) { f.status = '已处理'; E.audit('处理反馈', id, '待处理', '已处理'); E.save(); toast('反馈已标记处理', 'ok'); render(); }
    },
    notify: notifyDrawer,
    'read-all': function () {
      E.scopeNotifications().forEach(function (n) { n.read = true; }); E.save(); updateNotifyDot(); toast('已全部标记已读', 'ok'); notifyDrawer();
    },
    scan: function () {
      var r = E.runReminderScan();
      toast('巡检完成：命中 ' + r.hit + ' / 新增提醒 ' + r.sent + ' / 跳过 ' + r.skipped, r.sent ? 'warn' : 'ok');
      render();
    },
    'reset-data': function () {
      modal('重置演示数据', '<div class="note-box danger">将清空当前所有录入数据并恢复初始演示数据（含 3 张超时订单与全量审计日志）。此操作不可撤销。</div>', '<button class="btn sec" data-act="close-modal">取消</button><button class="btn danger" data-act="reset-confirm">确认重置</button>');
    },
    'reset-confirm': function () { E.reset(); closeModal(); S.queryRows = null; S.aiAnswer = null; toast('演示数据已重置', 'ok'); render(); },
    'query-run': function () { runQuery(false); render(); },
    'query-export': function () { runQuery(true); },
    'ai-chip': function (el, id, v) { S.aiQ = v; S.aiAnswer = answerAI(v); E.audit('AI 问数', v.slice(0, 20), '', E.getRole()); E.save(); render(); },
    'ai-ask': function () { var q = $('#ai-q') ? $('#ai-q').value : ''; if (!q.trim()) { toast('请输入问题', 'warn'); return; } S.aiQ = q; S.aiAnswer = answerAI(q); E.audit('AI 问数', q.slice(0, 20), '', E.getRole()); E.save(); render(); },
    'export-customers': function () {
      var rows = E.scopeCustomers();
      E.exportCSV(rows, [['id', '编号'], ['name', '客户名称'], ['industry', '行业'], ['level', '等级'], ['salesId', '绑定销售'], ['techId', '绑定技术服务员'], ['createdAt', '建档时间'], ['tags', '标签']].map(function (c) { return { label: c[1], get: function (r) { var v = r[c[0]]; if (c[0] === 'createdAt') return E.fmtD(v); if (c[0] === 'salesId' || c[0] === 'techId') return uName(v); return v; } }; }), '客户档案_' + E.fmtD(E.now()) + '.csv');
      toast('已导出 ' + rows.length + ' 行', 'ok');
    },
    'export-orders': function () {
      var rows = E.scopeOrders();
      E.exportCSV(rows, [['id', '订单号'], ['customerId', '客户'], ['salesId', '销售'], ['status', '状态'], ['amount', '金额'], ['createdAt', '下单时间'], ['approvedAt', '下发时间']].map(function (c) { return { label: c[1], get: function (r) { var v = r[c[0]]; if (c[0] === 'createdAt' || c[0] === 'approvedAt') return v ? E.fmt(v) : ''; if (c[0] === 'customerId') return cName(v); if (c[0] === 'salesId') return uName(v); if (c[0] === 'status') return E.STATUS[v].label; return v; } }; }), '订单_' + E.fmtD(E.now()) + '.csv');
      toast('已导出 ' + rows.length + ' 行', 'ok');
    },
    'export-audit': function () {
      E.exportCSV(E.db().auditLogs, [['at', '时间'], ['by', '操作人'], ['role', '角色'], ['action', '动作'], ['target', '对象'], ['before', '变更前'], ['after', '变更后']].map(function (c) { return { label: c[1], get: function (r) { var v = r[c[0]]; if (c[0] === 'at') return E.fmt(v); if (c[0] === 'by') return uName(v); if (c[0] === 'role') return E.ROLES[v] ? E.ROLES[v].name : v; return v; } }; }), '审计日志_' + E.fmtD(E.now()) + '.csv');
      toast('已导出审计日志', 'ok');
    },
    'global-search': function () { go('query'); }
  };

  /* ---------------- 事件绑定 ---------------- */
  function bind() {
    document.addEventListener('click', function (e) {
      var el = e.target.closest('[data-act]'); if (!el) return;
      var act = el.dataset.act;
      if (act === 'close-modal' && e.target.closest('.modal') && !e.target.closest('.x')) return;
      if (A[act]) { e.stopPropagation(); A[act](el, el.dataset.id, el.dataset.val, e); }
    });
    document.addEventListener('change', function (e) {
      var t = e.target;
      if (t.id === 'role-select') { E.setRole(t.value); S.queryRows = null; S.aiAnswer = null; closeDrawer(); toast('已切换为 ' + E.ROLES[t.value].name, 'ok'); render(); return; }
      if (t.dataset && t.dataset.f) { S.filter[t.dataset.f] = t.value; if (t.dataset.f === 'qType') S.queryRows = null; render(); }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { closeModal(); closeDrawer(); }
      if (e.key === 'Enter' && e.target.id === 'ai-q') { A['ai-ask'](); }
    });
    $('#btn-notify').addEventListener('click', notifyDrawer);
    $('#btn-global-search').addEventListener('click', function () { go('query'); });
    var logoutBtn = $('#btn-logout');
    if (logoutBtn) logoutBtn.addEventListener('click', function () { E.logout(); location.reload(); });
    $('#menu-btn').addEventListener('click', function () { $('#sidebar').classList.add('open'); $('#side-mask').classList.add('show'); });
    $('#side-close').addEventListener('click', function () { $('#sidebar').classList.remove('open'); $('#side-mask').classList.remove('show'); });
    $('#side-mask').addEventListener('click', function () { $('#sidebar').classList.remove('open'); $('#side-mask').classList.remove('show'); });
    $('#login-roles').addEventListener('click', function (e) {
      if (e.target.closest('#btn-login')) {
        doLogin($('#login-email').value, $('#login-password').value);
        return;
      }
      var b = e.target.closest('[data-role]'); if (!b) return;
      var u = E.userOfRole(b.dataset.role);
      $('#login-email').value = u.email;
      $('#login-password').value = u.password;
      doLogin(u.email, u.password);
    });
    $('#login-roles').addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && e.target && e.target.id === 'login-password') doLogin($('#login-email').value, $('#login-password').value);
    });
  }
  function renderLogin() {
    var form = '<div class="login-form">' +
      '<div class="fld"><label>登录邮箱</label><input id="login-email" value="admin@river.demo" autocomplete="username"></div>' +
      '<div class="fld"><label>密码</label><input id="login-password" type="password" value="demo1234" autocomplete="current-password"></div>' +
      '<button class="btn lg" id="btn-login">登 录</button>' +
      '<div class="hint" style="margin-top:10px">演示密码统一为 <b class="mono">demo1234</b>；真实系统为邮箱 + 密码 + JWT，登录后每个请求都由后端按权限点与数据范围重新判定。</div>' +
      '</div>';
    var cards = Object.keys(E.ROLES).map(function (r) {
      var u = E.userOfRole(r);
      return '<button class="role-card" data-role="' + r + '">' +
        '<div class="rc-top"><span class="rc-av">' + E.ROLES[r].short + '</span><b>' + h(E.ROLES[r].name) + '</b></div>' +
        '<small>' + h(E.ROLES[r].desc) + '</small>' +
        '<div class="rc-acct mono">' + h(u.email) + '</div></button>';
    }).join('');
    $('#login-roles').innerHTML = form + '<div class="login-label" style="margin:18px 0 10px">或直接以某个角色进入（演示用）</div><div class="role-grid">' + cards + '</div>';
  }
  function doLogin(email, password) {
    var r = E.login(email, password);
    if (!r.ok) { toast(r.msg, 'err'); return; }
    boot();
  }
  function clock() { var c = $('#clock'); if (c) c.textContent = E.fmt(E.now()); }
  function boot() {
    if (!E.getRole() && E.currentUser()) E.setRole(E.currentUser().role);
    $('#login-screen').classList.add('hidden');
    $('#app-shell').classList.remove('hidden');
    S.page = 'home'; S.tab = {}; S.filter = {}; S.queryRows = null; S.aiAnswer = null;
    try {
      var h0 = (location.hash || '').replace(/^#/, '');
      if (h0 && PAGES[h0] && E.canRead(h0)) S.page = h0;
    } catch (e) { }
    E.runReminderScan();
    render(); clock();
    var u = E.me(); toast('已以 ' + E.ROLES[E.getRole()].name + ' · ' + u.name + ' 登录', 'ok');
  }
  function init() {
    E.load(); bind(); renderLogin(); clock();
    /* 演示便捷入口：index.html?as=sales 直接以该角色账号登录（等价点击角色卡） */
    try {
      var m = /[?&]as=([a-z]+)/.exec(location.search);
      if (m && E.ROLES[m[1]] && !E.currentUser()) {
        var u0 = E.userOfRole(m[1]);
        if (u0) E.login(u0.email, u0.password);
      }
    } catch (e) { }
    var acct = E.currentUser();
    var r = E.getRole();
    if (acct && r && E.ROLES[r]) boot(); else { $('#login-screen').classList.remove('hidden'); $('#app-shell').classList.add('hidden'); }
    setInterval(clock, 30000);
    /* 演示环境：每 60 秒巡检一次（云端等价为每小时自动化任务） */
    setInterval(function () {
      if (!E.getRole()) return;
      var res = E.runReminderScan();
      if (res.sent > 0) { toast('超时巡检：新增 ' + res.sent + ' 条提醒', 'warn'); render(); }
      else updateNotifyDot();
    }, 60000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
