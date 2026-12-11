/**
 * Shared form helpers for Xiaohongshu (小红书创作服务平台) video and image_text adapters.
 */

import {
  pickBestCollection,
  dismissModal,
  insertContentEditableText,
} from "../shared/helpers.mjs";

const XHS_VISIBILITY_LABELS = {
  private: ["仅自己可见"],
  unlisted: ["仅互关好友可见", "部分可见"],
};

export async function fillXhsTitleAndDesc(page, fitted, { timeoutMs = 120000 } = {}) {
  const knowBtn = page.getByRole("button", { name: "我知道了" });
  if (await knowBtn.isVisible().catch(() => false)) {
    await knowBtn.click().catch(() => {});
  }

  const titleInput = page.getByPlaceholder("填写标题会有更多赞哦");
  await titleInput.waitFor({ state: "visible", timeout: timeoutMs });
  await titleInput.scrollIntoViewIfNeeded().catch(() => {});
  await titleInput.fill(fitted.title);

  const descBox = page.locator('[contenteditable="true"], [role="textbox"][aria-multiline="true"]').first();
  await descBox.waitFor({ state: "visible", timeout: 15000 });
  await insertContentEditableText(page, descBox, fitted.fullDescription);
}

export async function setXhsCollection(page, payload, warnings) {
  try {
    const opened = await page.evaluate(() => {
      const btn = document.querySelector(".collection-plugin-button");
      if (!btn) return false;
      btn.scrollIntoView({ block: "center" });
      btn.click();
      return true;
    }).catch(() => false);
    if (!opened) return null;
    await page.waitForTimeout(600);
    const optionSelector = '.d-select-dropdown .d-option, .d-select-dropdown [role="option"], [class*="collection"] [class*="item"]';
    const rawNames = await page.evaluate((sel) =>
      [...document.querySelectorAll(sel)]
        .map((e) => e.innerText?.trim())
        .filter((s) => s && s.length < 30 && !/创建合集/.test(s)),
      optionSelector
    ).catch(() => []);
    const candidates = [...new Set(rawNames)];
    const best = pickBestCollection(candidates, payload);
    if (best) {
      await page.evaluate(({ sel, targetName }) => {
        const el = [...document.querySelectorAll(sel)]
          .find((e) => e.innerText?.trim() === targetName);
        (el?.closest(".d-option, [role='option'], li") || el)?.click();
      }, { sel: optionSelector, targetName: best }).catch(() => {});
      await page.waitForTimeout(400);
      return best;
    }
    await page.keyboard.press("Escape").catch(() => {});
  } catch (err) {
    warnings.push(`collection skipped: ${err instanceof Error ? err.message : String(err)}`);
    await page.keyboard.press("Escape").catch(() => {});
  }
  return null;
}

export async function setXhsOriginality(page, isOriginal, warnings) {
  if (isOriginal === false) return;
  try {
    const origBtn = page.getByRole("button", { name: "声明原创", exact: true }).last();
    if (!(await origBtn.isVisible().catch(() => false))) {
      const toggle = page
        .locator('.original-wrapper .d-switch-simulator, .original-wrapper .d-switch, .original-wrapper [role="switch"]')
        .first();
      if (!(await toggle.isVisible().catch(() => false))) return;
      await toggle.scrollIntoViewIfNeeded({ timeout: 5000 }).catch(() => {});
      const isUnchecked = await toggle.evaluate((el) => {
        const ariaChecked = el.getAttribute("aria-checked");
        if (ariaChecked === "true") return false;
        if (ariaChecked === "false") return true;
        if (el.classList.contains("checked") || el.querySelector(".checked")) return false;
        if (el.classList.contains("unchecked") || el.querySelector(".unchecked")) return true;
        return true;
      }).catch(() => false);
      if (isUnchecked) {
        await toggle.click({ timeout: 5000, noWaitAfter: true });
        await page.waitForTimeout(400);
      }
    }
    if (await origBtn.isVisible().catch(() => false)) {
      const agreeBox = page.locator(".d-modal input[type=checkbox], .d-modal .d-checkbox-simulator, .d-modal .d-checkbox").first();
      await agreeBox.click({ timeout: 5000, force: true, noWaitAfter: true });
      await page.waitForTimeout(300);
      await origBtn.click({ timeout: 5000, noWaitAfter: true });
      await page.waitForTimeout(400);
    }
  } catch (err) {
    warnings.push(`originality declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
  }
}

export async function setXhsAiDeclaration(page, isAiGenerated, warnings) {
  if (isAiGenerated === false) return;
  try {
    const sel = page.locator('[aria-label="内容类型声明"] .d-select, .declaration-control .d-select').first();
    if (!(await sel.isVisible().catch(() => false))) return;
    await sel.scrollIntoViewIfNeeded().catch(() => {});
    await sel.click({ timeout: 5000 });
    await page.waitForTimeout(400);
    const opt = page
      .locator(".d-dropdown-content, .d-popover, .d-select-dropdown")
      .getByText("笔记含AI合成内容", { exact: true })
      .first();
    if (await opt.isVisible().catch(() => false)) {
      await opt.click({ timeout: 5000 });
      await page.waitForTimeout(400);
    } else {
      await page.keyboard.press("Escape").catch(() => {});
    }
  } catch (err) {
    warnings.push(`AI declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
    await page.keyboard.press("Escape").catch(() => {});
  }
}

export async function setXhsVisibility(page, visibility, warnings) {
  if (!visibility || visibility === "public") return;
  const labels = XHS_VISIBILITY_LABELS[visibility] || [];
  for (const label of labels) {
    const opt = page.locator(".d-radio, [role='radio'], label").filter({ hasText: label }).first();
    if (await opt.isVisible().catch(() => false)) {
      await opt.scrollIntoViewIfNeeded().catch(() => {});
      await opt.click({ timeout: 5000 }).catch(() => {});
      return;
    }
  }
  warnings.push(`visibility '${visibility}' control not found on xiaohongshu`);
}

export async function readXhsPageState(page) {
  return Promise.race([
    page
      .evaluate(() => {
        const isVis = (el) =>
          Boolean(el) && getComputedStyle(el).display !== "none" && el.getBoundingClientRect().width > 0;
        const title = document.querySelector('input[placeholder*="填写标题会有更多赞哦"]')?.value?.trim() || "";
        const descEl = document.querySelector('[contenteditable="true"], [role="textbox"][aria-multiline="true"]');
        const desc = descEl?.innerText?.trim() || "";
        const origSwitch = document.querySelector(
          '.original-wrapper .d-switch-simulator, .original-wrapper .d-switch, .original-wrapper [role="switch"]'
        );
        const origChecked = origSwitch
          ? origSwitch.getAttribute("aria-checked") === "true" ||
            origSwitch.classList.contains("checked") ||
            Boolean(origSwitch.querySelector(".checked"))
          : false;
        const declText =
          document.querySelector('[aria-label="内容类型声明"], .declaration-control')?.innerText?.trim() || "";
        const openDialogs = [...document.querySelectorAll('.d-modal, [role="dialog"]')]
          .filter(isVis)
          .map((d) => d.innerText.trim().slice(0, 80));
        const coverBg = document.querySelector(".default--ai-cover-layout")?.style?.backgroundImage || "";
        const pubBtn = [...document.querySelectorAll("button, [role='button'], .publish-video")].find((b) =>
          /^发布(笔记)?$/.test((b.innerText || "").trim())
        );
        return {
          title,
          descLength: Array.from(desc).length,
          coverBg,
          origChecked,
          hasAiDecl: declText.includes("AI"),
          declText,
          openDialogs,
          publishButtonVisible: isVis(pubBtn),
          publishButtonDisabled: Boolean(pubBtn?.disabled),
        };
      })
      .catch(() => ({})),
    new Promise((r) => setTimeout(() => r({}), 5000)),
  ]);
}

