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

async function finishedBalance(page: Page) {
  await page.goto("/inventory")
  await page.getByRole("button", { name: "库存余额", exact: true }).click()
  const loaded = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return (
      url.pathname === "/api/v1/inventory/balances" &&
      url.searchParams.get("search") === "DEMO-FG-1"
    )
  })
  await page.getByLabel("搜索库存物品编号或名称").fill("DEMO-FG-1")
  const response = await loaded
  expect(response.ok()).toBe(true)
  // Response metadata synchronizes an initially empty inventory list; quantities are read from UI.
  const data: { data: { warehouse_name: string; item_code: string }[] } =
    await response.json()
  const exists = data.data.some(
    (r) => r.warehouse_name === "测试成品仓" && r.item_code === "DEMO-FG-1",
  )
  const row = page.locator("section").filter({
    has: page.locator("strong").filter({ hasText: /测试成品仓 · DEMO-FG-1/ }),
  })
  await expect(row).toHaveCount(exists ? 1 : 0)
  if (!exists) return 0n
  const quantity = (await row.innerText()).match(/实际库存：([\d,.]+)/)
  expect(quantity, "成品仓应展示实际库存数量").not.toBeNull()
  return scaled(quantity![1])
}

async function noHorizontalOverflow(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
}

async function recordGood(
  page: Page,
  amount: string,
  total: string,
  note: string,
) {
  await page.getByRole("button", { name: "登记生产记录", exact: true }).click()
  await page.getByLabel("本次合格数量", { exact: true }).fill(amount)
  await page.getByLabel("本次不合格数量", { exact: true }).fill("0")
  await page.getByLabel("生产记录备注", { exact: true }).fill(note)
  await noHorizontalOverflow(page)
  await page.getByRole("button", { name: "保存生产记录", exact: true }).click()
  await expect(page.getByTestId("production-actual")).toContainText(
    new RegExp(`实际合格完成：${total}(?:\\.0+)?`),
  )
}

async function requestFinished(page: Page, code: string, quantity: string) {
  await page.getByRole("button", { name: "申请成品入库", exact: true }).click()
  await page.getByLabel("成品入库单编号", { exact: true }).fill(code)
  await selectContains(page, "成品入库仓库", "测试成品仓")
  await page.getByLabel("本次成品入库数量", { exact: true }).fill(quantity)
  await page
    .getByLabel("成品入库说明", { exact: true })
    .fill(`本地分批入库测试${quantity}件`)
  await noHorizontalOverflow(page)
  await page
    .getByRole("button", { name: "提交成品入库申请", exact: true })
    .click()
  await expect(
    page.getByRole("heading", {
      name: `${code} · 完工入库 · 草稿`,
      exact: true,
    }),
  ).toBeVisible()
}

async function confirmAndReplay(page: Page, code: string, total: string) {
  const responsePromise = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      /\/production\/stock-documents\/[^/]+\/confirm$/.test(
        new URL(response.url()).pathname,
      ),
  )
  await page.getByRole("button", { name: `确认${code}`, exact: true }).click()
  const response = await responsePromise
  expect(response.ok()).toBe(true)
  const endpoint = new URL(response.url()).pathname
  const body = response.request().postDataJSON()
  await expect(
    page.getByRole("heading", {
      name: `${code} · 完工入库 · 已确认`,
      exact: true,
    }),
  ).toBeVisible()
  // Replay the UI's real confirmation request using the current browser login; never inject credentials.
  const replayStatus = await page.evaluate(
    async ({ endpoint, body }) => {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("access_token")}`,
        },
        body: JSON.stringify(body),
      })
      return response.status
    },
    { endpoint, body },
  )
  expect(replayStatus).toBe(200)
  await page.reload()
  await expect(page.getByTestId("production-actual")).toContainText(
    new RegExp(`实际入库：${total}(?:\\.0+)?`),
  )
  await noHorizontalOverflow(page)
}

test("手机分批记录12加8、成品仓两次入库、重复确认幂等并回传销售实际进度", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const suffix = Date.now().toString()
  const orderCode = `UI-M33-SO-${suffix}`
  const workCode = `UI-M33-WO-${suffix}`
  const receipt12 = `UI-M33-FG12-${suffix}`
  const receipt8 = `UI-M33-FG8-${suffix}`

  await login(page, "warehouse")
  const baseline = await finishedBalance(page)
  await switchRole(page, "sales_a")
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(orderCode)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试M3.3收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("仅供本地分批生产验证")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill("20")
  await page.getByLabel("单价1", { exact: true }).fill("1.25")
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
  await expect(page).toHaveURL(/\?id=/)
  const workUrl = page.url()
  await page.getByRole("button", { name: "下达生产工单", exact: true }).click()
  await expect(
    page.getByText(`${workCode} · 已下达`, { exact: true }),
  ).toBeVisible()

  await page.setViewportSize({ width: 390, height: 844 })
  await recordGood(page, "12", "12", "本地手机第一批合格12件")
  await expect(page.getByTestId("production-actual")).toContainText(
    /实际入库：0(?:\.0+)?/,
  )
  await requestFinished(page, receipt12, "12")
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m3-3-production-mobile.png",
    fullPage: true,
  })

  await switchRole(page, "warehouse")
  expect(await finishedBalance(page)).toBe(baseline)
  await page.goto(workUrl)
  await confirmAndReplay(page, receipt12, "12")
  expect(await finishedBalance(page)).toBe(baseline + 120000n)

  await switchRole(page, "production")
  await page.goto(workUrl)
  await recordGood(page, "8", "20", "本地手机第二批合格8件")
  await requestFinished(page, receipt8, "8")
  await switchRole(page, "warehouse")
  expect(await finishedBalance(page)).toBe(baseline + 120000n)
  await page.goto(workUrl)
  await confirmAndReplay(page, receipt8, "20")
  expect(await finishedBalance(page)).toBe(baseline + 200000n)
  await page.getByRole("button", { name: "库存流水", exact: true }).click()
  await expect(
    page.getByText(`完工入库 · 来源单据：${receipt12}`, { exact: true }),
  ).toHaveCount(1)
  await expect(
    page.getByText(`完工入库 · 来源单据：${receipt8}`, { exact: true }),
  ).toHaveCount(1)
  await page.getByRole("button", { name: "库存对账", exact: true }).click()
  await expect(page.getByTestId("stock-reconcile")).toContainText("差异 0 组")
  await noHorizontalOverflow(page)

  await switchRole(page, "sales_a")
  await page.goto(orderUrl)
  const progress = page.getByTestId("order-production-progress")
  await expect(progress).toContainText(workCode)
  await expect(progress).toContainText(/合格完成\s+20(?:\.0+)?/)
  await expect(progress).toContainText(/实际入库\s+20(?:\.0+)?/)
  await noHorizontalOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m3-3-sales-progress-mobile.png",
    fullPage: true,
  })
  await page.setViewportSize({ width: 1280, height: 900 })
  await noHorizontalOverflow(page)
  await page.screenshot({
    path: "../.local/m3-3-sales-progress-desktop.png",
    fullPage: true,
  })
})
