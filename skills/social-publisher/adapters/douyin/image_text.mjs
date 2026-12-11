/**
 * Douyin (抖音创作者中心) image_text adapter — calibrated against creator.douyin.com.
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
  fillDouyinTitleAndDesc,
  setDouyinCollection,
  setDouyinAiDeclaration,
  setDouyinVisibility,
  readDouyinPageState,
} from "./common.mjs";

export async function stage({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  validateImageAssets(fitted.images, capability);

  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  await page.getByText("发布图文", { exact: true }).first().click();
  await page.waitForTimeout(500);

  const fileInput = page.locator('input[type="file"]').first();
  await uploadFilesToInput(fileInput, fitted.images, { pathMapping: payload.path_mapping });

  await dismissModal(page);
  await fillDouyinTitleAndDesc(page, fitted, { timeoutMs: 60000 });
  const selectedCollection = await setDouyinCollection(page, payload, fitted.warnings);
  await setDouyinAiDeclaration(page, payload.is_ai_generated, fitted.warnings);
  await setDouyinVisibility(page, payload.visibility, fitted.warnings);

  const pageState = await readDouyinPageState(page);
  pageState.imageCount = fitted.images.length;
  pageState.collection = selectedCollection;
  const checks = {
    titleFilled: Boolean(pageState.title),
    descFilled: !fitted.fullDescription || (pageState.descLength || 0) > 0,
    aiDeclared: payload.is_ai_generated === false || Boolean(pageState.hasAiDecl),
    noBlockingDialog: (pageState.openDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(pageState.publishButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function commit({ page }) {
  const publishBtn = page.getByRole("button", { name: "发布", exact: true });
  return commitPublishButton(page, publishBtn, { label: "发布" });
}
