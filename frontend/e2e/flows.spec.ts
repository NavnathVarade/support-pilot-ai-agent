import { expect, test, type Browser, type Page } from '@playwright/test'

const PASSWORD = 'DemoPass123!'

async function signIn(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

async function as(browser: Browser, email: string) {
  const context = await browser.newContext()
  const page = await context.newPage()
  await signIn(page, email)
  return { page, context }
}

test('anonymous visitors are sent to sign in', async ({ page }) => {
  await page.goto('/admin/approvals')
  await expect(page).toHaveURL(/\/login/)
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
})

test('each role lands on its own area and cannot open another', async ({ browser }) => {
  const customer = await as(browser, 'priya@acme.example.com')
  await expect(customer.page).toHaveURL(/\/app$/)
  await customer.page.goto('/admin')
  await expect(customer.page).toHaveURL(/\/app$/)
  await customer.context.close()

  const agent = await as(browser, 'agent@acme.example.com')
  await expect(agent.page).toHaveURL(/\/staff\/tickets/)
  await expect(agent.page.getByRole('link', { name: 'Approvals' })).toHaveCount(0)
  await agent.context.close()

  const admin = await as(browser, 'admin@acme.example.com')
  await expect(admin.page).toHaveURL(/\/admin$/)
  await expect(admin.page.getByText('Open tickets')).toBeVisible()
  await admin.context.close()
})

test('wrong password shows an error and registration validates strength', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill('priya@acme.example.com')
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('alert')).toContainText('Incorrect email or password')
  await page.goto('/register')
  await page.getByLabel('Password').fill('weak')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('At least 10 characters')).toBeVisible()
})

test('customer asks a policy question and sees a verifiable citation', async ({ browser }) => {
  const { page, context } = await as(browser, 'priya@acme.example.com')
  await page.getByRole('link', { name: 'Assistant' }).click()
  await page.getByRole('button', { name: 'New conversation' }).first().click()
  await page.getByLabel('Message').fill('How long does standard shipping take?')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText(/3 to 5 business days/).first()).toBeVisible({ timeout: 20_000 })
  const source = page.getByRole('button', { name: /Shipping policy/ })
  await source.click()
  await expect(page.getByText(/Standard shipping takes 3 to 5 business days/).last()).toBeVisible()
  await context.close()
})

test('refund needs admin approval and the customer sees the outcome', async ({ browser }) => {
  const customer = await as(browser, 'priya@acme.example.com')
  const page = customer.page
  await page.getByRole('link', { name: 'Assistant' }).click()
  await page.getByRole('button', { name: 'New conversation' }).first().click()
  await page.getByLabel('Message').fill('I want a refund for ORD-1004')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText(/refund window has passed/)).toBeVisible({ timeout: 20_000 })

  await page.getByLabel('Message').fill('I want a refund for ORD-1001')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText(/submitted your refund request/)).toBeVisible({ timeout: 20_000 })

  const admin = await as(browser, 'admin@acme.example.com')
  await admin.page.getByRole('link', { name: 'Approvals' }).click()
  await expect(admin.page.getByText('ORD-1001 · 89.00 USD')).toBeVisible()
  await admin.page.getByRole('button', { name: 'Reject…' }).click()
  await admin.page.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(admin.page.getByRole('alert')).toContainText('reason')
  await admin.page.getByLabel('Reason shown to the customer').fill('Packaging was opened')
  await admin.page.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(admin.page.getByText('No pending approvals')).toBeVisible()

  // The customer page polls for the result.
  await expect(page.getByText(/was not approved. Reason: Packaging was opened/)).toBeVisible({ timeout: 15_000 })
  await admin.context.close(); await customer.context.close()
})

test('approving executes the action once', async ({ browser }) => {
  const customer = await as(browser, 'sam@acme.example.com')
  const page = customer.page
  await page.getByRole('link', { name: 'Assistant' }).click()
  await page.getByRole('button', { name: 'New conversation' }).first().click()
  await page.getByLabel('Message').fill('Please refund order ORD-1005')
  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByText(/submitted your refund request/)).toBeVisible({ timeout: 20_000 })
  const admin = await as(browser, 'admin@acme.example.com')
  await admin.page.getByRole('link', { name: 'Approvals' }).click()
  await admin.page.getByRole('button', { name: 'Approve', exact: true }).click()
  await admin.page.getByRole('dialog').getByRole('button', { name: 'Approve' }).click()
  await expect(admin.page.getByText('No pending approvals')).toBeVisible()
  await expect(page.getByText(/refund of 129.00 USD for ORD-1005 was recorded/)).toBeVisible({ timeout: 15_000 })
  await customer.page.getByRole('link', { name: 'Orders' }).click()
  await expect(page.getByRole('row', { name: /ORD-1005/ })).toContainText('Refunded')
  await admin.context.close(); await customer.context.close()
})

test('handoff reaches an agent who can reply', async ({ browser }) => {
  const customer = await as(browser, 'priya@acme.example.com')
  await customer.page.getByRole('link', { name: 'Assistant' }).click()
  await customer.page.getByRole('button', { name: 'New conversation' }).first().click()
  await customer.page.getByLabel('Message').fill('I want to talk to a human please')
  await customer.page.getByRole('button', { name: 'Send' }).click()
  await expect(customer.page.getByText(/asked our support team to join/)).toBeVisible({ timeout: 20_000 })
  const agent = await as(browser, 'agent@acme.example.com')
  await agent.page.getByRole('link', { name: 'Conversations' }).click()
  await agent.page.getByRole('row', { name: /Priya Sharma/ }).first().click()
  await agent.page.getByLabel('Message').fill('Hi Priya, Arjun here. How can I help?')
  await agent.page.getByRole('button', { name: 'Send' }).click()
  await expect(customer.page.getByText('Hi Priya, Arjun here. How can I help?')).toBeVisible({ timeout: 15_000 })
  await agent.context.close(); await customer.context.close()
})

test('admin uploads a document and it becomes ready, then the assistant cites it', async ({ browser }) => {
  const admin = await as(browser, 'admin@acme.example.com')
  await admin.page.getByRole('link', { name: 'Knowledge base' }).click()
  await admin.page.getByLabel('Upload document').setInputFiles({ name: 'loyalty.md', mimeType: 'text/markdown', buffer: Buffer.from('# Loyalty\nLoyalty members earn double points every Tuesday.') })
  await expect(admin.page.getByRole('row', { name: /loyalty/ })).toContainText('Ready', { timeout: 20_000 })
  await admin.page.getByLabel('Upload document').setInputFiles({ name: 'bad.exe', mimeType: 'application/octet-stream', buffer: Buffer.from('MZ') })
  await expect(admin.page.getByRole('alert')).toContainText('Only PDF, DOCX, TXT and Markdown')
  const customer = await as(browser, 'priya@acme.example.com')
  await customer.page.getByRole('link', { name: 'Assistant' }).click()
  await customer.page.getByRole('button', { name: 'New conversation' }).first().click()
  await customer.page.getByLabel('Message').fill('When do loyalty members earn double points?')
  await customer.page.getByRole('button', { name: 'Send' }).click()
  await expect(customer.page.getByRole('button', { name: /loyalty/i })).toBeVisible({ timeout: 20_000 })
  await admin.context.close(); await customer.context.close()
})

test('layout works on a phone', async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 800 } })
  const page = await context.newPage()
  await signIn(page, 'priya@acme.example.com')
  await expect(page.getByText('Hello, Priya')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('button', { name: 'Open menu' }).click()
  await expect(page.getByRole('link', { name: 'Orders' })).toBeVisible()
  await context.close()
})
