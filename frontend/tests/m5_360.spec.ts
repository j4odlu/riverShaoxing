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
async function saveLab(page: Page, code: string) {
  for (const [label, value] of [
    ["实验申请编号", code],
    ["实验名称", "测试关联实验"],
    ["实验目的", "测试客户360关联入口"],
    ["实验要求", "测试关联来源一致"],
    ["样品说明", "测试样品说明"],
  ])
    await page.getByLabel(label, { exact: true }).fill(value)
  await page
    .getByRole("button", { name: "保存实验申请草稿", exact: true })
    .click()
  await expect(page.getByTestId("lab-status")).toHaveText(`${code} · 草稿`)
}
test("客户360沿原权限展示实际跨域记录并从客户服务反馈发起同源实验", async ({
  page,
}) => {
  await login(page, "tech_a")
  const token = await page.evaluate(() => localStorage.getItem("access_token"))
  const headers = { Authorization: `Bearer ${token}` }
  const response = await page.request.get(
    "/api/v1/customers/?search=DEMO-A-1",
    { headers },
  )
  expect(response.status()).toBe(200)
  const customer = (await response.json()).data.find(
    (c: { code: string }) => c.code === "DEMO-A-1",
  )
  await page.goto(`/customers?id=${customer.id}`)
  await expect(
    page.getByRole("heading", { name: "客户发货及物流", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("没有业务财务金额查询权限", { exact: true }),
  ).toBeVisible()
  await page
    .getByRole("button", { name: "为客户新建实验申请", exact: true })
    .click()
  await expect(page.getByLabel("实验申请客户", { exact: true })).toHaveValue(
    customer.id,
  )
  const stamp = Date.now()
  await saveLab(page, `UI-M5360-C-${stamp}`)
  const service = await page.request.post("/api/v1/service-records/", {
    headers,
    data: {
      code: `UI-M5360-S-${stamp}`,
      request_id: crypto.randomUUID(),
      customer_id: customer.id,
      service_date: "2026-12-10",
      mode: "remote",
      purpose: "测试服务关联入口",
      content: "测试实际来源服务",
    },
  })
  expect(service.status()).toBe(200)
  const source = await service.json()
  expect(
    (
      await page.request.post(`/api/v1/service-records/${source.id}/submit`, {
        headers,
        data: { version: source.version },
      })
    ).status(),
  ).toBe(200)
  await page.goto(`/services?id=${source.id}`)
  await page
    .getByRole("button", { name: "从服务发起实验申请", exact: true })
    .click()
  await expect(
    page.getByLabel("可选关联实验服务", { exact: true }),
  ).toHaveValue(source.id)
  await saveLab(page, `UI-M5360-SL-${stamp}`)
  const fb = await page.request.post("/api/v1/feedback/", {
    headers,
    data: {
      code: `UI-M5360-F-${stamp}`,
      request_id: crypto.randomUUID(),
      customer_id: customer.id,
      category: "need",
      title: "测试反馈入口",
      description: "测试关联实验需求",
      service_id: source.id,
    },
  })
  expect(fb.status()).toBe(200)
  const feedback = await fb.json()
  expect(
    (
      await page.request.post(`/api/v1/feedback/${feedback.id}/submit`, {
        headers,
        data: { version: feedback.version },
      })
    ).status(),
  ).toBe(200)
  await page.goto(`/feedback?id=${feedback.id}`)
  await page
    .getByRole("button", { name: "从反馈发起实验申请", exact: true })
    .click()
  await expect(
    page.getByLabel("可选关联问题反馈", { exact: true }),
  ).toHaveValue(feedback.id)
  await expect(
    page.getByLabel("可选关联实验服务", { exact: true }),
  ).toHaveValue(source.id)
  await saveLab(page, `UI-M5360-FL-${stamp}`)
  if (!(await page.getByTestId("user-menu").isVisible()))
    await page.getByRole("button", { name: "切换导航", exact: true }).click()
  await page.getByTestId("user-menu").click()
  await page.getByRole("menuitem", { name: "退出登录" }).click()
  await expect(page.getByTestId("email-input")).toBeVisible()
  await login(page, "admin")
  await page.goto(`/customers?id=${customer.id}`)
  await expect(
    page.getByRole("heading", { name: "客户发货及物流", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("heading", { name: "客户授权业务财务", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("没有业务财务金额查询权限", { exact: true }),
  ).toHaveCount(0)
  await expect(page.getByTestId("related-laboratory")).toContainText(
    "UI-M5360-FL-",
  )
  await page.screenshot({
    path: "../.local/m5-customer360-pc.png",
    fullPage: true,
  })
})
