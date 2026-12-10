import fs from "node:fs"
import path from "node:path"
import { expect, type Page, test } from "@playwright/test"

type Account = { email: string; password: string; employee_id: string }
const accounts: Record<string, Account> = JSON.parse(
  fs.readFileSync(
    path.resolve(import.meta.dirname, "../../.local/demo-accounts.json"),
    "utf8",
  ),
)
test.use({ storageState: { cookies: [], origins: [] } })

async function login(page: Page, key: string) {
  page.on("pageerror", (error) =>
    console.error("Browser page error:", error.message),
  )
  page.on("response", (response) => {
    if (response.status() >= 500)
      console.error(
        "Browser server error:",
        response.status(),
        new URL(response.url()).pathname,
      )
  })
  await page.goto("/login")
  await page.getByTestId("email-input").fill(accounts[key].email)
  await page.getByTestId("password-input").fill(accounts[key].password)
  await page.getByRole("button", { name: "登录", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "企业首页", exact: true }),
  ).toBeVisible()
}

async function select(page: Page, name: string, label: string) {
  await page.getByLabel(name, { exact: true }).selectOption({ label })
}

test("管理员用中文界面创建部门岗位账号角色员工并保留审计", async ({ page }) => {
  await login(page, "admin")
  await page.getByRole("link", { name: "系统管理", exact: true }).click()
  const suffix = Date.now().toString()
  const department = `测试界面部门${suffix}`
  await page.getByLabel("名称", { exact: true }).fill(department)
  await select(page, "上级部门", "销售部")
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: department, exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "岗位管理", exact: true }).click()
  const position = `测试界面岗位${suffix}`
  await page.getByLabel("名称", { exact: true }).fill(position)
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: position, exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "登录账号", exact: true }).click()
  const email = `ui_${suffix}@demo.example.com`
  await page.getByLabel("账号姓名").fill("测试界面员工")
  await page.getByLabel("登录邮箱").fill(email)
  await page.getByLabel("初始密码（至少8位）").fill(`UI-local-${suffix}-only`)
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(page.getByText(email, { exact: false }).last()).toBeVisible()
  await page.getByRole("button", { name: "角色权限", exact: true }).click()
  const role = `测试界面角色${suffix}`
  await page.getByLabel("角色名称").fill(role)
  await page.getByLabel("查看客户", { exact: true }).check()
  await select(page, "客户数据范围", "仅指定授权客户")
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: role, exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "员工管理", exact: true }).click()
  const employee = `测试界面员工${suffix}`
  await page.getByLabel("员工姓名").fill(employee)
  await select(page, "所属部门", department)
  await select(page, "所属岗位", position)
  await select(page, "关联登录账号", email)
  await page.getByLabel(role, { exact: true }).check()
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: employee, exact: true }),
  ).toBeVisible()
  await page
    .getByRole("button", { name: `编辑${employee}`, exact: true })
    .click()
  await select(page, "员工状态", "停用")
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(page.getByText("保存成功", { exact: true })).toBeVisible()
  await page.getByRole("button", { name: "操作审计", exact: true }).click()
  await expect(page.getByText(/停用员工/).first()).toBeVisible()
  await page.screenshot({
    path: "../.local/m1-system-desktop.png",
    fullPage: true,
  })
})

test("销售A可新增编辑停用客户，不能变更他人归属", async ({ page }) => {
  await login(page, "sales_a")
  await page.getByRole("link", { name: "客户管理", exact: true }).click()
  await page.getByLabel("搜索编号、名称或联系人").fill("DEMO-")
  await expect(page.getByRole("button", { name: /DEMO-A-1/ })).toBeVisible()
  await expect(page.getByRole("button", { name: /DEMO-B-/ })).toHaveCount(0)
  await page.getByLabel("搜索编号、名称或联系人").fill("")
  await page.getByRole("button", { name: "新建客户", exact: true }).click()
  const code = `UI-${Date.now()}`
  await page.getByLabel("客户编号", { exact: true }).fill(code)
  await page.getByLabel("客户名称", { exact: true }).fill("测试浏览器新增客户")
  await page.getByLabel("客户分类", { exact: true }).fill("浏览器测试")
  await page.getByLabel("联系人", { exact: true }).fill("测试联系人")
  await page.getByLabel("联系电话").fill("000-00000000")
  await page.getByLabel("联系地址").fill("仅用于本地测试")
  await select(page, "技术服务负责人", "测试-技术服务人员A")
  await expect(page.getByLabel("销售负责人")).toBeDisabled()
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  await page.getByRole("button", { name: new RegExp(code) }).click()
  await expect(
    page.getByRole("heading", { name: "客户360度档案", exact: true }),
  ).toBeVisible()
  // M5 replaces the M1 placeholders with real, individually authorized domains.
  await expect(page.getByText("尚未开放", { exact: true })).toHaveCount(0)
  for (const name of [
    "客户发货及物流",
    "客户授权业务财务",
    "客户技术服务记录",
    "问题与需求反馈",
    "实验申请与报告",
  ]) {
    await expect(page.getByRole("heading", { name, exact: true })).toBeVisible()
  }
  await expect(
    page.getByText("没有业务财务金额查询权限", { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "编辑客户", exact: true }).click()
  await page.getByLabel("备注").fill("测试浏览器修改记录")
  await select(page, "客户状态", "停用")
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  await expect(
    page.getByText("测试浏览器修改记录", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("definition").filter({ hasText: /^停用$/ }),
  ).toBeVisible()
  await page.screenshot({
    path: "../.local/m1-customer-desktop.png",
    fullPage: true,
  })
})

for (const key of ["sales_b", "tech_a", "tech_b", "manager", "office"]) {
  test(`${key} 实际登录并查看授权客户`, async ({ page }) => {
    await login(page, key)
    await page.getByRole("link", { name: "客户管理", exact: true }).click()
    const ownCode = ["sales_b", "tech_b"].includes(key)
      ? "DEMO-B-1"
      : "DEMO-A-1"
    await page.getByLabel("搜索编号、名称或联系人").fill(ownCode)
    await page.getByRole("button", { name: new RegExp(ownCode) }).click()
    await expect(
      page.getByRole("heading", { name: "客户360度档案", exact: true }),
    ).toBeVisible()
    if (["tech_a", "tech_b", "office"].includes(key))
      await expect(
        page.getByRole("button", { name: "编辑客户", exact: true }),
      ).toHaveCount(0)
  })
}

test("仓库账号直接访问客户页面被拒绝且无客户统计泄露", async ({ page }) => {
  await login(page, "warehouse")
  await expect(page.getByTestId("customer-count")).toHaveText("0")
  await page.goto("/customers")
  await expect(page.getByRole("alert")).toHaveText("没有客户档案访问权限")
  await page.goto("/system")
  await expect(page.getByRole("alert")).toHaveText("没有系统管理权限")
})

test("销售搜索及切换账号不泄露前一账号客户", async ({ page }) => {
  await login(page, "sales_a")
  await page.goto("/customers")
  await page.getByLabel("搜索编号、名称或联系人").fill("测试客户B")
  await expect(page.getByTestId("customer-total")).toHaveText("共 0 位授权客户")
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "退出登录" }).click()
  await login(page, "sales_b")
  await page.goto("/customers")
  // Accumulated local demo customers may move the baseline record past page one.
  await page.getByLabel("搜索编号、名称或联系人").fill("DEMO-")
  await expect(page.getByRole("button", { name: /DEMO-B-1/ })).toBeVisible()
  await expect(page.getByRole("button", { name: /DEMO-A-/ })).toHaveCount(0)
})

test("手机浏览器可导航查看并录入客户", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, "sales_a")
  await page.getByRole("button", { name: "切换导航", exact: true }).click()
  await page.getByRole("link", { name: "客户管理", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "客户管理", exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "新建客户", exact: true }).click()
  await page
    .getByLabel("客户编号", { exact: true })
    .fill(`MOBILE-${Date.now()}`)
  await page.getByLabel("客户名称", { exact: true }).fill("测试手机客户")
  await select(page, "技术服务负责人", "测试-技术服务人员A")
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  await expect(page.getByText("保存成功", { exact: true })).toBeVisible()
  await page
    .getByRole("button", { name: /测试手机客户/ })
    .first()
    .click()
  await expect(
    page.getByRole("heading", { name: "客户360度档案", exact: true }),
  ).toBeVisible()
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  )
  expect(overflow).toBe(false)
  await page.screenshot({
    path: "../.local/m1-customer-mobile.png",
    fullPage: true,
  })
})

test("销售经理在页面改派客户后新旧负责人访问随之变化", async ({ page }) => {
  await login(page, "manager")
  await page.goto("/customers")
  await page.getByRole("button", { name: "新建客户", exact: true }).click()
  const code = `FLOW-${Date.now()}`
  await page.getByLabel("客户编号", { exact: true }).fill(code)
  await page.getByLabel("客户名称", { exact: true }).fill("测试负责人变更场景")
  await select(page, "销售负责人", "测试-销售人员A")
  await select(page, "技术服务负责人", "测试-技术服务人员A")
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  await page.getByRole("button", { name: new RegExp(code) }).click()
  await expect(page).toHaveURL(/\?id=/)
  const detailUrl = page.url()
  await page.getByRole("button", { name: "编辑客户", exact: true }).click()
  await select(page, "销售负责人", "测试-销售人员B")
  await select(page, "技术服务负责人", "测试-技术服务人员B")
  await page.getByRole("button", { name: "保存客户", exact: true }).click()
  const history = page.locator("section").filter({
    has: page.getByRole("heading", { name: "客户归属历史", exact: true }),
  })
  await expect(history).toContainText("测试-销售人员A")
  await expect(history).toContainText("测试-销售人员B")
  for (const key of ["sales_a", "tech_a", "sales_b", "tech_b"]) {
    await page.getByTestId("user-menu").click()
    await page.getByRole("menuitem", { name: "退出登录" }).click()
    await login(page, key)
    await page.goto(detailUrl)
    if (key.endsWith("_a"))
      await expect(page.getByRole("alert")).toHaveText("客户不存在或无访问权限")
    else
      await expect(
        page.getByRole("heading", { name: "客户360度档案", exact: true }),
      ).toBeVisible()
  }
})
