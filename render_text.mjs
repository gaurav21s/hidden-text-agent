// Print document.body.innerText of a page rendered in headless Chromium.
// usage: node render_text.mjs <url>
import { createRequire } from 'module';

// playwright-core comes from this repo's package.json (npm install). Chromium: set CHROMIUM_PATH,
// or let Playwright use its own download (npx playwright-core install chromium-headless-shell).
const require = createRequire(import.meta.url);
const { chromium } = require('playwright-core');

const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
const page = await browser.newPage();
await page.goto(process.argv[2], { waitUntil: 'load', timeout: 60000 });
process.stdout.write(await page.evaluate(() => document.body.innerText));
await browser.close();
