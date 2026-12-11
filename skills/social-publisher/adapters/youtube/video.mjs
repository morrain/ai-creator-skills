/**
 * YouTube Studio video adapter — calibrated against studio.youtube.com/?d=ud.
 */

import {
  fitPayloadToCapability,
  uploadFilesToInput,
  detectLoginOrCaptcha,
  pickBestCollection,
  commitPublishButton,
  buildVerifiedStageResult,
} from "../shared/helpers.mjs";

const VISIBILITY_RADIO_MAP = {
  private: "PRIVATE",
  unlisted: "UNLISTED",
  public: "PUBLIC",
};

async function setYoutubeThumbnail(page, coverPath, pathMapping, warnings) {
  if (!coverPath) return;
  try {
    const thumbInput = page.locator('ytcp-thumbnail-uploader input#file-loader[accept*="image"]').first();
    if ((await thumbInput.count()) > 0) {
      await uploadFilesToInput(thumbInput, coverPath, { pathMapping });
      await page.waitForTimeout(600);
    }
  } catch (err) {
    warnings.push(`thumbnail upload skipped: ${err instanceof Error ? err.message : String(err)}`);
  }
}

async function setYoutubePlaylist(page, payload, warnings) {
  try {
    const trigger = page.locator("ytcp-video-metadata-playlists ytcp-dropdown-trigger").first();
    if (!(await trigger.isVisible().catch(() => false))) return null;
    await trigger.click();
    await page.waitForTimeout(500);
    const items = page.locator("ytcp-playlist-dialog ytcp-checkbox-lit, ytcp-playlist-dialog .label");
    const rawNames = await items.allInnerTexts().catch(() => []);
    const candidates = rawNames.map((s) => s.trim()).filter(Boolean);
    const best = pickBestCollection(candidates, payload);
    if (best) {
      await page.locator("ytcp-playlist-dialog").getByText(best, { exact: true }).first().click();
      await page.waitForTimeout(200);
      await page.locator("ytcp-playlist-dialog .done-button, ytcp-playlist-dialog #done-button").first().click();
      await page.waitForTimeout(300);
      return best;
    }
    await page.keyboard.press("Escape").catch(() => {});
  } catch (err) {
    warnings.push(`playlist skipped: ${err instanceof Error ? err.message : String(err)}`);
    await page.keyboard.press("Escape").catch(() => {});
  }
  return null;
}

async function setYoutubeAlteredContent(page, isAiGenerated, warnings) {
  if (isAiGenerated === false) return;
  try {
    const showMore = page.locator("#toggle-button").first();
    if (await showMore.isVisible().catch(() => false)) {
      await showMore.click();
      await page.waitForTimeout(600);
    }
    const alteredYes = page.locator('tp-yt-paper-radio-button[name="VIDEO_HAS_ALTERED_CONTENT_YES"]').first();
    await alteredYes.scrollIntoViewIfNeeded().catch(() => {});
    await alteredYes.click({ timeout: 5000 });
    await page.waitForTimeout(300);
  } catch (err) {
    warnings.push(`altered content (AI) declaration skipped: ${err instanceof Error ? err.message : String(err)}`);
  }
}

async function readYoutubeDetailsState(page) {
  return page.evaluate(() => {
    const titleEl = document.querySelector('#title-textarea #textbox, div#textbox[aria-label*="标题"], div#textbox[aria-label*="title" i]');
    const descEl = document.querySelector('#description-textarea #textbox, div#textbox[aria-label*="介绍"], div#textbox[aria-label*="Tell viewers" i]');
    const notMfkEl = document.querySelector('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]');
    const alteredYesEl = document.querySelector('tp-yt-paper-radio-button[name="VIDEO_HAS_ALTERED_CONTENT_YES"]');
    const isChecked = (el) => Boolean(el && (el.hasAttribute("checked") || el.getAttribute("aria-checked") === "true"));

    return {
      title: (titleEl?.textContent || "").trim(),
      descLength: (descEl?.textContent || "").trim().length,
      notForKidsChecked: isChecked(notMfkEl),
      alteredContentChecked: isChecked(alteredYesEl),
    };
  });
}

async function readYoutubeVisibilityState(page, visRadioName) {
  return page.evaluate((radioName) => {
    const visEl = document.querySelector(`tp-yt-paper-radio-button[name="${radioName}"]`);
    const doneBtn = document.querySelector("#done-button");
    const isChecked = (el) => Boolean(el && (el.hasAttribute("checked") || el.getAttribute("aria-checked") === "true"));
    const isVisible = (el) => {
      if (!el) return false;
      const rect = el.getBoundingClientRect();
      return rect.width > 0 && rect.height > 0 && getComputedStyle(el).visibility !== "hidden";
    };

    const blockingDialogs = Array.from(document.querySelectorAll("ytcp-confirmation-dialog, tp-yt-paper-dialog"))
      .filter((el) => !el.closest("ytcp-uploads-dialog") || el.matches("ytcp-confirmation-dialog"))
      .filter((el) => isVisible(el))
      .map((el) => (el.textContent || "").trim().slice(0, 80))
      .filter(Boolean);

    return {
      visibilityChecked: isChecked(visEl),
      doneButtonVisible: isVisible(doneBtn),
      doneButtonDisabled: Boolean(doneBtn && (doneBtn.hasAttribute("disabled") || doneBtn.getAttribute("aria-disabled") === "true")),
      blockingDialogs,
    };
  }, visRadioName);
}

export async function stage({ page, payload, adapter, capability }) {
  const fitted = fitPayloadToCapability(payload, capability);
  console.error("[youtube] navigating to creator_url...");
  await page.goto(adapter.creator_url, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(2500);

  const gate = await detectLoginOrCaptcha(page, adapter);
  if (gate) return { ...gate, skipScreenshot: true };

  console.error("[youtube] uploading video...");
  const fileInput = page.locator('input[name="Filedata"], input[type="file"]').first();
  await fileInput.waitFor({ state: "attached", timeout: 30000 });
  await uploadFilesToInput(fileInput, payload.video_path, { pathMapping: payload.path_mapping });
  console.error("[youtube] video uploaded");

  console.error("[youtube] filling title and description...");
  const titleBox = page
    .locator('#title-textarea #textbox, div#textbox[aria-label*="标题"], div#textbox[aria-label*="title" i]')
    .first();
  await titleBox.waitFor({ state: "visible", timeout: 60000 });
  await titleBox.click();
  await titleBox.fill(fitted.title);

  const descBox = page
    .locator('#description-textarea #textbox, div#textbox[aria-label*="介绍"], div#textbox[aria-label*="Tell viewers" i]')
    .first();
  await descBox.click();
  await descBox.fill(fitted.fullDescription);

  console.error("[youtube] setting thumbnail...");
  await setYoutubeThumbnail(page, payload.cover_path, payload.path_mapping, fitted.warnings);
  console.error("[youtube] selecting playlist...");
  const selectedPlaylist = await setYoutubePlaylist(page, payload, fitted.warnings);

  const notForKidsRadio = page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').first();
  await notForKidsRadio.click();

  console.error("[youtube] setting altered content...");
  await setYoutubeAlteredContent(page, payload.is_ai_generated, fitted.warnings);

  const detailsState = await readYoutubeDetailsState(page);

  console.error("[youtube] advancing wizard to visibility...");
  const nextBtn = page.locator("#next-button").first();
  for (let i = 0; i < 3; i++) {
    await nextBtn.click();
    await page.waitForTimeout(800);
  }

  const visRadioName = VISIBILITY_RADIO_MAP[payload.visibility] || "PUBLIC";
  const visRadio = page.locator(`tp-yt-paper-radio-button[name="${visRadioName}"]`).first();
  await visRadio.waitFor({ state: "visible", timeout: 15000 });
  await visRadio.click();
  await page.waitForTimeout(400);

  console.error("[youtube] verifying page DOM state...");
  const visState = await readYoutubeVisibilityState(page, visRadioName);
  const pageState = {
    ...detailsState,
    collection: selectedPlaylist,
    visibility: visRadioName,
    visibilityChecked: visState.visibilityChecked,
    publishButtonVisible: visState.doneButtonVisible,
    publishButtonDisabled: visState.doneButtonDisabled,
    openDialogs: visState.blockingDialogs,
  };
  const checks = {
    titleFilled: Boolean(detailsState.title),
    descFilled: !fitted.fullDescription || (detailsState.descLength || 0) > 0,
    notForKidsSelected: Boolean(detailsState.notForKidsChecked),
    aiDeclared: payload.is_ai_generated === false || Boolean(detailsState.alteredContentChecked),
    visibilitySelected: Boolean(visState.visibilityChecked),
    noBlockingDialog: (visState.blockingDialogs?.length || 0) === 0,
    publishButtonVisible: Boolean(visState.doneButtonVisible),
  };
  return buildVerifiedStageResult(adapter.platform, checks, pageState, fitted.warnings);
}

export async function commit({ page }) {
  const doneBtn = page.locator("#done-button").first();
  return commitPublishButton(page, doneBtn, { label: "Publish" });
}
