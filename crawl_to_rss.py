import asyncio
import hashlib
import re
from datetime import datetime, timezone
from email.utils import format_datetime
from urllib.parse import urljoin, urlparse
from xml.sax.saxutils import escape

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

TARGETS = [
    {"name": "HuggingFace Trending Spaces", "url": "https://huggingface.co/spaces"},
    {"name": "HuggingFace Trending Models", "url": "https://huggingface.co/models?sort=trending"},
    {"name": "HuggingFace Abliterated Models", "url": "https://huggingface.co/models?search=abliterated&sort=trending"},
    {"name": "HuggingFace Uncensored Models", "url": "https://huggingface.co/models?search=uncensored&sort=trending"},
    {"name": "OpenRouter Models", "url": "https://openrouter.ai/models"},
    {"name": "Models.dev LLM Directory", "url": "https://models.dev/"},
    {"name": "There's An AI For That", "url": "https://theresanaiforthat.com/just-launched/"},
    {"name": "PapersWithCode Latest", "url": "https://paperswithcode.com/latest"},
    {"name": "Exploit-DB", "url": "https://www.exploit-db.com/"},
    {"name": "CXSecurity Exploits", "url": "https://cxsecurity.com/exploit/"},
    {"name": "Packet Storm Security", "url": "https://packetstormsecurity.com/files/"},
]

RELEVANCE_RE = re.compile(
    r"\b(ai|llm|gpt|claude|gemini|deepseek|qwen|comfyui|flux|sora|veo|kling|wan2|"
    r"uncensored|abliterated|heretic|gguf|ollama|open[- ]?source|free|api|token|credit|trial|"
    r"jailbreak|prompt injection|pentest|exploit|cve-\d{4}-\d+|0day|zero[- ]?day|rce|lpe|ssrf|"
    r"bug bounty|red[- ]?team|mcp|agent|workflow|script|bypass|poc|"
    r"camera|cctv|hikvision|iot|firmware|flipper|android|ios|termux|nethunter|router|wifi|wpa3|vpn)\b",
    re.I,
)

SKIP_URL_RE = re.compile(
    r"(login|signup|register|pricing|about|terms|privacy|contact|careers|cookie|twitter\.com/intent|facebook\.com/sharer)",
    re.I,
)

MAX_ITEMS = 60
PROXY_URL = None


def extract_links_from_markdown(md_text: str, base_url: str, source_name: str):
    items = []
    for match in re.finditer(r"\[([^\[\]]{15,180})\]\((https?://[^)\s]+|/[^)\s]+)\)", md_text or ""):
        title = re.sub(r"\s+", " ", match.group(1)).strip(" -|•*")
        raw_link = match.group(2).strip()
        link = urljoin(base_url, raw_link)

        if len(title) < 16 or SKIP_URL_RE.search(link):
            continue
        if urlparse(link).scheme not in ("http", "https"):
            continue
        if not RELEVANCE_RE.search(title) and not RELEVANCE_RE.search(link):
            continue

        start = max(0, match.start() - 120)
        end = min(len(md_text), match.end() + 260)
        snippet = re.sub(r"\s+", " ", md_text[start:end]).strip()

        items.append({
            "id": hashlib.sha256(link.encode("utf-8")).hexdigest()[:16],
            "title": f"[{source_name}] {title[:180]}",
            "link": link,
            "description": snippet[:600],
            "pubDate": datetime.now(timezone.utc),
        })
    return items


async def main():
    browser_cfg = BrowserConfig(
        headless=True,
        enable_stealth=True,
        proxy=PROXY_URL,
        verbose=False,
    )
    run_cfg = CrawlerRunConfig(
        scan_full_page=True,
        wait_until="domcontentloaded",
        page_timeout=45000,
    )

    collected = {}
    async with AsyncWebCrawler(config=browser_cfg) as crawler:
        for target in TARGETS:
            print(f"[+] Crawling {target['name']} ({target['url']}) ...")
            try:
                res = await crawler.arun(url=target["url"], config=run_cfg)
                md = res.markdown or ""
                found = extract_links_from_markdown(md, target["url"], target["name"])
                for it in found[:8]:
                    collected[it["link"]] = it
                print(f"    -> extracted {len(found)} matching links")
            except Exception as e:
                print(f"    [!] Failed {target['name']}: {e}")

    items = list(collected.values())[:MAX_ITEMS]
    now_rfc = format_datetime(datetime.now(timezone.utc))

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0">',
        "  <channel>",
        "    <title>Crawl4AI Deep Web Radar</title>",
        "    <link>https://github.com/nizila/crawl-ai-radar</link>",
        "    <description>Automated Crawl4AI feed for AI tools, models.dev, free APIs, uncensored models, CXSecurity exploits and security</description>",
        f"    <lastBuildDate>{escape(now_rfc)}</lastBuildDate>",
    ]
    for it in items:
        lines.append("    <item>")
        lines.append(f"      <title>{escape(it['title'])}</title>")
        lines.append(f"      <link>{escape(it['link'])}</link>")
        lines.append(f'      <guid isPermaLink="true">{escape(it["link"])}</guid>')
        lines.append(f"      <pubDate>{escape(format_datetime(it['pubDate']))}</pubDate>")
        lines.append(f"      <description>{escape(it['description'])}</description>")
        lines.append("    </item>")
    lines.append("  </channel>")
    lines.append("</rss>")

    with open("crawl-ai-radar.xml", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Saved {len(items)} items to crawl-ai-radar.xml")


if __name__ == "__main__":
    asyncio.run(main())
