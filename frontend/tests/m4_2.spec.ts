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

test("备货就绪开始计时、实际发货多个运单及通知回传销售手机", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const suffix = Date.now().toString()
  const orderCode = `UI-M42-SO-${suffix}`
  const shipmentCode = `UI-M42-SH-${suffix}`
  const tracking1 = `TEST-M42-A-${suffix}`
  const tracking2 = `TEST-M42-B-${suffix}`

  await login(page, "warehouse")
  await page.goto("/inventory")
  await page
    .getByRole("button", { name: "新建入库或调整", exact: true })
    .click()
  const receiptCode = `UI-M42-IN-${suffix}`
  await page.getByLabel("库存单据编号").fill(receiptCode)
  await selectContains(page, "业务仓库", "M3-FG")
  await page
    .getByLabel("来源说明或调整原因")
    .fill("M4.2本地物流测试成品20件前置")
  await selectContains(page, "库存物品1", "DEMO-FG-1")
  await page.getByLabel("库存数量1", { exact: true }).fill("20")
  await page.getByRole("button", { name: "保存库存草稿", exact: true }).click()
  await page.getByRole("button", { name: "确认库存单据", exact: true }).click()
  await expect(
    page.getByText(`${receiptCode} · 材料入库 · 已确认`, { exact: true }),
  ).toBeVisible()

  await switchRole(page, "sales_a")
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(orderCode)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试M4.2收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("本地物流测试收货地址")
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

  await switchRole(page, "warehouse")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/dispatch-tasks")
  const task = page.locator("section").filter({
    has: page.getByRole("heading", {
      name: `${orderCode} · 待确认备货就绪`,
      exact: true,
    }),
  })
  await expect(task).toBeVisible()
  await selectContains(page, `备货仓库${orderCode}`, "M3-FG")
  await page
    .getByRole("button", {
      name: `确认${orderCode}备货就绪并开始12小时计时`,
      exact: true,
    })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${orderCode} · 待发货计时中`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(page.getByText(/单价：|订单金额：/)).toHaveCount(0)
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-2-dispatch-mobile.png",
    fullPage: true,
  })

  await page.goto("/shipments")
  await page.getByRole("button", { name: "新建发货单", exact: true }).click()
  await page.getByLabel("发货单编号", { exact: true }).fill(shipmentCode)
  await page.getByLabel("查找发货来源订单", { exact: true }).fill(orderCode)
  await selectContains(page, "发货来源订单", orderCode)
  await selectContains(page, "实际发货仓库", "M3-FG")
  await page.getByLabel(/选择发货DEMO-FG-1/).check()
  await page.getByLabel("本次发货数量DEMO-FG-1", { exact: true }).fill("20")
  await page.getByRole("button", { name: "保存发货草稿", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${shipmentCode} · 草稿`,
  )
  await expect(page).toHaveURL(/\?id=(?!new)/)
  const shipmentUrl = page.url()
  await page.getByRole("button", { name: "确认实际发货", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${shipmentCode} · 已确认`,
  )
  await page.getByRole("button", { name: "新增物流运单", exact: true }).click()
  await page.getByLabel("物流公司", { exact: true }).fill("测试物流公司甲")
  await page.getByLabel("运单编号", { exact: true }).fill(tracking1)
  await page.getByLabel("物流联系方式", { exact: true }).fill("000-00000001")
  await page
    .getByLabel("物流备注", { exact: true })
    .fill("人工登记，本地测试第一运单")
  await page.getByRole("button", { name: "保存物流运单", exact: true }).click()
  await expect(
    page.getByRole("heading", {
      name: `测试物流公司甲 · ${tracking1} · 已登记`,
      exact: true,
    }),
  ).toBeVisible()
  await page
    .getByRole("button", { name: `编辑运单${tracking1}`, exact: true })
    .click()
  await page
    .getByLabel("当前物流状态", { exact: true })
    .selectOption("in_transit")
  const handingOver = new Date(Date.now() - 60_000)
    .toLocaleString("sv-SE", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    })
    .replace(" ", "T")
  await page
    .getByLabel("交物流时间（北京时间）", { exact: true })
    .fill(handingOver)
  await page
    .getByLabel("物流修改原因", { exact: true })
    .fill("测试实际交接物流，更新为运输中")
  await page.getByRole("button", { name: "保存物流运单", exact: true }).click()
  const firstTracking = page.locator("article").filter({
    has: page.getByRole("heading", {
      name: `测试物流公司甲 · ${tracking1} · 运输中`,
      exact: true,
    }),
  })
  await expect(firstTracking).toBeVisible()
  await firstTracking.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "测试物流凭证.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("M4.2 LOCAL LOGISTICS TEST"),
  })
  await expect(
    firstTracking.getByRole("button", { name: "下载测试物流凭证.txt" }),
  ).toBeVisible()
  await page.getByRole("button", { name: "新增物流运单", exact: true }).click()
  await page.getByLabel("物流公司", { exact: true }).fill("测试物流公司乙")
  await page.getByLabel("运单编号", { exact: true }).fill(tracking2)
  await page.getByRole("button", { name: "保存物流运单", exact: true }).click()
  await expect(
    page.getByRole("heading", {
      name: `测试物流公司乙 · ${tracking2} · 已登记`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(page.getByText(/订单金额：|单价：/)).toHaveCount(0)
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-2-logistics-warehouse-mobile.png",
    fullPage: true,
  })

  await switchRole(page, "sales_a")
  await page.goto(shipmentUrl)
  await expect(
    page.getByRole("heading", {
      name: `测试物流公司甲 · ${tracking1} · 运输中`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(
    page.getByRole("heading", {
      name: `测试物流公司乙 · ${tracking2} · 已登记`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "新增物流运单", exact: true }),
  ).toHaveCount(0)
  await expect(page.getByRole("button", { name: /编辑运单/ })).toHaveCount(0)
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-2-logistics-sales-mobile.png",
    fullPage: true,
  })
  await page.goto("/dispatch-tasks")
  await expect(
    page.getByRole("heading", {
      name: `${orderCode} · 发货已完成`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: /确认.*备货就绪并开始12小时计时/ }),
  ).toHaveCount(0)
  await page.goto("/workbench")
  const notification = page
    .getByTestId("notification-inbox")
    .getByRole("article")
    .filter({ hasText: orderCode })
    .first()
  await expect(notification).toBeVisible({ timeout: 45000 })
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-2-notifications-mobile.png",
    fullPage: true,
  })
  await notification
    .getByRole("button", { name: `查看通知${orderCode}`, exact: true })
    .click()
  await expect(page).toHaveURL(/\/(shipments|orders|dispatch-tasks)(\?|$)/)
  await page.goto(orderUrl)
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    "已全部发货",
  )
})
