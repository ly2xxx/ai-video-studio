// Screenshot every SVG of a folder: node shoot.cjs <folder>
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
(async () => {
  const folder = process.argv[2], browser = await chromium.launch(), page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  for (const file of fs.readdirSync(folder).filter((name) => name.endsWith('.svg'))) {
    await page.setContent(`<body style="margin:0">${fs.readFileSync(path.join(folder, file), 'utf8')}</body>`);
    await page.screenshot({ path: path.join(folder, file.replace('.svg', '.png')) });
  }
  await browser.close();
})();
