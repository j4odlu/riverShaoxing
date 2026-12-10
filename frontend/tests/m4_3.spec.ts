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
test.use({ storageState: { cookies: [], origins: [] } })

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
  await page.getByLabel(/选择发货DEMO-FG-1/).check()
  await page.getByLabel("本次发货数量DEMO-FG-1", { exact: true }).fill(quantity)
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

test("真实生产20入库、分批发货12加8、财务分次收款与独立费用付款及手机权限", async ({
  page,
}) => {
  test.setTimeout(180_000)
  const suffix = Date.now().toString()
  const orderCode = `UI-M43-SO-${suffix}`
  const workCode = `UI-M43-WO-${suffix}`
  const receiptCode = `UI-M43-FG-${suffix}`
  const ship12 = `UI-M43-S12-${suffix}`
  const ship8 = `UI-M43-S8-${suffix}`
  await login(page, "sales_a")
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(orderCode)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试M4.3收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("仅供本地全业务流转验证")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill("20")
  await page.getByLabel("单价1", { exact: true }).fill("100")
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(page).toHaveURL(/\?id=(?!new)/)
  const orderUrl = page.url()
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${orderCode} · 已确认`, { exact: true }),
  ).toBeVisible()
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
  await page.getByLabel("本次成品入库数量", { exact: true }).fill("20")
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
  const privateFile = await receive(page, `UI-M43-R500-${suffix}`, "500", true)
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /实际已收款：¥500(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥700(?:\.0+)?(?![\d.])/,
  )
  await receive(page, `UI-M43-R700-${suffix}`, "700")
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
  await receive(page, `UI-M43-R800-${suffix}`, "800")
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /实际已收款：¥800(?:\.0+)?(?![\d.])/,
  )
  await expect(page.getByTestId("finance-business-amounts")).toContainText(
    /尚未结清金额：¥0(?:\.0+)?(?![\d.])/,
  )
  await page.setViewportSize({ width: 390, height: 844 })
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m4-3-finance-business-mobile.png",
    fullPage: true,
  })
  await page.getByRole("button", { name: "独立费用", exact: true }).click()
  await page.getByRole("button", { name: "新建独立费用", exact: true }).click()
  const expenseCode = `UI-M43-EX-${suffix}`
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
    path: "../.local/m4-3-expense-entry-mobile.png",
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
  const paymentCode = `UI-M43-PAY-${suffix}`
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
    path: "../.local/m4-3-expense-payment-mobile.png",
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
})
