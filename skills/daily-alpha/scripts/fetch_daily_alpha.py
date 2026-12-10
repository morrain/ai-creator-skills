#!/usr/bin/env python3
"""Daily Alpha deterministic fetcher, cleaner, and cross-day carryover marker.

Pure Python standard library implementation (Python 3.9+).
Fetches 9 high-signal AI/Tech and Finance/Markets sources concurrently,
applies per-source filtering and normalization, soft-marks items that appeared
in the previous N days' markdown pools as `[延续]`, and writes the pure-English
cleaned pool directly to `{output_dir}/daily-alpha/raw/{YYYY-MM-DD}.md`.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import email.utils
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

USER_AGENT = "Mozilla/5.0 (compatible; DailyAlphaBot/1.0)"

SOURCES: list[dict[str, str]] = [
    {
        "id": "techmeme",
        "num": "1",
        "name": "Techmeme",
        "category": "AI/科技",
        "url": "https://www.techmeme.com/feed.xml",
        "kind": "rss",
    },
    {
        "id": "hn",
        "num": "2",
        "name": "Hacker News",
        "category": "AI/科技",
        "url": "https://hnrss.org/frontpage",
        "kind": "rss",
    },
    {
        "id": "hf_papers",
        "num": "3",
        "name": "Hugging Face Daily Papers",
        "category": "AI/科技",
        "url": "https://huggingface.co/api/daily_papers",
        "kind": "json",
    },
    {
        "id": "github_trending",
        "num": "4",
        "name": "GitHub Trending",
        "category": "AI/科技",
        "url": "https://mshibanami.github.io/GitHubTrendingRSS/daily/all.xml",
        "kind": "rss",
    },
    {
        "id": "bloomberg",
        "num": "5",
        "name": "Bloomberg Markets",
        "category": "财经/投资",
        "url": "https://feeds.bloomberg.com/markets/news.rss",
        "kind": "rss",
    },
    {
        "id": "ft",
        "num": "6",
        "name": "Financial Times (FT) Markets",
        "category": "财经/投资",
        "url": "https://www.ft.com/markets?format=rss",
        "kind": "rss",
    },
    {
        "id": "cnbc",
        "num": "7",
        "name": "CNBC World",
        "category": "财经/投资",
        "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362",
        "kind": "rss",
    },
    {
        "id": "wsj",
        "num": "8",
        "name": "WSJ Markets",
        "category": "财经/投资",
        "url": "https://feeds.content.dowjones.io/public/rss/RSSMarketsMain",
        "kind": "rss",
    },
    {
        "id": "polymarket",
        "num": "9",
        "name": "Polymarket",
        "category": "财经/投资",
        "url": "https://gamma-api.polymarket.com/events?active=true&closed=false&limit=50&order=volume24hr&ascending=false",
        "kind": "json",
    },
]

TRACKING_PARAMS_PREFIX = ("utm_",)
TRACKING_PARAMS_EXACT = {
    "mod",
    "ref",
    "source",
    "sr_share",
    "sref",
    "cmpid",
    "ocid",
    "taid",
    "fbclid",
    "gclid",
}

HN_ALGOLIA_FALLBACK_URL = "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=25"
TECHMEME_DASH_RE = re.compile(r"\s+[—–-]{1,2}\s+")
HN_HIRING_RE = re.compile(r"\b(?:is\s+hiring|hiring)\b", re.IGNORECASE)
LIVE_UPDATE_RE = re.compile(r"\blive\s+(?:updates?|blog|coverage)\b", re.IGNORECASE)
WSJ_NOISE_PATH_RE = re.compile(
    r"/(?:buyside|lifestyle|arts-culture|style|real-estate/luxury-homes)/",
    re.IGNORECASE,
)
POLYMARKET_DENY_TAGS = {
    "sports",
    "esports",
    "games",
    "dota-2",
    "counter-strike-2",
    "cs2",
    "soccer",
    "ucl",
    "nba",
    "nba-finals",
    "basketball",
    "hockey",
    "nhl",
    "ncaa",
    "ncaa-basketball",
    "nfl",
    "mlb",
    "tennis",
    "ufc",
    "mma",
    "f1",
    "formula-1",
    "cricket",
    "rugby",
    "golf",
    "boxing",
    "olympics",
    "pop-culture",
    "movies",
    "music",
    "tv",
    "celebrities",
    "awards",
    "oscars",
    "grammys",
    "tweets-markets",
    "elon-musk-tweets",
    "crypto-prices",
    "hit-price",
    "multi-strikes",
    "weather",
    "temperature",
}
POLYMARKET_ALLOW_TAGS = {
    "ai",
    "tech",
    "technology",
    "science",
    "openai",
    "anthropic",
    "nvidia",
    "apple",
    "google",
    "meta",
    "microsoft",
    "tesla",
    "spacex",
    "semiconductors",
    "robotics",
    "software",
    "ipo",
    "economy",
    "fed",
    "fomc",
    "fed-rates",
    "finance",
    "business",
    "economic-policy",
    "inflation",
    "gdp",
    "recession",
    "stocks",
    "earnings",
    "tariffs",
    "trade",
    "geopolitics",
    "politics",
    "elections",
    "us-presidential-election",
    "world",
    "china",
    "europe",
    "middle-east",
    "regulation",
    "antitrust",
    "sec",
}
POLYMARKET_NOISE_TITLE_RE = re.compile(
    r"(?:\bvs\.?\b|\bBO[35]\b|\btweets?\b|what\s+price\s+will\s+(?:bitcoin|ethereum|solana|xrp)\s+hit|"
    r"\b(?:bitcoin|ethereum|solana|xrp)\s+(?:above|below|price)\b)",
    re.IGNORECASE,
)
MD_URL_RE = re.compile(r"\]\((https?://[^)\s]+)\)")
SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
BLOCK_TAG_RE = re.compile(r"</?(?:p|div|br|li|ul|ol|h[1-6]|tr|td|blockquote|pre)\b[^>]*>", re.IGNORECASE)
HTML_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class FeedItem:
    title: str
    link: str
    summary: str
    published: str
    source: str
    category: str
    meta: list[str] = field(default_factory=list)
    extra_links: list[str] = field(default_factory=list)
    is_carryover: bool = False


@dataclass
class SourceResult:
    source_id: str
    num: str
    name: str
    category: str
    ok: bool
    items: list[FeedItem] = field(default_factory=list)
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


def clean_html(raw: str, max_len: int = 280) -> str:
    if not raw:
        return ""
    text = SCRIPT_STYLE_RE.sub(" ", raw)
    text = BLOCK_TAG_RE.sub(" ", text)
    text = HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    if max_len > 0 and len(text) > max_len:
        cut = text[:max_len].rsplit(" ", 1)[0]
        if len(cut) < max_len * 0.6:
            cut = text[:max_len]
        text = cut.rstrip(" ,;:-") + "..."
    return text


def sanitize_md_inline(text: str) -> str:
    text = WHITESPACE_RE.sub(" ", html.unescape(text or "")).strip()
    return text.replace("[", "\\[").replace("]", "\\]")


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
    query_pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=False)
    filtered = [
        (k, v)
        for k, v in query_pairs
        if k.lower() not in TRACKING_PARAMS_EXACT
        and not any(k.lower().startswith(p) for p in TRACKING_PARAMS_PREFIX)
    ]
    filtered.sort()
    query = urllib.parse.urlencode(filtered)
    return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))


def parse_datetime_value(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    # Try RFC 2822 (RSS pubDate)
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
    except Exception:
        pass
    # Try ISO 8601 (JSON APIs / Atom)
    try:
        iso = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    return None


def format_local_dt(dt: datetime | None, tz: Any, fallback: str = "N/A") -> str:
    if dt is None:
        return fallback
    return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M")


def local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def get_child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if local_tag(child.tag) in wanted and child.text:
            val = child.text.strip()
            if val:
                return val
    return ""


def http_get(url: str, timeout: int, accept: str | None = None) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept or "application/rss+xml, application/xml, application/json, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_history_urls(
    raw_dir: Path,
    base_output_dir: Path,
    today_date: datetime,
    history_days: int,
) -> tuple[set[str], list[str]]:
    seen: set[str] = set()
    loaded_files: list[str] = []
    if history_days <= 0:
        return seen, loaded_files
    for offset in range(1, history_days + 1):
        d = (today_date - timedelta(days=offset)).strftime("%Y-%m-%d")
        candidates = [raw_dir / f"{d}.md"]
        if base_output_dir != raw_dir:
            candidates.append(base_output_dir / f"{d}.md")
        p = next((c for c in candidates if c.is_file()), None)
        if p is None:
            continue
        try:
            content = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel_label = str(p.relative_to(base_output_dir)) if base_output_dir in p.parents else p.name
        loaded_files.append(rel_label)
        for match in MD_URL_RE.findall(content):
            norm = normalize_url(match)
            if norm:
                seen.add(norm)
    return seen, loaded_files


def parse_rss_source(
    src: dict[str, str],
    raw_bytes: bytes,
    now_utc: datetime,
    window_hours: int,
    tz: Any,
) -> SourceResult:
    sid = src["id"]
    cutoff = now_utc - timedelta(hours=window_hours)

    try:
        root = ET.fromstring(raw_bytes)
    except ET.ParseError as exc:
        return SourceResult(
            source_id=sid,
            num=src["num"],
            name=src["name"],
            category=src["category"],
            ok=False,
            error=f"XML 解析失败: {exc}",
            note=f"XML 解析失败: {exc}",
        )

    channel = root.find("channel")
    channel_pub_dt = (
        parse_datetime_value(get_child_text(channel, "pubdate", "lastbuilddate"))
        if channel is not None
        else None
    )

    xml_items = list(channel.findall("item")) if channel is not None else list(root.findall(".//item"))
    raw_count = len(xml_items)

    items: list[FeedItem] = []
    dropped_window = 0
    dropped_noise = 0

    for node in xml_items:
        title = clean_html(get_child_text(node, "title"), max_len=0)
        link = get_child_text(node, "link").strip()
        if not title or not link:
            dropped_noise += 1
            continue

        pub_dt = parse_datetime_value(get_child_text(node, "pubdate", "published", "updated"))
        desc_raw = get_child_text(node, "description", "summary")
        content_raw = get_child_text(node, "encoded", "content")

        if sid == "techmeme":
            if pub_dt is not None and pub_dt < cutoff:
                dropped_window += 1
                continue
            full_desc = clean_html(desc_raw, max_len=0)
            # Techmeme descriptions repeat "Author / Outlet : <Title> — <Blurb>"; strip redundant prefix.
            parts = TECHMEME_DASH_RE.split(full_desc, maxsplit=1)
            blurb = parts[1] if len(parts) == 2 and len(parts[1]) >= 20 else full_desc
            summary = clean_html(blurb, max_len=180)
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt, tz),
                    source=src["name"],
                    category=src["category"],
                )
            )

        elif sid == "hn":
            if HN_HIRING_RE.search(title):
                dropped_noise += 1
                continue
            comments_url = get_child_text(node, "comments").strip()
            points_m = re.search(r"Points:\s*(\d+)", desc_raw, re.IGNORECASE)
            comments_m = re.search(r"#\s*Comments:\s*(\d+)", desc_raw, re.IGNORECASE)
            meta: list[str] = []
            if points_m or comments_m:
                pts = points_m.group(1) if points_m else "?"
                cmts = comments_m.group(1) if comments_m else "?"
                meta.append(f"Points: {pts} / Comments: {cmts}")
            if comments_url:
                meta.append(f"[HN Discussion]({comments_url})")
            # Remove boilerplate hnrss metadata from summary
            summary = ""
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt, tz),
                    source=src["name"],
                    category=src["category"],
                    meta=meta,
                    extra_links=[comments_url] if comments_url else [],
                )
            )

        elif sid == "github_trending":
            # GitHub Trending RSS items lack item-level pubDate; keep all current entries.
            raw_body = desc_raw or content_raw
            summary = clean_html(raw_body, max_len=220)
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt or channel_pub_dt, tz, fallback="Trending Today"),
                    source=src["name"],
                    category=src["category"],
                )
            )

        elif sid == "cnbc":
            sponsored = get_child_text(node, "sponsored").lower()
            item_type = get_child_text(node, "type").lower()
            if sponsored == "true" or "sponsor" in item_type or LIVE_UPDATE_RE.search(title):
                dropped_noise += 1
                continue
            if pub_dt is not None and pub_dt < cutoff:
                dropped_window += 1
                continue
            summary = clean_html(desc_raw, max_len=180)
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt, tz),
                    source=src["name"],
                    category=src["category"],
                )
            )

        elif sid == "wsj":
            if WSJ_NOISE_PATH_RE.search(link) or "buyside" in title.lower() or LIVE_UPDATE_RE.search(title):
                dropped_noise += 1
                continue
            if pub_dt is not None and pub_dt < cutoff:
                dropped_window += 1
                continue
            summary = clean_html(desc_raw, max_len=180)
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt, tz),
                    source=src["name"],
                    category=src["category"],
                )
            )

        else:  # bloomberg, ft
            if pub_dt is not None and pub_dt < cutoff:
                dropped_window += 1
                continue
            summary = clean_html(desc_raw, max_len=180)
            items.append(
                FeedItem(
                    title=title,
                    link=link,
                    summary=summary,
                    published=format_local_dt(pub_dt, tz),
                    source=src["name"],
                    category=src["category"],
                )
            )

    notes = [f"原始 {raw_count} 条"]
    if dropped_window:
        notes.append(f"超窗过滤 {dropped_window} 条")
    if dropped_noise:
        notes.append(f"去噪过滤 {dropped_noise} 条")
    if sid == "github_trending":
        notes.append("无条目级时间，保留全部在榜")

    return SourceResult(
        source_id=sid,
        num=src["num"],
        name=src["name"],
        category=src["category"],
        ok=True,
        items=items,
        note="，".join(notes),
    )


def _parse_json_list(raw_val: Any) -> list[Any]:
    if isinstance(raw_val, list):
        return raw_val
    if isinstance(raw_val, str):
        try:
            parsed = json.loads(raw_val)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            return []
    return []


def _format_usd_compact(amount: float) -> str:
    if amount >= 1_000_000:
        return f"${amount / 1_000_000:.2f}M"
    if amount >= 1_000:
        return f"${amount / 1_000:.1f}K"
    return f"${amount:.0f}"


def _extract_polymarket_lead(markets: list[dict[str, Any]]) -> tuple[str, float, float, float]:
    """Return (lead_label, lead_prob, lead_delta_24h, max_abs_delta_24h)."""
    active_markets = [
        m for m in markets if isinstance(m, dict) and m.get("active", True) and not m.get("closed", False)
    ]
    if not active_markets:
        active_markets = [m for m in markets if isinstance(m, dict)]

    best_label = "Yes"
    best_prob = -1.0
    best_delta = 0.0
    max_abs_delta = 0.0

    is_multi = len(active_markets) > 1
    for m in active_markets:
        outcomes = _parse_json_list(m.get("outcomes"))
        prices_raw = _parse_json_list(m.get("outcomePrices"))
        try:
            prices = [float(p) for p in prices_raw]
        except (TypeError, ValueError):
            prices = []

        try:
            delta = float(m.get("oneDayPriceChange") or 0.0)
        except (TypeError, ValueError):
            delta = 0.0
        max_abs_delta = max(max_abs_delta, abs(delta))

        if not prices:
            continue

        if is_multi:
            prob = prices[0]
            label = str(m.get("groupItemTitle") or m.get("question") or "Yes").strip()
            m_delta = delta
        else:
            top_idx = max(range(len(prices)), key=lambda i: prices[i])
            prob = prices[top_idx]
            label = str(outcomes[top_idx]) if top_idx < len(outcomes) else f"Option {top_idx + 1}"
            m_delta = delta if top_idx == 0 else -delta

        if prob > best_prob:
            best_prob = prob
            best_label = label
            best_delta = m_delta

    if best_prob < 0:
        best_prob = 0.0
    return best_label, best_prob, best_delta, max_abs_delta


def parse_polymarket(
    src: dict[str, str],
    raw_bytes: bytes,
    now_utc: datetime,
    window_hours: int,
    tz: Any,
    top_k: int = 10,
    min_vol_24h: float = 5000.0,
    swing_threshold: float = 0.08,
) -> SourceResult:
    try:
        data = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        return SourceResult(
            source_id=src["id"],
            num=src["num"],
            name=src["name"],
            category=src["category"],
            ok=False,
            error=f"JSON 解析失败: {exc}",
            note=f"JSON 解析失败: {exc}",
        )

    if not isinstance(data, list):
        return SourceResult(
            source_id=src["id"],
            num=src["num"],
            name=src["name"],
            category=src["category"],
            ok=False,
            error="API 返回非数组结构",
            note="API 返回非数组结构",
        )

    raw_count = len(data)
    new_cutoff = now_utc - timedelta(hours=window_hours)
    candidates: list[tuple[int, float, dict[str, Any], FeedItem]] = []
    dropped_noise = 0

    for ev in data:
        if not isinstance(ev, dict):
            continue
        title = clean_html(str(ev.get("title") or ""), max_len=0)
        slug = str(ev.get("slug") or "").strip()
        if not title or not slug or POLYMARKET_NOISE_TITLE_RE.search(title):
            dropped_noise += 1
            continue

        tag_slugs = {
            str(t.get("slug") or "").strip().lower()
            for t in (ev.get("tags") or [])
            if isinstance(t, dict) and t.get("slug")
        }
        if tag_slugs & POLYMARKET_DENY_TAGS or not (tag_slugs & POLYMARKET_ALLOW_TAGS):
            dropped_noise += 1
            continue

        try:
            vol_24h = float(ev.get("volume24hr") or 0.0)
            liquidity = float(ev.get("liquidity") or 0.0)
        except (TypeError, ValueError):
            vol_24h, liquidity = 0.0, 0.0

        if vol_24h < min_vol_24h or liquidity < min_vol_24h:
            dropped_noise += 1
            continue

        markets = ev.get("markets") or []
        lead_label, lead_prob, lead_delta, max_abs_delta = _extract_polymarket_lead(markets)
        created_dt = parse_datetime_value(str(ev.get("createdAt") or ev.get("startDate") or ""))
        is_new = created_dt is not None and created_dt >= new_cutoff
        is_swing = max_abs_delta >= swing_threshold

        tier = 1 if (is_swing or is_new) else 0
        delta_pct = lead_delta * 100.0
        delta_str = f"{delta_pct:+.1f}% 24h"
        lead_clean = sanitize_md_inline(clean_html(lead_label, max_len=45))
        meta: list[str] = [
            f"Lead: {lead_clean} {lead_prob * 100:.1f}% ({delta_str})",
            f"24h Vol: {_format_usd_compact(vol_24h)}",
        ]
        signals: list[str] = []
        if is_swing:
            signals.append(f"Odds Swing (max Δ{max_abs_delta * 100:.1f}%)")
        if is_new:
            signals.append("New Market (24h)")
        if signals:
            meta.append(f"Signal: {', '.join(signals)}")

        matched_tags = sorted(tag_slugs & POLYMARKET_ALLOW_TAGS)[:3]
        if matched_tags:
            meta.append(f"Tags: {', '.join(matched_tags)}")

        link = f"https://polymarket.com/event/{slug}"
        summary = clean_html(str(ev.get("description") or ""), max_len=140)
        item = FeedItem(
            title=title,
            link=link,
            summary=summary,
            published=format_local_dt(created_dt, tz, fallback="Active Market"),
            source=src["name"],
            category=src["category"],
            meta=meta,
        )
        candidates.append((tier, vol_24h, ev, item))

    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    selected = candidates[:top_k]
    items = [row[3] for row in selected]
    tier1_count = sum(1 for row in selected if row[0] == 1)

    return SourceResult(
        source_id=src["id"],
        num=src["num"],
        name=src["name"],
        category=src["category"],
        ok=True,
        items=items,
        note=(
            f"API 返回 {raw_count} 条，过滤噪音/低流动性 {dropped_noise} 条，"
            f"混合入选 Top {len(items)}（异动/新上线 {tier1_count} 条）"
        ),
    )


def parse_hf_papers(src: dict[str, str], raw_bytes: bytes, tz: Any, top_k: int = 15) -> SourceResult:
    try:
        data = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        return SourceResult(
            source_id=src["id"],
            num=src["num"],
            name=src["name"],
            category=src["category"],
            ok=False,
            error=f"JSON 解析失败: {exc}",
            note=f"JSON 解析失败: {exc}",
        )

    if not isinstance(data, list):
        return SourceResult(
            source_id=src["id"],
            num=src["num"],
            name=src["name"],
            category=src["category"],
            ok=False,
            error="API 返回非数组结构",
            note="API 返回非数组结构",
        )

    raw_count = len(data)

    def sort_key(entry: dict[str, Any]) -> int:
        paper = entry.get("paper") or {}
        try:
            return int(paper.get("upvotes") or 0)
        except (TypeError, ValueError):
            return 0

    ranked = sorted(
        [e for e in data if isinstance(e, dict)],
        key=sort_key,
        reverse=True,
    )[:top_k]

    items: list[FeedItem] = []
    for entry in ranked:
        paper = entry.get("paper") or {}
        paper_id = str(paper.get("id") or "").strip()
        title = clean_html(str(entry.get("title") or paper.get("title") or ""), max_len=0)
        if not paper_id or not title:
            continue
        link = f"https://huggingface.co/papers/{paper_id}"
        upvotes = sort_key(entry)
        num_comments = entry.get("numComments")
        org_obj = entry.get("organization") or {}
        org_name = str(org_obj.get("fullname") or org_obj.get("name") or "").strip()
        github_repo = str(paper.get("githubRepo") or "").strip()
        github_stars = paper.get("githubStars")
        pub_dt = parse_datetime_value(
            str(paper.get("submittedOnDailyAt") or entry.get("publishedAt") or "")
        )
        summary = clean_html(str(entry.get("summary") or paper.get("summary") or ""), max_len=200)

        meta: list[str] = [f"Upvotes: {upvotes}"]
        if num_comments is not None:
            meta.append(f"Comments: {num_comments}")
        if org_name:
            meta.append(f"Org: {org_name}")
        extra_links: list[str] = []
        if github_repo:
            star_str = f" ({github_stars}★)" if github_stars is not None else ""
            meta.append(f"[GitHub{star_str}]({github_repo})")
            extra_links.append(github_repo)

        items.append(
            FeedItem(
                title=title,
                link=link,
                summary=summary,
                published=format_local_dt(pub_dt, tz),
                source=src["name"],
                category=src["category"],
                meta=meta,
                extra_links=extra_links,
            )
        )

    return SourceResult(
        source_id=src["id"],
        num=src["num"],
        name=src["name"],
        category=src["category"],
        ok=True,
        items=items,
        note=f"API 返回 {raw_count} 篇，按 Upvotes 取 Top {len(items)}",
    )


def parse_hn_algolia(src: dict[str, str], raw_bytes: bytes, tz: Any, primary_err: str) -> SourceResult:
    try:
        payload = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        msg = f"主源失败({primary_err})；Algolia 兜底 JSON 解析失败: {exc}"
        return SourceResult(src["id"], src["num"], src["name"], src["category"], False, error=msg, note=msg)

    hits = payload.get("hits") if isinstance(payload, dict) else None
    if not isinstance(hits, list):
        msg = f"主源失败({primary_err})；Algolia 兜底返回结构异常"
        return SourceResult(src["id"], src["num"], src["name"], src["category"], False, error=msg, note=msg)

    raw_count = len(hits)
    items: list[FeedItem] = []
    dropped_noise = 0
    for hit in hits:
        if not isinstance(hit, dict):
            continue
        title = clean_html(str(hit.get("title") or ""), max_len=0)
        obj_id = str(hit.get("objectID") or "").strip()
        if not title or not obj_id:
            dropped_noise += 1
            continue
        if HN_HIRING_RE.search(title):
            dropped_noise += 1
            continue
        comments_url = f"https://news.ycombinator.com/item?id={obj_id}"
        link = str(hit.get("url") or "").strip() or comments_url
        pts = hit.get("points")
        cmts = hit.get("num_comments")
        pub_dt = parse_datetime_value(str(hit.get("created_at") or ""))
        meta: list[str] = [
            f"Points: {pts if pts is not None else '?'} / Comments: {cmts if cmts is not None else '?'}",
            f"[HN Discussion]({comments_url})",
        ]
        items.append(
            FeedItem(
                title=title,
                link=link,
                summary="",
                published=format_local_dt(pub_dt, tz),
                source=src["name"],
                category=src["category"],
                meta=meta,
                extra_links=[comments_url],
            )
        )

    notes = [f"hnrss 降级至 Algolia 兜底（原始 {raw_count} 条）"]
    if dropped_noise:
        notes.append(f"去噪过滤 {dropped_noise} 条")
    return SourceResult(
        source_id=src["id"],
        num=src["num"],
        name=src["name"],
        category=src["category"],
        ok=True,
        items=items,
        note="，".join(notes),
    )


def fetch_one(
    src: dict[str, str],
    now_utc: datetime,
    window_hours: int,
    tz: Any,
    timeout: int,
) -> SourceResult:
    primary_timeout = min(timeout, 10) if src["id"] == "hn" else timeout
    accept_hdr = "application/json, */*;q=0.8" if src["kind"] == "json" else None
    try:
        raw_bytes = http_get(src["url"], timeout=primary_timeout, accept=accept_hdr)
    except Exception as exc:
        if isinstance(exc, urllib.error.HTTPError):
            msg = f"HTTP {exc.code}: {exc.reason}"
        elif isinstance(exc, urllib.error.URLError):
            msg = f"网络错误: {exc.reason}"
        elif isinstance(exc, TimeoutError):
            msg = f"请求超时 ({primary_timeout}s)"
        else:
            msg = f"异常: {type(exc).__name__}: {exc}"

        if src["id"] == "hn":
            try:
                fallback_bytes = http_get(HN_ALGOLIA_FALLBACK_URL, timeout=timeout)
                return parse_hn_algolia(src, fallback_bytes, tz=tz, primary_err=msg)
            except Exception as fb_exc:
                msg = f"{msg}；Algolia 兜底亦失败: {fb_exc}"

        return SourceResult(src["id"], src["num"], src["name"], src["category"], False, error=msg, note=msg)

    if src["kind"] == "json":
        if src["id"] == "polymarket":
            return parse_polymarket(src, raw_bytes, now_utc=now_utc, window_hours=window_hours, tz=tz)
        return parse_hf_papers(src, raw_bytes, tz=tz)
    return parse_rss_source(src, raw_bytes, now_utc=now_utc, window_hours=window_hours, tz=tz)


def mark_carryover(results: list[SourceResult], history_urls: set[str]) -> int:
    total_carryover = 0
    if not history_urls:
        return 0
    for res in results:
        for item in res.items:
            candidates = [item.link, *item.extra_links]
            if any(normalize_url(u) in history_urls for u in candidates if u):
                item.is_carryover = True
                total_carryover += 1
    return total_carryover


def render_markdown(
    results: list[SourceResult],
    now_local: datetime,
    tz_label: str,
    window_hours: int,
    history_files: list[str],
    total_carryover: int,
) -> str:
    date_str = now_local.strftime("%Y-%m-%d")
    time_str = now_local.strftime("%Y-%m-%d %H:%M")
    total_items = sum(len(r.items) for r in results)
    ok_count = sum(1 for r in results if r.ok)

    hist_note = f"对照历史文件：{', '.join(history_files)}" if history_files else "无历史文件可对照"

    lines: list[str] = [
        f"# {date_str}",
        "",
        (
            f"> **抓取时间**：{time_str} ({tz_label}) | "
            f"**时间窗口**：过去 {window_hours} 小时及当前在榜 | "
            f"**信源成功**：{ok_count}/{len(results)} | "
            f"**有效条目**：共 {total_items} 条（`[延续]` {total_carryover} 条；{hist_note}）"
        ),
        "",
        "## 信源抓取状态",
        "",
        "| 信源 | 赛道 | 状态 | 有效条目 | 延续条目 | 备注 |",
        "| :--- | :--- | :--- | ---: | ---: | :--- |",
    ]

    for r in results:
        status = "✅ 成功" if r.ok else "❌ 失败"
        carry_n = sum(1 for it in r.items if it.is_carryover)
        safe_note = r.note.replace("|", "\\|")
        lines.append(f"| {r.name} | {r.category} | {status} | {len(r.items)} | {carry_n} | {safe_note} |")

    lines.append("")
    lines.append("---")

    sections = [
        ("一、AI / 科技赛道", "AI/科技"),
        ("二、财经 / 投资赛道", "财经/投资"),
    ]
    for heading, cat in sections:
        lines.append("")
        lines.append(f"## {heading}")
        for r in results:
            if r.category != cat:
                continue
            lines.append("")
            lines.append(f"### {r.num}. {r.name}")
            if not r.ok:
                lines.append(f"- *抓取失败：{r.error}*")
                continue
            if not r.items:
                lines.append("- *时间窗口内无有效条目*")
                continue
            for it in r.items:
                prefix = "`[延续]` " if it.is_carryover else ""
                title_md = sanitize_md_inline(it.title)
                lines.append(f"- {prefix}**[{title_md}]({it.link})**")
                details: list[str] = [f"`{it.published}`"]
                if it.meta:
                    details.append(" | ".join(it.meta))
                if it.summary:
                    details.append(it.summary)
                lines.append(f"  - {' | '.join(details)}")

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch and clean Daily Alpha 9 sources and write {YYYY-MM-DD}.md."
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help=(
            "Workspace/studio root directory; raw pool is written to "
            "<output-dir>/daily-alpha/raw/{YYYY-MM-DD}.md (default: current directory)."
        ),
    )
    parser.add_argument(
        "--tz",
        default="Asia/Shanghai",
        help="IANA timezone for benchmark date and timestamps (default: Asia/Shanghai).",
    )
    parser.add_argument(
        "--window-hours",
        type=int,
        default=25,
        help="Lookback window in hours for news RSS feeds (default: 25 = 24h + 1h buffer).",
    )
    parser.add_argument(
        "--history-days",
        type=int,
        default=2,
        help="Number of previous days' {YYYY-MM-DD}.md files to scan for [延续] soft-marking (default: 2).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=15,
        help="Per-source HTTP request timeout in seconds (default: 15).",
    )
    args = parser.parse_args()

    tz, tz_label = resolve_timezone(args.tz)
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(tz)
    date_str = now_local.strftime("%Y-%m-%d")

    base_output_dir = Path(args.output_dir).expanduser().resolve()
    alpha_dir = base_output_dir / "daily-alpha"
    raw_dir = alpha_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    output_path = raw_dir / f"{date_str}.md"
    top10_output_path = alpha_dir / f"{date_str}.md"

    history_urls, history_files = load_history_urls(
        raw_dir, base_output_dir, now_local, args.history_days
    )

    results_by_id: dict[str, SourceResult] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        future_map = {
            pool.submit(fetch_one, src, now_utc, args.window_hours, tz, args.timeout): src["id"]
            for src in SOURCES
        }
        for fut in concurrent.futures.as_completed(future_map):
            sid = future_map[fut]
            results_by_id[sid] = fut.result()

    ordered_results = [results_by_id[src["id"]] for src in SOURCES]
    total_carryover = mark_carryover(ordered_results, history_urls)

    markdown = render_markdown(
        ordered_results,
        now_local=now_local,
        tz_label=tz_label,
        window_hours=args.window_hours,
        history_files=history_files,
        total_carryover=total_carryover,
    )
    output_path.write_text(markdown, encoding="utf-8")

    summary = {
        "date": date_str,
        "timezone": tz_label,
        "output_path": str(output_path),
        "raw_output_path": str(output_path),
        "top10_output_path": str(top10_output_path),
        "output_bytes": len(markdown.encode("utf-8")),
        "sources_ok": sum(1 for r in ordered_results if r.ok),
        "sources_total": len(ordered_results),
        "total_items": sum(len(r.items) for r in ordered_results),
        "carryover_items": total_carryover,
        "history_files_scanned": history_files,
        "sources": [
            {
                "name": r.name,
                "category": r.category,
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
