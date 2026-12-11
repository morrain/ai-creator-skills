import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fitPayloadToCapability, mapMediaPath, validateImageAssets } from "../adapters/shared/helpers.mjs";

describe("adapter shared helpers", () => {
  it("truncates title by Unicode code points to capability max_title_length and records warning", () => {
    const res = fitPayloadToCapability(
      {
        title: "AI算力熄火了？🔥8GW停工暴跌背后，7家核心台企却创历史新高",
        description: "正文内容",
        tags: ["AI算力", "#博通", "#半导体"],
      },
      { max_title_length: 20, max_description_length: 1000, max_tags: 2 }
    );

    assert.equal(Array.from(res.title).length, 20);
    assert.ok(res.warnings.some((w) => w.includes("title")));
    assert.deepEqual(res.tags, ["#AI算力", "#博通"]);
    assert.ok(res.fullDescription.includes("#AI算力 #博通"));
  });

  it("maps VPS path prefix to local Windows/macOS sync drive path when pathMapping is provided", () => {
    const mapped = mapMediaPath("/root/gdrive/daily-alpha-studio/short-videos/2026-12-11/final_9x16.mp4", {
      "/root/gdrive": "G:\\我的云端硬盘",
    });
    assert.equal(mapped, "G:\\我的云端硬盘\\daily-alpha-studio\\short-videos\\2026-12-11\\final_9x16.mp4");

    const unmapped = mapMediaPath("/tmp/a.mp4", {});
    assert.equal(unmapped, "/tmp/a.mp4");
  });

  it("appends only missing tags and preserves tags when truncating long descriptions", () => {
    const res = fitPayloadToCapability(
      {
        title: "标题",
        description: "这是一段包含 #AI 的超长正文内容需要被截断处理",
        tags: ["#AI", "#算力", "#芯片"],
      },
      { max_title_length: 20, max_description_length: 25, max_tags: 3 }
    );

    assert.ok(res.fullDescription.includes("#算力 #芯片"));
    assert.equal(res.fullDescription.match(/#AI/g)?.length || 0, 1);
    assert.ok(Array.from(res.fullDescription).length <= 25);
    assert.ok(res.warnings.some((w) => w.includes("preserving tags")));
  });

  it("validates unsupported image formats and max_image_size_mb", () => {
    assert.throws(
      () => validateImageAssets(["/tmp/anim.gif"], { unsupported_image_formats: ["gif"] }),
      /Unsupported image format '\.gif'/
    );

    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sp-img-size-"));
    const bigFile = path.join(dir, "big.png");
    try {
      fs.writeFileSync(bigFile, Buffer.alloc(2 * 1024 * 1024));
      assert.throws(
        () => validateImageAssets([bigFile], { max_image_size_mb: 1 }),
        /exceeds platform limit/
      );
    } finally {
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
});
