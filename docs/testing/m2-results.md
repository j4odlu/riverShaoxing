# M2 实际交付与测试结果

日期2026-12-09（Asia/Taipei）；分支codex/m2-orders；用户指定基线83456f5 / milestone/m1-local。全部为本地虚构测试业务，尚未客户正式验收或生产部署。

## 实际闭环

客户档案→统一物品/分类/基础单位→多明细销售订单草稿→精确金额→确认→生产及仓库各一项持久化任务→两部门登录接收→销售详情/工作台查看实时状态→客户360关联订单。另验证未接收订单取消同步关闭任务；已接收禁止直接取消。物品及订单支持私有附件，订单支持修改/确认/取消审计和交易快照。

没有创建虚构库存、生产完成量、发货量、物流或正式应收；上述实际生产、库存和财务模块仍未开发。

## M1快速审查

工作区初始干净，基线标签与83456f5一致，创建M2分支；读取现有规范、迁移、需求矩阵与M1验收记录。实际重跑原91后端测试：91通过，0失败，29.35秒。独立只读审查未发现阻塞M2缺陷，复用M1角色、员工及Customer权限；两项非阻塞债务见[m2-review.md](m2-review.md)。

## 后端测试

命令（根目录）：`uv run python scripts/test_backend.py`。

- 最终 **120通过、0失败、0跳过**，50.76秒，原91项+M2新增29项；真实PostgreSQL18.6的独立river_test。
- 原始JUnit：`.local/backend-results.xml`；新增代码：backend/tests/test_m2.py、m2_support.py。测试仅清理该测试库及该库引用的附件UUID，不清空开发库或删除开发附件。
- 覆盖统一成品/原料、重复编号、停用/不允许销售、字典/查询/分页、授权客户及跨销售、金额/精度/非法数值/注入/溢出、草稿/版本、交易快照、确认/取消/任务接收、重复请求、并发创建/确认、取消与接收真实并发、部门和价格/附件/审计范围。
- 真实PG触发器故意拒绝第二任务插入：API409，订单仍草稿，无任务、无确认审计；验证事务整体回滚。没有用Mock证明M2业务。
- 唯一警告为上游Starlette TestClient使用httpx的弃用提示，保留M0/M1测试标准。

## 迁移测试

命令：`uv run python scripts/check_migrations.py`。

随机创建的全新PostgreSQL库中执行8步：upgrade head/check；downgrade M1(a794719f0ee0)/upgrade head/check；downgrade M0(fe56fa70289e)/upgrade head/check。全部通过，三次检查无模型漂移；随后只删除脚本自建的随机库。开发库只执行增量upgrade，当前head=4c710e5860b5。

## 实际浏览器业务

命令（frontend）：`PLAYWRIGHT_BASE_URL=http://localhost:8000` 环境下执行 `bun x playwright test tests/login.spec.ts tests/m1.spec.ts tests/m2.spec.ts --project=chromium --workers=1 --reporter=line`。

- 最终 **26通过、0失败、0跳过**，33.8秒。原21项（含一次认证setup）+M2新增5项。
- M0/M1页面回归保留；M1“尚未开放”断言从6变5，仅因客户360销售订单接入，未删除原断言或降低权限标准。
- 管理员中文页面管理分类、单位、路由、产品/原料启停及真实附件上传；销售录入两产品订单（3×0.105=0.32、2.5×12.34=30.85，合计31.17）、下载附件、确认；生产/仓库通过登录表单进入各自任务并接收，销售登录查看状态及客户关联/工作台订单。
- 草稿编辑、确认后禁止直接编辑、取消同步关闭任务、跨销售搜索及直接访问拒绝均实际操作。
- Chromium 390×844视口实际新建确认订单、切换生产账号接收任务，并检查页面无横向溢出；不是实体手机/iOS Safari认证。
- 截图已检查：`.local/m2-order-desktop.png`、m2-order-mobile.png、m2-production-tasks.png、m2-warehouse-tasks.png、m2-task-mobile.png；产物和凭据不提交。
- 早期前端编译发现仅导出OrderCreate/OrderUpdate而无OrderInput，已从生成类型派生输入并通过tsc；没有绕过类型检查。M2业务首轮112项通过，加入审查回归后119项通过，补充取消/接收并发后120项通过。

## 构建、审查与范围复核

- `bun run build`：Vite2259模块及TypeScript通过；OpenAPI客户端通过现有generate_client.py实际重新生成。
- `uv run mypy app/modules --follow-imports=silent`：26个源文件通过；新增及修改后端代码Ruff、前端Biome通过。
- 独立审查发现草稿重复编号异常边界、价格写入/附件范围两项P2，均已修复、实际PG回归并由独立Agent只读复验。详见[m2-review.md](m2-review.md)。
- [20项验收追踪](m2-acceptance.md)逐项映射代码与证据；新增依赖为0，未切框架、未重建组织权限、未引入工作流/消息引擎，没有超前库存或财务业务。

## 业务假设及未执行

正式含税/税率/折扣/零价规则、正式角色矩阵、已接收任务撤销、订单变更审批仍待确认；当前采用[m2-rules.md](../business/m2-rules.md)中明确的测试策略。

Docker/云部署、云存储、文件/数据库备份恢复、生产安全及性能验收、实体手机/其他浏览器、非登录的完整上游E2E未执行。没有声称完整经营系统或部署完成。正式客户验收未执行。
