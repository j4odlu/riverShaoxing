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

async function login(page: Page, key: string) {
  await page.goto("/login")
  await page.getByTestId("email-input").fill(accounts[key].email)
  await page.getByTestId("password-input").fill(accounts[key].password)
  await page.getByRole("button", { name: "登录", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "企业首页", exact: true }),
  ).toBeVisible()
}

async function switchRole(page: Page, key: string) {
  if (!(await page.getByTestId("user-menu").isVisible()))
    await page.getByRole("button", { name: "切换导航", exact: true }).click()
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "退出登录" }).click()
  await expect(page.getByTestId("email-input")).toBeVisible()
  await login(page, key)
}

async function selectContains(page: Page, label: string, text: string) {
  const field = page.getByLabel(label, { exact: true })
  const option = field.getByRole("option").filter({ hasText: text }).first()
  await expect(option).toBeAttached()
  await field.selectOption((await option.getAttribute("value"))!)
}

function scaled(value: string): bigint {
  const [whole, fraction = ""] = value.replaceAll(",", "").split(".")
  return BigInt(whole) * 10000n + BigInt(fraction.padEnd(4, "0"))
}

async function rawBalance(page: Page) {
  await page.goto("/inventory")
  await page.getByRole("button", { name: "库存余额", exact: true }).click()
  await page.getByLabel("搜索库存物品编号或名称").fill("DEMO-RAW-1")
  const row = page.locator("section").filter({
    has: page.locator("strong").filter({
      hasText: /测试原材料仓 · DEMO-RAW-1/,
    }),
  })
  await expect(row).toHaveCount(1)
  await expect(row).toContainText("实际库存：")
  const quantity = (await row.innerText()).match(/实际库存：([\d,.]+)/)
  expect(quantity, "原材料仓应展示实际库存数量").not.toBeNull()
  return scaled(quantity![1])
}

test("20件订单下达工单、领料30及退料5由仓库确认并与流水对账", async ({
  page,
}) => {
  test.setTimeout(90_000)
  const suffix = Date.now().toString()
  const receiptCode = `UI-M32-IN-${suffix}`
  const orderCode = `UI-M32-SO-${suffix}`
  const workCode = `UI-M32-WO-${suffix}`
  const issueCode = `UI-M32-ISS-${suffix}`
  const returnCode = `UI-M32-RET-${suffix}`

  // Supply a genuine confirmed receipt through the warehouse UI; retain other local data.
  await login(page, "warehouse")
  await page.goto("/inventory")
  await page
    .getByRole("button", { name: "新建入库或调整", exact: true })
    .click()
  await page.getByLabel("库存单据编号").fill(receiptCode)
  await selectContains(page, "业务仓库", "M3-RAW")
  await page.getByLabel("来源说明或调整原因").fill("M3.2本地浏览器测试原料入库")
  await selectContains(page, "库存物品1", "DEMO-RAW-1")
  await page.getByLabel("库存数量1", { exact: true }).fill("100")
  await page.getByRole("button", { name: "保存库存草稿", exact: true }).click()
  await expect(
    page.getByText(`${receiptCode} · 材料入库 · 草稿`, { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "确认库存单据", exact: true }).click()
  await expect(
    page.getByText(`${receiptCode} · 材料入库 · 已确认`, { exact: true }),
  ).toBeVisible()
  const suppliedBalance = await rawBalance(page)

  await switchRole(page, "sales_a")
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(orderCode)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试M3.2收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page.getByLabel("收货地址", { exact: true }).fill("仅供本地业务验证")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill("20")
  await page.getByLabel("单价1", { exact: true }).fill("1.25")
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "销售订单详情", exact: true }),
  ).toBeVisible()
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
  await page
    .getByLabel("生产备注", { exact: true })
    .fill("本地测试20件工单，不虚构完工或成品入库")
  await page.getByRole("button", { name: "保存生产草稿", exact: true }).click()
  await expect(
    page.getByText(`${workCode} · 草稿`, { exact: true }),
  ).toBeVisible()
  await expect(page).toHaveURL(/\?id=/)
  const workUrl = page.url()
  await page.getByRole("button", { name: "下达生产工单", exact: true }).click()
  await expect(
    page.getByText(`${workCode} · 已下达`, { exact: true }),
  ).toBeVisible()

  await page
    .getByRole("button", { name: "登记领料或退料", exact: true })
    .click()
  await page.getByLabel("领退料单编号", { exact: true }).fill(issueCode)
  await selectContains(page, "领退料仓库", "测试原材料仓")
  await page
    .getByLabel("领退料说明", { exact: true })
    .fill("测试生产领用原料30")
  await page.getByLabel("查找生产材料", { exact: true }).fill("DEMO-RAW-1")
  await selectContains(page, "生产材料1", "DEMO-RAW-1")
  await page.getByLabel("领退料数量1", { exact: true }).fill("30")
  await page
    .getByRole("button", { name: "提交领退料申请", exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${issueCode} · 生产领料 · 草稿`,
      exact: true,
    }),
  ).toBeVisible()

  await switchRole(page, "warehouse")
  expect(await rawBalance(page)).toBe(suppliedBalance)
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: `确认${issueCode}`, exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${issueCode} · 生产领料 · 已确认`,
      exact: true,
    }),
  ).toBeVisible()
  expect(await rawBalance(page)).toBe(suppliedBalance - 300000n)

  await switchRole(page, "production")
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: "登记领料或退料", exact: true })
    .click()
  await page.getByLabel("领退料单编号", { exact: true }).fill(returnCode)
  await page
    .getByLabel("领退料类型", { exact: true })
    .selectOption("material_return")
  await selectContains(page, "原领料单", issueCode)
  await page
    .getByLabel("领退料说明", { exact: true })
    .fill("测试退回原领料单的剩余原料5")
  await page.getByLabel("查找生产材料", { exact: true }).fill("DEMO-RAW-1")
  await selectContains(page, "生产材料1", "DEMO-RAW-1")
  await page.getByLabel("领退料数量1", { exact: true }).fill("5")
  await page
    .getByRole("button", { name: "提交领退料申请", exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${returnCode} · 生产退料 · 草稿`,
      exact: true,
    }),
  ).toBeVisible()

  await switchRole(page, "warehouse")
  expect(await rawBalance(page)).toBe(suppliedBalance - 300000n)
  await page.goto(workUrl)
  await page
    .getByRole("button", { name: `确认${returnCode}`, exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${returnCode} · 生产退料 · 已确认`,
      exact: true,
    }),
  ).toBeVisible()
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际合格完成：0(?:\.0+)?/,
  )
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际入库：0(?:\.0+)?/,
  )
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m3-2-workorder.png",
    fullPage: true,
  })
  expect(await rawBalance(page)).toBe(suppliedBalance - 250000n)
  await page.getByRole("button", { name: "库存流水", exact: true }).click()
  await expect(
    page.getByText(`生产领料 · 来源单据：${issueCode}`, { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText(`生产退料 · 来源单据：${returnCode}`, { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "库存对账", exact: true }).click()
  await expect(page.getByTestId("stock-reconcile")).toContainText("差异 0 组")
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m3-2-reconcile.png",
    fullPage: true,
  })
})
