import { test, expect } from '@playwright/test'

test.use({ baseURL: 'http://127.0.0.1:8011' })

test('F12 edit a 100k character manuscript', async ({ page }) => {
  test.setTimeout(90_000)
  const samples: Record<string, number> = {}
  await page.route('https://**', route => route.abort())

  const manuscript = Array.from({ length: 4_000 }, (_, index) =>
    `第${index + 1}段。潮水漫过石阶，林烬站在岸边，沈澜望向远处的灯塔。`,
  ).join('\n\n').slice(0, 100_000)
  await page.goto('/book/ai-browser-fixture/workbench?chapter=2')
  const editor = page.getByRole('textbox', { name: '章节内容...' })
  await expect(editor).toBeVisible()
  const original = await editor.inputValue()
  const start = Date.now()
  await editor.fill(manuscript)
  await expect(editor).toHaveValue(manuscript)
  samples.desktopManuscriptFillMs = Date.now() - start

  const edits = []
  for (let i = 0; i < 20; i++) {
    const edit = Date.now()
    await editor.press('Z')
    edits.push(Date.now() - edit)
  }
  await expect.poll(async () => (await editor.inputValue()).length).toBe(manuscript.length + 20)
  samples.editP95Ms = edits.sort((a,b) => a-b)[18]
  await editor.fill(original)
  console.log('F12 editor timings (ms):', JSON.stringify(samples))
})

test('F12 navigate 2000 people and 5000 edges on desktop and mobile', async ({ page }) => {
  const samples: Record<string, number> = {}
  await page.route('https://**', route => route.abort())
  const people = Array.from({ length: 2000 }, (_, index) => ({
    id: `f12-person-${index}`,
    name: `测试人物${String(index).padStart(3, '0')}`,
    relationships: [],
  }))
  const facts = Array.from({ length: 5000 }, (_, index) => ({
    id: `f12-edge-${index}`,
    subject: people[index % 2000].name,
    predicate: '认识',
    object: people[(index + 1 + Math.floor(index / 2000)) % 2000].name,
    entity_type: 'character',
    importance: index % 25 === 0 ? 'primary' : 'secondary',
    attributes: { object_type: 'character' },
  }))
  await page.route('**/api/v1/novels/ai-browser-fixture/knowledge', route =>
    route.fulfill({ json: { version: 1, chapters: [], premise_lock: '', facts } }),
  )
  await page.route('**/api/v1/bible/novels/ai-browser-fixture/bible', route =>
    route.fulfill({ json: { characters: people, locations: [] } }),
  )
  const graphStart = Date.now()
  await page.goto('/book/ai-browser-fixture/characters')
  const filter = page.getByRole('textbox', { name: '筛选人物' })
  const locate = page.getByRole('combobox', { name: '定位人物' })
  await expect(filter).toBeVisible()
  await expect(page.getByRole('button', { name: '隐藏标签' })).toBeVisible()
  await expect(locate).toBeVisible()
  const status = page.locator('.crg-toolbar [role=status]')
  await expect(status).toContainText('共 2000 人 · 当前 100 个节点')
  samples.controlsReadyMs = Date.now() - graphStart
  await expect(page.locator('.crg-chart canvas').first()).toBeVisible()
  samples.graphReadyMs = Date.now() - graphStart
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 })
    const startFilter = Date.now()
    await filter.fill('测试人物499')
    await expect(status).toContainText('当前 1 个节点')
    samples['filterMs' + width] = Date.now() - startFilter
    await filter.clear()
    await locate.selectOption({ label: '测试人物499' })
    await expect(status).toContainText('当前 1 个节点')
    await page.getByRole('button', { name: '展开一层' }).click()
    await expect(status).toContainText('当前 7 个节点')
    await locate.selectOption({ label: '全部人物' })
    await expect(status).toContainText('共 2000 人 · 当前 100 个节点')
  }
  samples.mobileDocumentWidth = await page.evaluate(() => document.documentElement.scrollWidth)
  expect(samples.mobileDocumentWidth).toBeLessThanOrEqual(390)
  console.log('F12 browser timings (ms):', JSON.stringify(samples))
})
