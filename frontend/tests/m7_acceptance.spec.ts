import fs from "node:fs"
import path from "node:path"
import { expect, type Page, test } from "@playwright/test"

const accounts: Record<string, { email: string; password: string }> =
  JSON.parse(
    fs.readFileSync(
      path.resolve(import.meta.dirname, "../../.local/demo-accounts.json"),
      "utf8",
    ),
  )
test.use({ storageState: { cookies: [], origins: [] }, actionTimeout: 15000 })
let customerCode = "",
  productCode = "",
  rawCode = ""
let customerUrl = ""

async function login(page: Page, role: string) {
  await page.goto("/login")
  await page.getByTestId("email-input").fill(accounts[role].email)
  await page.getByTestId("password-input").fill(accounts[role].password)
  await page.getByRole("button", { name: "登录", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "企业首页", exact: true }),
  ).toBeVisible()
}
async function switchRole(page: Page, role: string) {
  if (!(await page.getByTestId("user-menu").isVisible()))
    await page.getByRole("button", { name: "切换导航", exact: true }).click()
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "退出登录" }).click()
  await expect(page.getByTestId("email-input")).toBeVisible()
  await login(page, role)
}
async function selectContains(page: Page, label: string, text: string) {
  const field = page.getByLabel(label, { exact: true })
  const option = field.getByRole("option").filter({ hasText: text }).first()
  await expect(option).toBeAttached()
  await field.selectOption((await option.getAttribute("value"))!)
}
async function noOverflow(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
}
async function shipment(
  page: Page,
  code: string,
  order: string,
  quantity: string,
) {
  await page.goto("/shipments")
  await page.getByRole("button", { name: "新建发货单", exact: true }).click()
  await page.getByLabel("发货单编号", { exact: true }).fill(code)
  await page.getByLabel("查找发货来源订单", { exact: true }).fill(order)
  await selectContains(page, "发货来源订单", order)
  await selectContains(page, "实际发货仓库", "M3-FG")
  await page.getByLabel(`选择发货${productCode}`).check()
  await page
    .getByLabel(`本次发货数量${productCode}`, { exact: true })
    .fill(quantity)
  await page.getByRole("button", { name: "保存发货草稿", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(`${code} · 草稿`)
  await page.getByRole("button", { name: "确认实际发货", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${code} · 已确认`,
  )
  await page.getByRole("button", { name: "新增物流运单", exact: true }).click()
  await page.getByLabel("物流公司", { exact: true }).fill("测试M4.3物流")
  await page.getByLabel("运单编号", { exact: true }).fill(`TR-${code}`)
  await page.getByRole("button", { name: "保存物流运单", exact: true }).click()
  await expect(
    page.getByRole("heading", {
      name: `测试M4.3物流 · TR-${code} · 已登记`,
      exact: true,
    }),
  ).toBeVisible()
}
async function openBusiness(
  page: Page,
  orderCode: string,
  shipmentCode: string,
) {
  await page.goto("/finance")
  await page.getByLabel("搜索订单或发货业务", { exact: true }).fill(orderCode)
  await page.getByRole("button").filter({ hasText: shipmentCode }).click()
  await expect(
    page.getByRole("heading", { name: "发货业务财务详情", exact: true }),
  ).toBeVisible()
  return page.url()
}
async function receive(
  page: Page,
  code: string,
  amount: string,
  upload = false,
) {
  await page.getByRole("button", { name: "新建收款", exact: true }).click()
  await page.getByLabel("收付款编号", { exact: true }).fill(code)
  await page.getByLabel("实际收付款金额", { exact: true }).fill(amount)
  await page
    .getByLabel("收付款备注", { exact: true })
    .fill("本地实际收款测试记录")
  await page
    .getByRole("button", { name: "保存收付款草稿", exact: true })
    .click()
  await expect(page.getByTestId("payment-status")).toHaveText(`${code} · 草稿`)
  let downloadPath = ""
  if (upload) {
    await page.getByLabel("上传附件", { exact: true }).setInputFiles({
      name: "测试财务凭证.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("M4.3 PRIVATE FINANCE TEST"),
    })
    const download = page.waitForResponse(
      (r) =>
        r.request().method() === "GET" &&
        /\/business-files\/download\/[^/]+\/content$/.test(
          new URL(r.url()).pathname,
        ),
    )
    const saved = page.waitForEvent("download")
    await page
      .getByRole("button", { name: "下载测试财务凭证.txt", exact: true })
      .click()
    const response = await download
    expect(response.ok()).toBe(true)
    await saved
    downloadPath = new URL(response.url()).pathname
  }
  await page.getByRole("button", { name: "确认收款", exact: true }).click()
  await expect(page.getByTestId("payment-status")).toHaveText(
    `${code} · 已确认`,
  )
  await expect(page.getByLabel("上传附件", { exact: true })).toHaveCount(0)
  await page
    .getByRole("button", { name: "返回收付款来源", exact: true })
    .click()
  return downloadPath
}
async function denied(page: Page, urls: string[]) {
  const results = await page.evaluate(
    async (paths) =>
      Promise.all(
        paths.map(async (url) => {
          const response = await fetch(url, {
            headers: {
              Authorization: `Bearer ${localStorage.getItem("access_token")}`,
            },
          })
          return response.status
        }),
      ),
    urls,
  )
  for (const status of results) expect([403, 404]).toContain(status)
  await page.goto("/finance")
  await expect(page.getByRole("alert")).toContainText("没有业务财务访问权限")
}

async function status(page: Page, code: string, value: string) {
  await expect(page.getByTestId("lab-status")).toHaveText(`${code} · ${value}`)
}
function pdf(text: string) {
  const stream = `BT /F1 12 Tf 50 750 Td (${text}) Tj ET\n`
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
    `<< /Length ${Buffer.byteLength(stream)} >>\nstream\n${stream}endstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ]
  let data = "%PDF-1.4\n"
  const offsets = [0]
  for (const [i, object] of objects.entries()) {
    offsets.push(Buffer.byteLength(data))
    data += `${i + 1} 0 obj\n${object}\nendobj\n`
  }
  const xref = Buffer.byteLength(data)
  data += `xref\n0 6\n0000000000 65535 f \n${offsets
    .slice(1)
    .map((n) => `${String(n).padStart(10, "0")} 00000 n \n`)
    .join("")}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`
  return Buffer.from(data)
}
async function download(page: Page, filename: string, expected: Buffer) {
  const loaded = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      /\/business-files\/download\/[^/]+\/content$/.test(
        new URL(r.url()).pathname,
      ),
  )
  const saved = page.waitForEvent("download")
  await page
    .getByRole("button", { name: `下载${filename}`, exact: true })
    .click()
  const response = await loaded
  expect(response.ok()).toBe(true)
  expect((await response.body()).equals(expected)).toBe(true)
  await saved
  return new URL(response.url()).pathname
}
async function newRequest(page: Page, code: string, serviceId: string) {
  await page.goto("/laboratory?new=true")
  await page.getByLabel("实验申请编号", { exact: true }).fill(code)
  await page.getByLabel("实验名称", { exact: true }).fill(`测试通用实验${code}`)
  await selectContains(page, "实验申请客户", customerCode)
  await page
    .getByLabel("实验目的", { exact: true })
    .fill("测试产品使用效果，不模拟仪器自动数据")
  await page
    .getByLabel("实验要求", { exact: true })
    .fill("测试要求：按照人工登记的通用方法记录")
  await page
    .getByLabel("样品说明", { exact: true })
    .fill("测试样品一份，不涉及实际客户数据")
  await page.getByLabel(`实验产品${productCode}`, { exact: true }).check()
  await selectContains(page, "可选关联实验服务", serviceId)
  await page
    .getByRole("button", { name: "保存实验申请草稿", exact: true })
    .click()
  await status(page, code, "草稿")
  return page.url()
}
async function submit(page: Page, code: string) {
  const posted = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      /\/laboratory\/[^/]+\/submit$/.test(new URL(r.url()).pathname),
  )
  await page.getByRole("button", { name: "提交实验申请", exact: true }).click()
  const response = await posted
  expect(response.status(), await response.text()).toBe(200)
  await status(page, code, "待实验室接收")
}
async function assign(page: Page, code: string) {
  await page
    .getByRole("button", { name: "实验室接收申请", exact: true })
    .click()
  await status(page, code, "实验室已接收")
  await selectContains(page, "实验执行人员", "测试-实验室人员")
  await page
    .getByLabel("实验分派说明或改派原因", { exact: true })
    .fill("测试实验室经理分派")
  await page.getByRole("button", { name: "分派实验任务", exact: true }).click()
  await status(page, code, "已分派")
}
async function execution(page: Page, outcome: "success" | "failed") {
  await page
    .getByRole("button", { name: "新增实验执行记录", exact: true })
    .click()
  for (const [label, value] of [
    ["执行实验内容", "测试实际执行内容"],
    ["执行实验方法", "测试通用人工方法"],
    ["执行实验过程", "测试人工过程：观察并记录"],
    ["执行实验原始数据", "仅供本地测试数据：25"],
    [
      "执行实验结果",
      outcome === "success" ? "测试有效结果" : "测试失败：样品准备不足",
    ],
    [
      "执行实验结论",
      outcome === "success"
        ? "测试结论：本次有效完成"
        : "测试结论：需要重新实验",
    ],
  ])
    await page.getByLabel(label, { exact: true }).fill(value)
  await page
    .getByLabel("本次实验执行结果", { exact: true })
    .selectOption(outcome)
  await page
    .getByRole("button", { name: "保存实验执行记录", exact: true })
    .click()
  await expect(page.getByTestId("lab-executions")).toContainText(
    outcome === "success" ? "测试有效结果" : "测试失败：样品准备不足",
  )
}
async function report(
  page: Page,
  code: string,
  version: number,
  summary: string,
) {
  await page
    .getByRole("button", {
      name: version === 1 ? "编制实验报告" : "新建报告更正版本",
      exact: true,
    })
    .click()
  await page.getByLabel("实验报告编号", { exact: true }).fill(code)
  await page.getByLabel("实验报告名称", { exact: true }).fill("测试实验报告")
  await page.getByLabel("实验报告结论摘要", { exact: true }).fill(summary)
  if (version > 1)
    await page
      .getByLabel("实验报告更正原因", { exact: true })
      .fill("测试更正：补充结论说明，不覆盖原报告")
  await page.getByRole("button", { name: "保存报告草稿", exact: true }).click()
  const card = page.getByTestId(`lab-report-${version}`)
  await expect(card.getByRole("heading", { level: 3 })).toHaveText(
    `${code} · 第${version}版 · 草稿`,
  )
  return (await card.getAttribute("data-report-id"))!
}

async function materialFlow(
  page: Page,
  workUrl: string,
  code: string,
  quantity: string,
  original?: string,
) {
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: "登记领料或退料", exact: true })
    .click()
  await page.getByLabel("领退料单编号", { exact: true }).fill(code)
  if (original) {
    await page
      .getByLabel("领退料类型", { exact: true })
      .selectOption("material_return")
    await selectContains(page, "原领料单", original)
  }
  if (!original) await selectContains(page, "领退料仓库", "测试原材料仓")
  await page.getByLabel("领退料说明", { exact: true }).fill("M7模拟领退料")
  await page.getByLabel("查找生产材料", { exact: true }).fill(rawCode)
  await selectContains(page, "生产材料1", rawCode)
  await page.getByLabel("领退料数量1", { exact: true }).fill(quantity)
  await page
    .getByRole("button", { name: "提交领退料申请", exact: true })
    .click()
  await switchRole(page, "warehouse")
  await page.goto(workUrl)
  await page.getByRole("button", { name: `确认${code}`, exact: true }).click()
  await expect(
    page.getByRole("heading", { name: new RegExp(`${code}.*已确认`) }),
  ).toBeVisible()
  await switchRole(page, "production")
  await page.goto(workUrl)
}

test("M7_TEST场景A同源客户订单生产库存分批发货物流及财务", async ({ page }) => {
  test.setTimeout(600_000)
  const suffix = Date.now().toString()
  const orderCode = `M7_TEST-SO-${suffix}`
  const workCode = `M7_TEST-WO-${suffix}`
  const receiptCode = `M7_TEST-FG-${suffix}`
  const ship12 = `M7_TEST-S12-${suffix}`
  const ship8 = `M7_TEST-S8-${suffix}`
  customerCode = `M7_TEST_C_${suffix}`
  productCode = `M7_TEST_FG_${suffix}`
  rawCode = `M7_TEST_RAW_${suffix}`
  await login(page, "admin")
  for (const [kind, code] of [
    ["成品", productCode],
    ["原材料", rawCode],
  ]) {
    await page.goto("/catalog")
    await page.getByRole("button", { name: "新建物品", exact: true }).click()
    await page.getByLabel("物品编号", { exact: true }).fill(code)
    await page.getByLabel("物品名称", { exact: true }).fill(`M7模拟${kind}`)
    await page.getByLabel("规格型号", { exact: true }).fill("中文模拟规格")
    await selectContains(page, "物品分类", kind)
    await selectContains(page, "基础计量单位", "公斤")
    if (kind === "成品")
      await page.getByLabel("允许销售", { exact: true }).check()
    await page.getByLabel("参与生产", { exact: true }).check()
    await page.getByLabel("参与库存管理", { exact: true }).check()
    await page.getByRole("button", { name: "保存物品", exact: true }).click()
    await page.getByLabel("搜索物品编号、名称或规格").fill(code)
    await expect(
      page.getByRole("button").filter({ hasText: code }),
    ).toBeVisible()
  }
  await switchRole(page, "sales_a")
  await page.goto("/customers")
  await page.getByRole("button", { name: "新建客户", exact: true }).click()
  await page.getByLabel("客户编号", { exact: true }).fill(customerCode)
  await page.getByLabel("客户名称", { exact: true }).fill("M7模拟综合客户")
  await page.getByLabel("客户分类", { exact: true }).fill("M7模拟")
  await page.getByLabel("联系人", { exact: true }).fill("模拟联系人")
  await selectContains(page, "技术服务负责人", "测试-技术服务人员A")
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  await page.getByRole("button").filter({ hasText: customerCode }).click()
  customerUrl = page.url()
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(orderCode)
  await page.getByLabel("查找授权客户", { exact: true }).fill(customerCode)
  await selectContains(page, "订单客户", customerCode)
  await page.getByLabel("收货人", { exact: true }).fill("测试M4.3收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("仅供本地全业务流转验证")
  await page.getByLabel("查找可销售物品", { exact: true }).fill(productCode)
  await selectContains(page, "产品1", productCode)
  await page.getByLabel("数量1", { exact: true }).fill("20")
  await page.getByLabel("单价1", { exact: true }).fill("100")
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(page).toHaveURL(/\?id=(?!new)/)
  const orderUrl = page.url()
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${orderCode} · 已确认`, { exact: true }),
  ).toBeVisible()
  for (const [role, route] of [
    ["production", "/production-tasks"],
    ["warehouse", "/warehouse-tasks"],
  ]) {
    await switchRole(page, role)
    await page.goto(route)
    await page.getByLabel("按订单编号搜索任务").fill(orderCode)
    await page
      .getByRole("button", { name: `接收${orderCode}`, exact: true })
      .click()
    await expect(
      page.getByRole("heading").filter({ hasText: orderCode }),
    ).toContainText("已接收")
  }
  await switchRole(page, "production")
  await page.goto("/production")
  await page.getByRole("button", { name: "新建生产工单", exact: true }).click()
  await page.getByLabel("生产工单编号", { exact: true }).fill(workCode)
  await page.getByLabel("查找来源订单编号", { exact: true }).fill(orderCode)
  await selectContains(page, "来源订单明细", orderCode)
  await page.getByLabel("计划生产数量", { exact: true }).fill("20")
  await page.getByRole("button", { name: "保存生产草稿", exact: true }).click()
  await expect(
    page.getByText(`${workCode} · 草稿`, { exact: true }),
  ).toBeVisible()
  const workUrl = page.url()
  await page.getByRole("button", { name: "下达生产工单", exact: true }).click()
  await expect(
    page.getByText(`${workCode} · 已下达`, { exact: true }),
  ).toBeVisible()
  await switchRole(page, "warehouse")
  await page.goto("/inventory")
  await page
    .getByRole("button", { name: "新建入库或调整", exact: true })
    .click()
  await page.getByLabel("库存单据编号").fill(`M7_TEST_IN_${suffix}`)
  await selectContains(page, "业务仓库", "M3-RAW")
  await page.getByLabel("来源说明或调整原因").fill("M7模拟原料入库150")
  await page.getByLabel("查找库存物品", { exact: true }).fill(rawCode)
  await selectContains(page, "库存物品1", rawCode)
  await page.getByLabel("库存数量1", { exact: true }).fill("150")
  await page.getByRole("button", { name: "保存库存草稿", exact: true }).click()
  await page.getByRole("button", { name: "确认库存单据", exact: true }).click()
  await switchRole(page, "production")
  await materialFlow(page, workUrl, `M7_TEST_ISS_${suffix}`, "30")
  await materialFlow(
    page,
    workUrl,
    `M7_TEST_RET_${suffix}`,
    "5",
    `M7_TEST_ISS_${suffix}`,
  )
  await page.getByRole("button", { name: "登记生产记录", exact: true }).click()
  await page.getByLabel("本次合格数量", { exact: true }).fill("20")
  await page.getByLabel("本次不合格数量", { exact: true }).fill("0")
  await page
    .getByLabel("生产记录备注", { exact: true })
    .fill("M4.3真实业务页面测试20件")
  await page.getByRole("button", { name: "保存生产记录", exact: true }).click()
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际合格完成：20(?:\.0+)?/,
  )
  await page.getByRole("button", { name: "申请成品入库", exact: true }).click()
  await page.getByLabel("成品入库单编号", { exact: true }).fill(receiptCode)
  await selectContains(page, "成品入库仓库", "测试成品仓")
  await page.getByLabel("本次成品入库数量", { exact: true }).fill("12")
  await page
    .getByLabel("成品入库说明", { exact: true })
    .fill("M4.3本地测试完工入库")
  await page
    .getByRole("button", { name: "提交成品入库申请", exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${receiptCode} · 完工入库 · 草稿`,
      exact: true,
    }),
  ).toBeVisible()
  await switchRole(page, "warehouse")
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: `确认${receiptCode}`, exact: true })
    .click()
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际入库：12(?:\.0+)?/,
  )
  await switchRole(page, "production")
  await page.goto(workUrl)
  await page.getByRole("button", { name: "申请成品入库", exact: true }).click()
  await page
    .getByLabel("成品入库单编号", { exact: true })
    .fill(`${receiptCode}-8`)
  await selectContains(page, "成品入库仓库", "测试成品仓")
  await page.getByLabel("本次成品入库数量", { exact: true }).fill("8")
  await page.getByLabel("成品入库说明", { exact: true }).fill("M7第二批入库8")
  await page
    .getByRole("button", { name: "提交成品入库申请", exact: true })
    .click()
  await switchRole(page, "warehouse")
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: `确认${receiptCode}-8`, exact: true })
    .click()
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际入库：20(?:\.0+)?/,
  )
  await shipment(page, ship12, orderCode, "12")
  await shipment(page, ship8, orderCode, "8")

  await switchRole(page, "finance")
  await openBusiness(page, orderCode, ship12)
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /本次发货业务金额：¥1,200(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥0(?:\.0+)?(?![\d.])/,
  )
  await page
    .getByRole("button", { name: "确认业务财务记录", exact: true })
    .click()
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥1,200(?:\.0+)?(?![\d.])/,
  )
  const financeUrl = page.url()
  const businessId = new URL(financeUrl).searchParams.get("id")!
  const privateFile = await receive(page, `M7_TEST-R500-${suffix}`, "500", true)
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /实际已收款：¥500(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥700(?:\.0+)?(?![\d.])/,
  )
  await receive(page, `M7_TEST-R700-${suffix}`, "700")
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /实际已收款：¥1,200(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥0(?:\.0+)?(?![\d.])/,
  )
  await openBusiness(page, orderCode, ship8)
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /本次发货业务金额：¥800(?:\.0+)?(?![\d.])/,
  )
  await page
    .getByRole("button", { name: "确认业务财务记录", exact: true })
    .click()
  await expect(
    page.getByRole("button", { name: "新建收款", exact: true }),
  ).toBeVisible()
  await receive(page, `M7_TEST-R800-${suffix}`, "800")
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /实际已收款：¥800(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥0(?:\.0+)?(?![\d.])/,
  )
  await page.setViewportSize({ width: 390, height: 844 })
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m7-finance-business-mobile.png",
    fullPage: true,
  })
  await page.getByRole("button", { name: "独立费用", exact: true }).click()
  await page.getByRole("button", { name: "新建独立费用", exact: true }).click()
  const expenseCode = `M7_TEST-EX-${suffix}`
  await page.getByLabel("费用编号", { exact: true }).fill(expenseCode)
  await page.getByLabel("费用类别", { exact: true }).fill("测试办公费用")
  await page.getByLabel("费用金额", { exact: true }).fill("123.45")
  await selectContains(page, "费用所属部门", "财务部")
  await page
    .getByLabel("费用往来方", { exact: true })
    .fill("测试办公用品供应商")
  await page
    .getByLabel("费用说明", { exact: true })
    .fill("独立费用测试，不关联客户订单工单")
  await expect(page.getByLabel("可选关联客户", { exact: true })).toHaveValue("")
  await expect(page.getByLabel("可选关联订单", { exact: true })).toHaveValue("")
  await expect(page.getByLabel("可选关联工单", { exact: true })).toHaveValue("")
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m7-expense-entry-mobile.png",
    fullPage: true,
  })
  await page.getByRole("button", { name: "保存费用草稿", exact: true }).click()
  await expect(page.getByTestId("expense-status")).toHaveText(
    `${expenseCode} · 草稿`,
  )
  await page.getByRole("button", { name: "确认费用", exact: true }).click()
  await expect(page.getByTestId("expense-status")).toHaveText(
    `${expenseCode} · 已确认`,
  )
  await page.getByRole("button", { name: "新建费用付款", exact: true }).click()
  const paymentCode = `M7_TEST-PAY-${suffix}`
  await page.getByLabel("收付款编号", { exact: true }).fill(paymentCode)
  await page.getByLabel("实际收付款金额", { exact: true }).fill("123.45")
  await page
    .getByRole("button", { name: "保存收付款草稿", exact: true })
    .click()
  await expect(page.getByTestId("payment-status")).toHaveText(
    `${paymentCode} · 草稿`,
  )
  await page.getByRole("button", { name: "确认付款", exact: true }).click()
  await expect(page.getByTestId("payment-status")).toHaveText(
    `${paymentCode} · 已确认`,
  )
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m7-expense-payment-mobile.png",
    fullPage: true,
  })
  await page
    .getByRole("button", { name: "返回收付款来源", exact: true })
    .click()
  await expect(page.getByTestId("expense-balances")).toHaveText(
    /实际已付款：¥123\.45 · 尚未支付：¥0(?:\.0+)?/,
  )
  await switchRole(page, "sales_a")
  await denied(page, [`/api/v1/finance/business/${businessId}`, privateFile])
  await page.goto(orderUrl)
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    "已全部发货",
  )
  await expect(page.getByText(/实际已收款|尚未结清金额/)).toHaveCount(0)
  await switchRole(page, "warehouse")
  await denied(page, [`/api/v1/finance/business/${businessId}`, privateFile])
  const reconciliation = await page.evaluate(async () => {
    const r = await fetch("/api/v1/inventory/reconcile", {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("access_token")}`,
      },
    })
    return { status: r.status, data: await r.json() }
  })
  expect(reconciliation.status).toBe(200)
  expect(reconciliation.data.differences).toEqual([])
  await page.goto("/inventory")
  await page.getByRole("button", { name: "库存余额", exact: true }).click()
  for (const [code, quantity] of [
    [rawCode, "125"],
    [productCode, "0"],
  ]) {
    await page.getByLabel("搜索库存物品编号或名称").fill(code)
    const row = page
      .locator("section")
      .filter({ has: page.locator("strong").filter({ hasText: code }) })
    await expect(row).toHaveCount(1)
    await expect(row).toContainText(
      new RegExp(`实际库存：${quantity}(?:\\.0+)?(?:[^0-9]|$)`),
    )
  }

  await switchRole(page, "manager")
  await page.goto(orderUrl)
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    "已全部发货",
  )
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    `TR-${ship12}`,
  )
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    `TR-${ship8}`,
  )
  fs.writeFileSync(
    path.resolve(
      import.meta.dirname,
      `../../.local/m7-source-${test.info().project.name}.json`,
    ),
    JSON.stringify(
      {
        test_data: true,
        suffix,
        customerCode,
        productCode,
        rawCode,
        customerUrl,
        orderCode,
        workCode,
        ship12,
        ship8,
        expenseCode,
        orderUrl,
        workUrl,
      },
      null,
      2,
    ),
  )
})
test("M7_TEST场景B同源客户技术服务反馈实验报告及360", async ({ page }) => {
  test.setTimeout(600_000)
  const source = JSON.parse(
    fs.readFileSync(
      path.resolve(
        import.meta.dirname,
        `../../.local/m7-source-${test.info().project.name}.json`,
      ),
      "utf8",
    ),
  )
  expect(source.test_data).toBe(true)
  ;({ customerCode, productCode, rawCode, customerUrl } = source)
  const {
    suffix: sourceSuffix,
    orderCode,
    workCode,
    ship12,
    ship8,
    expenseCode,
    orderUrl,
    workUrl,
  } = source
  const suffix = `${sourceSuffix}_${Date.now()}`
  await login(page, "tech_a")
  await page.setViewportSize({ width: 390, height: 844 })
  const serviceCode = `M7_TEST_SVC_${suffix}`,
    feedbackCode = `M7_TEST_FB_${suffix}`,
    labCode = `M7_TEST_LAB_${suffix}`,
    reportCode = `M7_TEST_RPT_${suffix}`
  await page.goto("/services?id=new")
  await page.getByLabel("服务记录编号", { exact: true }).fill(serviceCode)
  await selectContains(page, "服务客户", customerCode)
  await page.getByLabel(`服务产品${productCode}`, { exact: true }).check()
  await page.getByLabel("服务方式", { exact: true }).selectOption("onsite")
  await page.getByLabel("服务地点", { exact: true }).fill("M7模拟客户现场")
  await page
    .getByLabel("服务目的", { exact: true })
    .fill("M7检查新产品使用情况")
  await page
    .getByLabel("服务内容", { exact: true })
    .fill("M7现场记录，明确模拟并非真实经营数据")
  await page.getByRole("button", { name: "保存服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${serviceCode} · 草稿`,
  )
  const serviceUrl = page.url(),
    serviceId = new URL(serviceUrl).searchParams.get("id")!
  const image = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=",
    "base64",
  )
  await page.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "M7模拟现场图片.png",
    mimeType: "image/png",
    buffer: image,
  })
  await expect(
    page.getByRole("button", { name: "下载M7模拟现场图片.png", exact: true }),
  ).toBeVisible()
  await download(page, "M7模拟现场图片.png", image)
  // Valid synthetic H264 MP4, generated with FFmpeg color=blue 160x120, one second.
  const video = Buffer.from(
    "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",
    "base64",
  )
  await page.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "M7模拟现场短视频.mp4",
    mimeType: "video/mp4",
    buffer: video,
  })
  await expect(
    page.getByRole("button", { name: "下载M7模拟现场短视频.mp4", exact: true }),
  ).toBeVisible()
  const videoPath = await download(page, "M7模拟现场短视频.mp4", video)

  await page.getByRole("button", { name: "提交服务记录", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${serviceCode} · 已提交`,
  )
  await switchRole(page, "sales_a")
  await page.goto("/workbench")
  await expect(
    page
      .getByTestId("notification-inbox")
      .getByRole("article")
      .filter({ hasText: serviceCode })
      .first(),
  ).toBeVisible({ timeout: 45000 })
  await switchRole(page, "tech_a")
  await page.goto(`/feedback?new=true&service_id=${serviceId}`)
  await page.getByLabel("反馈编号", { exact: true }).fill(feedbackCode)
  await selectContains(page, "反馈客户", customerCode)
  await selectContains(page, "可选关联服务记录", serviceCode)
  await page.getByLabel("反馈标题", { exact: true }).fill("M7模拟产品包装问题")
  await page
    .getByLabel("反馈详细描述", { exact: true })
    .fill("M7模拟需仓库核实产品包装标识，保留原始内容")
  await page.getByLabel(`反馈产品${productCode}`, { exact: true }).check()
  await page.getByRole("button", { name: "保存反馈草稿", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 草稿`,
  )
  const feedbackUrl = page.url()
  await page.getByRole("button", { name: "提交反馈", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 待总经办接收`,
  )
  await switchRole(page, "office")
  await page.goto(feedbackUrl)
  await page.getByRole("button", { name: "总经办接收", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 总经办已接收`,
  )
  await selectContains(page, "反馈责任部门", "仓库")
  await selectContains(page, "反馈处理人员", "测试-仓库人员")
  await page
    .getByLabel("反馈分派说明或改派原因", { exact: true })
    .fill("M7模拟分派仓库核实")
  await page.getByRole("button", { name: "分派责任人员", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 已分派`,
  )
  await switchRole(page, "warehouse")
  await page.goto(feedbackUrl)
  const preserved = "M7模拟包装已核实，结果返还总经办"
  const resultInput = page.getByLabel("反馈处理进展或结果", { exact: true })
  await resultInput.fill(preserved)
  let releaseStart!: () => void
  const startGate = new Promise<void>((resolve) => {
    releaseStart = resolve
  })
  const startRoute = "**/api/v1/feedback/*/start"
  await page.route(startRoute, async (route) => {
    const actual = await route.fetch()
    await startGate
    await route.fulfill({ response: actual })
  })
  await page.getByRole("button", { name: "开始处理", exact: true }).click()
  try {
    await expect(resultInput).toBeDisabled()
    await expect(resultInput).toHaveValue(preserved)
  } finally {
    releaseStart()
  }
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 处理中`,
  )
  await expect(resultInput).toBeEnabled()
  await expect(resultInput).toHaveValue(preserved)
  await page.unroute(startRoute)
  await page.getByRole("button", { name: "提交处理结果", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 已提交处理结果`,
  )
  await switchRole(page, "office")
  await page.goto(feedbackUrl)
  await page
    .getByLabel("反馈关闭或退回原因", { exact: true })
    .fill("M7模拟总经办核实后关闭")
  await page.getByRole("button", { name: "确认关闭反馈", exact: true }).click()
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${feedbackCode} · 已关闭`,
  )
  await switchRole(page, "tech_a")
  const labUrl = await newRequest(page, labCode, serviceCode)
  await submit(page, labCode)
  await switchRole(page, "lab_manager")
  await page.goto(labUrl)
  await assign(page, labCode)
  await switchRole(page, "lab")
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto(labUrl)
  await page.getByRole("button", { name: "开始实验执行", exact: true }).click()
  await execution(page, "success")
  await page
    .getByRole("button", { name: "标记实验执行完成", exact: true })
    .click()
  await status(page, labCode, "执行完成待报告")
  const reportId = await report(
    page,
    reportCode,
    1,
    "M7模拟实验报告结论，不作真实检测依据",
  )
  const reportBytes = pdf(`M7 SIMULATED REPORT ${suffix}`),
    reportName = `M7模拟报告-${suffix}.pdf`
  await page
    .getByTestId("lab-report-1")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({
      name: reportName,
      mimeType: "application/pdf",
      buffer: reportBytes,
    })
  await expect(
    page.getByRole("button", { name: `下载${reportName}`, exact: true }),
  ).toBeVisible()
  await switchRole(page, "lab_manager")
  await page.goto(labUrl)
  await page.getByRole("button", { name: "确认报告第1版", exact: true }).click()
  await page.getByRole("button", { name: "发布报告第1版", exact: true }).click()
  await status(page, labCode, "报告已发布")
  for (const role of ["sales_a", "tech_a"]) {
    await switchRole(page, role)
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto("/workbench")
    const notice = page
      .getByTestId("notification-inbox")
      .getByRole("article")
      .filter({ hasText: reportCode })
      .first()
    await expect(notice).toBeVisible({ timeout: 45000 })
    await notice.getByRole("button").click()
    await expect(page.getByTestId("lab-report-1")).toBeVisible()
    await download(page, reportName, reportBytes)
    await noOverflow(page)
    await page.goto(customerUrl)
    for (const code of [serviceCode, feedbackCode, labCode])
      await expect(
        page.getByRole("button").filter({ hasText: code }),
      ).toBeVisible()
  }
  await page.screenshot({
    path: `../.local/m7-connected-${test.info().project.name}-mobile.png`,
    fullPage: true,
  })
  await switchRole(page, "sales_b")
  const videoDenied = await page.evaluate(async (url) => {
    const r = await fetch(url, {
      headers: {
        Authorization: `Bearer ${localStorage.getItem("access_token")}`,
      },
    })
    return r.status
  }, videoPath)
  expect([403, 404]).toContain(videoDenied)
  await page.goto(customerUrl)
  await expect(page.getByRole("alert")).toContainText("客户不存在或无访问权限")
  fs.writeFileSync(
    path.resolve(
      import.meta.dirname,
      `../../.local/m7-connected-${test.info().project.name}.json`,
    ),
    JSON.stringify(
      {
        test_data: true,
        prefix: suffix,
        customerCode,
        productCode,
        rawCode,
        orderCode,
        workCode,
        ship12,
        ship8,
        expenseCode,
        serviceCode,
        feedbackCode,
        labCode,
        reportCode,
        reportId,
        customerUrl,
        orderUrl,
        workUrl,
      },
      null,
      2,
    ),
  )
})
