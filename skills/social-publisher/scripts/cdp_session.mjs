/**
 * Manage Chrome CDP connections (via playwright-core) and multi-tab staging/commit lifecycles.
 */

import path from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

/**
 * Resolve a logical account name to a local CDP HTTP endpoint URL.
 * @param {string} [account]
 * @param {Record<string, number>} [accountsConfig]
 */
export function resolveCdpUrl(account = "default", accountsConfig = { default: 9222 }) {
  const port = accountsConfig[account] ?? accountsConfig.default ?? 9222;
  return `http://127.0.0.1:${port}`;
}

async function defaultProbe(cdpUrl, timeoutMs) {
  const res = await fetch(`${cdpUrl}/json/version`, {
    signal: AbortSignal.timeout(timeoutMs),
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

/**
 * Probe and connect to an already-running Chrome instance via CDP (never downloads/launches a browser).
 * @param {{
 *   cdpUrl: string,
 *   timeoutMs?: number,
 *   probeFn?: (url: string, timeoutMs: number) => Promise<any>,
 *   connectFn?: (url: string) => Promise<any>
 * }} options
 */
export async function connectCdpBrowser({
  cdpUrl,
  timeoutMs = 3000,
  probeFn = defaultProbe,
  connectFn = (url) => chromium.connectOverCDP(url),
}) {
  try {
    await probeFn(cdpUrl, timeoutMs);
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    throw new Error(
      `CDP endpoint unreachable at ${cdpUrl} (${detail}). ` +
        `Start Chrome with --remote-debugging-port=9222 --user-data-dir=... ` +
        `and (if running on a remote VPS) ensure SSH reverse tunnel -R 9222:127.0.0.1:9222 is active.`
    );
  }

  const browser = await connectFn(cdpUrl);
  const contexts = browser.contexts();
  const context = contexts.length > 0 ? contexts[0] : await browser.newContext();
  return { browser, context };
}

async function defaultImportAdapter(_platform, adapter, capability) {
  const entryPath = path.join(adapter.adapterDir, capability.entry);
  return import(pathToFileURL(entryPath).href);
}

/**
 * Create an adapter executor backed by a Playwright BrowserContext.
 * Keeps each platform's tab open across stage -> confirmation -> commit.
 */
export function createCdpAdapterExecutor({
  context,
  screenshotDir,
  importAdapterFn = defaultImportAdapter,
}) {
  const loadedModules = new Map();

  async function getAdapterModule(platform, adapter, capability) {
    const key = `${platform}:${capability.entry}`;
    if (!loadedModules.has(key)) {
      loadedModules.set(key, await importAdapterFn(platform, adapter, capability));
    }
    return loadedModules.get(key);
  }

  return {
    async stage({ platform, payload, adapter, capability }) {
      const mod = await getAdapterModule(platform, adapter, capability);
      const page = await context.newPage();

      try {
        const result = await mod.stage({ page, payload, adapter, capability, screenshotDir });
        if (result?.status === "ready") {
          return { ...result, tabHandle: page };
        }
        const shotPath = result?.skipScreenshot
          ? undefined
          : result?.screenshotPath || path.join(screenshotDir, `${platform}_blocked.png`);
        if (!result?.skipScreenshot && !result?.screenshotPath && typeof page.screenshot === "function") {
          await page.screenshot({ path: shotPath }).catch(() => {});
        }
        return {
          status: "blocked",
          code: result?.code || "STAGE_BLOCKED",
          reason: result?.reason || "Platform staging paused or blocked.",
          summary: result?.summary,
          screenshotPath: shotPath,
          tabHandle: page,
        };
      } catch (err) {
        const shotPath = path.join(screenshotDir, `${platform}_error.png`);
        if (typeof page.screenshot === "function") {
          await page.screenshot({ path: shotPath }).catch(() => {});
        }
        return {
          status: "blocked",
          code: "ADAPTER_ERROR",
          reason: err instanceof Error ? err.message : String(err),
          screenshotPath: shotPath,
          tabHandle: page,
        };
      }
    },

    async commit({ platform, staged, adapter, capability }) {
      const mod = await getAdapterModule(platform, adapter, capability);
      const page = staged.tabHandle;
      if (!page) {
        throw new Error(`Missing open tabHandle for platform '${platform}'.`);
      }
      if (typeof page.bringToFront === "function") {
        await page.bringToFront();
      }
      return mod.commit({ page, staged, adapter, capability });
    },

    async findOpenTab(adapter) {
      if (typeof context.pages !== "function" || !adapter?.creator_url) return null;
      const targetHost = new URL(adapter.creator_url).hostname;
      const pages = context.pages();
      for (let i = pages.length - 1; i >= 0; i--) {
        const p = pages[i];
        try {
          if (new URL(p.url()).hostname === targetHost) {
            return p;
          }
        } catch {
          // Ignore pages with non-HTTP URLs like about:blank
        }
      }
      return null;
    },
  };
}
