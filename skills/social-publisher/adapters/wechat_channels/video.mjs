/**
 * WeChat Channels (微信视频号) video adapter — calibrated against channels.weixin.qq.com.
 * Note: Form lives inside <wujie-app> Shadow DOM, which Playwright locators pierce automatically.
 */

import {
  fitPayloadToCapability,
  uploadFilesToInput,
  detectLoginOrCaptcha,
  pickBestCollection,
  dismissModal,
  insertContentEditableText,
  commitPublishButton,
  buildVerifiedStageResult,
} from "../shared/helpers.mjs";

const withTimeout = (promise, ms, fallback) =>
  Promise.race([promise, new Promise((resolve) => setTimeout(() => resolve(fallback), ms))]);

async function clickVisibleWechatDialogButton(page, exactText) {
  return withTimeout(
    page
      .evaluate((targetText) => {
        const root = document.querySelector("wujie-app")?.shadowRoot || document;
        const isVis = (el) => {
          if (!el) return false;
          const r = el.getBoundingClientRect();
          const s = getComputedStyle(el);
          return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
        };
        const visibleDialogs = [...root.querySelectorAll(".weui-desktop-dialog")].filter(isVis);
        for (const dlg of visibleDialogs.reverse()) {
          const btn = [...dlg.querySelectorAll("button")].find(
            (b) => b.innerText.trim() === targetText && isVis(b) && !b.disabled
          );
          if (btn) {
            btn.scrollIntoView({ block: "center" });
            btn.click();
            return true;
          }
        }
        return false;
      }, exactText)
      .catch(() => false),
    15000,
    false
  );
}

async function hasVisibleWechatDialog(page) {
  return withTimeout(
    page
      .evaluate(() => {
        const root = document.querySelector("wujie-app")?.shadowRoot || document;
        return [...root.querySelectorAll(".weui-desktop-dialog")].some((d) => {
          const r = d.getBoundingClientRect();
          const s = getComputedStyle(d);
          return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
        });
      })
      .catch(() => true),
    15000,
    true
  );
}

async function setWechatCover(page, coverPath, pathMapping, warnings) {
  if (!coverPath) return;
  try {
    console.error("[wechat_channels] opening cover modal...");
    const coverWrap = page.locator(".vertical-cover-wrap").first();
    await coverWrap.scrollIntoViewIfNeeded({ timeout: 10000 }).catch(() => {});
    await coverWrap.hover({ timeout: 10000 }).catch(() => {});
    await page.waitForTimeout(200);
    await coverWrap.click({ timeout: 10000, force: true, noWaitAfter: true });
    await page.waitForTimeout(800);
    console.error("[wechat_channels] uploading cover image...");
    const imgInput = page.locator('input[type="file"][accept*="image"]').first();
    await uploadFilesToInput(imgInput, coverPath, { pathMapping });
    console.error("[wechat_channels] cover image uploaded, checking crop/confirm...");
    await page.waitForTimeout(3000);
    for (let attempt = 0; attempt < 6; attempt++) {
      const state = await withTimeout(
        page
          .evaluate(() => {
            const root = document.querySelector("wujie-app")?.shadowRoot || document;
            const isVis = (el) => {
              if (!el) return false;
              const r = el.getBoundingClientRect();
              const s = getComputedStyle(el);
              return r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden";
            };
            const visibleDialogs = [...root.querySelectorAll(".weui-desktop-dialog")].filter(isVis);
            if (visibleDialogs.length === 0) return { closed: true, clicked: null };
            let clicked = null;
            for (const targetText of ["确定", "确认"]) {
              for (const dlg of [...visibleDialogs].reverse()) {
                const btn = [...dlg.querySelectorAll("button")].find(
                  (b) => b.innerText.trim() === targetText && isVis(b) && !b.disabled
                );
                if (btn) {
                  btn.scrollIntoView({ block: "center" });
                  btn.click();
                  clicked = targetText;
                  break;
                }
              }
              if (clicked) break;
            }
            return { closed: false, clicked };
          })
          .catch(() => ({ closed: false, clicked: null })),
        45000,
        { closed: false, clicked: null }
      );
      console.error(`[wechat_channels] cover attempt ${attempt + 1}: ${JSON.stringify(state)}`);
      if (state.closed) {
        console.error("[wechat_channels] cover modal closed");
        break;
      }
      await page.waitForTimeout(state.clicked ? 1500 : 1000);
    }
  } catch (err) {
    warnings.push(`cover upload skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
  }
}

async function setWechatCollection(page, payload, warnings) {
  try {
    const opened = await withTimeout(
      page
        .evaluate(() => {
          const root = document.querySelector("wujie-app")?.shadowRoot || document;
          const el = root.querySelector(".post-album-display");
          if (!el) return false;
          el.scrollIntoView({ block: "center" });
          el.click();
          return true;
        })
        .catch(() => false),
      30000,
      false
    );
    if (!opened) return null;
    await page.waitForTimeout(500);
    const rawNames = await withTimeout(
      page
        .evaluate(() => {
          const root = document.querySelector("wujie-app")?.shadowRoot || document;
          return [...root.querySelectorAll(".post-album-wrap .option-item")].map((item) => {
            const nameEl = item.querySelector(".name") || item;
            return nameEl.innerText?.trim() || "";
          });
        })
        .catch(() => []),
      30000,
      []
    );
    const cleanMap = rawNames
      .map((raw, idx) => ({ idx, clean: raw.trim() }))
      .filter((x) => x.clean && !/创建新合集|全部|带货商品/.test(x.clean));
    const best = pickBestCollection(
      cleanMap.map((x) => x.clean),
      payload
    );
    if (best) {
      const target = cleanMap.find((x) => x.clean === best);
      await withTimeout(
        page
          .evaluate((idx) => {
            const root = document.querySelector("wujie-app")?.shadowRoot || document;
            const items = root.querySelectorAll(".post-album-wrap .option-item");
            items[idx]?.click();
          }, target.idx)
          .catch(() => {}),
        5000,
        null
      );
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

async function setWechatOriginality(page, isOriginal, warnings) {
  if (isOriginal === false) return;
  try {
    await withTimeout(
      page
        .evaluate(() => {
          const root = document.querySelector("wujie-app")?.shadowRoot || document;
          const isVis = (el) =>
            el && getComputedStyle(el).display !== "none" && el.getBoundingClientRect().width > 0;
          const dialogVis = [...root.querySelectorAll(".declare-original-dialog, .weui-desktop-dialog")].some(
            (d) => isVis(d) && d.innerText.includes("声明原创")
          );
          if (!dialogVis) {
            const labels = [...root.querySelectorAll("label.ant-checkbox-wrapper")];
            const trigger = labels.find((l) => l.innerText.includes("声明后"));
            if (trigger) {
              trigger.scrollIntoView({ block: "center" });
              const input = trigger.querySelector("input.ant-checkbox-input");
              const checked = Boolean(input?.checked) || trigger.classList.contains("ant-checkbox-wrapper-checked");
              if (!checked) {
                input?.click();
              }
            }
          }
        })
        .catch(() => {}),
      30000,
      null
    );
    await page.waitForTimeout(500);
    for (let attempt = 0; attempt < 3; attempt++) {
      const dialogStillOpen = await withTimeout(
        page
          .evaluate(() => {
            const root = document.querySelector("wujie-app")?.shadowRoot || document;
            const isVis = (el) =>
              el && getComputedStyle(el).display !== "none" && el.getBoundingClientRect().width > 0;
            const dialogs = [...root.querySelectorAll(".declare-original-dialog, .weui-desktop-dialog")].filter(
              (d) => isVis(d) && d.innerText.includes("声明原创")
            );
            if (dialogs.length === 0) return false;
            const dialog = dialogs[dialogs.length - 1];
            const input = dialog.querySelector("input.ant-checkbox-input, .ant-checkbox input");
            const wrapper = dialog.querySelector(".ant-checkbox");
            const checked = Boolean(input?.checked) || wrapper?.classList.contains("ant-checkbox-checked");
            if (!checked) {
              (input || wrapper)?.click();
            }
            const btn = [...dialog.querySelectorAll("button")].find(
              (b) => b.innerText.trim() === "声明原创" && isVis(b) && !b.disabled
            );
            btn?.click();
            return true;
          })
          .catch(() => false),
        30000,
        false
      );
      if (!dialogStillOpen) break;
      await page.waitForTimeout(600);
    }
  } catch (err) {
    warnings.push(`originality declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
  }
}

async function setWechatAiDeclaration(page, isAiGenerated, warnings) {
  if (isAiGenerated === false) return;
  try {
    const opened = await withTimeout(
      page
        .evaluate(() => {
          const root = document.querySelector("wujie-app")?.shadowRoot || document;
          const el = root.querySelector(".mark-tag-select .select-display");
          if (!el) return false;
          el.scrollIntoView({ block: "center" });
          el.click();
          return true;
        })
        .catch(() => false),
      30000,
      false
    );
    if (opened) {
      await page.waitForTimeout(400);
      await withTimeout(
        page
          .evaluate(() => {
            const roots = [document.querySelector("wujie-app")?.shadowRoot, document].filter(Boolean);
            for (const root of roots) {
              const opts = [...root.querySelectorAll(".mark-tag-option, .option-item, li")];
              const opt = opts.find((o) => o.innerText?.trim() === "含AI生成内容");
              if (opt) {
                opt.click();
                return true;
              }
            }
            return false;
          })
          .catch(() => false),
        30000,
        false
      );
      await page.waitForTimeout(300);
    }
  } catch (err) {
    warnings.push(`AI declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
    await page.keyboard.press("Escape").catch(() => {});
  }
}

async function readWechatPageState(page) {
  return withTimeout(
    page
      .evaluate(() => {
        const root = document.querySelector("wujie-app")?.shadowRoot || document;
        const isVis = (el) =>
          Boolean(el) && getComputedStyle(el).display !== "none" && el.getBoundingClientRect().width > 0;
        const title = root.querySelector('input[placeholder*="短标题"]')?.value?.trim() || "";
        const desc = root.querySelector('[data-placeholder="添加描述"]')?.innerText?.trim() || "";
        const hasCoverImg = Boolean(root.querySelector(".vertical-cover-wrap img")?.getAttribute("src"));
        const album = root.querySelector(".post-album-display")?.innerText?.trim() || "";
        const markTag = root.querySelector(".mark-tag-select .select-display")?.innerText?.trim() || "";
        const origLabel = [...root.querySelectorAll("label.ant-checkbox-wrapper")].find((l) =>
          l.innerText.includes("声明后")
        );
        const origChecked =
          Boolean(origLabel?.querySelector("input")?.checked) ||
          Boolean(origLabel?.classList.contains("ant-checkbox-wrapper-checked"));
        const openDialogs = [...root.querySelectorAll(".weui-desktop-dialog")]
          .filter(isVis)
          .map((d) => d.innerText.trim().slice(0, 80));
        const pubBtn = [...root.querySelectorAll("button")].find((b) => b.innerText.trim() === "发表");
        return {
          title,
          descLength: Array.from(desc).length,
          hasCoverImg,
          collection: album && album !== "选择合集" ? album : null,
          markTag,
          origChecked,
          openDialogs,
          publishButtonVisible: isVis(pubBtn),
          publishButtonDisabled: Boolean(pubBtn?.disabled),
        };
      })
      .catch(() => ({})),
    45000,
    {}
  );
}

export async function fillForm({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  await dismissModal(page);

  console.error("[wechat_channels] filling title and description...");
  const shortTitleInput = page.getByPlaceholder("填写短标题有机会获得更多流量");
  await shortTitleInput.waitFor({ state: "visible", timeout: 120000 });
  await shortTitleInput.scrollIntoViewIfNeeded().catch(() => {});
  await shortTitleInput.fill(fitted.title);

  const descByPlaceholder = page.locator('[data-placeholder="添加描述"]').first();
  const descBox = (await descByPlaceholder.count().catch(() => 0)) > 0
    ? descByPlaceholder
    : page.locator('[contenteditable="true"]').first();
  await insertContentEditableText(page, descBox, fitted.fullDescription);

  if (payload.visibility && payload.visibility !== "public") {
    const labelText = payload.visibility === "private" ? "仅自己可见" : "部分可见";
    const visOpt = page.getByText(labelText, { exact: true }).first();
    if (await visOpt.isVisible().catch(() => false)) {
      await visOpt.click().catch(() => {});
    } else {
      fitted.warnings.push(`visibility '${payload.visibility}' control not found on wechat_channels`);
    }
  }

  await setWechatCover(page, payload.cover_path, payload.path_mapping, fitted.warnings);
  console.error("[wechat_channels] selecting collection...");
  await setWechatCollection(page, payload, fitted.warnings);
  console.error("[wechat_channels] setting originality...");
  await setWechatOriginality(page, payload.is_original, fitted.warnings);
  console.error("[wechat_channels] setting AI declaration...");
  await setWechatAiDeclaration(page, payload.is_ai_generated, fitted.warnings);

  console.error("[wechat_channels] verifying page DOM state...");
  await page.waitForTimeout(500);
  const pageState = await readWechatPageState(page);
  const checks = {
    titleFilled: Boolean(pageState.title),
    descFilled: !fitted.fullDescription || (pageState.descLength || 0) > 0,
    coverSet: !payload.cover_path || Boolean(pageState.hasCoverImg),
    aiDeclared: payload.is_ai_generated === false || pageState.markTag === "含AI生成内容",
    originalityDeclared: payload.is_original === false || Boolean(pageState.origChecked),
    noBlockingDialog: (pageState.openDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(pageState.publishButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function stage({ page, payload, adapter, capability }) {
  console.error("[wechat_channels] navigating to creator_url...");
  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  console.error("[wechat_channels] uploading video...");
  const fileInput = page.locator('input[type="file"]').first();
  await uploadFilesToInput(fileInput, payload.video_path, { pathMapping: payload.path_mapping });
  console.error("[wechat_channels] video uploaded");

  return fillForm({ page, payload, adapter, capability });
}

export async function commit({ page }) {
  const publishBtn = page.getByRole("button", { name: "发表", exact: true });
  return commitPublishButton(page, publishBtn, { label: "发表" });
}
