const { chromium } = require('playwright');
// Usage: on a freshly seeded database (python seed.py --reset, the same day) start the backend and `npm run dev`, then: node e2e/demo_flows.cjs [screenshot-dir]
// Needs Playwright with Chromium (npm i -D playwright && npx playwright install chromium).
const path = require('path');
const fs = require('fs');
const OUT = path.resolve(process.argv[2] ?? 'e2e-screens') + '/';
fs.mkdirSync(OUT, { recursive: true });
(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 400, height: 860 }, deviceScaleFactor: 2 });
  const errors = [];
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  const shot = async (p, name) => { await p.waitForTimeout(350); await p.screenshot({ path: OUT + name + '.png', fullPage: true }); console.log('shot', name); };
  const login = async (p, label) => {
    await p.goto('http://localhost:5173/'); await p.evaluate(() => sessionStorage.clear()); await p.reload();
    await p.getByRole('button', { name: label }).click(); await p.getByRole('button', { name: 'Log in' }).click();
  };
  // ---------------- Flow A
  await page.goto('http://localhost:5173/'); await page.waitForSelector('text=Demo accounts'); await shot(page, '00_login');
  await login(page, 'Customer (Ama)'); await page.waitForSelector('text=Book an appointment'); await shot(page, 'A1_home');
  await page.getByRole('button', { name: 'Book an appointment' }).click(); await page.waitForSelector('text=Colouring'); await shot(page, 'A2_choose_service');
  await page.getByRole('button', { name: /Haircut/ }).click(); await page.waitForSelector('.slot');
  // pick the second day chip (a future open day) and 10:00
  await page.locator('.chips').nth(1).locator('.chip').nth(1).click(); await page.waitForTimeout(400);
  await page.getByRole('button', { name: '10:00', exact: true }).click(); await shot(page, 'A3_choose_barber_slot');
  // second tab, same customer, same stale slot list
  const page2 = await ctx.newPage();
  await page2.goto('http://localhost:5173/'); await page2.evaluate(() => sessionStorage.clear()); await page2.reload();
  await login(page2, 'Customer (Ama)'); await page2.getByRole('button', { name: 'Book an appointment' }).click();
  await page2.getByRole('button', { name: /Haircut/ }).click(); await page2.waitForSelector('.slot');
  await page2.locator('.chips').nth(1).locator('.chip').nth(1).click(); await page2.waitForTimeout(400);
  await page2.getByRole('button', { name: '10:00', exact: true }).click();
  await page.getByRole('button', { name: /^Book 10:00/ }).click(); await page.waitForSelector('text=You are booked'); await shot(page, 'A4_confirmation');
  await page2.getByRole('button', { name: /^Book 10:00/ }).click(); await page2.waitForSelector('[role=alert]');
  console.log('tab2 banner:', await page2.locator('[role=alert]').innerText()); await shot(page2, 'A3b_double_booking_409');
  await page2.close();
  // ---------------- Flow B
  await login(page, 'Barber (Kojo)'); await page.waitForSelector('text=Today\'s queue'); await page.waitForSelector('.list-item'); await shot(page, 'B1_todays_queue');
  await page.locator('.list-item', { hasText: '17:00' }).click(); await page.waitForSelector('text=Start service'); await shot(page, 'B2_appointment_detail');
  await page.getByRole('button', { name: 'Start service' }).click(); await page.waitForSelector('text=Record payment'); await shot(page, 'B2b_in_service');
  await page.getByRole('button', { name: 'Record payment' }).click();
  await page.getByRole('button', { name: 'MoMo' }).click(); await page.getByRole('button', { name: /^Confirm/ }).click(); await page.waitForSelector('[role=alert]');
  console.log('momo banner:', await page.locator('[role=alert]').innerText()); await shot(page, 'B3a_momo_without_reference');
  await page.getByPlaceholder('e.g. MP2612140001').fill('MP2612140001'); await shot(page, 'B3_record_payment');
  await page.getByRole('button', { name: /^Confirm/ }).click(); await page.waitForSelector('text=Payment recorded'); await shot(page, 'B4_receipt');
  // ---------------- Flow C
  await login(page, 'Owner'); await page.waitForSelector('text=Owner dashboard'); await page.waitForSelector('text=GHS 60.00'); await shot(page, 'C1_owner_dashboard');
  await page.getByRole('button', { name: 'Close the day' }).click();
  await page.getByLabel('Cash counted (GHS)').fill('25'); await page.getByLabel('MoMo received (GHS)').fill('60');
  await page.getByRole('button', { name: 'Close the day' }).click(); await page.waitForSelector('[role=alert]');
  console.log('close banner:', await page.locator('[role=alert]').innerText()); await shot(page, 'C2a_note_required');
  await page.getByLabel(/^Note/).fill('GHS 20 cash short; float used for change, checking tomorrow'); await shot(page, 'C2_close_day');
  await page.getByRole('button', { name: 'Close the day' }).click(); await page.waitForSelector('text=Variance report'); await shot(page, 'C3_variance_report');
  await page.getByRole('button', { name: 'Back to dashboard' }).click(); await page.waitForSelector('text=Today has been closed'); await shot(page, 'C1b_dashboard_closed');
  console.log('console errors:', errors.length ? errors : 'none');
  await browser.close();
})().catch(e => { console.error('FAILED', e); process.exit(1); });
