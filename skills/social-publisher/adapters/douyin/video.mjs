/**
 * Douyin (抖音创作者中心) video adapter — calibrated against creator.douyin.com.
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
  fillDouyinTitleAndDesc,
  setDouyinCollection,
  setDouyinAiDeclaration,
  setDouyinVisibility,
  readDouyinPageState,
} from "./common.mjs";

async function setDouyinCover(page, coverPath, pathMapping, warnings) {
  if (!coverPath) return { coverChanged: true };
  const suppressFileChooser = () => {};
  page.on("filechooser", suppressFileChooser);
  try {
    const coverImg = page.locator('[class*="coverControl"] img, [class*="cover-control"] img').first();
    await coverImg.waitFor({ state: "visible", timeout: 20000 }).catch(() => {});
    const beforeSrc = await coverImg.getAttribute("src").catch(() => "");

    const coverCtrl = page
      .locator('[class*="coverControl"], [class*="cover-control"], [aria-label*="封面"]')
      .or(page.getByText(/^(选择封面|修改封面|上传封面)$/))
      .first();
    const modal = page.locator('.semi-modal, [role="dialog"]').filter({ hasText: "设置竖封面" }).first();

    for (let attempt = 0; attempt < 3; attempt++) {
      await coverCtrl.scrollIntoViewIfNeeded({ timeout: 5000 }).catch(() => {});
      await coverCtrl.hover({ timeout: 5000 }).catch(() => {});
      await page.waitForTimeout(300);
      await coverCtrl.click({ timeout: 5000, force: true, noWaitAfter: true });
      const opened = await modal.waitFor({ state: "visible", timeout: 5000 }).then(() => true).catch(() => false);
      if (opened) break;
      await page.waitForTimeout(1500);
    }
    await modal.waitFor({ state: "visible", timeout: 5000 });

    const dropZone = modal.locator(".semi-upload").filter({ hasText: "点击上传文件或拖拽文件到这里" }).first();
    if (!(await dropZone.isVisible().catch(() => false))) {
      const uploadTab = modal.getByText("上传封面", { exact: true }).first();
      if (await uploadTab.isVisible().catch(() => false)) {
        await uploadTab.click({ timeout: 5000, force: true }).catch(() => {});
        await page.waitForTimeout(400);
      }
    }

    const dropInput = modal
      .locator(".semi-upload")
      .filter({ hasText: "点击上传文件或拖拽文件到这里" })
      .locator("input.semi-upload-hidden-input")
      .first();
    const modalInput = (await dropInput.count().catch(() => 0)) > 0
      ? dropInput
      : modal.locator('input[type="file"][accept*="image"]').last();
    await uploadFilesToInput(modalInput, coverPath, { pathMapping });

    await page.waitForTimeout(2500);
    const doneBtn = modal.getByRole("button", { name: /^(完成|保存)$/, exact: true }).first();
    if (await doneBtn.isVisible().catch(() => false)) {
      await doneBtn.click({ timeout: 20000, noWaitAfter: true });
    }
    await modal.waitFor({ state: "hidden", timeout: 20000 }).catch(() => {});
    await page.waitForTimeout(1000);

    const afterSrc = await coverImg.getAttribute("src").catch(() => "");
    return { coverChanged: Boolean(afterSrc) && afterSrc !== beforeSrc };
  } catch (err) {
    warnings.push(`cover upload skipped: ${err instanceof Error ? err.message : String(err)}`);
    await dismissModal(page);
    return { coverChanged: false };
  } finally {
    page.off("filechooser", suppressFileChooser);
  }
}

export async function fillForm({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  console.error("[douyin] waiting for /post/video form...");
  await dismissModal(page);

  console.error("[douyin] filling title and description...");
  await fillDouyinTitleAndDesc(page, fitted, { timeoutMs: 120000 });

  console.error("[douyin] setting cover...");
  const coverRes = await setDouyinCover(page, payload.cover_path, payload.path_mapping, fitted.warnings);
  console.error("[douyin] selecting collection...");
  const selectedCollection = await setDouyinCollection(page, payload, fitted.warnings);
  console.error("[douyin] setting AI declaration...");
  await setDouyinAiDeclaration(page, payload.is_ai_generated, fitted.warnings);
  await setDouyinVisibility(page, payload.visibility, fitted.warnings);

  console.error("[douyin] verifying page DOM state...");
  const pageState = await readDouyinPageState(page);
  pageState.collection = selectedCollection;
  pageState.coverSet = !payload.cover_path || Boolean(coverRes?.coverChanged);
  const checks = {
    titleFilled: Boolean(pageState.title),
    descFilled: !fitted.fullDescription || (pageState.descLength || 0) > 0,
    coverSet: pageState.coverSet,
    aiDeclared: payload.is_ai_generated === false || Boolean(pageState.hasAiDecl),
    noBlockingDialog: (pageState.openDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(pageState.publishButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function stage({ page, payload, adapter, capability }) {
  console.error("[douyin] navigating to creator_url...");
  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  console.error("[douyin] uploading video...");
  const fileInput = page.locator('input[type="file"]').first();
  await uploadFilesToInput(fileInput, payload.video_path, { pathMapping: payload.path_mapping });
  console.error("[douyin] video uploaded");

  return fillForm({ page, payload, adapter, capability });
}

export async function commit({ page }) {
  const publishBtn = page.getByRole("button", { name: "发布", exact: true });
  return commitPublishButton(page, publishBtn, { label: "发布" });
}
