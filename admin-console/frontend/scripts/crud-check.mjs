// 在临时数据库上验证前端表单的 新增 -> 编辑 -> 删除 全链路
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
page.on('console', (message) => {
  if (message.type() === 'error') errors.push(message.text())
})
page.on('pageerror', (error) => errors.push(String(error)))

async function login() {
  await page.goto('http://127.0.0.1:5174/login', { waitUntil: 'networkidle' })
  await page.fill('input[autocomplete="username"]', 'admin')
  await page.fill('input[autocomplete="current-password"]', 'admin123')
  await page.click('button.login-submit')
  await page.waitForURL('**/overview', { timeout: 15000 })
}

function formItem(label) {
  return page.locator('.el-dialog .el-form-item').filter({ hasText: label })
}

await login()
await page.goto('http://127.0.0.1:5174/resources/courses', {
  waitUntil: 'networkidle'
})

// 新增
await page.click('.page-heading button')
await page.waitForSelector('.el-dialog__title')
await formItem('课程名称').locator('input').fill('E2E 测试课程')
await formItem('方向').locator('input').fill('自动化测试')
await formItem('岗位').locator('input').fill('测试工程师')
await formItem('排序').locator('input').fill('7')
await page.locator('.el-dialog__footer .el-button--primary').click()
await page.waitForSelector('.el-dialog', { state: 'hidden', timeout: 10000 })
await page.waitForTimeout(500)

const createdRow = page.locator('.el-table__body tbody tr', {
  hasText: 'E2E 测试课程'
})
console.log('created row count:', await createdRow.count())
if ((await createdRow.count()) !== 1) throw new Error('新增后未看到记录')

// 编辑
await createdRow.locator('button', { hasText: '编辑' }).click()
await page.waitForSelector('.el-dialog__title')
const titleInput = formItem('课程名称').locator('input')
await titleInput.fill('E2E 测试课程（已修改）')
await page.locator('.el-dialog__footer .el-button--primary').click()
await page.waitForSelector('.el-dialog', { state: 'hidden', timeout: 10000 })
await page.waitForTimeout(500)
const editedRow = page.locator('.el-table__body tbody tr', {
  hasText: 'E2E 测试课程（已修改）'
})
console.log('edited row count:', await editedRow.count())
if ((await editedRow.count()) !== 1) throw new Error('编辑后未看到修改结果')

// 删除
await editedRow.locator('button', { hasText: '删除' }).click()
await page.waitForSelector('.el-message-box')
await page.getByRole('button', { name: '确认删除' }).click()
await page.waitForTimeout(800)
const remaining = page.locator('.el-table__body tbody tr', {
  hasText: 'E2E 测试课程'
})
console.log('remaining rows after delete:', await remaining.count())
if ((await remaining.count()) !== 0) throw new Error('删除后记录仍存在')

await page.screenshot({ path: `${OUT}/06-crud-result.png`, fullPage: true })
console.log('console errors:', errors.length ? errors : 'none')
await browser.close()
