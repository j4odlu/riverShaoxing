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
async function status(page: Page, code: string, value: string) {
  await expect(page.getByTestId("feedback-status")).toHaveText(
    `${code} · ${value}`,
  )
}
async function sourceService(page: Page, code: string) {
  await page.goto("/services?id=new")
  await page.getByLabel("服务记录编号", { exact: true }).fill(code)
  await selectContains(page, "服务客户", "DEMO-A-1")
  await page
    .getByLabel("服务目的", { exact: true })
    .fill("M5.2反馈来源服务测试")
  await page
    .getByLabel("服务内容", { exact: true })
    .fill("测试使用反馈来源，独立无订单服务")
  await page.getByRole("button", { name: "保存服务草稿", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(`${code} · 草稿`)
  const id = new URL(page.url()).searchParams.get("id")!
  await page.getByRole("button", { name: "提交服务记录", exact: true }).click()
  await expect(page.getByTestId("service-status")).toHaveText(
    `${code} · 已提交`,
  )
  return id
}
async function newFeedback(
  page: Page,
  code: string,
  serviceCode: string,
  serviceId: string,
  upload: boolean,
) {
  await page.goto(`/feedback?new=true&service_id=${serviceId}`)
  await page.getByLabel("反馈编号", { exact: true }).fill(code)
  await selectContains(page, "反馈客户", "DEMO-A-1")
  await selectContains(page, "可选关联服务记录", serviceCode)
  await expect(
    page.getByLabel("可选关联反馈订单", { exact: true }),
  ).toHaveValue("")
  await page.getByLabel("反馈类型", { exact: true }).selectOption("usage")
  await page
    .getByLabel("反馈标题", { exact: true })
    .fill(`测试产品使用问题${code}`)
  await page
    .getByLabel("反馈详细描述", { exact: true })
    .fill("测试反馈原始内容：需要仓库核实包装及标签，保持原文。")
  await page.getByLabel("反馈产品DEMO-FG-1", { exact: true }).check()
  await noOverflow(page)
  if (upload)
    await page.screenshot({
      path: "../.local/m5-2-feedback-entry-mobile.png",
      fullPage: true,
    })
  await page.getByRole("button", { name: "保存反馈草稿", exact: true }).click()
  await status(page, code, "草稿")
  const url = page.url()
  if (upload) {
    const buffer = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=",
      "base64",
    )
    await page.getByLabel("上传附件", { exact: true }).setInputFiles({
      name: "测试产品问题.png",
      mimeType: "image/png",
      buffer,
    })
    await expect(
      page.getByRole("button", { name: "下载测试产品问题.png", exact: true }),
    ).toBeVisible()
  }
  const submitted = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      /\/feedback\/[^/]+\/submit$/.test(new URL(r.url()).pathname),
  )
  await page.getByRole("button", { name: "提交反馈", exact: true }).click()
  const response = await submitted
  expect(response.ok()).toBe(true)
  const body = response.request().postDataJSON()
  const endpoint = new URL(response.url()).pathname
  const data = await response.json()
  expect(data.task_id).toBeTruthy()
  await status(page, code, "待总经办接收")
  const replay = await page.evaluate(
    async ({ endpoint, body }) => {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("access_token")}`,
        },
        body: JSON.stringify(body),
      })
      return { status: response.status, data: await response.json() }
    },
    { endpoint, body },
  )
  expect(replay.status).toBe(200)
  expect(replay.data.task_id).toBe(data.task_id)
  return {
    url,
    taskId: data.task_id as string,
    customerId: data.customer_id as string,
  }
}

test("技术反馈到总经办分派仓库、退回再处理关闭及任务隔离", async ({ page }) => {
  test.setTimeout(120_000)
  const suffix = Date.now()
  const serviceCode = `UI-M52-SVC-${suffix}`
  const code = `UI-M52-FB-${suffix}`
  const secondCode = `UI-M52-OTHER-${suffix}`
  await login(page, "tech_a")
  const serviceId = await sourceService(page, serviceCode)
  await page.setViewportSize({ width: 390, height: 844 })
  const first = await newFeedback(page, code, serviceCode, serviceId, true)
  const second = await newFeedback(
    page,
    secondCode,
    serviceCode,
    serviceId,
    false,
  )
  expect(second.taskId).not.toBe(first.taskId)
  await switchRole(page, "office")
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto("/feedback")
  await page
    .getByLabel("仅我的部门接收或分派给我的任务", { exact: true })
    .check()
  await page.getByLabel("搜索反馈编号标题或内容", { exact: true }).fill(code)
  await page.getByRole("button").filter({ hasText: code }).click()
  await status(page, code, "待总经办接收")
  await page.getByRole("button", { name: "总经办接收", exact: true }).click()
  await status(page, code, "总经办已接收")
  await selectContains(page, "反馈责任部门", "仓库")
  await selectContains(page, "反馈处理人员", "测试-仓库人员")
  await page
    .getByLabel("反馈分派说明或改派原因", { exact: true })
    .fill("测试总经办分派仓库核实")
  await page.getByRole("button", { name: "分派责任人员", exact: true }).click()
  await status(page, code, "已分派")
  await expect(page.getByTestId("feedback-task")).toHaveAttribute(
    "data-task-id",
    first.taskId,
  )
  await switchRole(page, "warehouse")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/feedback")
  await page
    .getByLabel("仅我的部门接收或分派给我的任务", { exact: true })
    .check()
  await page.getByLabel("搜索反馈编号标题或内容", { exact: true }).fill(code)
  await page.getByRole("button").filter({ hasText: code }).click()
  await page.getByRole("button", { name: "开始处理", exact: true }).click()
  await status(page, code, "处理中")
  await page
    .getByLabel("反馈处理进展或结果", { exact: true })
    .fill("测试进展：正在核对包装标签")
  await page.getByRole("button", { name: "登记处理进展", exact: true }).click()
  await expect(page.getByTestId("feedback-history")).toContainText(
    "测试进展：正在核对包装标签",
  )
  await page
    .getByLabel("反馈处理进展或结果", { exact: true })
    .fill("测试第一次结果：标签已核实")
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-2-feedback-work-mobile.png",
    fullPage: true,
  })
  await page.getByRole("button", { name: "提交处理结果", exact: true }).click()
  await status(page, code, "已提交处理结果")
  const statuses = await page.evaluate(
    async (customerId) =>
      Promise.all(
        [`/api/v1/customers/${customerId}`, "/api/v1/finance/summary"].map(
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
    first.customerId,
  )
  for (const responseStatus of statuses)
    expect([403, 404]).toContain(responseStatus)
  await page.goto(second.url)
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(page.getByTestId("feedback-original")).toHaveCount(0)
  await switchRole(page, "office")
  await page.goto(first.url)
  await page
    .getByLabel("反馈关闭或退回原因", { exact: true })
    .fill("测试退回：请补充标签照片核对结果")
  await page.getByRole("button", { name: "退回继续处理", exact: true }).click()
  await status(page, code, "已分派")
  await switchRole(page, "warehouse")
  await page.goto(first.url)
  await page.getByRole("button", { name: "开始处理", exact: true }).click()
  await status(page, code, "处理中")
  await page
    .getByLabel("反馈处理进展或结果", { exact: true })
    .fill("测试第二次结果：已补齐标签照片核对结论")
  await page.getByRole("button", { name: "提交处理结果", exact: true }).click()
  await status(page, code, "已提交处理结果")
  await switchRole(page, "office")
  await page.goto(first.url)
  await page
    .getByLabel("反馈关闭或退回原因", { exact: true })
    .fill("测试总经办核实补充处理结果，确认关闭")
  await page.getByRole("button", { name: "确认关闭反馈", exact: true }).click()
  await status(page, code, "已关闭")
  await expect(page.getByTestId("feedback-history")).toContainText(
    "测试第一次结果",
  )
  await expect(page.getByTestId("feedback-history")).toContainText(
    "测试退回：请补充标签照片核对结果",
  )
  await expect(page.getByTestId("feedback-history")).toContainText(
    "测试第二次结果",
  )
  await expect(page.getByTestId("feedback-original")).toContainText("保持原文")
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m5-2-feedback-closed-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "tech_a")
  await page.goto(`/services?id=${serviceId}`)
  const related = page.getByTestId("related-feedback")
  await expect(
    related.getByRole("button").filter({ hasText: code }),
  ).toBeVisible()
  await expect(
    related.getByRole("button").filter({ hasText: secondCode }),
  ).toBeVisible()
})
