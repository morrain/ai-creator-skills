/**
 * Xiaohongshu (小红书创作服务平台) video adapter — calibrated against creator.xiaohongshu.com.
 */

import {
  fitPayloadToCapability,
  uploadFilesToInput,
  detectLoginOrCaptcha,
  dismissModal,
  commitPublishButton,
  buildVerifiedStageResult,
} from "../shared/helpers.mjs";
import {
  fillXhsTitleAndDesc,
  setXhsCollection,
  setXhsOriginality,
  setXhsAiDeclaration,
  setXhsVisibility,
  readXhsPageState,
} from "./common.mjs";

async function setXhsCover(page, coverPath, pathMapping, warnings) {
  if (!coverPath) return { coverChanged: true };
  try {
    const preview = page.locator(".default--ai-cover-layout").first();
    await preview.scrollIntoViewIfNeeded({ timeout: 5000 }).catch(() => {});
    const beforeBg = await preview.evaluate((el) => el.style.backgroundImage || "").catch(() => "");
    await preview.hover({ timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(300);
    const editEntry = page.locator(".cover-edit-entry, .cover-edit-stack").first();
    await editEntry.click({ timeout: 5000, force: true });
    await page.waitForTimeout(800);

    const modal = page.locator(".cover-modal, .d-modal").filter({ hasText: "设置封面" }).first();
    await modal.waitFor({ state: "visible", timeout: 8000 });
    const uploadBtn = modal.getByText("上传", { exact: true }).first();
    const [fileChooser] = await Promise.all([
      page.waitForEvent("filechooser", { timeout: 5000 }).catch(() => null),
      uploadBtn.click({ timeout: 5000, force: true }),
    ]);
    if (fileChooser) {
      await uploadFilesToInput(fileChooser, coverPath, { pathMapping });
    } else {
      const imgInput = page.locator('input[type="file"][accept*="image"]').first();
      await imgInput.waitFor({ state: "attached", timeout: 5000 });
      await uploadFilesToInput(imgInput, coverPath, { pathMapping });
    }
    await page.waitForTimeout(2000);
    const doneBtn = modal.getByRole("button", { name: /^(完成|确定|保存)$/ }).first();
    if (await doneBtn.isVisible().catch(() => false)) {
      await doneBtn.click({ timeout: 5000 });
    }
    await modal.waitFor({ state: "hidden", timeout: 10000 }).catch(() => {});
    await page.waitForTimeout(800);
    const afterBg = await preview.evaluate((el) => el.style.backgroundImage || "").catch(() => "");
    return { coverChanged: Boolean(afterBg) && afterBg !== beforeBg };
  } catch (err) {
    warnings.push(`cover upload skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
    return { coverChanged: false };
  }
}

export async function fillForm({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  await dismissModal(page);

  console.error("[xiaohongshu] filling title and description...");
  await fillXhsTitleAndDesc(page, fitted, { timeoutMs: 120000 });

  console.error("[xiaohongshu] setting cover...");
  const coverRes = await setXhsCover(page, payload.cover_path, payload.path_mapping, fitted.warnings);
  console.error("[xiaohongshu] selecting collection...");
  const selectedCollection = await setXhsCollection(page, payload, fitted.warnings);
  console.error("[xiaohongshu] setting originality...");
  await setXhsOriginality(page, payload.is_original, fitted.warnings);
  console.error("[xiaohongshu] setting AI declaration...");
  await setXhsAiDeclaration(page, payload.is_ai_generated, fitted.warnings);
  await setXhsVisibility(page, payload.visibility, fitted.warnings);

  console.error("[xiaohongshu] verifying page DOM state...");
  const pageState = await readXhsPageState(page);
  pageState.collection = selectedCollection;
  pageState.coverSet = !payload.cover_path || Boolean(coverRes?.coverChanged);
  const checks = {
    titleFilled: Boolean(pageState.title),
    descFilled: !fitted.fullDescription || (pageState.descLength || 0) > 0,
    coverSet: pageState.coverSet,
    originalityDeclared: payload.is_original === false || Boolean(pageState.origChecked),
    aiDeclared: payload.is_ai_generated === false || Boolean(pageState.hasAiDecl),
    noBlockingDialog: (pageState.openDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(pageState.publishButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function stage({ page, payload, adapter, capability }) {
  console.error("[xiaohongshu] navigating to creator_url...");
  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  const videoTab = page.locator('[role="tab"]:has-text("上传视频"), .creator-tab:has-text("上传视频")').first();
  if (await videoTab.isVisible().catch(() => false)) {
    await videoTab.click().catch(() => {});
    await page.waitForTimeout(300);
  }

  console.error("[xiaohongshu] uploading video...");
  const fileInput = page.locator('input[type="file"]').first();
  await uploadFilesToInput(fileInput, payload.video_path, { pathMapping: payload.path_mapping });
  console.error("[xiaohongshu] video uploaded");

  return fillForm({ page, payload, adapter, capability });
}

export async function commit({ page }) {
  const publishBtn = page.getByRole("button", { name: /^发布(笔记)?$/ }).first();
  return commitPublishButton(page, publishBtn, { label: "发布笔记" });
}
