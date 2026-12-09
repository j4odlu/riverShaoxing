# M3 本地使用与验证

仅用于本机测试。沿用.env、独立PostgreSQL端口55439；river_dev用于手工/浏览器，river_test仅自动化清理测试。不要把测试脚本指向真实业务库。

## 启动与账号

沿用项目一键本地启动及docs/deployment/local-windows.md。升级在backend执行 `uv run alembic upgrade head`，根目录执行 `uv run python scripts/seed_m3.py --confirm-demo` 手动补充测试生产/仓库角色及仓库；不会写入库存余额、生产实绩或启动时生成模拟数据。重复初始化保留已有密码。

账号从被Git忽略的.local/demo-accounts.json在本机查看，按admin、sales_a、production、warehouse选择，密码随机且不写本文、不提交。若文件缺失且账号已有，使用账号恢复流程，不设生产通用密码。仅测试数据，不接触真实客户资料。

入口：http://localhost:8000/login；库存 /inventory；生产 /production；订单 /orders；个人工作台 /workbench；管理员 /system。请使用localhost，同源认证与前端API配置一致。

## 实际业务操作

1. 管理员在库存页维护仓库类型/负责人/状态；系统管理维护角色、部门及权限。主数据物品启用生产/库存属性并配置基础单位。演示原料DEMO-RAW-1、成品DEMO-FG-1、仓库M3-RAW/M3-FG均明确测试名称。
2. 仓库在库存页新建材料入库草稿，填实际数量、业务日期及来源，可上传附件；检查后确认。余额、流水才改变。初始100与后续50分别建单确认，不直接改余额。
3. 销售以授权客户创建20件订单并确认。生产从工作台进入生产工单，按来源订单查找明细，创建工单20并下达；可拆分计划但不超订单量。
4. 生产申请领料30，仓库从生产工单打开对应草稿确认，原料150→120；生产选择原领料申请退料5，仓库确认120→125。申请草稿不会扣/增库存。
5. 生产登记合格20（也可12+8分批），保存后上传记录附件；成品仍0。申请成品入库12到成品仓，仓库确认后12；另申请8并确认后20。
6. 销售在订单详情查看实际生产工单、计划、合格、不合格及入库；客户详情中的关联订单可进入此页。工单页显示记录、库存单据与操作历史；库存页查看余额/流水和对账。
7. 错单经授权填写原因冲销，追加反向流水；库存不足、存在生产实绩的原领料、已有有效退料的原领料拒绝直接冲销。存在任何库存/生产历史的工单不能直接取消；未执行工单取消时关闭相关草稿。

## 验证命令

根目录 `uv run python scripts/test_backend.py`（真实river_test）；`uv run python scripts/check_migrations.py`（随机临时库，完成后删除）。backend `uv run mypy app/modules --follow-imports=silent --no-error-summary`。frontend `bun run build`。浏览器设置PLAYWRIGHT_BASE_URL=http://localhost:8000，执行 `bun x playwright test tests/login.spec.ts tests/m1.spec.ts tests/m2.spec.ts tests/m3_1.spec.ts tests/m3_2.spec.ts tests/m3_3.spec.ts --project=chromium --workers=1 --reporter=line`。不与其他会话并发清理river_test。

当前没有实际发货、库存预留、正式应收、成本及生产纠错流程。Docker/云部署、备份恢复与实体手机独立待验证；手机浏览器测试为390×844视口，不能代替实体设备或客户正式验收。
