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
async function noOverflow(page: Page) {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth,
    ),
  ).toBe(false)
}
type Source = { id: string; code: string }
type HistoryManifest = {
  test_data: boolean
  result: string
  prefix: string
  years: number[]
  records: Record<string, Record<string, Source>>
}
function completedManifest(filename: string): HistoryManifest {
  if (!fs.existsSync(filename))
    throw new Error(
      `历史清单不存在：${filename}。请先运行 uv run python scripts/seed_history.py --confirm-demo，或设置 HISTORY_MANIFEST 指向已完成的清单。`,
    )
  const data: HistoryManifest = JSON.parse(fs.readFileSync(filename, "utf8"))
  if (
    !data.test_data ||
    data.result !== "passed" ||
    ![2023, 2024, 2025, 2026].every(
      (year) =>
        data.years?.includes(year) && data.records?.[String(year)]?.REPORT_FILE,
    )
  )
    throw new Error(`历史清单未完成四年模拟业务验证：${filename}`)
  return data
}
function loadManifest(): HistoryManifest {
  if (process.env.HISTORY_MANIFEST)
    return completedManifest(process.env.HISTORY_MANIFEST)
  const directory = path.resolve(import.meta.dirname, "../../.local/history")
  const candidates = fs.existsSync(directory)
    ? fs
        .readdirSync(directory)
        .map((name) => path.join(directory, name, "manifest.json"))
        .filter((filename) => fs.existsSync(filename))
        .sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs)
    : []
  for (const filename of candidates) {
    try {
      return completedManifest(filename)
    } catch {
      /* Ignore unfinished or unrelated historical runs. */
    }
  }
  throw new Error(
    "缺少已完成2023—2026四年验证的历史模拟数据清单。请先在项目根目录运行 uv run python scripts/seed_history.py --confirm-demo，或通过 HISTORY_MANIFEST 指定已完成的 manifest.json；本测试不会自动生成业务数据。",
  )
}
const manifest = loadManifest()

async function query(page: Page, year: number, domain: string, code: string) {
  await page.goto("/business-query")
  await page.getByLabel("查询业务类型", { exact: true }).selectOption(domain)
  await page.getByLabel("搜索业务编号或名称", { exact: true }).fill(code)
  await page
    .getByLabel("业务开始日期（北京时间）", { exact: true })
    .fill(`${year}-01-01`)
  await page
    .getByLabel("业务结束日期（北京时间）", { exact: true })
    .fill(`${year}-12-31`)
  const entry = page.getByTestId("business-entry").filter({ hasText: code })
  await expect(entry).toHaveCount(1)
  await expect(entry).toContainText(`业务日期：${year}-`)
  await expect(
    page.getByText("共 1 条授权业务记录", { exact: true }),
  ).toBeVisible()
  return entry
}

test("2023至2026历史跨域按业务日期查询和真实来源定位", async ({ page }) => {
  test.setTimeout(180000)
  expect(manifest.test_data).toBe(true)
  await login(page, "admin")
  const domains = [
    ["customers", "CUSTOMER", "/customers"],
    ["orders", "ORDER", "/orders"],
    ["production", "WORK", "/production"],
    ["stock", "RECEIPT", "/inventory"],
    ["shipments", "SHIPMENT", "/shipments"],
    ["finance", "FINANCE", "/finance"],
    ["services", "SERVICE", "/services"],
    ["lab_requests", "LAB", "/laboratory"],
    ["lab_reports", "REPORT", "/laboratory"],
  ] as const
  for (const year of manifest.years) {
    const row = manifest.records[String(year)]
    for (const [domain, key, route] of domains) {
      const source = row[key]
      const code = domain === "finance" ? row.SHIPMENT.code : source.code
      const entry = await query(page, year, domain, code)
      if (year === 2023 || domain === "orders") {
        await entry.click()
        await expect(page).toHaveURL(new RegExp(`${route}\\?`))
        const parameter = domain === "lab_reports" ? "report_id" : "id"
        await expect
          .poll(() => new URL(page.url()).searchParams.get(parameter))
          .toBe(source.id)
        await expect(page.getByRole("alert")).toHaveCount(0)
      }
    }
  }
  const row = manifest.records["2023"]
  const productionReceipt = await query(page, 2023, "stock", row.FINISHED.code)
  await productionReceipt.click()
  await expect(page).toHaveURL(new RegExp(`/production\\?id=${row.WORK.id}`))
  await expect(page.getByTestId("production-actual")).toBeVisible()
})

test("手机历史已发布报告下载、跨客户及未发布私有报告隔离", async ({ page }) => {
  test.setTimeout(120000)
  await login(page, "sales_a")
  await page.setViewportSize({ width: 390, height: 844 })
  for (const year of manifest.years) {
    const row = manifest.records[String(year)]
    const entry = await query(page, year, "lab_reports", row.REPORT.code)
    await entry.click()
    const card = page.getByTestId("lab-report-1")
    await expect(card.getByRole("heading", { level: 3 })).toContainText(
      "已发布",
    )
    await expect(page.getByTestId("lab-executions")).toHaveCount(0)
    const download = page.waitForResponse(
      (r) =>
        r.request().method() === "GET" &&
        new URL(r.url()).pathname ===
          `/api/v1/business-files/download/${row.REPORT_FILE.id}/content`,
    )
    const saved = page.waitForEvent("download")
    await card
      .getByRole("button", {
        name: "下载HISTORY_TEST模拟报告.pdf",
        exact: true,
      })
      .click()
    const response = await download
    expect(response.ok()).toBe(true)
    const expected = fs.readFileSync(
      path.resolve(
        import.meta.dirname,
        `../../.local/attachments/${row.REPORT_FILE.id.replaceAll("-", "")}`,
      ),
    )
    expect((await response.body()).equals(expected)).toBe(true)
    expect(expected.subarray(0, 5).toString()).toBe("%PDF-")
    await saved
    await noOverflow(page)
  }
  await page.screenshot({
    path: "../.local/m6-3-history-report-mobile.png",
    fullPage: true,
  })
  const privateSource = manifest.records["2026"]
  await page.goto("/business-query")
  await page
    .getByLabel("查询业务类型", { exact: true })
    .selectOption("lab_reports")
  await page
    .getByLabel("搜索业务编号或名称", { exact: true })
    .fill(privateSource.PRIVATE_REPORT.code)
  await expect(
    page.getByText("共 0 条授权业务记录", { exact: true }),
  ).toBeVisible()
  await page.goto(`/laboratory?report_id=${privateSource.PRIVATE_REPORT.id}`)
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(page.getByTestId("lab-reports")).toHaveCount(0)
  const privateStatus = await page.evaluate(
    async (id) =>
      (
        await fetch(`/api/v1/business-files/download/${id}/content`, {
          headers: {
            Authorization: `Bearer ${localStorage.getItem("access_token")}`,
          },
        })
      ).status,
    privateSource.PRIVATE_REPORT_FILE.id,
  )
  expect([403, 404]).toContain(privateStatus)
  await switchRole(page, "sales_b")
  const row = manifest.records["2023"]
  await page.goto(`/laboratory?report_id=${row.REPORT.id}`)
  await expect(page.getByRole("alert")).toBeVisible()
  await page.goto("/business-query")
  await page.getByLabel("查询业务类型", { exact: true }).selectOption("orders")
  await page
    .getByLabel("搜索业务编号或名称", { exact: true })
    .fill(row.ORDER.code)
  await page
    .getByLabel("业务开始日期（北京时间）", { exact: true })
    .fill("2023-01-01")
  await page
    .getByLabel("业务结束日期（北京时间）", { exact: true })
    .fill("2023-12-31")
  await expect(
    page.getByText("共 0 条授权业务记录", { exact: true }),
  ).toBeVisible()
})
