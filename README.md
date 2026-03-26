# astudio-dev-browser

ASTUDIO's setup, hardening, and Claude Code skill for [dev-browser](https://github.com/SawyerHood/dev-browser) - a sandboxed browser automation CLI.

## What is dev-browser?

A CLI tool that lets AI agents (Claude Code) control a web browser by writing small JavaScript scripts. It runs scripts in a secure QuickJS WASM sandbox with a Playwright browser underneath.

**Why we use it instead of Playwright MCP:**
- Better security (WASM sandbox isolates scripts from the host system)
- Named pages persist between script runs (keep login sessions alive)
- Parallel tabs via Promise.all
- Screenshots and file output jailed to ~/.dev-browser/tmp/

## Quick Setup

```bash
git clone git@github.com:AStudio-Team/astudio-dev-browser.git
cd astudio-dev-browser
bash setup.sh
```

That installs dev-browser, Playwright browsers, hardens permissions, and adds the Claude Code skill.

## Usage

Tell Claude Code: **"use dev-browser"** and it will handle the rest.

### Manual usage

```bash
# Headless (no window, for automation)
dev-browser --headless <<'EOF'
const page = await browser.getPage("main");
await page.goto("https://example.com");
console.log(await page.title());
EOF

# Visible browser (watch it work)
dev-browser <<'EOF'
const page = await browser.getPage("main");
await page.goto("https://example.com");
EOF

# Stop daemon when done
dev-browser stop
```

## Key Concepts

### Named Pages Persist

Pages created with `browser.getPage("name")` survive between script runs. This means you can log into a site in one script and reuse the session in the next.

### snapshotForAI - Discover Before You Click

Never hardcode CSS selectors. Use `snapshotForAI()` to see what's on the page, then interact:

```js
const page = await browser.getPage("main");
await page.goto("https://some-site.com");
const snap = await page.snapshotForAI();
console.log(snap.full);
// Now you know the exact element names to use
```

### getByRole - The Right Way to Interact

After discovering elements, use Playwright's role-based selectors:

```js
await page.getByRole('textbox', { name: 'Email' }).fill('test@example.com');
await page.getByRole('button', { name: 'Submit' }).click();
await page.getByRole('checkbox', { name: 'Accept terms' }).check();
```

### Parallel Tabs

```js
const urls = ["https://site1.com", "https://site2.com", "https://site3.com"];
const pages = await Promise.all(urls.map((u, i) => browser.getPage("tab-" + i)));
await Promise.all(pages.map((p, i) => p.goto(urls[i])));
// All 3 load simultaneously
```

### Screenshots

```js
const buf = await page.screenshot();
const path = await saveScreenshot(buf, "screenshot.png");
// Saved to ~/.dev-browser/tmp/screenshot.png
```

## Security

### What we hardened

The setup script applies these automatically:

| Setting | Value | Why |
|---------|-------|-----|
| ~/.dev-browser/ permissions | 700 (owner only) | Prevents other users from accessing daemon socket |
| daemon.sock permissions | 600 (owner only) | Prevents unauthorized script execution |

### What's safe

- Scripts run in a QuickJS WASM sandbox (not Node.js) - cannot access your filesystem, network, or processes
- File I/O is jailed to ~/.dev-browser/tmp/ - path traversal, symlinks, null bytes all blocked
- Files written with 0600 permissions (owner-only)
- 40 security tests passed, 0 failed

### What to be aware of

- `page.evaluate()` runs JavaScript in the browser context - it can see cookies, localStorage of any page it navigates to
- Browser profiles persist at ~/.dev-browser/browsers/ - clear periodically if you visit sensitive sites
- Run `dev-browser stop` when you're done to kill the daemon and browser

## Common Gotchas

1. **"Element not visible" timeout** - The element exists but is hidden/collapsed. Scroll to it first or expand the parent.
2. **Time inputs need 24h format** - Use "19:00" not "7:00 PM" for `<input type="time">`.
3. **selectOption fails** - Check actual option values first: `await page.$$eval('select option', opts => opts.map(o => o.value))`
4. **Browser stays headless after --headless** - The daemon reuses browser instances. Run `dev-browser stop` to reset.
5. **Chrome --connect doesn't work** - Chrome must be launched fresh with `--remote-debugging-port=9222`. Quit Chrome fully first.
6. **Cloudflare blocks automation** - Some sites detect Playwright. Use `--connect` with your real Chrome for those.
7. **Default timeout is 30s** - Use `--timeout 60` for multi-step workflows.

## File Structure

```
astudio-dev-browser/
  README.md              # This file
  setup.sh               # One-command setup script
  skills/
    dev-browser/
      SKILL.md            # Claude Code skill definition
```

## Upstream

This is a setup/skill wrapper around [SawyerHood/dev-browser](https://github.com/SawyerHood/dev-browser) (MIT License, 4,600+ stars). We don't modify the upstream code.
