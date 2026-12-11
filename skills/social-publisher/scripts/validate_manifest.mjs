#!/usr/bin/env node
/**
 * Validate a Publish Manifest object or JSON file against the social-publisher contract.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const SUPPORTED_CONTENT_TYPES = ["video", "image_text"];
export const SUPPORTED_VISIBILITY = ["public", "private", "unlisted"];

function isNonEmptyString(val) {
  return typeof val === "string" && val.trim().length > 0;
}

/**
 * Validate a Publish Manifest object.
 * @param {unknown} manifest
 * @returns {{ valid: boolean, errors: Array<{ field: string, message: string }> }}
 */
export function validateManifest(manifest) {
  const errors = [];
  if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) {
    return { valid: false, errors: [{ field: "$", message: "Manifest must be a JSON object." }] };
  }

  if (!SUPPORTED_CONTENT_TYPES.includes(manifest.content_type)) {
    errors.push({
      field: "content_type",
      message: `content_type must be one of: ${SUPPORTED_CONTENT_TYPES.join(", ")}.`,
    });
  }

  if (!manifest.media || typeof manifest.media !== "object" || Array.isArray(manifest.media)) {
    errors.push({ field: "media", message: "media must be an object." });
  } else {
    if (manifest.content_type === "video" && !isNonEmptyString(manifest.media.video_path)) {
      errors.push({ field: "media.video_path", message: "video_path is required when content_type is 'video'." });
    }
    if (manifest.content_type === "image_text") {
      const imgs = manifest.media.images;
      if (!Array.isArray(imgs) || imgs.length === 0 || !imgs.every(isNonEmptyString)) {
        errors.push({
          field: "media.images",
          message: "images must be a non-empty array of file paths when content_type is 'image_text'.",
        });
      }
    }
  }

  if (!manifest.common || typeof manifest.common !== "object" || Array.isArray(manifest.common)) {
    errors.push({ field: "common", message: "common must be an object." });
  } else {
    if (!isNonEmptyString(manifest.common.title)) {
      errors.push({ field: "common.title", message: "common.title must be a non-empty string." });
    }
    if (manifest.common.visibility !== undefined && !SUPPORTED_VISIBILITY.includes(manifest.common.visibility)) {
      errors.push({
        field: "common.visibility",
        message: `common.visibility must be one of: ${SUPPORTED_VISIBILITY.join(", ")}.`,
      });
    }
    if (manifest.common.tags !== undefined && (!Array.isArray(manifest.common.tags) || !manifest.common.tags.every(isNonEmptyString))) {
      errors.push({ field: "common.tags", message: "common.tags must be an array of non-empty strings." });
    }
  }

  if (!Array.isArray(manifest.targets) || manifest.targets.length === 0 || !manifest.targets.every(isNonEmptyString)) {
    errors.push({ field: "targets", message: "targets must be a non-empty array of platform identifiers." });
  }

  return { valid: errors.length === 0, errors };
}

function runCli() {
  const targetPath = process.argv[2];
  if (!targetPath || targetPath === "--help" || targetPath === "-h") {
    console.log("Usage: node validate_manifest.mjs <path-to-publish_manifest.json>");
    process.exit(targetPath ? 0 : 1);
  }
  const absPath = path.resolve(targetPath);
  const raw = fs.readFileSync(absPath, "utf8");
  const parsed = JSON.parse(raw);
  const result = validateManifest(parsed);
  console.log(JSON.stringify(result, null, 2));
  process.exit(result.valid ? 0 : 1);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli();
}
