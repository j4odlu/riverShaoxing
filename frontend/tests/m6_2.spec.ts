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

async function selectContains(page: Page, label: string, value: string) {
  const field = page.getByLabel(label, { exact: true })
  const option = field.getByRole("option").filter({ hasText: value }).first()
  await expect(option).toBeAttached()
  await field.selectOption((await option.getAttribute("value"))!)
}

test("统一工作台待办直达处理、已办与真实未读通知筛选分页", async ({ page }) => {
  test.setTimeout(120000)
  const code = `UI-M62-WB-${Date.now()}`
  await login(page, "sales_a")
  const url = await draft(page, code, "administrative")
  await submit(page, code)
  await switchRole(page, "admin_staff")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/workbench")
  const area = page.getByTestId("workbench-business")
  await area
    .getByLabel("工作台业务类型", { exact: true })
    .selectOption("matters")
  await area.getByLabel("搜索工作台编号或标题", { exact: true }).fill(code)
  await area.getByTestId("business-entry").filter({ hasText: code }).click()
  await expect(page).toHaveURL(
    new RegExp(`/matters\\?id=${new URL(url).searchParams.get("id")}`),
  )
  await page
    .getByRole("button", { name: "接收并由我处理", exact: true })
    .click()
  await status(page, code, "已接收")
  await page
    .getByLabel("事项处理进展或结果", { exact: true })
    .fill("统一工作台真实处理结果：已核对并完成演示事项")
  await page
    .getByRole("button", { name: "完成并回传结果", exact: true })
    .click()
  await status(page, code, "已完成")
  await page.goto("/workbench")
  await page.getByRole("button", { name: /我的已办/ }).click()
  await area
    .getByLabel("工作台业务类型", { exact: true })
    .selectOption("matters")
  await area.getByLabel("搜索工作台编号或标题", { exact: true }).fill(code)
  await expect(
    area.getByTestId("business-entry").filter({ hasText: code }),
  ).toBeVisible()
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-2-workbench-mobile.png",
    fullPage: true,
  })
  await switchRole(page, "sales_a")
  await page.goto("/workbench")
  const inbox = page.getByTestId("notification-inbox")
  await inbox.getByLabel("通知状态", { exact: true }).selectOption("unread")
  const notice = inbox
    .getByRole("article")
    .filter({ hasText: code })
    .filter({ hasText: /完成|结果/ })
    .first()
  await expect(notice).toBeVisible({ timeout: 45000 })
  await notice.getByRole("button").click()
  await status(page, code, "已完成")
  await page.goto("/workbench")
  await inbox.getByLabel("通知状态", { exact: true }).selectOption("read")
  await expect(
    inbox.getByRole("article").filter({ hasText: code }).first(),
  ).toContainText("已读")
  await inbox.getByLabel("通知状态", { exact: true }).selectOption("")
  await expect(
    inbox.getByRole("button", { name: "下一页通知", exact: true }),
  ).toBeEnabled()
  const next = page.waitForResponse((r) => {
    const u = new URL(r.url())
    return (
      u.pathname === "/api/v1/workbench/notices" &&
      u.searchParams.get("offset") === "10"
    )
  })
  await inbox.getByRole("button", { name: "下一页通知", exact: true }).click()
  expect((await next).ok()).toBe(true)
  await expect(
    inbox.getByRole("button", { name: "上一页通知", exact: true }),
  ).toBeEnabled()
  await inbox.getByRole("button", { name: "上一页通知", exact: true }).click()
})

test("统一查询真实多条件、详情定位及白名单不泄露财务和实验草稿", async ({
  page,
}) => {
  test.setTimeout(120000)
  const code = `UI-M62-SO-${Date.now()}`
  await login(page, "sales_a")
  await page.goto("/orders?id=new")
  await page.getByLabel("订单编号", { exact: true }).fill(code)
  await selectContains(page, "订单客户", "DEMO-A-1")
  await page.getByLabel("收货人", { exact: true }).fill("测试统一查询")
  await page.getByLabel("收货电话", { exact: true }).fill("00000000000")
  await page.getByLabel("收货地址", { exact: true }).fill("本地统一查询测试")
  await selectContains(page, "产品1", "DEMO-FG-1")
  await page.getByLabel("数量1", { exact: true }).fill("2")
  await page.getByLabel("单价1", { exact: true }).fill("321.09")
  await page.getByRole("button", { name: "保存订单草稿", exact: true }).click()
  await expect(page).toHaveURL(/\?id=(?!new)/)
  const orderId = new URL(page.url()).searchParams.get("id")!
  await page.getByRole("button", { name: "确认订单", exact: true }).click()
  await expect(
    page.getByText(`${code} · 已确认`, { exact: true }),
  ).toBeVisible()
  await page.goto("/business-query")
  await page.getByLabel("查询业务类型", { exact: true }).selectOption("orders")
  await page.getByLabel("搜索业务编号或名称", { exact: true }).fill(code)
  await page
    .getByLabel("查询业务状态", { exact: true })
    .selectOption("confirmed")
  await selectContains(page, "查询关联客户", "DEMO-A-1")
  await selectContains(page, "查询涉及产品", "DEMO-FG-1")
  await selectContains(page, "查询相关人员", "仅与我相关")
  const today = new Date().toLocaleDateString("sv-SE", {
    timeZone: "Asia/Shanghai",
  })
  await page.getByLabel("业务开始日期（北京时间）", { exact: true }).fill(today)
  await page.getByLabel("业务结束日期（北京时间）", { exact: true }).fill(today)
  await expect(
    page.getByText("共 1 条授权业务记录", { exact: true }),
  ).toBeVisible()
  const entry = page.getByTestId("business-entry")
  await expect(entry).toHaveCount(1)
  await expect(entry).not.toContainText("321.09")
  const white = await page.evaluate(async (code) => {
    const response = await fetch(
      `/api/v1/workbench/business?domain=orders&search=${encodeURIComponent(code)}`,
      {
        headers: {
          Authorization: `Bearer ${localStorage.getItem("access_token")}`,
        },
      },
    )
    return response.json()
  }, code)
  expect(white.count).toBe(1)
  expect(white.data[0]).not.toHaveProperty("amount")
  expect(white.data[0]).not.toHaveProperty("unit_price")
  await entry.click()
  await expect(page).toHaveURL(new RegExp(`/orders\\?id=${orderId}`))
  await switchRole(page, "warehouse")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto("/business-query")
  await expect(
    page
      .getByLabel("查询业务类型")
      .getByRole("option", { name: "业务财务", exact: true }),
  ).toHaveCount(0)
  await page.getByLabel("搜索业务编号或名称", { exact: true }).fill(code)
  await expect(page.getByText(/单价|订单金额|321\.09/)).toHaveCount(0)
  await expect(page.getByTestId("business-entry")).toHaveCount(1)
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-2-query-mobile.png",
    fullPage: true,
  })
  const restricted = await page.evaluate(async () => {
    const headers = {
      Authorization: `Bearer ${localStorage.getItem("access_token")}`,
    }
    const finance = await (
      await fetch("/api/v1/workbench/business?domain=finance", { headers })
    ).json()
    const reports = await (
      await fetch("/api/v1/workbench/business?domain=lab_reports", { headers })
    ).json()
    return { finance, reports }
  })
  expect(restricted.finance.count).toBe(0)
  expect(restricted.reports.count).toBe(0)
})

test("人事基础档案真实新增改部门岗位启停，无法升级角色，销售无权", async ({
  page,
}) => {
  test.setTimeout(90000)
  const name = `测试M62基础人员${Date.now()}`
  await login(page, "hr")
  await page.goto("/personnel")
  await page.getByRole("button", { name: "新建基础人员", exact: true }).click()
  await page.getByLabel("基础人员姓名", { exact: true }).fill(name)
  await selectContains(page, "基础人员所属部门", "行政部")
  const created = page.waitForResponse(
    (r) =>
      r.request().method() === "POST" &&
      new URL(r.url()).pathname === "/api/v1/personnel/",
  )
  await page.getByRole("button", { name: "保存基础人员", exact: true }).click()
  const response = await created
  expect(response.ok()).toBe(true)
  const person = await response.json()
  await page.getByLabel("搜索基础人员姓名", { exact: true }).fill(name)
  const row = page.getByTestId("personnel-record").filter({ hasText: name })
  await expect(row).toBeVisible()
  await row
    .getByRole("button", { name: `编辑基础人员${name}`, exact: true })
    .click()
  await selectContains(page, "基础人员所属部门", "宣传部")
  const position = page
    .getByLabel("基础人员岗位", { exact: true })
    .getByRole("option")
    .filter({ hasNotText: "不指定岗位" })
    .first()
  await expect(position).toBeAttached()
  const positionName = (await position.innerText()).trim()
  await page
    .getByLabel("基础人员岗位", { exact: true })
    .selectOption((await position.getAttribute("value"))!)
  await page.getByLabel("基础人员启用", { exact: true }).uncheck()
  await page.getByRole("button", { name: "保存基础人员", exact: true }).click()
  await expect(row).toContainText("停用")
  await expect(row).toContainText("宣传部")
  await expect(row).toContainText(positionName)
  await row
    .getByRole("button", { name: `编辑基础人员${name}`, exact: true })
    .click()
  await page.getByLabel("基础人员启用", { exact: true }).check()
  await page.getByRole("button", { name: "保存基础人员", exact: true }).click()
  await expect(row).toContainText("启用")
  const blocked = await page.evaluate(
    async ({ id, name, department }) => {
      const headers = {
        Authorization: `Bearer ${localStorage.getItem("access_token")}`,
        "Content-Type": "application/json",
      }
      const role = await fetch("/api/v1/enterprise/roles", {
        method: "POST",
        headers,
        body: JSON.stringify({
          name: "测试禁止提升权限",
          permissions: ["organization.manage"],
          customer_scope: "all",
        }),
      })
      const extra = await fetch(`/api/v1/personnel/${id}`, {
        method: "PUT",
        headers,
        body: JSON.stringify({
          name,
          department_id: department,
          is_active: true,
          role_ids: [],
        }),
      })
      return { role: role.status, extra: extra.status }
    },
    { id: person.id, name, department: person.department_id },
  )
  expect(blocked.role).toBe(403)
  expect(blocked.extra).toBe(422)
  await page.setViewportSize({ width: 390, height: 844 })
  await noOverflow(page)
  await page.screenshot({
    path: "../.local/m6-2-personnel-mobile.png",
    fullPage: true,
  })
  await page.goto("/system")
  await expect(page.getByRole("alert")).toContainText("没有系统管理权限")
  await switchRole(page, "sales_a")
  await page.goto("/personnel")
  await expect(page.getByRole("alert")).toHaveText("没有基础人员访问权限")
  await denied(page, ["/api/v1/personnel/"])
})
