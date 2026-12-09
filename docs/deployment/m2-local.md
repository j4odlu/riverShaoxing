# M2 本地升级与操作

保留M1基线83456f5及milestone/m1-local，不重新初始化项目。当前仍是本地开发验证，不是部署验收。独立PostgreSQL127.0.0.1:55439继续使用；启动/停机见[M1本地说明](m1-local.md)。

## 升级

```powershell
cd E:/River/projects/riverShaoxing/backend
uv run alembic upgrade head
cd ..
uv run python scripts/seed_m2.py --confirm-demo
uv run python scripts/generate_client.py
cd frontend
bun.cmd run build
cd ../backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

新增迁移4c710e5860b5，前序a794719f0ee0，保留全部历史。仅重启本项目对应服务，不终止其他应用。迁移不会自动创建模拟账号。

seed_m2必须手动确认，只允许development模式、回环地址、55439端口、river_dev/river_test库；生成/扩展标明测试的角色及物品，不重置已有密码。为演示扩展已有测试销售角色的订单/主数据权限，生产/仓库获本部门任务权限；正式角色矩阵待确认。原有自定义非测试角色不受该脚本调整。

## 页面及模拟业务

- [产品及物料](http://localhost:8000/catalog)：新建、查找、分类/状态过滤、分页、编辑启停、附件、创建/修改历史。
- [分类、单位及任务部门](http://localhost:8000/dictionaries)：维护基础单位/分类及确认任务目标部门。
- [销售订单](http://localhost:8000/orders)：选择授权客户和启用可销售物品，录入多行数量/单价，保存草稿后查看精确金额，编辑、确认、取消、附件及审计。
- [生产任务](http://localhost:8000/production-tasks)、[仓库任务](http://localhost:8000/warehouse-tasks)：本部门接收真实订单需求，不显示价格。
- [客户档案](http://localhost:8000/customers)接入关联订单；[工作台](http://localhost:8000/workbench)查看授权订单和部门入口。

账号及随机密码仍只在本机忽略的`.local/demo-accounts.json`。新增production@demo.example.com；sales_a/sales_b/manager负责订单，production与warehouse接收，admin管理主数据；其他账号保留M1用途。不要把凭据复制到仓库、截图或公开聊天。

建议试用：管理员建成品/原料→销售A选测试客户A下单→确认→生产及仓库分别登录按订单编号查找并接收→销售查看接收状态→客户详情查看关联订单。另建未接收订单验证取消会关闭两个任务；已有接收任务时取消会被拒绝。任务不等于实际生产或发货。

## 验证

```powershell
# 项目根目录，真实数据库；仅river_test会清理测试数据
uv run python scripts/test_backend.py
uv run python scripts/check_migrations.py
cd backend
uv run mypy app/modules --follow-imports=silent
cd ../frontend
bun.cmd run build
$env:PLAYWRIGHT_BASE_URL='http://localhost:8000'
bun.cmd x playwright test tests/login.spec.ts tests/m1.spec.ts tests/m2.spec.ts --project=chromium --workers=1 --reporter=line
```

数据库测试的M2清理仅删除river_test元数据引用的测试附件UUID，不触碰开发库文件。浏览器在river_dev新增带测试标记的数据，搜索/分页支持重复运行，不清空开发库。

私有附件当前在.local/attachments，直接目录不经静态Web暴露；下载API逐次鉴权。开发者不能只复制数据库而忘记文件内容；正式备份恢复/云存储策略尚未验证。

Docker/云部署、正式税额/应收、实际生产/库存/发货/物流、实体手机及生产文件安全策略不在M2验收范围。数据库降级只在一次性库验证过，会移除M2业务表，正式回退前必须另有备份与授权。
