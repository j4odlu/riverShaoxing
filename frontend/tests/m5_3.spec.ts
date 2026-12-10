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
async function newRequest(page: Page, code: string) {
  await page.goto("/laboratory?new=true")
  await page.getByLabel("实验申请编号", { exact: true }).fill(code)
  await page.getByLabel("实验名称", { exact: true }).fill(`测试通用实验${code}`)
  await selectContains(page, "实验申请客户", "DEMO-A-1")
  await page
    .getByLabel("实验目的", { exact: true })
    .fill("测试产品使用效果，不模拟仪器自动数据")
  await page
    .getByLabel("实验要求", { exact: true })
    .fill("测试要求：按照人工登记的通用方法记录")
  await page
    .getByLabel("样品说明", { exact: true })
    .fill("测试样品一份，不涉及实际客户数据")
  await page.getByLabel("实验产品DEMO-FG-1", { exact: true }).check()
  await expect(
    page.getByLabel("可选关联实验服务", { exact: true }),
  ).toHaveValue("")
  await expect(
    page.getByLabel("可选关联问题反馈", { exact: true }),
  ).toHaveValue("")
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
async function denied(page: Page, paths: string[]) {
  const statuses = await page.evaluate(
    async (urls) =>
      Promise.all(
        urls.map(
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
    paths,
  )
  for (const value of statuses) expect([403, 404]).toContain(value)
}

test("独立申请退回补充、执行报告确认发布、通知回传及新旧版本和内部资料隔离", async ({
  page,
}) => {
  test.setTimeout(180_000)
  const suffix = Date.now()
  const code = `UI-M53-LAB-${suffix}`
  const reportCode = `UI-M53-RP-${suffix}`
  const pdf1 = pdf(`M5.3 LOCAL REPORT ${suffix} VERSION 1`)
  const pdf2 = pdf(`M5.3 LOCAL REPORT ${suffix} VERSION 2 CORRECTION`)
  const file1 = `测试实验报告V1-${suffix}.pdf`
  const file2 = `测试实验报告V2-${suffix}.pdf`
  await login(page, "tech_a")
  await page.setViewportSize({ width: 390, height: 844 })
  const url = await newRequest(page, code)
  const labId = new URL(url).searchParams.get("id")!
  await page.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "测试实验样品.png",
    mimeType: "image/png",
    buffer: Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=",
      "base64",
    ),
  })
  await expect(
    page.getByRole("button", { name: "下载测试实验样品.png", exact: true }),
  ).toBeVisible()
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-3-lab-request-mobile.png",
    fullPage: true,
  })
  await submit(page, code)
  await switchRole(page, "lab_manager")
  await page.goto(url)
  // Hold a real audit response so the user can type while background refresh is still pending.
  // Payload and authorization come from the actual PostgreSQL-backed API, unchanged.
  let releaseAudit!: () => void
  const auditGate = new Promise<void>((resolve) => {
    releaseAudit = resolve
  })
  let holdAudit = true
  await page.route(`**/api/v1/laboratory/${labId}/audit`, async (route) => {
    const response = await route.fetch()
    if (holdAudit) await auditGate
    await route.fulfill({ response })
  })
  await page
    .getByRole("button", { name: "实验室接收申请", exact: true })
    .click()
  await status(page, code, "实验室已接收")
  await page
    .getByLabel("实验退回或取消原因", { exact: true })
    .fill("测试资料不足：请补充样品制备说明")
  holdAudit = false
  releaseAudit()
  await expect(
    page.getByRole("button", { name: "退回补充申请资料", exact: true }),
  ).toBeEnabled()
  await expect(
    page.getByLabel("实验退回或取消原因", { exact: true }),
  ).toHaveValue("测试资料不足：请补充样品制备说明")
  await page
    .getByRole("button", { name: "退回补充申请资料", exact: true })
    .click()
  await status(page, code, "已退回补充")
  await switchRole(page, "tech_a")
  await page.goto(url)
  await page.getByRole("button", { name: "编辑实验申请", exact: true }).click()
  await page
    .getByLabel("样品说明", { exact: true })
    .fill("测试已补充：样品制备及保存说明完整")
  await expect(page.locator("form :invalid")).toHaveCount(0)
  const updated = page.waitForResponse(
    (r) =>
      r.request().method() === "PUT" &&
      /\/laboratory\/[^/]+$/.test(new URL(r.url()).pathname),
  )
  await page
    .getByRole("button", { name: "保存实验申请草稿", exact: true })
    .click()
  expect((await updated).ok()).toBe(true)
  await status(page, code, "已退回补充")
  await submit(page, code)
  await switchRole(page, "lab_manager")
  await page.goto(url)
  await assign(page, code)
  await switchRole(page, "lab")
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto(url)
  await page.getByRole("button", { name: "开始实验执行", exact: true }).click()
  await status(page, code, "实验执行中")
  await execution(page, "success")
  const original = Buffer.from(`LOCAL TEST RAW EXECUTION ${suffix}`)
  await page
    .getByTestId("lab-executions")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({
      name: "测试实验原始资料.txt",
      mimeType: "text/plain",
      buffer: original,
    })
  await expect(
    page.getByRole("button", { name: "下载测试实验原始资料.txt", exact: true }),
  ).toBeVisible()
  const rawPath = await download(page, "测试实验原始资料.txt", original)
  await page
    .getByRole("button", { name: "标记实验执行完成", exact: true })
    .click()
  await status(page, code, "执行完成待报告")
  await expect(page.getByTestId("lab-task")).toContainText("等待报告")
  const reportId = await report(page, reportCode, 1, "测试V1结论：有效完成")
  await page
    .getByRole("button", { name: "编辑报告第1版草稿", exact: true })
    .click()
  await page
    .getByLabel("实验报告结论摘要", { exact: true })
    .fill("测试V1结论：有效完成，草稿已核对")
  await page.getByRole("button", { name: "保存报告草稿", exact: true }).click()
  await expect(page.getByTestId("lab-report-1")).toContainText("草稿已核对")
  await page
    .getByTestId("lab-report-1")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({ name: file1, mimeType: "application/pdf", buffer: pdf1 })
  await expect(
    page.getByRole("button", { name: `下载${file1}`, exact: true }),
  ).toBeVisible()
  await switchRole(page, "sales_a")
  await page.goto(url)
  await expect(page.getByTestId("lab-executions")).toHaveCount(0)
  await expect(page.getByTestId("lab-report-1")).toHaveCount(0)
  await denied(page, [`/api/v1/laboratory/reports/${reportId}`, rawPath])
  await switchRole(page, "lab_manager")
  await page.goto(url)
  await page.getByRole("button", { name: "确认报告第1版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-1").getByRole("heading", { level: 3 }),
  ).toContainText("已确认待发布")
  await status(page, code, "执行完成待报告")
  await page.getByRole("button", { name: "发布报告第1版", exact: true }).click()
  await status(page, code, "报告已发布")
  await expect(
    page.getByTestId("lab-report-1").getByRole("heading", { level: 3 }),
  ).toContainText("已发布")
  await switchRole(page, "sales_a")
  await page.goto("/customers")
  await page
    .getByLabel("搜索编号、名称或联系人", { exact: true })
    .fill("DEMO-A-1")
  await page.getByRole("button").filter({ hasText: "DEMO-A-1" }).click()
  await page
    .getByTestId("related-laboratory")
    .getByRole("button")
    .filter({ hasText: code })
    .click()
  await download(page, file1, pdf1)
  await expect(page.getByTestId("lab-executions")).toHaveCount(0)
  await page.goto("/workbench")
  const notice = page
    .getByTestId("notification-inbox")
    .getByRole("article")
    .filter({ hasText: reportCode })
    .first()
  await expect(notice).toBeVisible({ timeout: 45000 })
  await notice.getByRole("button").click()
  await expect(page).toHaveURL(/report_id=/)
  await expect(page.getByTestId("lab-report-1")).toBeVisible()
  await switchRole(page, "tech_a")
  await page.goto(`/laboratory?report_id=${reportId}`)
  await download(page, file1, pdf1)
  await expect(page.getByTestId("lab-executions")).toHaveCount(0)
  await switchRole(page, "lab")
  await page.goto(url)
  const report2Id = await report(
    page,
    reportCode,
    2,
    "测试V2更正结论：补充使用条件",
  )
  await page
    .getByTestId("lab-report-2")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({ name: file2, mimeType: "application/pdf", buffer: pdf2 })
  await expect(
    page.getByRole("button", { name: `下载${file2}`, exact: true }),
  ).toBeVisible()
  await switchRole(page, "lab_manager")
  await page.goto(url)
  await page.getByRole("button", { name: "确认报告第2版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-2").getByRole("heading", { level: 3 }),
  ).toContainText("已确认待发布")
  await page.getByRole("button", { name: "发布报告第2版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-2").getByRole("heading", { level: 3 }),
  ).toContainText("已发布")
  await switchRole(page, "sales_a")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`/laboratory?report_id=${report2Id}`)
  await expect(page.getByTestId("lab-report-2")).toContainText("补充使用条件")
  await expect(page.getByTestId("lab-report-2")).toContainText(
    "测试更正：补充结论说明",
  )
  await download(page, file1, pdf1)
  await download(page, file2, pdf2)
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-3-lab-report-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "sales_b")
  await page.goto(`/laboratory?report_id=${report2Id}`)
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(page.getByTestId("lab-input")).toHaveCount(0)
  await denied(page, [
    `/api/v1/laboratory/${labId}`,
    `/api/v1/laboratory/reports/${report2Id}`,
  ])
})

test("原因取消申请及失败执行保留后重试、无报告文件不能确认", async ({
  page,
}) => {
  test.setTimeout(120_000)
  const suffix = Date.now()
  const cancelled = `UI-M53-CANCEL-${suffix}`
  await login(page, "tech_a")
  await newRequest(page, cancelled)
  await page
    .getByLabel("实验退回或取消原因", { exact: true })
    .fill("测试取消原因：客户取消未开展的实验")
  await page.getByRole("button", { name: "取消实验申请", exact: true }).click()
  await status(page, cancelled, "已取消")
  await expect(page.getByTestId("lab-history")).toContainText("测试取消原因")
  const code = `UI-M53-RETRY-${suffix}`
  const url = await newRequest(page, code)
  await submit(page, code)
  await switchRole(page, "lab_manager")
  await page.goto(url)
  await assign(page, code)
  await switchRole(page, "lab")
  await page.goto(url)
  await page.getByRole("button", { name: "开始实验执行", exact: true }).click()
  await status(page, code, "实验执行中")
  await execution(page, "failed")
  await page
    .getByRole("button", { name: "标记实验执行完成", exact: true })
    .click()
  await expect(page.getByRole("alert")).toContainText(
    "须先保存有效成功执行记录",
  )
  await status(page, code, "实验执行中")
  await execution(page, "success")
  await expect(page.getByTestId("lab-executions")).toContainText("失败待重试")
  await expect(page.getByTestId("lab-executions")).toContainText("有效完成")
  await page
    .getByRole("button", { name: "标记实验执行完成", exact: true })
    .click()
  await status(page, code, "执行完成待报告")
  await report(page, `UI-M53-NOFILE-${suffix}`, 1, "测试已执行但尚未上传文件")
  await switchRole(page, "lab_manager")
  await page.goto(url)
  await page.getByRole("button", { name: "确认报告第1版", exact: true }).click()
  await expect(page.getByRole("alert")).toContainText("须先上传真实报告文件")
  await expect(
    page.getByTestId("lab-report-1").getByRole("heading", { level: 3 }),
  ).toContainText("草稿")
  await page
    .getByTestId("lab-report-1")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({
      name: "测试确认后发现问题V1.pdf",
      mimeType: "application/pdf",
      buffer: pdf(`LOCAL TEST CONFIRMED CORRECTION ${suffix}`),
    })
  await expect(
    page.getByRole("button", {
      name: "下载测试确认后发现问题V1.pdf",
      exact: true,
    }),
  ).toBeVisible()
  await page.getByRole("button", { name: "确认报告第1版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-1").getByRole("heading", { level: 3 }),
  ).toContainText("已确认待发布")
  await report(
    page,
    `UI-M53-NOFILE-${suffix}`,
    2,
    "测试确认后发现错误，直接新版本纠正，不先发布错误版",
  )
  await page.getByRole("button", { name: "发布报告第1版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-1").getByRole("alert"),
  ).toContainText("存在更新报告版本")
  await status(page, code, "执行完成待报告")
  await page
    .getByTestId("lab-report-2")
    .getByLabel("上传附件", { exact: true })
    .setInputFiles({
      name: "测试纠正后V2.pdf",
      mimeType: "application/pdf",
      buffer: pdf(`LOCAL TEST CORRECTED VERSION 2 ${suffix}`),
    })
  await expect(
    page.getByRole("button", { name: "下载测试纠正后V2.pdf", exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "确认报告第2版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-2").getByRole("heading", { level: 3 }),
  ).toContainText("已确认待发布")
  await page.getByRole("button", { name: "发布报告第2版", exact: true }).click()
  await expect(
    page.getByTestId("lab-report-2").getByRole("heading", { level: 3 }),
  ).toContainText("已发布")
})
