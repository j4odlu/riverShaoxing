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
async function logout(page: Page) {
  if (!(await page.getByTestId("user-menu").isVisible()))
    await page.getByRole("button", { name: "切换导航", exact: true }).click()
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "退出登录" }).click()
  await expect(page.getByTestId("email-input")).toBeVisible()
}
async function selectContains(page: Page, label: string, text: string) {
  const select = page.getByLabel(label, { exact: true })
  const option = select.getByRole("option").filter({ hasText: text }).first()
  await expect(option).toBeAttached()
  await select.selectOption((await option.getAttribute("value"))!)
}
async function draft(page: Page, code: string, multiple = true) {
  await page.goto("/orders")
  await page.getByRole("button", { name: "新建订单", exact: true }).click()
  await page.getByLabel("订单编号", { exact: true }).fill(code)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("下单日期", { exact: true }).fill("2026-12-09")
  await page.getByLabel("计划交付日期", { exact: true }).fill("2026-12-15")
  await page.getByLabel("收货人", { exact: true }).fill("测试浏览器收货人")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page
    .getByLabel("收货地址", { exact: true })
    .fill("仅供本地测试的收货地址")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill("3")
  await page.getByLabel("单价1", { exact: true }).fill("0.105")
  if (multiple) {
    await page.getByRole("button", { name: "增加明细", exact: true }).click()
    await selectContains(page, "产品2", "DEMO-FG-2")
    await page.getByLabel("数量2", { exact: true }).fill("2.5")
    await page.getByLabel("单价2", { exact: true }).fill("12.34")
  }
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "销售订单详情", exact: true }),
  ).toBeVisible()
  await expect(page).toHaveURL(/\?id=(?!new)/)
  return page.url()
}

test("管理员中文界面管理分类单位、成品原料和附件", async ({ page }) => {
  await login(page, "admin")
  await page.getByRole("link", { name: "产品及物料", exact: true }).click()
  await page.getByRole("link", { name: "分类、单位及任务部门配置" }).click()
  const suffix = Date.now()
  const category = `测试分类${suffix}`
  await page.getByLabel("分类名称", { exact: true }).fill(category)
  await page
    .getByRole("button", { name: "保存分类或单位", exact: true })
    .click()
  await expect(
    page.getByRole("button", { name: `编辑${category}` }),
  ).toBeVisible()
  await page.getByRole("button", { name: "单位管理", exact: true }).click()
  const unit = `测试桶${suffix}`
  await page.getByLabel("单位名称", { exact: true }).fill(unit)
  await page
    .getByRole("button", { name: "保存分类或单位", exact: true })
    .click()
  await expect(page.getByRole("button", { name: `编辑${unit}` })).toBeVisible()
  await selectContains(page, "生产责任部门", "生产部")
  await selectContains(page, "仓库责任部门", "仓库")
  await page.getByRole("button", { name: "保存任务部门", exact: true }).click()
  for (const [kind, code] of [
    ["成品", `UI-FG-${suffix}`],
    ["原材料", `UI-RAW-${suffix}`],
  ]) {
    await page.goto("/catalog")
    await page.getByRole("button", { name: "新建物品", exact: true }).click()
    await page.getByLabel("物品编号", { exact: true }).fill(code)
    await page.getByLabel("物品名称", { exact: true }).fill(`测试界面${kind}`)
    await page.getByLabel("规格型号", { exact: true }).fill("测试规格")
    await selectContains(page, "物品分类", kind)
    await selectContains(page, "基础计量单位", "公斤")
    if (kind === "成品")
      await page.getByLabel("允许销售", { exact: true }).check()
    await page.getByLabel("参与生产", { exact: true }).check()
    await page.getByRole("button", { name: "保存物品", exact: true }).click()
    await page.getByLabel("搜索物品编号、名称或规格").fill(code)
    await page.getByRole("button", { name: new RegExp(code) }).click()
    await page.getByLabel("上传附件", { exact: true }).setInputFiles({
      name: "测试物品说明.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("LOCAL TEST DATA"),
    })
    await expect(
      page.getByRole("button", { name: "下载测试物品说明.txt" }),
    ).toBeVisible()
    await page.getByLabel("启用物品", { exact: true }).uncheck()
    await page.getByRole("button", { name: "保存物品", exact: true }).click()
    await page.getByLabel("搜索物品编号、名称或规格").fill(code)
    await expect(
      page.getByRole("button", { name: new RegExp(code) }),
    ).toContainText("停用")
  }
})

test("销售确认多产品订单、生产仓库接收并回传销售", async ({ page }) => {
  await login(page, "sales_a")
  const code = `UI-FLOW-${Date.now()}`
  const url = await draft(page, code)
  await expect(page.getByTestId("order-total")).toHaveText("订单金额：¥31.17")
  await page.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "测试订单说明.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("LOCAL ORDER TEST"),
  })
  await expect(
    page.getByRole("button", { name: "下载测试订单说明.txt" }),
  ).toBeVisible()
  const downloaded = page.waitForEvent("download")
  await page.getByRole("button", { name: "下载测试订单说明.txt" }).click()
  expect((await downloaded).suggestedFilename()).toBe("测试订单说明.txt")
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已确认`, { exact: true }),
  ).toBeVisible()
  await expect(page.getByText(/生产任务：待接收/)).toBeVisible()
  await expect(page.getByText(/仓库备货任务：待接收/)).toBeVisible()
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m2-order-desktop.png",
    fullPage: true,
  })
  for (const [key, route, label] of [
    ["production", "/production-tasks", "生产任务"],
    ["warehouse", "/warehouse-tasks", "仓库备货任务"],
  ]) {
    await logout(page)
    await login(page, key)
    await page.goto(route)
    await page.getByLabel("按订单编号搜索任务").fill(code)
    await expect(
      page.getByRole("heading", {
        name: `${code} · ${label} · 待接收`,
        exact: true,
      }),
    ).toBeVisible()
    await expect(page.getByText(/单价：|订单金额：/)).toHaveCount(0)
    await page.getByRole("button", { name: `接收${code}`, exact: true }).click()
    await expect(
      page.getByRole("heading", {
        name: `${code} · ${label} · 已接收`,
        exact: true,
      }),
    ).toBeVisible()
    await page.screenshot({
      path: `../.local/m2-${key}-tasks.png`,
      fullPage: true,
    })
    await page.goto(url)
    await expect(page.getByRole("alert")).toHaveText("没有销售订单访问权限")
  }
  await logout(page)
  await login(page, "sales_a")
  await page.goto(url)
  await expect(page.getByText(/生产任务：已接收/)).toBeVisible()
  await expect(page.getByText(/仓库备货任务：已接收/)).toBeVisible()
  await page.getByRole("link", { name: "查看客户档案", exact: true }).click()
  await expect(page.getByRole("link", { name: new RegExp(code) })).toBeVisible()
  await page.goto("/workbench")
  await page.getByRole("button", { name: "最近业务", exact: true }).click()
  await page.getByLabel("搜索工作台编号或标题", { exact: true }).fill(code)
  const workbenchOrder = page
    .getByTestId("business-entry")
    .filter({ hasText: code })
  await expect(workbenchOrder).toBeVisible()
  await workbenchOrder.click()
  await expect(page).toHaveURL(url)
  await expect(page.getByText(/生产任务：已接收/)).toBeVisible()
  await expect(page.getByText(/仓库备货任务：已接收/)).toBeVisible()
})

test("草稿编辑、确认后取消及关联任务关闭", async ({ page }) => {
  await login(page, "sales_a")
  const code = `UI-CANCEL-${Date.now()}`
  await draft(page, code, false)
  await page.getByRole("button", { name: "编辑草稿", exact: true }).click()
  await page.getByLabel("数量1", { exact: true }).fill("10")
  await page.getByLabel("订单备注", { exact: true }).fill("测试草稿修改")
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(page.getByTestId("order-total")).toHaveText("订单金额：¥1.05")
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已确认`, { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "编辑草稿", exact: true }),
  ).toHaveCount(0)
  await page
    .getByLabel("取消原因", { exact: true })
    .fill("测试取消尚未接收的订单")
  await page.getByRole("button", { name: "取消订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已取消`, { exact: true }),
  ).toBeVisible()
  await expect(page.getByText(/生产任务：已取消/)).toBeVisible()
  await expect(page.getByText(/仓库备货任务：已取消/)).toBeVisible()
})

test("销售跨客户订单搜索及直接访问被拒绝", async ({ page }) => {
  await login(page, "sales_a")
  const code = `UI-PRIVATE-${Date.now()}`
  const url = await draft(page, code, false)
  await logout(page)
  await login(page, "sales_b")
  await page.goto("/orders")
  await page.getByLabel("搜索订单编号或客户名称").fill(code)
  await expect(page.getByTestId("orders-count")).toHaveText("共 0 张授权订单")
  await page.goto(url)
  await expect(page.getByRole("alert")).toHaveText("订单不存在或无访问权限")
})

test("手机视口实际新建并确认订单", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, "sales_a")
  const code = `MOBILE-SO-${Date.now()}`
  await draft(page, code, false)
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已确认`, { exact: true }),
  ).toBeVisible()
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m2-order-mobile.png",
    fullPage: true,
  })
  await logout(page)
  await login(page, "production")
  await page.goto("/production-tasks")
  await page.getByLabel("按订单编号搜索任务").fill(code)
  await page.getByRole("button", { name: `接收${code}`, exact: true }).click()
  await expect(
    page.getByRole("heading", {
      name: `${code} · 生产任务 · 已接收`,
      exact: true,
    }),
  ).toBeVisible()
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({
    path: "../.local/m2-task-mobile.png",
    fullPage: true,
  })
})
