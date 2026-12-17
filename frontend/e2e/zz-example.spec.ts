import { expect, test } from '@playwright/test'

test('open the local demo and view its annotated chapter', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: '体验审校示例' }).click()
  await expect(page).toHaveURL(/xuheng-demo\/review\/2/)
  await expect(page.getByRole('heading', { name: '潮声里的枪响' })).toBeVisible()
  await expect(page.getByText('沈澜开枪', { exact: false }).first()).toBeVisible()
})

test('preview and confirm a character rename in the settings drawer', async ({ page }) => {
  await page.goto('/book/ai-browser-fixture/review/2')
  await page.getByRole('button', { name: '审校设置', exact: true }).click()
  await page.getByText('人物改名与合并').click()
  await page.locator('#identity-person').selectOption('fixture-shen')
  await page.locator('#identity-name').fill('沈澜舟')
  await page.getByRole('button', { name: '预览影响' }).click()
  await page.getByRole('button', { name: '确认修改' }).click()
  await expect(page.getByText(/人物库已更新/)).toBeVisible()
})
