/**
 * Shared deterministic helpers for Platform Adapters (constraint fitting, path mapping, uploads, auth checks).
 */

import fs from "node:fs";
import path from "node:path";

const MIME_MAP = {
  ".mp4": "video/mp4",
  ".mov": "video/quicktime",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
};

function sliceByCodePoints(text, maxLen) {
  const chars = Array.from(text || "");
  if (!maxLen || chars.length <= maxLen) return { value: text || "", truncated: false };
  return { value: chars.slice(0, maxLen).join(""), truncated: true };
}

/**
 * Fit payload fields to the platform capability limits and collect truncation warnings.
 */
export function fitPayloadToCapability(payload, capability = {}) {
  const warnings = [];

  const titleRes = sliceByCodePoints(payload.title || "", capability.max_title_length);
  if (titleRes.truncated) {
    warnings.push(`title truncated from ${Array.from(payload.title).length} to ${capability.max_title_length} chars`);
  }

  const rawTags = Array.isArray(payload.tags) ? payload.tags : [];
  const maxTags = capability.max_tags ?? rawTags.length;
  const tags = rawTags
    .slice(0, maxTags)
    .map((t) => (t.startsWith("#") ? t : `#${t}`));
  if (rawTags.length > maxTags) {
    warnings.push(`tags trimmed from ${rawTags.length} to ${maxTags}`);
  }

  const tagLine = tags.join(" ");
  const baseDesc = (payload.description || "").trim();
  const missingTags = tags.filter((tag) => !baseDesc.includes(tag));
  const missingTagLine = missingTags.join(" ");

  let fullDescription = baseDesc;
  const maxDescLen = capability.max_description_length;
  if (missingTagLine) {
    if (maxDescLen && Array.from(missingTagLine).length < maxDescLen) {
      const separatorLen = baseDesc ? 1 : 0;
      const allowedBaseLen = maxDescLen - Array.from(missingTagLine).length - separatorLen;
      const slicedBase = sliceByCodePoints(baseDesc, Math.max(0, allowedBaseLen));
      if (slicedBase.truncated) {
        warnings.push(`description truncated to ${maxDescLen} chars (preserving tags)`);
      }
      fullDescription = [slicedBase.value.trimEnd(), missingTagLine].filter(Boolean).join("\n");
    } else {
      fullDescription = [baseDesc, missingTagLine].filter(Boolean).join("\n");
    }
  }

  const descRes = sliceByCodePoints(fullDescription, maxDescLen);
  if (descRes.truncated && !warnings.some((w) => w.includes("description truncated"))) {
    warnings.push(`description truncated to ${maxDescLen} chars`);
  }

  let images = payload.images;
  if (Array.isArray(images) && capability.max_images && images.length > capability.max_images) {
    warnings.push(`images trimmed from ${images.length} to ${capability.max_images}`);
    images = images.slice(0, capability.max_images);
  }

  return {
    title: titleRes.value,
    description: baseDesc,
    tags,
    fullDescription: descRes.value,
    images,
    warnings,
  };
}

/**
 * Map a VPS file path to a local Windows/macOS path when pathMapping is configured.
 */
export function mapMediaPath(filePath, pathMapping = {}) {
  if (!filePath || !pathMapping) return filePath;
  for (const [prefix, targetPrefix] of Object.entries(pathMapping)) {
    const normPrefix = prefix.replace(/\/+$/, "");
    if (filePath === normPrefix || filePath.startsWith(`${normPrefix}/`)) {
      const rel = filePath.slice(normPrefix.length).replace(/^\/+/, "");
      const sep = targetPrefix.includes("\\") ? "\\" : "/";
      const cleanTarget = targetPrefix.replace(/[\\/]+$/, "");
      const mappedRel = rel.split("/").join(sep);
      return mappedRel ? `${cleanTarget}${sep}${mappedRel}` : cleanTarget;
    }
  }
  return filePath;
}

/**
 * Upload one or more local files to a Playwright file input locator.
 * Uses mapped local path directly if pathMapping matches; otherwise streams buffer with extended timeout.
 */
export async function uploadFilesToInput(target, filePaths, { timeoutMs = 120000, pathMapping } = {}) {
  const list = Array.isArray(filePaths) ? filePaths : [filePaths];
  const mappedAll = list.map((p) => mapMediaPath(p, pathMapping));
  const usedMapping = mappedAll.some((p, idx) => p !== list[idx]);
  const applyFiles = async (arg) => {
    if (typeof target.setFiles === "function") {
      await target.setFiles(arg, { timeout: timeoutMs });
    } else {
      await target.setInputFiles(arg, { timeout: timeoutMs });
    }
  };

  if (usedMapping) {
    await applyFiles(mappedAll.length === 1 ? mappedAll[0] : mappedAll);
    return;
  }

  const payloads = list.map((p) => {
    const ext = path.extname(p).toLowerCase();
    return {
      name: path.basename(p),
      mimeType: MIME_MAP[ext] || "application/octet-stream",
      buffer: fs.readFileSync(p),
    };
  });
  await applyFiles(payloads.length === 1 ? payloads[0] : payloads);
}

/**
 * Detect expired login session or captcha gate on the current page.
 */
export async function detectLoginOrCaptcha(page, adapter) {
  const url = page.url();
  if (adapter.login_url_pattern && url.includes(adapter.login_url_pattern)) {
    return { status: "blocked", code: "LOGIN_REQUIRED", reason: `${adapter.display_name}需要登录（当前位于登录页）` };
  }
  if (adapter.login_indicator_text) {
    const visible = await page.getByText(adapter.login_indicator_text).first().isVisible().catch(() => false);
    if (visible) {
      return { status: "blocked", code: "LOGIN_REQUIRED", reason: `${adapter.display_name}需要扫码登录` };
    }
  }
  for (const captchaText of ["请完成验证", "拖动滑块", "安全验证", "完成拼图", "滑动验证"]) {
    const hit = await page.getByText(captchaText).first().isVisible().catch(() => false);
    if (hit) {
      return { status: "blocked", code: "CAPTCHA_REQUIRED", reason: `${adapter.display_name}触发人机验证，请手动处理` };
    }
  }
  return null;
}

export async function captureStageScreenshot(page, screenshotDir, platform) {
  const dir = screenshotDir || path.resolve("screenshots");
  fs.mkdirSync(dir, { recursive: true });
  const shotPath = path.join(dir, `${platform}_ready.png`);
  try {
    const ctx = typeof page.context === "function" ? page.context() : null;
    if (ctx && typeof ctx.newCDPSession === "function") {
      const cdp = await ctx.newCDPSession(page);
      try {
        const res = await Promise.race([
          cdp.send("Page.captureScreenshot", { format: "png" }),
          new Promise((_, rej) => setTimeout(() => rej(new Error("CDP screenshot timeout")), 20000)),
        ]);
        fs.writeFileSync(shotPath, Buffer.from(res.data, "base64"));
        return shotPath;
      } finally {
        await cdp.detach().catch(() => {});
      }
    }
  } catch {
    // Fallback to Playwright screenshot below
  }
  await page.screenshot({ path: shotPath, fullPage: false, timeout: 20000, animations: "disabled" });
  return shotPath;
}

/**
 * Pick the best matching collection/playlist name from available platform options.
 * Returns explicit payload.collection if matched, otherwise scores options against title/tags/description.
 * @param {string[]} availableNames
 * @param {{ collection?: string, title?: string, tags?: string[], description?: string }} payload
 */
export function pickBestCollection(availableNames, payload = {}) {
  const candidates = (availableNames || []).map((n) => n.trim()).filter(Boolean);
  if (candidates.length === 0) return null;

  if (payload.collection) {
    const target = payload.collection.trim().toLowerCase();
    const exact = candidates.find((c) => c.toLowerCase() === target);
    if (exact) return exact;
    const partial = candidates.find((c) => c.toLowerCase().includes(target) || target.includes(c.toLowerCase()));
    if (partial) return partial;
  }

  const corpus = [payload.title || "", ...(payload.tags || []), payload.description || ""]
    .join(" ")
    .toLowerCase()
    .replace(/#/g, "");

  let best = null;
  let bestScore = 0;
  for (const name of candidates) {
    const splitTokens = name
      .toLowerCase()
      .split(/[\s\-_/|·,，。:：]+/)
      .filter((t) => t.length >= 2);
    const asciiTokens = name.toLowerCase().match(/[a-z0-9]{2,}/g) || [];
    const tokens = [...new Set([...splitTokens, ...asciiTokens])];
    let score = 0;
    if (corpus.includes(name.toLowerCase())) score += 10;
    for (const tok of tokens) {
      if (corpus.includes(tok)) score += 2;
    }
    if (score > bestScore) {
      bestScore = score;
      best = name;
    }
  }
  return bestScore > 0 ? best : null;
}

/**
 * Dismiss any open modal/dialog across WeUI, Ant Design, Semi Design, and XHS UIs.
 * Plain Escape does not close Shadow DOM or keyboard-locked modals, so explicitly click Cancel/Close.
 * @param {import("playwright-core").Page} page
 */
export async function dismissModal(page) {
  await Promise.race([
    (async () => {
      await page.keyboard.press("Escape").catch(() => {});
      const dialogSelectors = [
        ".weui-desktop-dialog__wrp",
        ".declare-original-dialog",
        ".semi-modal-wrap",
        ".d-modal",
        '[role="dialog"]',
      ].join(", ");

      for (let i = 0; i < 3; i++) {
        const cancelBtn = page
          .locator(dialogSelectors)
          .getByRole("button", { name: "取消", exact: true })
          .last();
        if (await cancelBtn.isVisible().catch(() => false)) {
          await cancelBtn.click({ force: true, timeout: 1500 }).catch(() => {});
          await page.waitForTimeout(250);
          continue;
        }
        const closeIcon = page
          .locator(
            '.weui-desktop-dialog__close-btn, .semi-modal-close, .d-modal-close, [role="dialog"] [aria-label="Close"]'
          )
          .last();
        if (await closeIcon.isVisible().catch(() => false)) {
          await closeIcon.click({ force: true, timeout: 1500 }).catch(() => {});
          await page.waitForTimeout(250);
          continue;
        }
        break;
      }
    })(),
    new Promise((resolve) => setTimeout(resolve, 6000)),
  ]);
}

/**
 * Validate image file extensions and sizes against platform capability constraints.
 * Skips size check when the file does not exist locally (e.g. remote path_mapping scenarios).
 * @param {string[]} images
 * @param {{ unsupported_image_formats?: string[], max_image_size_mb?: number }} [capability]
 */
export function validateImageAssets(images = [], capability = {}) {
  const unsupported = new Set(
    (capability.unsupported_image_formats || []).map((ext) => ext.toLowerCase().replace(/^\./, ""))
  );
  const maxBytes = capability.max_image_size_mb ? capability.max_image_size_mb * 1024 * 1024 : null;

  for (const imgPath of images) {
    const ext = path.extname(imgPath).toLowerCase().replace(/^\./, "");
    if (ext && unsupported.has(ext)) {
      throw new Error(`Unsupported image format '.${ext}' for file: ${path.basename(imgPath)}`);
    }
    if (maxBytes && fs.existsSync(imgPath)) {
      const stat = fs.statSync(imgPath);
      if (stat.size > maxBytes) {
        const sizeMb = (stat.size / (1024 * 1024)).toFixed(1);
        throw new Error(
          `Image '${path.basename(imgPath)}' (${sizeMb}MB) exceeds platform limit (${capability.max_image_size_mb}MB)`
        );
      }
    }
  }
}

/**
 * Fill a contenteditable editor reliably using execCommand('insertText') with fill() fallback,
 * then press Escape to dismiss any hashtag autocomplete popover.
 * @param {import("playwright-core").Page} page
 * @param {import("playwright-core").Locator} locator
 * @param {string} text
 */
export async function insertContentEditableText(page, locator, text) {
  await locator.scrollIntoViewIfNeeded().catch(() => {});
  await locator.click({ timeout: 10000 });
  const inserted = await locator
    .evaluate((el, value) => {
      el.focus();
      if (typeof document.execCommand === "function") {
        document.execCommand("selectAll", false, null);
        return document.execCommand("insertText", false, value);
      }
      return false;
    }, text)
    .catch(() => false);
  if (!inserted) {
    await locator.fill(text);
  }
  await page.keyboard.press("Escape").catch(() => {});
}

/**
 * Wait for a publish/submit button to become enabled (e.g. after video/image upload completes),
 * click it, and wait briefly for navigation or button state transition.
 * @param {import("playwright-core").Page} page
 * @param {import("playwright-core").Locator} buttonLocator
 * @param {{ timeoutMs?: number, label?: string }} [options]
 */
export async function commitPublishButton(page, buttonLocator, { timeoutMs = 300000, label = "发布" } = {}) {
  await buttonLocator.waitFor({ state: "visible", timeout: Math.min(timeoutMs, 30000) });
  await buttonLocator.scrollIntoViewIfNeeded().catch(() => {});

  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const disabled = await buttonLocator
      .evaluate((el) => Boolean(el.disabled) || el.getAttribute("aria-disabled") === "true" || el.classList.contains("disabled"))
      .catch(() => true);
    if (!disabled) break;
    await page.waitForTimeout(1000);
  }

  const stillDisabled = await buttonLocator
    .evaluate((el) => Boolean(el.disabled) || el.getAttribute("aria-disabled") === "true" || el.classList.contains("disabled"))
    .catch(() => false);
  if (stillDisabled) {
    throw new Error(`Publish button '${label}' remained disabled after ${Math.round(timeoutMs / 1000)}s (upload may still be in progress).`);
  }

  const beforeUrl = page.url();
  await buttonLocator.click({ timeout: 15000 });
  await Promise.race([
    page.waitForURL((url) => url.href !== beforeUrl, { timeout: 8000 }).catch(() => {}),
    buttonLocator.waitFor({ state: "hidden", timeout: 8000 }).catch(() => {}),
    page.waitForTimeout(3000),
  ]);
  return { status: "published", url: page.url() };
}

/**
 * Verify that all required form items are completed in the live DOM before proceeding.
 * Returns { status: "ready", summary } if all checks pass, or { status: "blocked", code: "STAGE_INCOMPLETE", ... } otherwise.
 * @param {string} platform
 * @param {Record<string, boolean>} checks
 * @param {Record<string, any>} pageState
 * @param {string[]} [warnings]
 */
export function buildVerifiedStageResult(platform, checks, pageState, warnings = []) {
  const incomplete = Object.entries(checks)
    .filter(([, ok]) => !ok)
    .map(([name]) => name);

  if (incomplete.length > 0) {
    return {
      status: "blocked",
      code: "STAGE_INCOMPLETE",
      reason: `${platform} 以下事项未完成: ${incomplete.join(", ")}`,
      skipScreenshot: true,
      summary: {
        ...pageState,
        incomplete,
        warnings,
      },
    };
  }

  return {
    status: "ready",
    summary: {
      ...pageState,
      warnings,
    },
  };
}
