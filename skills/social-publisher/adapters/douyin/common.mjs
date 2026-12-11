/**
 * Shared form helpers for Douyin (抖音创作者中心) video and image_text adapters.
 */

import {
  pickBestCollection,
  dismissModal,
  insertContentEditableText,
} from "../shared/helpers.mjs";

const DOUYIN_VISIBILITY_LABELS = {
  private: ["仅自己可见"],
  unlisted: ["互关朋友可见", "好友可见"],
};

export async function fillDouyinTitleAndDesc(page, fitted, { timeoutMs = 120000 } = {}) {
  await page
    .waitForURL((u) => u.href.includes("/post/video") || u.href.includes("/post/image"), {
      timeout: timeoutMs,
      waitUntil: "commit",
    })
    .catch(() => {});
  const titleInput = page.locator('input[placeholder*="填写作品标题"]').first();
  await titleInput.waitFor({ state: "visible", timeout: timeoutMs });
  await titleInput.evaluate(
    (el, val) => {
      el.focus();
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value")?.set;
      if (setter) {
        setter.call(el, val);
      } else {
        el.value = val;
      }
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    },
    fitted.title,
    { timeout: timeoutMs }
  );

  const descByPlaceholder = page.locator('[data-placeholder="添加作品简介"]').first();
  const descBox = (await descByPlaceholder.count().catch(() => 0)) > 0
    ? descByPlaceholder
    : page.locator('[contenteditable="true"]').first();
  await descBox.waitFor({ state: "visible", timeout: 15000 });
  await insertContentEditableText(page, descBox, fitted.fullDescription);

  await page.evaluate(() => {
    const h = [...document.querySelectorAll("*")].find(
      (e) => e.childElementCount === 0 && e.textContent?.trim() === "基础信息"
    );
    h?.click();
  }).catch(() => {});
  await page.waitForTimeout(300);
}

export async function setDouyinCollection(page, payload, warnings) {
  try {
    await page.mouse.move(10, 10).catch(() => {});
    const opened = await page.evaluate(() => {
      const el = [...document.querySelectorAll("*")].find(
        (e) => e.childElementCount === 0 && e.textContent?.trim() === "请选择合集"
      );
      const target = el?.closest(".semi-select") || el;
      if (!target) return false;
      target.scrollIntoView({ block: "center" });
      target.click();
      return true;
    }).catch(() => false);
    if (!opened) return null;
    await page.waitForTimeout(500);
    const optionSelector = '.semi-select-option-list .semi-select-option, [role="listbox"] [role="option"]';
    const rawNames = await Promise.race([
      page.evaluate((sel) =>
        [...document.querySelectorAll(sel)].map((e) => e.innerText.trim()),
        optionSelector
      ).catch(() => []),
      new Promise((r) => setTimeout(() => r([]), 5000)),
    ]);
    const cleanMap = rawNames
      .map((raw, idx) => ({ idx, clean: raw.split(/\n/)[0].trim() }))
      .filter((x) => x.clean && !/^(请选择合集|不选择合集)$/.test(x.clean));
    const best = pickBestCollection(
      cleanMap.map((x) => x.clean),
      payload
    );
    if (best) {
      const target = cleanMap.find((x) => x.clean === best);
      await page.evaluate(({ sel, idx }) => {
        const opts = document.querySelectorAll(sel);
        opts[idx]?.click();
      }, { sel: optionSelector, idx: target.idx }).catch(() => {});
      await page.waitForTimeout(300);
      return best;
    }
    await page.keyboard.press("Escape").catch(() => {});
  } catch (err) {
    warnings.push(`collection skipped: ${err instanceof Error ? err.message : String(err)}`);
    await page.keyboard.press("Escape").catch(() => {});
  }
  return null;
}

export async function setDouyinAiDeclaration(page, isAiGenerated, warnings) {
  if (isAiGenerated === false) return;
  try {
    const aiOption = page.locator("label.semi-radio").filter({ hasText: "内容由AI生成" }).first();
    if (!(await aiOption.isVisible().catch(() => false))) {
      const declBtn = page.getByText("请选择自主声明", { exact: true }).first();
      if (!(await declBtn.isVisible().catch(() => false))) return;
      await declBtn.scrollIntoViewIfNeeded({ timeout: 5000 }).catch(() => {});
      await declBtn.evaluate((el) => el.click());
      await page.waitForTimeout(400);
    }
    await aiOption.evaluate((el) => el.click());
    await page.waitForTimeout(300);
    const confirmBtn = page
      .locator('.semi-modal, [role="dialog"]')
      .getByRole("button", { name: "确定", exact: true })
      .last();
    if (await confirmBtn.isVisible().catch(() => false)) {
      await confirmBtn.click({ timeout: 5000 });
      await page.waitForTimeout(300);
    }
  } catch (err) {
    warnings.push(`AI declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
  }
}

export async function setDouyinVisibility(page, visibility, warnings) {
  if (!visibility || visibility === "public") return;
  const labels = DOUYIN_VISIBILITY_LABELS[visibility] || [];
  for (const label of labels) {
    const opt = page.locator("label.semi-radio, [role='radio']").filter({ hasText: label }).first();
    if (await opt.isVisible().catch(() => false)) {
      await opt.scrollIntoViewIfNeeded().catch(() => {});
      await opt.click({ timeout: 5000 }).catch(() => {});
      return;
    }
  }
  warnings.push(`visibility '${visibility}' control not found on douyin`);
}

export async function readDouyinPageState(page) {
  return Promise.race([
    page
      .evaluate(() => {
        const isVis = (el) =>
          Boolean(el) && getComputedStyle(el).display !== "none" && el.getBoundingClientRect().width > 0;
        const title = document.querySelector('input[placeholder*="填写作品标题"]')?.value?.trim() || "";
        const descEl =
          document.querySelector('[data-placeholder="添加作品简介"]') ||
          document.querySelector('[contenteditable="true"]');
        const desc = descEl?.innerText?.trim() || "";
        const hasAiDecl = [...document.querySelectorAll("*")].some(
          (e) => e.childElementCount === 0 && e.textContent?.includes("内容由AI生成") && isVis(e)
        );
        const openDialogs = [...document.querySelectorAll('.semi-modal-wrap, [role="dialog"]')]
          .filter(isVis)
          .map((d) => d.innerText.trim().slice(0, 80));
        const hasCoverImg = [...document.querySelectorAll('[class*="coverControl"] img, [class*="cover-control"] img')].some(
          (img) => Boolean(img.getAttribute("src"))
        );
        const pubBtn = [...document.querySelectorAll("button")].find((b) => b.innerText.trim() === "发布");
        return {
          title,
          descLength: Array.from(desc).length,
          hasCoverImg,
          hasAiDecl,
          openDialogs,
          publishButtonVisible: isVis(pubBtn),
          publishButtonDisabled: Boolean(pubBtn?.disabled),
        };
      })
      .catch(() => ({})),
    new Promise((r) => setTimeout(() => r({}), 5000)),
  ]);
}

