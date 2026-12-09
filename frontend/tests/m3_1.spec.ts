import fs from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"

const accounts = JSON.parse(
  fs.readFileSync(
    path.resolve(import.meta.dirname, "../../.local/demo-accounts.json"),
    "utf8",
  ),
)
test.use({ storageState: { cookies: [], origins: [] } })
test("仓库真实入库、库存流水、冲销及对账", async ({ page }) => {
  await page.goto("/login")
  await page.getByTestId("email-input").fill(accounts.warehouse.email)
  await page.getByTestId("password-input").fill(accounts.warehouse.password)
  await page.getByRole("button", { name: "登录", exact: true }).click()
  await page.goto("/inventory")
  await page
    .getByRole("button", { name: "新建入库或调整", exact: true })
    .click()
  const code = `UI-ST-${Date.now()}`
  await page.getByLabel("库存单据编号").fill(code)
  await page
    .getByLabel("业务仓库")
    .selectOption({ label: "M3-RAW · 测试原材料仓" })
  await page.getByLabel("来源说明或调整原因").fill("仅用于本地浏览器测试")
  const option = page
    .getByLabel("库存物品1", { exact: true })
    .getByRole("option")
    .filter({ hasText: "DEMO-RAW-1" })
  await page
    .getByLabel("库存物品1", { exact: true })
    .selectOption((await option.getAttribute("value"))!)
  await page.getByLabel("库存数量1", { exact: true }).fill("50")
  await page.getByRole("button", { name: "保存库存草稿", exact: true }).click()
  await expect(
    page.getByText(`${code} · 材料入库 · 草稿`, { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "确认库存单据", exact: true }).click()
  await expect(
    page.getByText(`${code} · 材料入库 · 已确认`, { exact: true }),
  ).toBeVisible()
  await page.getByLabel("冲销原因").fill("本地测试冲销")
  await page.getByRole("button", { name: "冲销库存单据", exact: true }).click()
  await expect(
    page.getByText(`${code} · 材料入库 · 已冲销`, { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "返回库存业务", exact: true }).click()
  await page.getByRole("button", { name: "库存流水", exact: true }).click()
  await expect(
    page.getByText(`冲销 · 来源单据：${code}`, { exact: true }),
  ).toBeVisible()
  await page.getByRole("button", { name: "库存对账", exact: true }).click()
  await expect(page.getByTestId("stock-reconcile")).toContainText("差异 0 组")
  await page.screenshot({
    path: "../.local/m3-1-reconcile.png",
    fullPage: true,
  })
})
