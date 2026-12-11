/**
 * Reference Platform Adapter template. Copy into adapters/<platform>/<type>.mjs and calibrate selectors.
 */

import {
  fitPayloadToCapability,
  uploadFilesToInput,
  detectLoginOrCaptcha,
  captureStageScreenshot,
} from "../shared/helpers.mjs";

export async function stage({ page, payload, adapter, capability, screenshotDir }) {
  const fitted = fitPayloadToCapability(payload, capability);
  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return gate;

  await uploadFilesToInput(page.locator('input[type="file"]').first(), payload.video_path, {
    pathMapping: payload.path_mapping,
  });

  // Calibrate title/description semantic locators for your target platform:
  // await page.getByPlaceholder("...").fill(fitted.title);

  const screenshotPath = await captureStageScreenshot(page, screenshotDir, adapter.platform);
  return {
    status: "ready",
    screenshotPath,
    summary: { title: fitted.title, warnings: fitted.warnings },
  };
}

export async function commit({ page }) {
  await page.getByRole("button", { name: "发布" }).click();
  return { status: "published" };
}
