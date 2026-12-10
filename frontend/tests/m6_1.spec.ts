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
async function status(page: Page, code: string, value: string) {
  await expect(page.getByTestId("matter-status")).toHaveText(
    `${code} · ${value}`,
  )
}
async function draft(
  page: Page,
  code: string,
  kind: "administrative" | "publicity" | "supervision",
) {
  await page.goto(`/matters?new=true&kind=${kind}`)
  await expect(page.getByText(/暂定演示功能：/)).toBeVisible()
  await page.getByLabel("事项编号", { exact: true }).fill(code)
  await page.getByLabel("事项类型", { exact: true }).selectOption(kind)
  await page.getByLabel("事项标题", { exact: true }).fill(`测试部门事项${code}`)
  await page
    .getByLabel("事项详细说明", { exact: true })
    .fill(
      "本地演示事项：请接收部门人工处理并记录实际演示结果，不包含客户真实信息。",
    )
  await page.getByRole("button", { name: "保存事项草稿", exact: true }).click()
  await status(page, code, "草稿")
  return page.url()
}
async function submit(page: Page, code: string) {
  const loaded = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      /\/matters\/[^/]+\/submit$/.test(new URL(r.url()).pathname),
  )
  await page.getByRole("button", { name: "提交事项", exact: true }).click()
  const response = await loaded
  expect(response.ok()).toBe(true)
  const data = await response.json()
  await status(page, code, "待部门接收")
  expect(data.task_id).toBeTruthy()
  const endpoint = new URL(response.url()).pathname
  const body = response.request().postDataJSON()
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
  return data.task_id as string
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
  for (const status of statuses) expect([403, 404]).toContain(status)
}

test("行政事项手机提交图片、行政接收处理回传及私有对象隔离", async ({
  page,
}) => {
  test.setTimeout(120000)
  const code = `UI-M61-ADM-${Date.now()}`
  const image = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=",
    "base64",
  )
  await login(page, "sales_a")
  await page.setViewportSize({ width: 390, height: 844 })
  const url = await draft(page, code, "administrative")
  const id = new URL(url).searchParams.get("id")!
  await page.getByRole("button", { name: "编辑事项草稿", exact: true }).click()
  await page
    .getByLabel("事项详细说明", { exact: true })
    .fill("测试行政事项：请准备会议室资料并回传处理结果，保留原说明。")
  await page.getByRole("button", { name: "保存事项草稿", exact: true }).click()
  await expect(page.getByTestId("matter-original")).toContainText("保留原说明")
  await page.getByLabel("上传附件", { exact: true }).setInputFiles({
    name: "测试行政事项.png",
    mimeType: "image/png",
    buffer: image,
  })
  await expect(
    page.getByRole("button", { name: "下载测试行政事项.png", exact: true }),
  ).toBeVisible()
  const downloaded = page.waitForResponse(
    (r) =>
      r.request().method() === "GET" &&
      /\/business-files\/download\/[^/]+\/content$/.test(
        new URL(r.url()).pathname,
      ),
  )
  const fileEvent = page.waitForEvent("download")
  await page
    .getByRole("button", { name: "下载测试行政事项.png", exact: true })
    .click()
  const response = await downloaded
  expect(response.ok()).toBe(true)
  expect((await response.body()).equals(image)).toBe(true)
  await fileEvent
  const filePath = new URL(response.url()).pathname
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-1-matter-submission-mobile.png",
    fullPage: true,
  })
  const taskId = await submit(page, code)
  await switchRole(page, "admin_staff")
  await page.goto("/matters?mine=true&kind=administrative")
  await page.getByLabel("搜索事项编号或标题", { exact: true }).fill(code)
  await page.getByRole("button").filter({ hasText: code }).click()
  await page
    .getByRole("button", { name: "接收并由我处理", exact: true })
    .click()
  await status(page, code, "已接收")
  await expect(page.getByTestId("matter-task")).toHaveAttribute(
    "data-task-id",
    taskId,
  )
  await page.getByRole("button", { name: "开始处理事项", exact: true }).click()
  await status(page, code, "处理中")
  await page
    .getByLabel("事项处理进展或结果", { exact: true })
    .fill("测试行政进展：已核对会议资料需求")
  await page
    .getByRole("button", { name: "保存事项处理进展", exact: true })
    .click()
  await expect(page.getByTestId("matter-history")).toContainText("测试行政进展")
  await page
    .getByLabel("事项处理进展或结果", { exact: true })
    .fill("测试行政完成结果：会议室资料已准备并核对")
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-1-matter-processing-mobile.png",
    fullPage: true,
  })
  await page
    .getByRole("button", { name: "完成并回传结果", exact: true })
    .click()
  await status(page, code, "已完成")
  await expect(page.getByTestId("matter-result")).toContainText(
    "会议室资料已准备并核对",
  )
  await denied(page, ["/api/v1/customers/", "/api/v1/finance/summary"])
  await switchRole(page, "sales_a")
  await page.goto("/workbench")
  const notice = page
    .getByTestId("notification-inbox")
    .getByRole("article")
    .filter({ hasText: code })
    .filter({ hasText: /完成|结果/ })
    .first()
  await expect(notice).toBeVisible({ timeout: 45000 })
  await notice.getByRole("button").click()
  await status(page, code, "已完成")
  await expect(page.getByTestId("matter-history")).toContainText("测试行政进展")
  await expect(page.getByTestId("matter-result")).toContainText(
    "测试行政完成结果",
  )
  await expect(
    page.getByRole("button", { name: "完成并回传结果", exact: true }),
  ).toHaveCount(0)
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-1-matter-result-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "sales_b")
  await page.goto(url)
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(page.getByTestId("matter-original")).toHaveCount(0)
  await denied(page, [
    `/api/v1/matters/${id}`,
    filePath,
    `/api/v1/matters/${id}/audit`,
  ])
  await page.goto("/matters")
  await page.getByLabel("搜索事项编号或标题", { exact: true }).fill(code)
  await expect(page.getByText("共 0 条授权事项", { exact: true })).toBeVisible()
  await expect(page.getByRole("button").filter({ hasText: code })).toHaveCount(
    0,
  )
})

test("PC宣传与总经办督办复用同一事项机制，取消保留原因", async ({ page }) => {
  test.setTimeout(120000)
  const suffix = Date.now()
  await login(page, "sales_a")
  const cancelCode = `UI-M61-CANCEL-${suffix}`
  await draft(page, cancelCode, "administrative")
  await page
    .getByLabel("事项取消原因", { exact: true })
    .fill("测试取消原因：尚未提交，演示需求撤回")
  await page.getByRole("button", { name: "取消事项草稿", exact: true }).click()
  await status(page, cancelCode, "已取消")
  await expect(page.getByTestId("matter-history")).toContainText("演示需求撤回")
  const taskIds: string[] = []
  for (const [kind, receiver, label] of [
    ["publicity", "publicity", "宣传"],
    ["supervision", "office", "总经办督办"],
  ] as const) {
    const code = `UI-M61-${kind.toUpperCase()}-${suffix}`
    const url = await draft(page, code, kind)
    taskIds.push(await submit(page, code))
    await switchRole(page, receiver)
    await page.goto(url)
    await page
      .getByRole("button", { name: "接收并由我处理", exact: true })
      .click()
    await status(page, code, "已接收")
    await page
      .getByRole("button", { name: "开始处理事项", exact: true })
      .click()
    await status(page, code, "处理中")
    await page
      .getByLabel("事项处理进展或结果", { exact: true })
      .fill(`测试${label}实际演示结果：已人工核对并完成协作事项`)
    await page
      .getByRole("button", { name: "完成并回传结果", exact: true })
      .click()
    await status(page, code, "已完成")
    await expect(page.getByTestId("matter-task")).toHaveAttribute(
      "data-task-id",
      taskIds.at(-1)!,
    )
    await switchRole(page, "sales_a")
    await page.goto(url)
    await expect(page.getByTestId("matter-result")).toContainText(
      `测试${label}实际演示结果`,
    )
    await expect(page.getByText(/暂定演示功能：/)).toBeVisible()
  }
  expect(new Set(taskIds).size).toBe(2)
})
