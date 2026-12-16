// 用本机 Chrome 做真实浏览器冒烟验证：登录 -> 概览 -> 列表 -> 新增弹窗
import { chromium } from 'playwright-core'
import { mkdirSync } from 'node:fs'

const OUT = 'D:/code/ai-assistant-admin/.tmp'
mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch({
  executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless: true
})

const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const errors = []
const notFound = []
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(`console: ${message.text()}`)
})
page.on('pageerror', (error) => errors.push(`pageerror: ${String(error)}`))
page.on('response', (response) => {
  if (response.status() === 404) notFound.push(response.url())
})

async function shot(name) {
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  console.log(`screenshot: ${name}`)
}

await page.goto('http://127.0.0.1:5174/login', { waitUntil: 'networkidle' })
console.log('login title:', await page.title())
await shot('01-login')

await page.fill('input[autocomplete="username"]', 'admin')
await page.fill('input[autocomplete="current-password"]', 'admin123')
const overviewResponse = page.waitForResponse(
  (response) =>
    response.url().includes('/admin-api/overview') && response.status() === 200,
  { timeout: 15000 }
)
await page.click('button.login-submit')
await page.waitForURL('**/overview', { timeout: 15000 })
await overviewResponse
await page.waitForFunction(
  () => document.querySelectorAll('.el-sub-menu').length >= 2,
  { timeout: 10000 }
)
await page.waitForTimeout(800)
console.log('overview heading:', await page.locator('.page-heading h2').innerText())
console.log('menu groups:', await page.locator('.admin-menu .el-sub-menu').count())
console.log(
  'stat values:',
  await page.locator('.stat-card .stat-value').allInnerTexts()
)
await shot('02-overview')

await page.goto('http://127.0.0.1:5174/resources/practice_sessions', {
  waitUntil: 'networkidle'
})
await page.waitForFunction(
  () => document.querySelectorAll('.el-table__body tbody tr').length > 0,
  { timeout: 10000 }
)
console.log('practice heading:', await page.locator('.page-heading h2').innerText())
console.log('practice rows:', await page.locator('.el-table__body tbody tr').count())
await shot('03-practice-sessions')

await page.goto('http://127.0.0.1:5174/resources/courses', {
  waitUntil: 'networkidle'
})
await page.waitForTimeout(300)
await page.click('.page-heading button')
await page.waitForTimeout(500)
console.log('dialog title:', await page.locator('.el-dialog__title').innerText())
console.log('dialog fields:', await page.locator('.el-dialog .el-form-item').count())
await shot('04-create-dialog')
await page.click('.el-dialog__footer button')
await page.waitForTimeout(300)

await page.goto('http://127.0.0.1:5174/resources/leads', {
  waitUntil: 'networkidle'
})
await page.waitForTimeout(300)
await shot('05-leads')

console.log('404 responses:', notFound.length ? notFound : 'none')
console.log('console errors:', errors.length ? errors : 'none')
await browser.close()
