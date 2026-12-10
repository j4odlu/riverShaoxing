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
function scaled(value: string) {
  const [whole, fraction = ""] = value.replaceAll(",", "").split(".")
  return BigInt(whole) * 10000n + BigInt(fraction.padEnd(4, "0"))
}
async function balance(page: Page, code = "DEMO-FG-1") {
  await page.goto("/inventory")
  await page.getByRole("button", { name: "库存余额", exact: true }).click()
  const loaded = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return (
      url.pathname === "/api/v1/inventory/balances" &&
      url.searchParams.get("search") === code
    )
  })
  await page.getByLabel("搜索库存物品编号或名称").fill(code)
  const response = await loaded
  expect(response.ok()).toBe(true)
  const data: { data: { warehouse_name: string; item_code: string }[] } =
    await response.json()
  const exists = data.data.some(
    (row) => row.warehouse_name === "测试成品仓" && row.item_code === code,
  )
  const row = page
    .locator("section")
    .filter({
      has: page.locator("strong").filter({ hasText: `测试成品仓 · ${code}` }),
    })
  await expect(row).toHaveCount(exists ? 1 : 0)
  if (!exists) return 0n
  const quantity = (await row.innerText()).match(/实际库存：([\d,.]+)/)
  expect(quantity).not.toBeNull()
  return scaled(quantity![1])
}
async function receiveStock(
  page: Page,
  code: string,
  quantity: string,
  item = "DEMO-FG-1",
) {
  await page.goto("/inventory")
  await page
    .getByRole("button", { name: "新建入库或调整", exact: true })
    .click()
  await page.getByLabel("库存单据编号").fill(code)
  await selectContains(page, "业务仓库", "M3-FG")
  await page
    .getByLabel("来源说明或调整原因")
    .fill("M4.1浏览器发货测试库存前置，仅模拟数据")
  await selectContains(page, "库存物品1", item)
  await page.getByLabel("库存数量1", { exact: true }).fill(quantity)
  await page.getByRole("button", { name: "保存库存草稿", exact: true }).click()
  await page.getByRole("button", { name: "确认库存单据", exact: true }).click()
  await expect(
    page.getByText(`${code} · 材料入库 · 已确认`, { exact: true }),
  ).toBeVisible()
}
async function order(
  page: Page,
  code: string,
  quantity: string,
  multiple = false,
) {
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(code)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试M4.1收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("仅供本地真实分批发货验证")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill(quantity)
  await page.getByLabel("单价1", { exact: true }).fill("100")
  if (multiple) {
    await page.getByRole("button", { name: "增加明细", exact: true }).click()
    await selectContains(page, "产品2", "DEMO-FG-2")
    await page.getByLabel("数量2", { exact: true }).fill("1")
    await page.getByLabel("单价2", { exact: true }).fill("100")
  }
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(page).toHaveURL(/\?id=(?!new)/)
  const url = page.url()
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已确认`, { exact: true }),
  ).toBeVisible()
  return url
}
async function shippingForm(
  page: Page,
  code: string,
  orderCode: string,
  quantity: string,
  multiple = false,
) {
  await page.goto("/shipments")
  await page.getByRole("button", { name: "新建发货单", exact: true }).click()
  await page.getByLabel("发货单编号", { exact: true }).fill(code)
  await page.getByLabel("查找发货来源订单", { exact: true }).fill(orderCode)
  await selectContains(page, "发货来源订单", orderCode)
  await selectContains(page, "实际发货仓库", "M3-FG")
  await page.getByLabel(/选择发货DEMO-FG-1/).check()
  await page.getByLabel("本次发货数量DEMO-FG-1", { exact: true }).fill(quantity)
  if (multiple) {
    await page.getByLabel(/选择发货DEMO-FG-2/).check()
    await page.getByLabel("本次发货数量DEMO-FG-2", { exact: true }).fill("1")
  }
}
async function saveShipping(page: Page, code: string) {
  await page.getByRole("button", { name: "保存发货草稿", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(`${code} · 草稿`)
  await expect(page).toHaveURL(/\?id=(?!new)/)
  return page.url()
}
async function confirmShipping(page: Page, code: string, replay = false) {
  const loaded = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      /\/shipments\/[^/]+\/actions\/confirm$/.test(
        new URL(response.url()).pathname,
      ),
  )
  await page.getByRole("button", { name: "确认实际发货", exact: true }).click()
  const response = await loaded
  expect(response.ok()).toBe(true)
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${code} · 已确认`,
  )
  if (replay) {
    const status = await page.evaluate(
      async ({ endpoint, body }) =>
        (
          await fetch(endpoint, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: `Bearer ${localStorage.getItem("access_token")}`,
            },
            body: JSON.stringify(body),
          })
        ).status,
      {
        endpoint: new URL(response.url()).pathname,
        body: response.request().postDataJSON(),
      },
    )
    expect(status).toBe(200)
    await page.reload()
    await expect(page.getByTestId("shipment-status")).toHaveText(
      `${code} · 已确认`,
    )
  }
}
async function noOverflow(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
}

test("实际发货12加8、超量拒绝、确认幂等、库存对账及销售手机履约", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const suffix = Date.now().toString()
  const code = `UI-M41-SO-${suffix}`
  const first = `UI-M41-S12-${suffix}`
  const second = `UI-M41-S8-${suffix}`
  await login(page, "warehouse")
  const initial = await balance(page)
  await receiveStock(page, `UI-M41-IN-${suffix}`, "20")
  expect(await balance(page)).toBe(initial + 200000n)
  await switchRole(page, "sales_a")
  const orderUrl = await order(page, code, "20")
  await switchRole(page, "warehouse")
  await shippingForm(page, first, code, "21")
  await page.getByRole("button", { name: "保存发货草稿", exact: true }).click()
  await expect(page.getByRole("alert")).toContainText("超过订单剩余")
  await page.getByLabel("本次发货数量DEMO-FG-1", { exact: true }).fill("12")
  const firstUrl = await saveShipping(page, first)
  await expect(
    page.getByText("收货地址：仅供本地真实分批发货验证", { exact: true }),
  ).toBeVisible()
  await expect(page.getByText(/订单金额：|单价：/)).toHaveCount(0)
  await page
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({
      name: "测试发货凭证.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("M4 LOCAL SHIPPING TEST"),
    })
  await expect(
    page.getByRole("button", { name: "下载测试发货凭证.txt" }),
  ).toBeVisible()
  await confirmShipping(page, first, true)
  expect(await balance(page)).toBe(initial + 80000n)
  await switchRole(page, "sales_a")
  await page.goto(orderUrl)
  const fulfillment = page.getByTestId("order-fulfillment")
  await expect(fulfillment).toContainText(/已发\s+12(?:\.0+)?/)
  await expect(fulfillment).toContainText(/待发\s+8(?:\.0+)?/)
  await switchRole(page, "warehouse")
  await page.setViewportSize({ width: 390, height: 844 })
  await shippingForm(page, second, code, "8")
  await noOverflow(page)
  await saveShipping(page, second)
  await confirmShipping(page, second, true)
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-1-shipment-mobile.png",
    fullPage: true,
  })
  expect(await balance(page)).toBe(initial)
  await page.getByRole("button", { name: "库存流水", exact: true }).click()
  await expect(
    page.getByText(`销售出库 · 来源单据：${first}`, { exact: true }),
  ).toHaveCount(1)
  await expect(
    page.getByText(`销售出库 · 来源单据：${second}`, { exact: true }),
  ).toHaveCount(1)
  await page.getByRole("button", { name: "库存对账", exact: true }).click()
  await expect(page.getByTestId("stock-reconcile")).toContainText("差异 0 组")
  await page.goto(firstUrl)
  const download = page.waitForEvent("download")
  await page.getByRole("button", { name: "下载测试发货凭证.txt" }).click()
  expect((await download).suggestedFilename()).toBe("测试发货凭证.txt")
  await switchRole(page, "sales_a")
  await page.goto(orderUrl)
  await expect(fulfillment).toContainText("已全部发货")
  await expect(fulfillment).toContainText(/已发\s+20(?:\.0+)?/)
  await expect(fulfillment).toContainText(/待发\s+0(?:\.0+)?/)
  await noOverflow(page)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m4-1-sales-fulfillment-mobile.png",
    fullPage: true,
  })
})

test("多明细发货草稿可取消、确认后可按原因冲销恢复库存", async ({ page }) => {
  test.setTimeout(120_000)
  const suffix = Date.now().toString()
  const code = `UI-M41-MULTI-${suffix}`
  const cancelled = `UI-M41-CANCEL-${suffix}`
  const reversed = `UI-M41-REV-${suffix}`
  await login(page, "warehouse")
  const initial = await balance(page)
  const initial2 = await balance(page, "DEMO-FG-2")
  await receiveStock(page, `UI-M41-MIN1-${suffix}`, "1")
  await receiveStock(page, `UI-M41-MIN2-${suffix}`, "1", "DEMO-FG-2")
  await switchRole(page, "sales_a")
  const orderUrl = await order(page, code, "1", true)
  await switchRole(page, "warehouse")
  await shippingForm(page, cancelled, code, "1", true)
  await saveShipping(page, cancelled)
  await page
    .getByLabel("发货取消原因", { exact: true })
    .fill("测试取消未发生实际出库的草稿")
  await page.getByRole("button", { name: "取消发货草稿", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${cancelled} · 已取消`,
  )
  expect(await balance(page)).toBe(initial + 10000n)
  await shippingForm(page, reversed, code, "1", true)
  await saveShipping(page, reversed)
  await confirmShipping(page, reversed)
  expect(await balance(page)).toBe(initial)
  expect(await balance(page, "DEMO-FG-2")).toBe(initial2)
  await page.goto("/shipments")
  await page.getByLabel("搜索发货单编号").fill(reversed)
  await page.getByRole("button", { name: new RegExp(reversed) }).click()
  await page
    .getByLabel("发货冲销原因", { exact: true })
    .fill("测试冲销并恢复原出库数量")
  await page.getByRole("button", { name: "冲销实际发货", exact: true }).click()
  await expect(page.getByTestId("shipment-status")).toHaveText(
    `${reversed} · 已冲销`,
  )
  expect(await balance(page)).toBe(initial + 10000n)
  expect(await balance(page, "DEMO-FG-2")).toBe(initial2 + 10000n)
  await switchRole(page, "sales_a")
  await page.goto(orderUrl)
  await expect(page.getByTestId("order-fulfillment")).toContainText("未发货")
  await expect(page.getByTestId("order-fulfillment")).toContainText(
    /已冲销\s+1(?:\.0+)?/,
  )
})
