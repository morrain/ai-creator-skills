#!/usr/bin/env python3
"""Hot Topics deterministic fetcher for tophub.today.

Pure Python standard library implementation (Python 3.9+).
- Uses desktop Chrome User-Agent & Accept-Language to bypass Nginx 503.
- Downloads the full ~1.2MB tophub.today homepage without truncation.
- Dynamically discovers /n/... board URLs with semantic disambiguation
  (zero hardcoded /n/ paths or CSS class dependencies).
- Concurrently fetches target boards with 1x automatic retry & zero-blocking fallback.
- Strips iconfont Private Use Area chars, preserves direct third-party URLs,
  soft-marks cross-day carryover items as `[延续]` against prior 2 days' pools,
  and writes `<output-dir>/hot-topics/raw/{YYYY-MM-DD}.md`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

TOPHUB_BASE = "https://tophub.today"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

DEFAULT_BOARD_SPECS: list[dict[str, Any]] = [
    {
        "key": "zhihu",
        "label": "知乎热榜",
        "must": ["知乎"],
        "prefer": ["热榜"],
        "avoid": ["日报", "盐选", "专栏", "视频"],
    },
    {
        "key": "weixin",
        "label": "微信 24h热文榜",
        "must": ["微信"],
        "prefer": ["24h", "热文"],
        "avoid": ["视频", "读书", "小游戏"],
    },
    {
        "key": "36kr",
        "label": "36氪热榜",
        "must": ["36氪"],
        "prefer": ["24小时", "热榜", "人气"],
        "avoid": ["快讯"],
    },
    {
        "key": "juejin",
        "label": "掘金热门",
        "must": ["掘金"],
        "prefer": ["全站", "综合", "热榜"],
        "avoid": ["人工智能", "前端", "后端", "android", "ios", "阅读"],
    },
    {
        "key": "xueqiu",
        "label": "雪球热门",
        "must": ["雪球"],
        "prefer": ["热门", "热股", "话题", "今日"],
        "avoid": ["私募", "基金"],
    },
    {
        "key": "wallstreetcn",
        "label": "华尔街见闻",
        "must": ["华尔街见闻"],
        "prefer": ["日排行", "热榜", "热门", "最热"],
        "avoid": [],
    },
    {
        "key": "sinafinance",
        "label": "新浪财经",
        "must": ["新浪财经"],
        "prefer": ["新闻", "热榜", "排行", "热门"],
        "avoid": [],
    },
]

PUA_RE = re.compile(r"[\ue000-\uf8ff\U000f0000-\U000ffffd\U00100000-\U0010fffd]")
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
RANK_RE = re.compile(r"^\s*(\d{1,3})\s*\.?\s*$")
ANCHOR_NODE_RE = re.compile(
    r'<a\b[^>]*href=["\'](/n/[A-Za-z0-9_-]+)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
TITLE_TAG_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
MD_URL_RE = re.compile(r"\]\((https?://[^)\s]+)\)")

TRACKING_PARAMS_PREFIX = ("utm_",)
TRACKING_PARAMS_EXACT = {"ref", "source", "from", "spm", "share_id", "fbclid", "gclid"}


@dataclass
class BoardCandidate:
    href: str
    url: str
    anchor_text: str
    subtitle: str


@dataclass
class TopicItem:
    rank: int
    title: str
    url: str
    metric: str = ""
    is_carryover: bool = False


@dataclass
class BoardResult:
    label: str
    matched_title: str
    url: str
    ok: bool
    items: list[TopicItem] = field(default_factory=list)
    note: str = ""
    error: str = ""


def resolve_timezone(tz_name: str) -> tuple[timezone | Any, str]:
    if ZoneInfo is not None:
        try:
            return ZoneInfo(tz_name), tz_name
        except Exception:
            pass
    if tz_name in ("Asia/Shanghai", "Asia/Chongqing", "PRC", "CST"):
        return timezone(timedelta(hours=8)), "UTC+08:00"
    if tz_name.upper() == "UTC":
        return timezone.utc, "UTC"
    local_tz = datetime.now().astimezone().tzinfo or timezone.utc
    return local_tz, str(local_tz)


def clean_text(raw: str) -> str:
    text = TAG_RE.sub(" ", raw or "")
    text = html.unescape(text)
    text = PUA_RE.sub("", text)
    return WS_RE.sub(" ", text).strip()


def sanitize_md_inline(text: str) -> str:
    return clean_text(text).replace("[", "\\[").replace("]", "\\]")


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    scheme = parts.scheme.lower()
    netloc = parts.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parts.path.rstrip("/")
    pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
    filtered = [
        (k, v)
        for k, v in pairs
        if k.lower() not in TRACKING_PARAMS_EXACT
        and not any(k.lower().startswith(p) for p in TRACKING_PARAMS_PREFIX)
    ]
    filtered.sort()
    return urllib.parse.urlunsplit((scheme, netloc, path, urllib.parse.urlencode(filtered), ""))


def http_get_text(url: str, timeout: int, retries: int = 2) -> str:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return raw.decode("utf-8", errors="replace")
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def discover_board_candidates(home_html: str) -> list[BoardCandidate]:
    by_href: dict[str, BoardCandidate] = {}
    for m in ANCHOR_NODE_RE.finditer(home_html):
        href = m.group(1)
        anchor_text = clean_text(m.group(2))
        if not anchor_text:
            continue
        # Look immediately after </a> for adjacent subtitle text before next anchor
        tail_slice = home_html[m.end() : m.end() + 260]
        next_a = re.search(r"<a\b", tail_slice, re.IGNORECASE)
        if next_a:
            tail_slice = tail_slice[: next_a.start()]
        # Drop any unclosed trailing HTML tag fragment caused by fixed-width slicing
        tail_slice = re.sub(r"<[^>]*$", "", tail_slice)
        subtitle = clean_text(tail_slice)
        if len(subtitle) > 40:
            subtitle = subtitle[:40]

        prev = by_href.get(href)
        if prev is None:
            by_href[href] = BoardCandidate(
                href=href,
                url=urllib.parse.urljoin(TOPHUB_BASE, href),
                anchor_text=anchor_text,
                subtitle=subtitle,
            )
        else:
            # Prefer richer anchor_text + non-empty subtitle
            if len(anchor_text) > len(prev.anchor_text):
                prev.anchor_text = anchor_text
            if subtitle and not prev.subtitle:
                prev.subtitle = subtitle
    return list(by_href.values())


def score_candidate(cand: BoardCandidate, spec: dict[str, Any]) -> int:
    combined = f"{cand.anchor_text} {cand.subtitle}".lower()
    anchor_l = cand.anchor_text.lower()

    for req_kw in spec.get("must", []):
        if req_kw.lower() not in combined:
            return -10_000

    score = 100
    for kw in spec.get("must", []):
        if kw.lower() in anchor_l:
            score += 30
        if anchor_l.strip() == kw.lower():
            score += 20
    for kw in spec.get("prefer", []):
        if kw.lower() in combined:
            score += 40
    for kw in spec.get("avoid", []):
        if kw.lower() in combined:
            score -= 80
    # Slight preference for concise main board names
    score -= min(len(cand.anchor_text), 30)
    return score


def match_boards(
    candidates: list[BoardCandidate], specs: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], BoardCandidate | None]]:
    matched: list[tuple[dict[str, Any], BoardCandidate | None]] = []
    used_hrefs: set[str] = set()
    for spec in specs:
        best: BoardCandidate | None = None
        best_score = -9_999
        for cand in candidates:
            if cand.href in used_hrefs:
                continue
            sc = score_candidate(cand, spec)
            if sc > best_score:
                best_score = sc
                best = cand
        if best is not None and best_score > 0:
            used_hrefs.add(best.href)
            matched.append((spec, best))
        else:
            matched.append((spec, None))
    return matched


class _TableRowParser(HTMLParser):
    """Semantic HTML table parser requiring zero CSS class names."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[dict[str, Any]]]] = []
        self._in_table = 0
        self._cur_table: list[list[dict[str, Any]]] | None = None
        self._cur_row: list[dict[str, Any]] | None = None
        self._cur_cell: dict[str, Any] | None = None
        self._cur_a_href: str | None = None
        self._cur_a_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = dict(attrs)
        if t == "table":
            self._in_table += 1
            if self._in_table == 1:
                self._cur_table = []
        elif t == "tr" and self._in_table == 1 and self._cur_table is not None:
            self._cur_row = []
        elif t in ("td", "th") and self._cur_row is not None:
            self._cur_cell = {"text_parts": [], "links": []}
        elif t == "a" and self._cur_cell is not None:
            self._cur_a_href = (attr_map.get("href") or "").strip()
            self._cur_a_text = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "a" and self._cur_cell is not None and self._cur_a_href is not None:
            a_txt = clean_text(" ".join(self._cur_a_text))
            self._cur_cell["links"].append({"href": self._cur_a_href, "text": a_txt})
            self._cur_a_href = None
            self._cur_a_text = []
        elif t in ("td", "th") and self._cur_row is not None and self._cur_cell is not None:
            self._cur_cell["text"] = clean_text(" ".join(self._cur_cell["text_parts"]))
            self._cur_row.append(self._cur_cell)
            self._cur_cell = None
        elif t == "tr" and self._cur_table is not None and self._cur_row is not None:
            if self._cur_row:
                self._cur_table.append(self._cur_row)
            self._cur_row = None
        elif t == "table" and self._in_table > 0:
            if self._in_table == 1 and self._cur_table is not None:
                self.tables.append(self._cur_table)
                self._cur_table = None
            self._in_table -= 1

    def handle_data(self, data: str) -> None:
        if self._cur_cell is not None:
            self._cur_cell["text_parts"].append(data)
        if self._cur_a_href is not None:
            self._cur_a_text.append(data)


def resolve_best_url(links: list[dict[str, str]]) -> str:
    external: list[str] = []
    internal: list[str] = []
    for lk in links:
        href = (lk.get("href") or "").strip()
        if not href or href.startswith("javascript:") or href.startswith("#"):
            continue
        full = urllib.parse.urljoin(TOPHUB_BASE, href)
        host = urllib.parse.urlsplit(full).netloc.lower()
        if "tophub.today" in host or "tophubdata.com" in host:
            internal.append(full)
        elif full.startswith(("http://", "https://")):
            external.append(full)
    if external:
        return external[0]
    if internal:
        return internal[0]
    return ""


def parse_board_items(page_html: str, limit: int) -> tuple[str, list[TopicItem]]:
    page_title = ""
    tm = TITLE_TAG_RE.search(page_html)
    if tm:
        page_title = clean_text(tm.group(1)).split(" - ")[0].strip()

    parser = _TableRowParser()
    parser.feed(page_html)

    items: list[TopicItem] = []
    for table in parser.tables:
        parsed_rows: list[TopicItem] = []
        for row in table:
            rank: int | None = None
            rank_idx = -1
            for idx, cell in enumerate(row[:2]):
                rm = RANK_RE.match(cell.get("text", ""))
                if rm:
                    rank = int(rm.group(1))
                    rank_idx = idx
                    break
            if rank is None:
                continue

            # Collect links across non-rank cells
            all_links: list[dict[str, str]] = []
            title = ""
            title_cell_idx = -1
            for idx, cell in enumerate(row):
                if idx == rank_idx:
                    continue
                for lk in cell.get("links", []):
                    all_links.append(lk)
                    if not title and len(lk.get("text", "")) >= 2:
                        title = lk["text"]
                        title_cell_idx = idx

            if not title:
                # Fallback to longest cell text
                candidates_txt = [
                    (idx, cell.get("text", ""))
                    for idx, cell in enumerate(row)
                    if idx != rank_idx and cell.get("text", "")
                ]
                if candidates_txt:
                    title_cell_idx, title = max(candidates_txt, key=lambda x: len(x[1]))

            url = resolve_best_url(all_links)
            if not title or not url:
                continue

            # Extract hot metric from remaining text in title cell or trailing cells
            metric_parts: list[str] = []
            for idx, cell in enumerate(row):
                if idx == rank_idx:
                    continue
                c_txt = cell.get("text", "")
                if not c_txt:
                    continue
                if idx == title_cell_idx:
                    rem = c_txt.replace(title, "", 1).strip(" -|·")
                    if rem and len(rem) <= 60:
                        metric_parts.append(rem)
                else:
                    if c_txt != title and len(c_txt) <= 40:
                        metric_parts.append(c_txt)

            metric = " / ".join(dict.fromkeys(p for p in metric_parts if p))
            parsed_rows.append(TopicItem(rank=rank, title=title, url=url, metric=metric))

        if len(parsed_rows) >= 3:
            items = parsed_rows[:limit]
            break

    return page_title, items


def extract_card_items_from_home(home_html: str, href: str, limit: int) -> list[TopicItem]:
    """Semantically extracts board items directly from a homepage card (zero CSS class dependency)."""
    pos = -1
    for m in re.finditer(re.escape(href), home_html):
        # The board card occurrence is followed shortly by external item links (target="_blank" / http)
        probe = home_html[m.end() : m.end() + 1800]
        if re.search(r'<a\b[^>]*href=["\']https?://', probe, re.IGNORECASE):
            pos = m.end()
            break
    if pos == -1:
        return []

    # Slice from this board anchor up to the next /n/... board anchor
    next_board = re.search(r'<a\b[^>]*href=["\']/n/[A-Za-z0-9_-]+["\']', home_html[pos:], re.IGNORECASE)
    card_html = home_html[pos : pos + next_board.start()] if next_board else home_html[pos : pos + 45000]

    items: list[TopicItem] = []
    seen_urls: set[str] = set()
    span_re = re.compile(r"<span\b[^>]*>(.*?)</span>", re.IGNORECASE | re.DOTALL)
    ext_a_re = re.compile(
        r'<a\b[^>]*href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    for m in ext_a_re.finditer(card_html):
        url = html.unescape(m.group(1)).strip()
        host = urllib.parse.urlsplit(url).netloc.lower()
        if not url or "tophub.today" in host or "tophubdata.com" in host or "ipadown.com" in host:
            continue
        if url in seen_urls:
            continue

        inner = m.group(2)
        spans = [clean_text(s) for s in span_re.findall(inner)]
        spans = [s for s in spans if s]

        rank: int | None = None
        title = ""
        metric = ""
        if spans:
            rm = RANK_RE.match(spans[0])
            if rm:
                rank = int(rm.group(1))
                rest = spans[1:]
            else:
                rest = spans
            if rest:
                title = rest[0]
            if len(rest) >= 2:
                metric = " / ".join(rest[1:])
        else:
            full_txt = clean_text(inner)
            if full_txt:
                title = full_txt

        if not title:
            continue
        seen_urls.add(url)
        items.append(
            TopicItem(
                rank=rank if rank is not None else len(items) + 1,
                title=title,
                url=url,
                metric=metric,
            )
        )
        if len(items) >= limit:
            break

    return items


def fetch_board(
    spec: dict[str, Any],
    cand: BoardCandidate | None,
    home_html: str,
    limit: int,
    timeout: int,
) -> BoardResult:
    if cand is None:
        return BoardResult(
            label=spec["label"],
            matched_title="",
            url="",
            ok=False,
            error="首页未匹配到对应榜单入口",
            note="首页未匹配到对应榜单入口",
        )

    if cand.subtitle and cand.subtitle not in cand.anchor_text:
        display_title = f"{cand.anchor_text} {cand.subtitle}".strip()
    else:
        display_title = cand.anchor_text.strip()
    # Primary: extract directly from the already-fetched full homepage card (avoids /n/ burst 403)
    home_items = extract_card_items_from_home(home_html, cand.href, limit=limit)
    if len(home_items) >= 3:
        return BoardResult(
            label=spec["label"],
            matched_title=display_title,
            url=cand.url,
            ok=True,
            items=home_items,
            note=f"首页卡片直取「{display_title}」，取前 {len(home_items)} 条",
        )

    # Fallback: fetch the /n/... subpage when the board is not expanded on the homepage
    try:
        page_html = http_get_text(cand.url, timeout=timeout, retries=1)
    except urllib.error.HTTPError as exc:
        msg = f"HTTP {exc.code}: {exc.reason}"
        return BoardResult(spec["label"], display_title, cand.url, False, error=msg, note=msg)
    except Exception as exc:
        msg = f"请求异常: {exc}"
        return BoardResult(spec["label"], display_title, cand.url, False, error=msg, note=msg)

    page_title, items = parse_board_items(page_html, limit=limit)
    final_title = page_title or display_title
    if not items:
        msg = "榜单页面解析为空（可能结构变动或触发反爬）"
        return BoardResult(spec["label"], final_title, cand.url, False, error=msg, note=msg)

    return BoardResult(
        label=spec["label"],
        matched_title=final_title,
        url=cand.url,
        ok=True,
        items=items,
        note=f"子页抓取「{final_title}」，取前 {len(items)} 条",
    )


def load_history_urls(
    raw_dir: Path,
    topics_dir: Path,
    today_local: datetime,
    history_days: int,
) -> tuple[set[str], list[str]]:
    seen: set[str] = set()
    loaded: list[str] = []
    if history_days <= 0:
        return seen, loaded
    for offset in range(1, history_days + 1):
        d = (today_local - timedelta(days=offset)).strftime("%Y-%m-%d")
        candidates = [raw_dir / f"{d}.md", topics_dir / f"{d}.md"]
        p = next((c for c in candidates if c.is_file()), None)
        if p is None:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = str(p.relative_to(topics_dir)) if topics_dir in p.parents else p.name
        loaded.append(rel)
        for u in MD_URL_RE.findall(text):
            norm = normalize_url(u)
            if norm:
                seen.add(norm)
    return seen, loaded


def mark_carryover(results: list[BoardResult], history_urls: set[str]) -> int:
    count = 0
    if not history_urls:
        return 0
    for res in results:
        for it in res.items:
            if normalize_url(it.url) in history_urls:
                it.is_carryover = True
                count += 1
    return count


def render_markdown(
    results: list[BoardResult],
    now_local: datetime,
    tz_label: str,
    history_files: list[str],
    total_carryover: int,
) -> str:
    date_str = now_local.strftime("%Y-%m-%d")
    time_str = now_local.strftime("%Y-%m-%d %H:%M")
    ok_n = sum(1 for r in results if r.ok)
    total_items = sum(len(r.items) for r in results)
    hist_note = f"对照历史文件：{', '.join(history_files)}" if history_files else "无历史文件可对照"

    lines: list[str] = [
        f"# {date_str} 今日热榜原始素材池",
        "",
        (
            f"> **抓取时间**：{time_str} ({tz_label}) | "
            f"**来源**：[今日热榜](https://tophub.today/) | "
            f"**榜单成功**：{ok_n}/{len(results)} | "
            f"**有效词条**：共 {total_items} 条（`[延续]` {total_carryover} 条；{hist_note}）"
        ),
        "",
        "## 榜单抓取状态",
        "",
        "| 目标榜单 | 实际匹配榜单 | 状态 | 词条数 | 延续条数 | 备注 |",
        "| :--- | :--- | :--- | ---: | ---: | :--- |",
    ]
    for r in results:
        status = "✅ 成功" if r.ok else "❌ 失败"
        carry_n = sum(1 for it in r.items if it.is_carryover)
        matched_md = f"[{r.matched_title}]({r.url})" if r.url and r.matched_title else (r.matched_title or "-")
        safe_note = r.note.replace("|", "\\|")
        lines.append(f"| {r.label} | {matched_md} | {status} | {len(r.items)} | {carry_n} | {safe_note} |")

    lines.append("")
    lines.append("---")

    for idx, r in enumerate(results, 1):
        lines.append("")
        header_link = f"（[榜单页]({r.url})）" if r.url else ""
        lines.append(f"## {idx}. {r.label}{header_link}")
        if not r.ok:
            lines.append(f"- *抓取失败：{r.error}*")
            continue
        for it in r.items:
            prefix = "`[延续]` " if it.is_carryover else ""
            title_md = sanitize_md_inline(it.title)
            metric_part = f" | 热度：{it.metric}" if it.metric else ""
            lines.append(f"- `#{it.rank}` {prefix}**[{title_md}]({it.url})**{metric_part}")

    lines.append("")
    return "\n".join(lines)


def build_specs(boards_arg: str | None) -> list[dict[str, Any]]:
    if not boards_arg:
        return DEFAULT_BOARD_SPECS
    custom = [b.strip() for b in boards_arg.split(",") if b.strip()]
    if not custom:
        return DEFAULT_BOARD_SPECS
    specs: list[dict[str, Any]] = []
    for name in custom:
        # Reuse default disambiguation spec when matching a default board name
        preset = next(
            (s for s in DEFAULT_BOARD_SPECS if any(k in name for k in s["must"])),
            None,
        )
        if preset is not None and name in (preset["label"], *preset["must"]):
            specs.append(preset)
        else:
            specs.append({"key": name, "label": name, "must": [name], "prefer": ["热榜", "热搜", "热门"], "avoid": []})
    return specs


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch tophub.today hot boards with Chrome UA and write hot-topics/raw/{YYYY-MM-DD}.md."
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Workspace/studio root directory; raw pool is written to <output-dir>/hot-topics/raw/{YYYY-MM-DD}.md.",
    )
    parser.add_argument(
        "--tz",
        default="Asia/Shanghai",
        help="IANA timezone for benchmark date and timestamps (default: Asia/Shanghai).",
    )
    parser.add_argument(
        "--boards",
        default=None,
        help="Optional comma-separated custom board keywords (default: 7 core boards).",
    )
    parser.add_argument(
        "--top-per-board",
        type=int,
        default=25,
        help="Maximum items to keep per board (default: 25).",
    )
    parser.add_argument(
        "--history-days",
        type=int,
        default=2,
        help="Number of prior days to scan for [延续] soft-marking (default: 2).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=15,
        help="Per-request HTTP timeout in seconds (default: 15).",
    )
    args = parser.parse_args()

    tz, tz_label = resolve_timezone(args.tz)
    now_local = datetime.now(timezone.utc).astimezone(tz)
    date_str = now_local.strftime("%Y-%m-%d")

    base_dir = Path(args.output_dir).expanduser().resolve()
    topics_dir = base_dir / "hot-topics"
    raw_dir = topics_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_output_path = raw_dir / f"{date_str}.md"
    top10_output_path = topics_dir / f"{date_str}.md"

    specs = build_specs(args.boards)

    try:
        home_html = http_get_text(f"{TOPHUB_BASE}/", timeout=args.timeout, retries=1)
    except Exception as exc:
        err_payload = {
            "date": date_str,
            "timezone": tz_label,
            "ok": False,
            "error": f"首页抓取失败: {exc}",
        }
        print(json.dumps(err_payload, ensure_ascii=False, indent=2))
        return 1

    candidates = discover_board_candidates(home_html)
    matched = match_boards(candidates, specs)

    results_by_idx: dict[int, BoardResult] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fmap = {}
        for idx, (spec, cand) in enumerate(matched):
            fmap[pool.submit(fetch_board, spec, cand, home_html, args.top_per_board, args.timeout)] = idx
        for fut in concurrent.futures.as_completed(fmap):
            results_by_idx[fmap[fut]] = fut.result()

    ordered_results = [results_by_idx[i] for i in range(len(matched))]
    history_urls, history_files = load_history_urls(raw_dir, topics_dir, now_local, args.history_days)
    total_carryover = mark_carryover(ordered_results, history_urls)

    markdown = render_markdown(
        ordered_results,
        now_local=now_local,
        tz_label=tz_label,
        history_files=history_files,
        total_carryover=total_carryover,
    )
    raw_output_path.write_text(markdown, encoding="utf-8")

    summary = {
        "date": date_str,
        "timezone": tz_label,
        "ok": any(r.ok for r in ordered_results),
        "raw_output_path": str(raw_output_path),
        "top10_output_path": str(top10_output_path),
        "output_bytes": len(markdown.encode("utf-8")),
        "boards_ok": sum(1 for r in ordered_results if r.ok),
        "boards_total": len(ordered_results),
        "total_items": sum(len(r.items) for r in ordered_results),
        "carryover_items": total_carryover,
        "history_files_scanned": history_files,
        "boards": [
            {
                "label": r.label,
                "matched_title": r.matched_title,
                "url": r.url,
                "ok": r.ok,
                "items": len(r.items),
                "carryover": sum(1 for it in r.items if it.is_carryover),
                "note": r.note,
            }
            for r in ordered_results
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
