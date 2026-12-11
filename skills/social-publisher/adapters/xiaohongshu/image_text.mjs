/**
 * Xiaohongshu (小红书创作服务平台) image_text adapter — calibrated against creator.xiaohongshu.com.
 */

import {
  fitPayloadToCapability,
  uploadFilesToInput,
  detectLoginOrCaptcha,
  dismissModal,
  validateImageAssets,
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

export async function stage({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  validateImageAssets(fitted.images, capability);

  await page.goto(`${adapter.creator_url}?from=tab_switch`, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  const imageTab = page.locator('[role="tab"]:has-text("上传图文"), .creator-tab:has-text("上传图文")').first();
  if (await imageTab.isVisible().catch(() => false)) {
    await imageTab.click();
  } else {
    await page.getByText("上传图文", { exact: true }).last().click();
  }
  await page.waitForTimeout(500);

  const fileInput = page.locator('input[type="file"]').first();
  await uploadFilesToInput(fileInput, fitted.images, { pathMapping: payload.path_mapping });

  await dismissModal(page);
  await fillXhsTitleAndDesc(page, fitted, { timeoutMs: 60000 });
  const selectedCollection = await setXhsCollection(page, payload, fitted.warnings);
  await setXhsOriginality(page, payload.is_original, fitted.warnings);
  await setXhsAiDeclaration(page, payload.is_ai_generated, fitted.warnings);
  await setXhsVisibility(page, payload.visibility, fitted.warnings);

  const pageState = await readXhsPageState(page);
  pageState.imageCount = fitted.images.length;
  pageState.collection = selectedCollection;
  const checks = {
    titleFilled: Boolean(pageState.title),
    descFilled: !fitted.fullDescription || (pageState.descLength || 0) > 0,
    originalityDeclared: payload.is_original === false || Boolean(pageState.origChecked),
    aiDeclared: payload.is_ai_generated === false || Boolean(pageState.hasAiDecl),
    noBlockingDialog: (pageState.openDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(pageState.publishButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function commit({ page }) {
  const publishBtn = page.getByRole("button", { name: /^发布(笔记)?$/ }).first();
  return commitPublishButton(page, publishBtn, { label: "发布笔记" });
}
