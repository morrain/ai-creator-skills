#!/usr/bin/env node
/**
 * Zero-intrusion assembler: converts legacy workflow output directories into a validated Publish Manifest.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { validateManifest } from "./validate_manifest.mjs";

const SHORT_VIDEO_PLATFORM_MAP = {
  wechat_channels: "wechat_channels",
  douyin: "douyin",
  xiaohongshu: "xiaohongshu",
  youtube_shorts: "youtube",
};

function assembleShortVideoDir(absDir, options) {
  const errors = [];
  const scriptJsonPath = path.join(absDir, "02_script_and_copy.json");
  const videoPath = path.join(absDir, "final_9x16.mp4");

  if (!fs.existsSync(videoPath)) {
    errors.push(`Missing required video file: ${videoPath}`);
  }

  let parsed;
  try {
    parsed = JSON.parse(fs.readFileSync(scriptJsonPath, "utf8"));
  } catch (err) {
    errors.push(`Failed to parse ${scriptJsonPath}: ${err instanceof Error ? err.message : String(err)}`);
  }

  if (errors.length > 0) {
    return { ok: false, errors };
  }

  const coverCandidates = [
    path.join(absDir, "cover", "cover_9x16.png"),
    path.join(absDir, "cover_9x16.png"),
  ];
  const coverPath = coverCandidates.find((p) => fs.existsSync(p));

  const copyMap = parsed.publish_copy || {};
  const overrides = {};
  const inferredTargets = [];

  for (const [srcKey, targetKey] of Object.entries(SHORT_VIDEO_PLATFORM_MAP)) {
    const entry = copyMap[srcKey];
    if (!entry) continue;
    inferredTargets.push(targetKey);
    overrides[targetKey] = {
      ...(entry.title ? { title: entry.title } : {}),
      ...(entry.desc !== undefined ? { description: entry.desc } : {}),
      ...(Array.isArray(entry.tags) ? { tags: entry.tags } : {}),
    };
  }

  const firstCopy = Object.values(copyMap)[0] || {};
  const manifest = {
    version: "1.0",
    account: options.account || "default",
    content_type: "video",
    media: {
      video_path: videoPath,
      ...(coverPath ? { cover_path: coverPath } : {}),
    },
    common: {
      title: firstCopy.title || parsed.topic || path.basename(absDir),
      description: firstCopy.desc || "",
      tags: Array.isArray(firstCopy.tags) ? firstCopy.tags : [],
      is_ai_generated: true,
      is_original: true,
    },
    targets: options.targets?.length ? options.targets : inferredTargets,
    overrides,
  };

  const validation = validateManifest(manifest);
  if (!validation.valid) {
    return {
      ok: false,
      errors: validation.errors.map((e) => `${e.field}: ${e.message}`),
    };
  }
  return { ok: true, source: "workflow-daily-short-video", manifest };
}

function collectPosterImages(absDir) {
  const dirsToCheck = [path.join(absDir, "assets"), absDir];
  const imageExts = new Set([".png", ".jpg", ".jpeg", ".webp"]);

  for (const dir of dirsToCheck) {
    if (!fs.existsSync(dir)) continue;
    const files = fs
      .readdirSync(dir)
      .filter((name) => imageExts.has(path.extname(name).toLowerCase()) && !name.startsWith("cover_"))
      .sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
      .map((name) => path.join(dir, name));
    if (files.length > 0) return files;
  }
  return [];
}

function parsePosterPostCopy(postPath) {
  const raw = fs.readFileSync(postPath, "utf8");
  const lines = raw
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  const title = (lines[0] || "").replace(/^#+\s*/, "");
  const bodyLines = lines.slice(1);
  const tags = [];
  for (const line of bodyLines) {
    const matches = line.match(/#[^\s#]+/g);
    if (matches) tags.push(...matches);
  }
  return {
    title,
    description: bodyLines.join("\n"),
    tags: [...new Set(tags)],
  };
}

function assemblePosterDir(absDir, options) {
  const errors = [];
  const postPath = path.join(absDir, "poster_post.md");
  const images = collectPosterImages(absDir);

  if (!fs.existsSync(postPath)) {
    errors.push(`Missing required copy file: ${postPath}`);
  }
  if (images.length === 0) {
    errors.push(`Missing poster image files in ${absDir} or ${path.join(absDir, "assets")}`);
  }
  if (errors.length > 0) {
    return { ok: false, errors };
  }

  const parsedCopy = parsePosterPostCopy(postPath);
  const manifest = {
    version: "1.0",
    account: options.account || "default",
    content_type: "image_text",
    media: { images },
    common: {
      title: parsedCopy.title || path.basename(absDir),
      description: parsedCopy.description,
      tags: parsedCopy.tags,
      is_ai_generated: true,
      is_original: true,
    },
    targets: options.targets?.length ? options.targets : ["xiaohongshu", "douyin"],
  };

  const validation = validateManifest(manifest);
  if (!validation.valid) {
    return {
      ok: false,
      errors: validation.errors.map((e) => `${e.field}: ${e.message}`),
    };
  }
  return { ok: true, source: "workflow-poster", manifest };
}

/**
 * Assemble a validated Publish Manifest from a workflow output directory.
 * @param {string} dirPath
 * @param {{ targets?: string[], account?: string }} [options]
 */
export function assembleManifestFromDir(dirPath, options = {}) {
  const absDir = path.resolve(dirPath);
  if (!fs.existsSync(absDir) || !fs.statSync(absDir).isDirectory()) {
    return { ok: false, errors: [`Directory does not exist: ${absDir}`] };
  }

  const directManifestPath = path.join(absDir, "publish_manifest.json");
  if (fs.existsSync(directManifestPath)) {
    const parsed = JSON.parse(fs.readFileSync(directManifestPath, "utf8"));
    const validation = validateManifest(parsed);
    return validation.valid
      ? { ok: true, source: "direct", manifest: parsed }
      : { ok: false, errors: validation.errors.map((e) => `${e.field}: ${e.message}`) };
  }

  if (fs.existsSync(path.join(absDir, "02_script_and_copy.json"))) {
    return assembleShortVideoDir(absDir, options);
  }

  if (fs.existsSync(path.join(absDir, "poster_post.md")) || collectPosterImages(absDir).length > 0) {
    return assemblePosterDir(absDir, options);
  }

  return {
    ok: false,
    errors: [
      `Unrecognized workflow output directory: ${absDir}. Expected publish_manifest.json, 02_script_and_copy.json, or poster_post.md.`,
    ],
  };
}

function runCli() {
  const dirPath = process.argv[2];
  if (!dirPath || dirPath === "--help" || dirPath === "-h") {
    console.log("Usage: node assemble_manifest.mjs <workflow-output-dir> [--write]");
    process.exit(dirPath ? 0 : 1);
  }
  const writeFlag = process.argv.includes("--write");
  const res = assembleManifestFromDir(dirPath);
  if (!res.ok) {
    console.error(JSON.stringify(res, null, 2));
    process.exit(1);
  }
  if (writeFlag) {
    const outPath = path.join(path.resolve(dirPath), "publish_manifest.json");
    fs.writeFileSync(outPath, JSON.stringify(res.manifest, null, 2));
  }
  console.log(JSON.stringify(res, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli();
}
