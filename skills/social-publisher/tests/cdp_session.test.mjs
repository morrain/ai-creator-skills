import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { resolveCdpUrl, connectCdpBrowser, createCdpAdapterExecutor } from "../scripts/cdp_session.mjs";

describe("cdp_session", () => {
  it("resolves account names to local CDP URLs with default port 9222", () => {
    assert.equal(resolveCdpUrl("default"), "http://127.0.0.1:9222");
    assert.equal(resolveCdpUrl("matrix_b", { default: 9222, matrix_b: 9223 }), "http://127.0.0.1:9223");
    assert.equal(resolveCdpUrl("unknown", { default: 9222 }), "http://127.0.0.1:9222");
  });

  it("fails fast with actionable guidance when CDP endpoint is unreachable", async () => {
    await assert.rejects(
      () =>
        connectCdpBrowser({
          cdpUrl: "http://127.0.0.1:9222",
          probeFn: async () => {
            throw new Error("ECONNREFUSED");
          },
          connectFn: async () => {
            throw new Error("should not call connectFn when probe fails");
          },
        }),
      /127\.0\.0\.1:9222.*remote-debugging-port/s
    );
  });

  it("opens a dedicated tab per platform, keeps tabs open on stage/block, and brings tab to front on commit", async () => {
    const events = [];
    let pageSeq = 0;

    const fakeContext = {
      newPage: async () => {
        const id = ++pageSeq;
        return {
          id,
          bringToFront: async () => events.push(`front:${id}`),
          screenshot: async ({ path }) => events.push(`shot:${id}:${path}`),
        };
      },
    };

    const fakeAdapters = {
      wechat_channels: {
        stage: async ({ page }) => {
          events.push(`stage:wechat:${page.id}`);
          return { status: "ready", screenshotPath: "/tmp/wx.png", summary: { title: "t" } };
        },
        commit: async ({ page }) => {
          events.push(`commit:wechat:${page.id}`);
          return { status: "published" };
        },
      },
      douyin: {
        stage: async ({ page }) => {
          events.push(`stage:douyin:${page.id}`);
          return { status: "blocked", code: "LOGIN_REQUIRED", reason: "请扫码" };
        },
        commit: async () => {
          throw new Error("should not commit blocked platform");
        },
      },
    };

    const executor = createCdpAdapterExecutor({
      context: fakeContext,
      screenshotDir: "/tmp/shots",
      importAdapterFn: async (platform) => fakeAdapters[platform],
    });

    const wxStage = await executor.stage({
      platform: "wechat_channels",
      payload: { title: "t" },
      adapter: { adapterDir: "/a/wechat_channels" },
      capability: { entry: "video.mjs" },
    });
    assert.equal(wxStage.status, "ready");
    assert.equal(wxStage.tabHandle.id, 1);

    const dyStage = await executor.stage({
      platform: "douyin",
      payload: { title: "t" },
      adapter: { adapterDir: "/a/douyin" },
      capability: { entry: "video.mjs" },
    });
    assert.equal(dyStage.status, "blocked");
    assert.equal(dyStage.tabHandle.id, 2);

    const commitRes = await executor.commit({
      platform: "wechat_channels",
      staged: wxStage,
      adapter: { adapterDir: "/a/wechat_channels" },
      capability: { entry: "video.mjs" },
    });
    assert.equal(commitRes.status, "published");
    assert.deepEqual(events, [
      "stage:wechat:1",
      "stage:douyin:2",
      "shot:2:/tmp/shots/douyin_blocked.png",
      "front:1",
      "commit:wechat:1",
    ]);
  });
});
