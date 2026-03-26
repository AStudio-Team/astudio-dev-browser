---
name: dev-browser
description: Browser automation with sandboxed scripts. Use when users ask to navigate websites, fill forms, take screenshots, extract web data, test web apps, or automate browser workflows.
---

# dev-browser

A CLI for controlling browsers with sandboxed JavaScript scripts. Scripts run in QuickJS WASM (not Node.js) with a Playwright browser underneath.

## How to Use

### Step 1: Discover the page

Always use `snapshotForAI()` before interacting with unknown pages. Never hardcode CSS selectors.

```bash
dev-browser --headless <<'EOF'
const page = await browser.getPage("main");
await page.goto("URL_HERE");
const snap = await page.snapshotForAI();
console.log(snap.full);
EOF
```

### Step 2: Interact using role-based selectors

Based on what snapshotForAI returns, use `getByRole()`:

```bash
dev-browser --headless <<'EOF'
const page = await browser.getPage("main");
await page.getByRole('textbox', { name: 'Email' }).fill('value');
await page.getByRole('button', { name: 'Submit' }).click();
await page.getByRole('checkbox', { name: 'Terms' }).check();
await page.getByRole('radio', { name: 'Option A' }).click();
EOF
```

### Step 3: Extract data

```bash
dev-browser --headless <<'EOF'
const page = await browser.getPage("main");
const data = await page.evaluate(() => {
  return Array.from(document.querySelectorAll('h2')).map(h => h.textContent);
});
console.log(JSON.stringify(data));
EOF
```

## Key Patterns

- **Named pages persist:** `browser.getPage("name")` keeps state between script runs
- **Parallel tabs:** `Promise.all(urls.map((u,i) => browser.getPage("t"+i)))` then `Promise.all` the gotos
- **Screenshots:** `const buf = await page.screenshot(); await saveScreenshot(buf, "name.png");`
- **Visible browser:** Omit `--headless`. Run `dev-browser stop` first if switching from headless.
- **Longer timeouts:** `dev-browser --headless --timeout 60` for multi-step flows

## Gotchas

- Time inputs need 24h format ("19:00" not "7:00 PM")
- Check select options before using selectOption: `page.$$eval('select option', o => o.map(x => x.value))`
- Run `dev-browser stop` when done to kill daemon
- Cloudflare-protected sites need `--connect` with real Chrome
