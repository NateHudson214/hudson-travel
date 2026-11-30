import { test as base, expect } from '@playwright/test'

export const test = base.extend({
  controlledNetwork: [async ({ context, baseURL }, use, testInfo) => {
    const unexpected = [], errors = []
    const origin = new URL(baseURL).origin
    await context.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue()
      unexpected.push(route.request().url())
      return route.abort('blockedbyclient')
    })
    await context.routeWebSocket('**/*', route => {
      const url = new URL(route.url())
      if (url.hostname === '127.0.0.1' && url.port === new URL(baseURL).port) return route.connectToServer()
      unexpected.push(route.url())
      return route.close()
    })
    context.on('page', page => {
      page.on('pageerror', error => errors.push(error.message))
      page.on('console', message => {
        if (message.type() === 'warning' && message.text().includes('[Vue warn]')) errors.push(message.text())
      })
    })
    await use()
    await testInfo.attach('controlled-network-evidence', { contentType: 'application/json',
      body: JSON.stringify({ synthetic: true, unexpected_external_requests: unexpected, application_errors: errors }) })
    expect(unexpected).toEqual([])
    expect(errors).toEqual([])
    const response = await context.request.get(`${baseURL}/api/browser-test/status`)
    expect(response.ok()).toBeTruthy()
    expect((await response.json()).external_connection_attempts).toBe(0)
    await Promise.all(context.pages().map(page => page.close()))
    await expect.poll(async () => {
      const status = await (await context.request.get(`${baseURL}/api/market-demo/status`)).json()
      return [status.subscribers, status.owner_running]
    }).toEqual([0, false])
  }, { auto: true }],
})
export { expect }
export const resultPanel = page => page.getByRole('region', { name: 'Historical backtest result', exact: true })
export function card(page, name) {
  return page.getByRole('region', { name: 'Market feed status' }).locator('div').filter({ has: page.locator('span', { hasText: new RegExp(`^${name}$`) }) }).locator('strong')
}
export async function status(page) {
  const response = await page.request.get('/api/market-demo/status')
  expect(response.ok()).toBeTruthy()
  return response.json()
}
export async function enterMarket(page) {
  await page.goto('/#market')
  await expect(page.getByText('CONTROLLED COURSEWORK DEMO — SYNTHETIC PRICES. NOT LIVE YAHOO DATA.', { exact: true })).toBeVisible()
  await expect(card(page, 'Connection')).toHaveText('connected')
  await expect(page.getByRole('heading', { name: 'Crossover strategy and simulated account' })).toBeVisible()
}
export async function openLedger(page) {
  await page.getByLabel('Saved run ID', { exact: true }).fill('controlled-ledger')
  await page.getByRole('button', { name: 'Open saved run', exact: true }).click()
  await expect(resultPanel(page).getByRole('heading', { name: 'Saved run controlled-ledger' })).toBeVisible()
}
export const account = (page, label) => resultPanel(page).getByLabel('Simulated account summary').locator('div').filter({ has: page.locator('span', { hasText: new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`) }) }).locator('strong')
export async function renderedChart(chart, colors = []) {
  await expect(chart).toBeVisible()
  await expect.poll(() => chart.evaluate((element, wanted) => {
    const found = Object.fromEntries(wanted.map(color => [color, 0]))
    let drawn = 0
    for (const canvas of element.querySelectorAll('canvas')) {
      const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data
      for (let i = 0; i < pixels.length; i += 4) {
        if (pixels[i + 3] && (pixels[i] < 220 || pixels[i + 1] < 220 || pixels[i + 2] < 220)) drawn++
        const rgb = `${pixels[i]},${pixels[i + 1]},${pixels[i + 2]}`
        if (rgb in found) found[rgb]++
      }
    }
    return { drawn: drawn > 500, colors: Object.values(found).every(count => count > 5) }
  }, colors)).toEqual({ drawn: true, colors: true })
}
