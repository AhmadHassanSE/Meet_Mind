// Real API and real local Ollama: summarise a meeting, follow a point to the transcript, mark it confidential,
// and check that an admin who is not in the meeting must give a reason to open it.
// Run against a dedicated test backend/database (see CLAUDE.md), after smoke-ui.cjs.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { signIn } = require('./smoke-session.cjs');
(async () => {
  const base = process.env.MEETMIND_UI_URL || 'http://127.0.0.1:5173';
  const runs = path.resolve(__dirname, '../runs');
  fs.mkdirSync(runs, { recursive: true });
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  try {
    const page = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await signIn(page, base);
    // The organizer adds a meeting.
    const title = `Summary fixture ${Date.now()}`;
    await page.getByRole('link', { name: 'Add meeting' }).click();
    await page.getByLabel('Meeting title').fill(title);
    await page.getByLabel('Transcript', { exact: true }).fill([
      'Sara: The client wants the product launch moved from February to March.',
      'Ali: Then we need three more testers for the beta, because the beta now runs four weeks.',
      'Sara: Agreed. The budget allows two contractors for testing.',
      'Ali: I will send the updated test plan to Sara by Friday.',
    ].join('\n'));
    await page.getByRole('button', { name: 'Process meeting' }).click();
    await page.getByRole('tab', { name: 'Summary', exact: true }).click();
    await page.getByRole('button', { name: 'Summarise meeting' }).click();
    const points = page.locator('.summary-points').first().locator('li');
    await points.first().waitFor({ timeout: 300000 });
    assert(await points.count() >= 1);
    await page.screenshot({ path: path.join(runs, 'summary.png'), fullPage: true });
    const firstPoint = await points.first().locator('span').first().textContent();
    console.log('First key point from the local model:', firstPoint);
    await points.first().getByRole('button').click();
    await page.locator('.transcript article.spotlight').first().waitFor();
    // Persisted after reload, and shown on the meeting card when there is an overview.
    await page.reload();
    await page.getByRole('tab', { name: 'Summary', exact: true }).click();
    await page.locator('.summary-points li').first().waitFor();
    // Mark confidential.
    await page.getByRole('tab', { name: 'People', exact: true }).click();
    await page.getByLabel('Keep this meeting private to the people in it').click();  // ticks once the server confirms
    await page.locator('.meeting-hero .pill').filter({ hasText: 'Confidential' }).waitFor();
    const meetingUrl = page.url();
    // A second admin who is not in the meeting cannot see it until they give a reason.
    const email = `admin2-${Date.now()}@meetmind.test`;
    const other = await (await browser.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    await other.goto(base + '/signup');
    await other.getByLabel('Name').fill('Second Admin');
    await other.getByLabel('Email').fill(email);
    await other.getByLabel('Password').fill('second-admin-password');
    await other.getByRole('button', { name: 'Create account' }).click();
    await other.getByRole('heading', { name: /Good (morning|afternoon|evening)/ }).waitFor();
    await page.getByRole('link', { name: 'Admin' }).click();
    await page.getByRole('tab', { name: 'Users' }).click();
    await page.getByLabel(`Admin: ${email}`).click();
    await page.getByText('Admin access updated.').waitFor();
    await other.reload();
    await other.getByRole('link', { name: 'Admin' }).waitFor();
    assert.equal((await other.request.get(meetingUrl.replace(/\/meetings\//, '/api/meetings/'))).status(), 404);
    await other.getByRole('link', { name: 'Admin' }).click();
    await other.getByRole('tab', { name: 'Meetings' }).click();
    const row = other.locator('.admin-row').filter({ hasText: title });
    await row.getByText('Confidential').waitFor();
    await row.getByLabel(`Reason to open ${title}`).fill('Checking a complaint about this meeting');
    await row.getByRole('button', { name: 'Open with reason' }).click();
    await other.getByText(`You can open “${title}” for the next hour.`).waitFor();
    await row.getByRole('link', { name: 'Open meeting' }).click();
    await other.getByRole('heading', { name: title }).waitFor();
    await other.getByText('Your access to this meeting is recorded in the audit log.').waitFor();
    await other.screenshot({ path: path.join(runs, 'confidential-admin.png'), fullPage: true });
    assert.deepEqual(errors, []);
    console.log('Summary UI passed (real Ollama): grounded summary, transcript link, persistence, confidential flag, admin reason gate.');
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
