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
async function selectContains(page: Page, label: string, value: string) {
  const field = page.getByLabel(label, { exact: true })
  const option = field.getByRole("option").filter({ hasText: value }).first()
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
const image = {
  name: "测试服务现场.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=",
    "base64",
  ),
}

test("技术手机独立服务、图片、提交回传销售、补充纠错及未授权直读拒绝", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const code = `UI-M51-SVC-${Date.now()}`
  await login(page, "tech_a")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/services")
  await page.getByRole("button", { name: "新建服务记录", exact: true }).click()
  await page.getByLabel("服务记录编号", { exact: true }).fill(code)
  await selectContains(page, "服务客户", "DEMO-A-1")
  await page.getByLabel("服务方式", { exact: true }).selectOption("onsite")
  await page
    .getByLabel("服务地点", { exact: true })
    .fill("测试客户现场，仅用于本地验证")
  await expect(page.getByLabel("可选关联订单", { exact: true })).toHaveValue("")
  await page.getByLabel("服务产品DEMO-FG-1", { exact: true }).check()
  await page
    .getByLabel("服务目的", { exact: true })
    .fill("测试服务：检查产品使用情况")
  const original = "测试原始服务内容：检查应用条件并指导操作，原文必须保留。"
  await page.getByLabel("服务内容", { exact: true }).fill(original)
  await page
    .getByLabel("客户反馈", { exact: true })
    .fill("测试客户反馈：操作说明清楚")
  await page
    .getByLabel("服务结果", { exact: true })
    .fill("测试结果：已说明使用方法")
  await page
    .getByLabel("后续跟进", { exact: true })
    .fill("测试事项：后续核实使用效果")
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-1-service-entry-mobile.png",
    fullPage: true,
  })
  await page.getByRole("button", { name: "保存服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(`${code} · 草稿`)
  const serviceUrl = page.url()
  const recordId = new URL(serviceUrl).searchParams.get("id")!
  await page.getByRole("button", { name: "编辑服务草稿", exact: true }).click()
  await expect(
    page.getByLabel("服务产品DEMO-FG-1", { exact: true }),
  ).toBeChecked()
  await page
    .getByLabel("后续跟进", { exact: true })
    .fill("测试草稿修改：三日后回访")
  await page.getByRole("button", { name: "保存服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-original")).toContainText(
    "测试草稿修改：三日后回访",
  )
  await page.getByLabel("上传附件", { exact: true }).setInputFiles(image)
  await expect(
    page.getByRole("button", { name: `下载${image.name}`, exact: true }),
  ).toBeVisible()
  const downloadResponse = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      /\/business-files\/download\/[^/]+\/content$/.test(
        new URL(r.url()).pathname,
      ),
  )
  const downloadEvent = page.waitForEvent("download")
  await page
    .getByRole("button", { name: `下载${image.name}`, exact: true })
    .click()
  const response = await downloadResponse
  expect(response.ok()).toBe(true)
  expect((await response.body()).equals(image.buffer)).toBe(true)
  await downloadEvent
  const filePath = new URL(response.url()).pathname
  await page.getByRole("button", { name: "提交服务记录", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${code} · 已提交`,
  )
  await expect(
    page.getByRole("button", { name: "编辑服务草稿", exact: true }),
  ).toHaveCount(0)
  await expect(page.getByLabel("上传附件", { exact: true })).toHaveCount(0)
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-1-service-submitted-mobile.png",
    fullPage: true,
  })
  await page
    .getByLabel("服务补充原因", { exact: true })
    .fill("测试纠错：补充现场条件")
  await page
    .getByLabel("服务补充内容", { exact: true })
    .fill("测试补充内容：现场温度记录为25摄氏度，原服务内容不覆盖。")
  await page.getByRole("button", { name: "保存服务补充", exact: true }).click()
  await expect(page.getByTestId("service-supplements")).toContainText(
    "现场温度记录为25摄氏度",
  )
  await expect(page.getByTestId("service-original")).toContainText(original)
  await page
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({ ...image, name: "测试补充图片.png" })
  await expect(
    page.getByRole("button", { name: "下载测试补充图片.png", exact: true }),
  ).toBeVisible()
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-1-service-supplement-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "sales_a")
  await page.goto("/customers")
  await page
    .getByLabel("搜索编号、名称或联系人", { exact: true })
    .fill("DEMO-A-1")
  await page.getByRole("button").filter({ hasText: "DEMO-A-1" }).click()
  await expect(
    page.getByRole("heading", { name: "客户360度档案", exact: true }),
  ).toBeVisible()
  await page.getByRole("button").filter({ hasText: code }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${code} · 已提交`,
  )
  await expect(page.getByTestId("service-original")).toContainText(original)
  await expect(
    page.getByRole("button", { name: "保存服务补充", exact: true }),
  ).toHaveCount(0)
  await expect(page.getByLabel("上传附件", { exact: true })).toHaveCount(0)
  await page.goto("/workbench")
  const notice = page
    .getByTestId("notification-inbox")
    .getByRole("article")
    .filter({ hasText: code })
    .first()
  await expect(notice).toBeVisible({ timeout: 45000 })
  await notice.getByRole("button").click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${code} · 已提交`,
  )
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-1-service-sales-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "sales_b")
  await page.goto(serviceUrl)
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(page.getByTestId("service-original")).toHaveCount(0)
  const denied = await page.evaluate(
    async ({ recordId, filePath }) =>
      Promise.all(
        [`/api/v1/service-records/${recordId}`, filePath].map(
          async (url) =>
            (
              await fetch(url, {
                headers: {
                  Authorization: `Bearer ${localStorage.getItem("access_token")}`,
                },
              })
            ).status,
        ),
      ),
    { recordId, filePath },
  )
  for (const status of denied) expect([403, 404]).toContain(status)
  await page.goto("/services")
  await page.getByLabel("搜索服务编号或内容", { exact: true }).fill(code)
  await expect(page.getByRole("button").filter({ hasText: code })).toHaveCount(
    0,
  )
  await expect(
    page.getByText("共 0 条授权服务记录", { exact: true }),
  ).toBeVisible()
})

test("技术服务草稿可凭原因取消并保留操作历史", async ({ page }) => {
  const code = `UI-M51-CANCEL-${Date.now()}`
  await login(page, "tech_a")
  await page.goto("/services?id=new")
  await page.getByLabel("服务记录编号", { exact: true }).fill(code)
  await selectContains(page, "服务客户", "DEMO-A-1")
  await page.getByLabel("服务方式", { exact: true }).selectOption("remote")
  await page.getByLabel("服务目的", { exact: true }).fill("测试草稿取消")
  await page
    .getByLabel("服务内容", { exact: true })
    .fill("测试尚未实施的服务草稿，不可作为已提交业务")
  await page.getByRole("button", { name: "保存服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(`${code} · 草稿`)
  await page
    .getByLabel("服务取消原因", { exact: true })
    .fill("测试原因：客户改期，取消未提交草稿")
  await page.getByRole("button", { name: "取消服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${code} · 已取消`,
  )
  await expect(
    page.getByRole("button", { name: "提交服务记录", exact: true }),
  ).toHaveCount(0)
  await expect(
    page.getByRole("article").filter({ hasText: "测试原因：客户改期" }),
  ).toBeVisible()
})
