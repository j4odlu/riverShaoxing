# M7 真实前端业务及浏览器验证

2026-12-11。本记录只陈述实际执行；本地模拟不等于客户正式验收，手机视口不等于实体手机。最终Chrome/Firefox/WebKit A+B共6项通过/0失败/0跳过，先前失败及修复分别保留。

## 环境与方法

Windows 11 Pro for Workstations 10.0.26300 x64；Playwright 1.62.1。原有测试/页面只读复用，新独立`playwright.m7.config.ts`不改变原主配置。全部业务写入都由真实UI执行，登录角色来自忽略的本机账号文件，不打印密码或令牌；仅只读API做库存对账，无API预造业务。数据仅本轮唯一M7_TEST前缀，未清理开发数据或river_test。

实际headless启动：Chrome 158.0.8127.108、Firefox153.0、WebKit26.5成功，Edge channel缺可执行文件。Firefox/WebKit由`bun x playwright install firefox webkit`下载到工具缓存，没有安装宿主浏览器或改变系统功能。直接Bun执行临时launch脚本挂起后停止自己进程，改Node运行探测成功；不将该尝试计业务用例。

A为单一客户/新物品/新原料的完整订单履约，B读取A输出的本project来源清单继续同一客户技术服务→反馈→实验报告。输出清单、日志及截图在.local，不提交。B不是无关联的独立DEMO-A-1数据。初次A因helper在选原领料单后仍选择系统已锁定的仓库字段超时，修为退料沿原单仓库；保留本次部分测试业务，不计通过。第二轮A实际1通过/0失败，31.1秒；后加库存余额页面125/0断言还需最终复验。

## 场景与证据（最终结果后追加）

A：销售建客户绑技术；管理员建专用成品/原料；销售下单20×100；生产和仓库实际接收；工单下达；原料150入库、领30、退5；实际合格20、分批成品入库12+8；分批发货12+8及人工物流；财务确认1200/800、500+700及800收款、独立费用123.45和付款；销售/经理查看履约与运单；库存余额/流水对账。全部数量来自真实源单，无虚构库存或生产量。

B：同客户现场服务图片/合法短视频上传下载并提交回传销售；服务关联反馈→总经办接收分派→仓库处理→总经办关闭；同客户同服务实验申请→实验室接收分派→实际模拟执行记录→PDF编制上传→确认发布→销售和技术通知/字节下载、客户360关联历史。视频fixture是真实FFmpeg9.0.2生成1秒160×120蓝色H264 MP4，2289字节，内嵌bitstream便于重跑，不冒充实际客户现场视频。

最终运行命令（frontend目录，先跑A创建该project来源，再B续同客户）：

```powershell
bun x playwright test --config playwright.m7.config.ts --project chrome --project firefox --project webkit
```

最终已执行的A/B结果见下文；Edge缺标准可执行文件，不在此命令中冒充通过。

## 实体设备人工步骤

Android Chrome和iPhone Safari本轮未有实体设备。获得授权隔离试用HTTPS入口后，分别记录设备型号/系统/浏览器/网络/时间，使用明确模拟角色账号执行：登录；中文客户/编号检索；日期输入；工作台直达；订单/物流/历史查看；技术服务现场拍照/选图及视频上传；问题反馈；实验申请；已发布PDF查看与下载；部门事项接收/结果；通知未读到已读；退出后旧链接/API/私有文件拒绝。验证横竖屏、键盘遮挡、长中文名称、下载打开方式、网络中断重试。每步登记预期/实际、截图及问题编号；不能用开发端口公开暴露或手机视口截图冒充实体设备验证。


## A最终兼容结果

`bun x playwright test --config playwright.m7.config.ts --project chrome --project firefox --project webkit -g 场景A`：3通过/0失败/0跳过，2.2分钟；日志.local/m7-A-engines.log。三个引擎均实际执行完整A，不是只打开登录页；包括中文客户/规格、日期、库存余额125/0、手机财务页无横溢出及附件。较早Chromium A为1通过31.1秒（当时仅缺后补库存余额UI断言，已有reconcile），不重复计作三引擎结果。

该段记录A完成时的时序；B最终实际结果见下文。


## B调试与真实问题

新backend视频支持后，Chromium B首轮已实际通过PNG/合法MP4上传和逐字节下载、服务提交及销售通知；但测试在反馈保存后未等待导航就保存URL，office打开仍?new=true被正确拒绝，属新脚本错误。加草稿状态等待后再取URL，并给每次B续跑不同suffix，A客户/物品/订单不变；旧部分链保留不计完整通过。

B第二轮发生实际快操作输入风险：仓库点“开始处理”后立即在已有文本框填写，异步刷新将输入清空，提交按钮disabled。快照显示源已处理中但textarea为空；证据.local/m7-browser-failures/feedback-input-loss。已反馈根作为独立UX问题，不把等待状态的测试改动视为软件已修。后续用例先等待明确业务状态再填写，以继续检查其余流程；修复/复验结论待根记录。


B第三轮：根反馈修复后的真实start响应延迟回归通过（预写内容→延迟服务器真实响应→输入disabled且保留→成功后enabled且保留→提交结果），继续完成反馈关闭、实验执行及报告发布、销售通知与PDF字节下载；390手机报告页发现长合法文件名下载按钮横溢出，document.scrollWidth429>390。只读DOM仅下载button越界(left58/right428.58，whitespace-nowrap)。证据.local/m7-overflow.json和m7-overflow-report-mobile.png；未放宽noOverflow或截去编号，等待根最小样式修复后复验。


## 最终B与缺陷复验

根修复反馈异步输入（busy禁用、非提交动作保留content、按反馈id隔离）及下载长名换行后，对原失败长名报告只读复验：viewport390/scroll390，越界elements=[]；最新.local/m7-overflow.json与截图是修复后证据，修前429的实际终端观察及.local/m7-B-third.log失败保留。

`bun x playwright test --config playwright.m7.config.ts --project chrome --project firefox --project webkit -g 场景B`：3通过/0失败/0跳过，3.7分钟，.local/m7-B-engines-final.log。各引擎均在同一反馈内完成延迟真实start响应回归：预填→route.fetch真实API并延迟响应→输入disabled且原值不丢→放行后处理中/enabled仍原值→提交结果成功。没有Mock业务数据或通过等待状态隐藏缺陷。

PNG/MP4分别上传并逐字节下载，服务通知回销售；关联反馈经总经办/仓库真实关闭；同客户同服务实验执行、报告上传确认发布，销售/技术分别经通知打开并逐字节下载PDF，390无溢出；客户360可查服务/反馈/实验；sales_b视频直接URL403/404且客户详情拒绝。完成清单.local/m7-connected-{chrome,firefox,webkit}.json及同名mobile.png记录实际同源业务入口，WebKit手机客户360截图已亲自查看，信息清楚，无横向溢出。

最终为3引擎×A/B六项，不加总早期Chromium或同一场景重跑。早期A一次脚本失败，B三次失败（一次脚本导航、一次真实输入丢失、一次真实长名溢出）均已记录。两个真实UI缺陷由根最小修复，三引擎严格复验通过；未修改经营规则、未API预造业务/清库，部分调试链保留M7_TEST并不计完整通过。

## 未执行与范围

Edge channel缺本机标准可执行文件，未擅自安装宿主浏览器，不宣称Edge通过。WebKit为Windows实际Playwright引擎，不等于macOS Safari/iPhone。Chrome为本机真实Chrome headless，Firefox为真实工具引擎；390×844仅手机视口。实体Android/iPhone、实际手机摄像头/文件选择/PDF打开、云HTTPS/外网未执行，准确人工步骤见前文。性能、并发、事务/12小时边界由根单列真实PG及容量测试，本页六项不是完整安全或性能证明。
