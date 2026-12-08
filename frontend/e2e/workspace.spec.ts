import { expect, test } from '@playwright/test'
import path from 'node:path'
import fs from 'node:fs'

const token = process.env.E2E_USER_TOKEN ?? ''
const apiUrl = process.env.E2E_API_URL || 'http://127.0.0.1:8000'

test('restores every section from its URL and browser history', async ({ page }) => {
  const routes = ['chat', 'documents', 'rag', 'classification', 'agents']
  await page.goto('/')
  for (const [index, route] of routes.entries()) {
    await page.locator('.nav-item').nth(index).click()
    await expect(page).toHaveURL(new RegExp('/' + route + '$'))
    await page.reload()
    await expect(page.locator('.nav-item').nth(index)).toHaveAttribute('aria-current', 'page')
  }
  await page.goBack()
  await expect(page.locator('.nav-item').nth(3)).toHaveAttribute('aria-current', 'page')
  await page.goForward()
  await expect(page.locator('.nav-item').nth(4)).toHaveAttribute('aria-current', 'page')
})

test('visual audit across sections, languages and themes', async ({ page }) => {
  test.setTimeout(120_000)
  const auditDir = process.env.VISUAL_AUDIT_DIR
  if (auditDir) fs.mkdirSync(auditDir, { recursive: true })
  await page.goto('/')
  for (const language of ['en', 'ru']) {
    for (const theme of ['light', 'dark']) {
      await page.evaluate(({ language, theme }) => { localStorage.setItem('ui-language', language); localStorage.setItem('ui-theme', theme) }, { language, theme })
      await page.reload()
      const sections = language === 'ru' ? ['AI-чат', 'Документы', 'Вопросы к документам', 'Классификация', 'Агенты'] : ['AI chat', 'Documents', 'Document Q&A', 'Classification', 'Agents']
      for (const [index, label] of sections.entries()) {
        await page.locator('nav').getByRole('button', { name: label, exact: true }).click()
        const demo = page.locator('.orion-block')
        await expect(demo).toContainText('Orion Technologies')
        if (index !== 1) {
          const summary = demo.locator('summary')
          const card = demo.getByRole('button').first()
          const prompt = await card.locator('small').innerText()
          await card.click()
          await expect(page.locator('#workspace-input')).toHaveValue(prompt)
          await summary.click()
          await expect(card).toBeHidden()
          await summary.click()
        }
        for (const width of [390, 768, 1280]) {
          await page.setViewportSize({ width, height: 900 })
          const bounds = await demo.boundingBox()
          expect(bounds!.x).toBeGreaterThanOrEqual(0)
          expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width)
          expect(await demo.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
        }
        const text = await page.locator('body').innerText()
        expect(text).not.toMatch(/\?{3,}|\uFFFD/)
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true)
        if (auditDir) await page.screenshot({ path: path.join(auditDir, `${language}-${theme}-${index}.png`), fullPage: true })
      }
      if (language === 'ru') {
        await page.locator('nav').getByRole('button', { name: 'AI-чат', exact: true }).click()
        await expect(page.getByRole('complementary', { name: 'История диалогов' })).toBeVisible()
        await expect(page.getByRole('button', { name: 'Новый чат' })).toBeVisible()
      }
      await page.getByRole('button', { name: language === 'ru' ? 'Аккаунт' : 'Account' }).click()
      await expect(page.getByRole('dialog', { name: language === 'ru' ? 'Ваш аккаунт' : 'Your account' })).toBeVisible()
      await expect(page.getByRole('button', { name: language === 'ru' ? 'Выйти' : 'Log out' })).toHaveCount(0)
      if (auditDir) await page.screenshot({ path: path.join(auditDir, `${language}-${theme}-profile.png`), fullPage: true })
      await page.keyboard.press('Escape')
    }
  }
  await page.locator('nav').getByRole('button', { name: 'Документы', exact: true }).click()
  await page.locator('.upload-zone').evaluate(zone => {
    const transfer = new DataTransfer()
    transfer.items.add(new File(['sample'], 'policy.txt', { type: 'text/plain' }))
    zone.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: transfer }))
  })
  await expect(page.getByText('policy.txt', { exact: true })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true)
})

test('bilingual workspace and authenticated document lifecycle', async ({ page, request }) => {
  test.skip(!token, 'E2E_USER_TOKEN is required')
  await page.goto('/')
  await expect(page.getByText('Your knowledge, connected.')).toBeVisible()
  const thinking = page.getByRole('switch', { name: 'Thinking mode' })
  await thinking.focus()
  await page.keyboard.press('Space')
  await expect(thinking).toBeChecked()
  await page.keyboard.press('Space')
  await expect(thinking).not.toBeChecked()
  await page.getByRole('button', { name: 'Change language' }).click()
  await expect(page.getByText('Знания в одном месте.')).toBeVisible()
  await expect(page.getByRole('complementary', { name: 'История диалогов' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Новый чат' })).toBeVisible()
  await page.getByRole('button', { name: 'Сменить язык' }).click()
  await page.getByRole('button', { name: 'Dark theme' }).click()
  await expect(page.locator('.app')).toHaveClass(/dark/)
  if (process.env.E2E_SCREENSHOT) await page.screenshot({ path: path.join(path.dirname(path.resolve(process.env.E2E_SCREENSHOT)), 'workspace-dark.png'), fullPage: true })
  await page.getByRole('button', { name: 'Light theme' }).click()
  if (process.env.E2E_SCREENSHOT) await page.screenshot({ path: path.resolve(process.env.E2E_SCREENSHOT), fullPage: true })

  const response = await request.post(`${apiUrl}/documents`, {
    headers: { Authorization: `Bearer ${token}` }, data: { title: 'Synthetic E2E document', content: 'English and Russian test document' },
  })
  expect(response.ok()).toBeTruthy()
  const { id } = await response.json() as { id: string }
  try {
    await page.getByRole('button', { name: 'Account' }).click()
    await page.getByLabel('Access token').fill(token)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByText('Authenticated', { exact: true })).toBeVisible()
    await page.reload()
    await expect(page.getByText('Authenticated', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: /Documents/ }).click()
    await page.getByRole('button', { name: 'Refresh list' }).click()
    await expect(page.getByText('Synthetic E2E document')).toBeVisible()
    await page.getByRole('listitem').filter({ hasText: 'Synthetic E2E document' }).getByRole('button', { name: 'Edit' }).click()
    await page.getByLabel('Content').fill('Updated synthetic content')
    await page.getByRole('button', { name: 'Save' }).click()
    await expect(page.getByLabel('Content')).toHaveCount(0)
    const updated = await request.get(`${apiUrl}/documents/${id}`, { headers: { Authorization: `Bearer ${token}` } })
    expect((await updated.json() as { content: string }).content).toBe('Updated synthetic content')
    await page.getByRole('listitem').filter({ hasText: 'Synthetic E2E document' }).getByRole('button', { name: 'Delete' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByText('Synthetic E2E document')).toHaveCount(0)
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(page.getByRole('button', { name: /AI chat/ })).toBeVisible()
  } finally {
    await request.delete(`${apiUrl}/documents/${id}`, { headers: { Authorization: `Bearer ${token}` } })
  }
})

for (const scenario of [
  { language: 'English', prompt: 'Say hello in English in one short sentence.', input: 'Message', send: /Send/ },
  { language: 'Russian', prompt: 'Поздоровайся по-русски одним коротким предложением.', input: 'Сообщение', send: /Отправить/ },
]) {
  test(`streams a real local model response in ${scenario.language}`, async ({ page }) => {
    test.skip(!token, 'E2E_USER_TOKEN is required')
    test.skip(process.env.E2E_SKIP_LLM === '1', 'Local Ollama model is not available in this environment')
    await page.goto('/')
    if (scenario.language === 'Russian') await page.getByRole('button', { name: 'Change language' }).click()
    await page.getByRole('button', { name: scenario.language === 'Russian' ? 'Аккаунт' : 'Account' }).click()
    await page.getByLabel(scenario.language === 'Russian' ? 'Токен доступа' : 'Access token').fill(token)
    await page.getByRole('button', { name: scenario.language === 'Russian' ? 'Войти' : 'Sign in' }).click()
    await expect(page.getByText(scenario.language === 'Russian' ? 'Авторизация успешна' : 'Authenticated', { exact: true })).toBeVisible()
    await page.getByLabel(scenario.input).fill(scenario.prompt)
    await page.getByRole('button', { name: scenario.send }).click()
    await page.getByRole('button', { name: scenario.language === 'Russian' ? /Документы/ : /Documents/ }).click()
    await page.getByRole('button', { name: /AI chat|AI-чат/ }).click()
    await expect(page.locator('.answer').last().locator('p').first()).not.toBeEmpty({ timeout: 150_000 })
    await expect(page.getByLabel(scenario.input)).toHaveValue('', { timeout: 150_000 })
    await expect(page.getByRole('button', { name: scenario.send })).toBeDisabled({ timeout: 150_000 })
    if (scenario.language === 'English') {
      const rename = page.getByRole('button', { name: /Rename Say hello/ })
      await expect(rename).toBeVisible()
      await rename.click()
      await page.getByRole('dialog', { name: 'Rename conversation' }).getByLabel('Title').fill('Renamed chat')
      await page.getByRole('dialog', { name: 'Rename conversation' }).getByRole('button', { name: 'Save' }).click()
      await expect(page.getByRole('button', { name: 'Renamed chat', exact: true })).toBeVisible()
      await page.getByRole('button', { name: 'Delete Renamed chat' }).click()
      await page.getByRole('dialog', { name: 'Delete conversation?' }).getByRole('button', { name: 'Delete', exact: true }).click()
      await expect(page.getByRole('button', { name: 'Renamed chat', exact: true })).toHaveCount(0)
    }
  })
}

test('classifies a document and completes an agent approval', async ({ page }) => {
  test.skip(!token, 'E2E_USER_TOKEN is required')
  test.skip(process.env.E2E_SKIP_LLM === '1', 'Local models are not available in this environment')
  await page.goto('/')
  await page.getByRole('button', { name: 'Account' }).click()
  await page.getByLabel('Access token').fill(token)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Authenticated', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /Classification/ }).click()
  await page.getByLabel('Document text').fill('The finance team approved invoice payment.')
  await page.getByRole('button', { name: /Send/ }).click()
  await expect(page.locator('.answer p')).toHaveText(/^(finance|hr|it)$/)
  await page.getByRole('button', { name: /Agents/ }).click()
  await page.getByLabel('Message').fill('Classify this document: The finance team approved invoice payment.')
  await page.getByRole('button', { name: /Send/ }).click()
  await expect(page.getByRole('button', { name: 'Approve' })).toBeVisible({ timeout: 120_000 })
  await expect(page.getByRole('list', { name: 'Completed agent stages' })).toBeVisible()
  await page.getByRole('button', { name: 'Approve' }).click()
  await expect(page.locator('.run')).toContainText('completed', { timeout: 120_000 })
})

test('answers a question with a cited uploaded source', async ({ page }) => {
  test.skip(!token, 'E2E_USER_TOKEN is required')
  test.skip(process.env.E2E_SKIP_LLM === '1', 'Local models are not available in this environment')
  await page.goto('/')
  await page.getByRole('button', { name: 'Account' }).click()
  await page.getByLabel('Access token').fill(token)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Authenticated', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /Documents/ }).click()
  await page.getByLabel('File').setInputFiles({ name: 'e2e-policy.txt', mimeType: 'text/plain', buffer: Buffer.from('The finance team approved invoice payment.') })
  await page.getByRole('button', { name: 'Upload and index' }).click()
  await expect(page.getByText('e2e-policy.txt')).toBeVisible({ timeout: 120_000 })
  await page.getByRole('button', { name: /Document Q&A/ }).click()
  await page.getByLabel('Message').fill('What did the finance team approve?')
  await page.getByRole('button', { name: /Send/ }).click()
  await expect(page.locator('.sources')).toContainText('e2e-policy.txt', { timeout: 150_000 })
})

test('imports, repeats and removes only the Orion demo workspace', async ({ page }) => {
  test.skip(!token, 'E2E_USER_TOKEN is required')
  test.skip(process.env.E2E_SKIP_LLM === '1', 'Local embedding model is required')
  await page.goto('/')
  await page.getByRole('button', { name: 'Account' }).click()
  await page.getByLabel('Access token').fill(token)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Authenticated', { exact: true })).toBeVisible()
  await page.locator('nav').getByRole('button', { name: 'Documents', exact: true }).click()
  await page.getByRole('button', { name: 'Load Demo Workspace' }).click()
  await expect(page.getByRole('status').filter({ hasText: /Imported:/ })).toBeVisible({ timeout: 150_000 })
  await page.getByRole('button', { name: 'Load Demo Workspace' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Imported: 0; indexed: 0' })).toBeVisible({ timeout: 150_000 })
  await page.getByRole('button', { name: 'Remove demo' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Demo documents removed: 20' })).toBeVisible({ timeout: 150_000 })
})

test('confirms a selection and submits one bulk deletion', async ({ page, request }) => {
  test.skip(!token, 'E2E_USER_TOKEN is required')
  const headers = { Authorization: 'Bearer ' + token }
  const ids: string[] = []
  const suffix = Date.now()
  try {
    for (const index of [1, 2]) {
      const response = await request.post(apiUrl + '/documents', {
        headers, data: { title: `Bulk ${suffix} ${index}`, content: 'Temporary browser fixture' },
      })
      expect(response.ok()).toBeTruthy()
      ids.push((await response.json()).id)
    }
    await page.goto('/documents')
    await page.getByRole('button', { name: 'Account' }).click()
    await page.getByLabel('Access token').fill(token)
    await page.getByRole('button', { name: 'Sign in' }).click()
    for (const index of [1, 2]) await page.getByLabel(`Select Bulk ${suffix} ${index}`, { exact: true }).check()
    const submit = page.getByRole('button', { name: 'Delete selected' })
    await submit.click()
    await page.getByRole('button', { name: 'Cancel' }).click()
    let calls = 0
    page.on('request', req => { if (req.url().endsWith('/documents/bulk-delete')) calls++ })
    await submit.click()
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).evaluate(button => {
      button.click()
      button.click()
    })
    await expect(page.getByText('Selected documents deleted.')).toBeVisible()
    await expect(page.getByText(`Bulk ${suffix} 1`, { exact: true })).toHaveCount(0)
    expect(calls).toBe(1)
  } finally {
    for (const id of ids) await request.delete(apiUrl + '/documents/' + id, { headers })
  }
})
