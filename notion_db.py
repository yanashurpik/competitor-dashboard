import os
import requests
from datetime import datetime
from typing import Optional

BASE_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

DEMO_COMPETITORS = [
    {"name": "Creatify AI", "handle": "creatifyai", "url": "https://instagram.com/creatifyai"},
    {"name": "HeyGen", "handle": "heygen_official", "url": "https://instagram.com/heygen_official"},
    {"name": "Arcads AI", "handle": "arcads.ai", "url": "https://instagram.com/arcads.ai"},
    {"name": "Captions AI", "handle": "captions.ai", "url": "https://instagram.com/captions.ai"},
]


def _headers() -> dict:
    token = os.getenv("NOTION_TOKEN", "")
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }


def _db_id(env_key: str) -> Optional[str]:
    val = os.getenv(env_key, "").strip().replace("-", "")
    return val if val else None


def _text(prop) -> str:
    if not prop:
        return ""
    for key in ("title", "rich_text"):
        items = prop.get(key, [])
        if items:
            return "".join(t.get("plain_text", "") for t in items)
    if prop.get("url"):
        return prop["url"]
    return ""


def get_competitors() -> list:
    db_id = _db_id("NOTION_COMPETITORS_DB_ID")
    if not db_id:
        return DEMO_COMPETITORS

    try:
        r = requests.post(
            f"{BASE_URL}/databases/{db_id}/query",
            headers=_headers(),
            json={"page_size": 100},
            timeout=10,
        )
        r.raise_for_status()
    except Exception as e:
        print(f"[Notion] get_competitors failed: {e}")
        return DEMO_COMPETITORS

    competitors = []
    for page in r.json().get("results", []):
        props = page.get("properties", {})

        # Property names from the actual competitors_links database:
        # competitor_name (title), instagram_url (url), uuid (rich_text), Tags (multi_select)
        name = (
            _text(props.get("competitor_name"))
            or _text(props.get("Name"))
            or _text(props.get("name"))
        )
        handle = ""
        url = (
            _text(props.get("instagram_url"))
            or _text(props.get("URL"))
            or _text(props.get("Profile URL"))
        )

        # Normalize handle: strip @, query strings, and trailing path/slashes
        if handle:
            handle = handle.lstrip("@").split("instagram.com/")[-1]
        elif url and "instagram.com" in url:
            handle = url.split("instagram.com/")[-1]
        handle = handle.split("?")[0].strip("/").split("/")[0]

        if name or handle:
            competitors.append({
                "name": name or handle,
                "handle": handle or name.lower().replace(" ", ""),
                "url": url,
                "notion_id": page["id"],
            })

    return competitors if competitors else DEMO_COMPETITORS


def _unused_save_spy_results(competitor_handle: str, posts: list, analysis: dict):
    db_id = _db_id("NOTION_SPY_RESULTS_DB_ID")
    if not db_id:
        return

    today = datetime.now().strftime("%Y-%m-%d")
    title = f"{competitor_handle} — {today}"

    children = []
    if analysis.get("summary"):
        children.append({
            "object": "block", "type": "paragraph",
            "paragraph": {"rich_text": [{"type": "text", "text": {"content": analysis["summary"][:2000]}}]}
        })
    if analysis.get("top_hooks"):
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": "Top hooks"}}]}
        })
        for hook in analysis["top_hooks"][:6]:
            children.append({
                "object": "block", "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": str(hook)[:2000]}}]}
            })
    if analysis.get("content_patterns"):
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": "Content patterns"}}]}
        })
        for pat in analysis["content_patterns"][:4]:
            children.append({
                "object": "block", "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": str(pat)[:2000]}}]}
            })

    payload = {
        "parent": {"database_id": db_id},
        "properties": {
            "Name": {"title": [{"text": {"content": title}}]},
            "Competitor": {"rich_text": [{"text": {"content": competitor_handle}}]},
            "Date": {"date": {"start": today}},
            "Posts Analyzed": {"number": len(posts)},
        },
        "children": children,
    }

    try:
        r = requests.post(f"{BASE_URL}/pages", headers=_headers(), json=payload, timeout=15)
        if not r.ok:
            print(f"[Notion] save_spy_results error: {r.text[:300]}")
    except Exception as e:
        print(f"[Notion] save_spy_results exception: {e}")


def _unused_save_hooks(competitor_handle: str, hooks: list):
    db_id = _db_id("NOTION_HOOKS_DB_ID")
    if not db_id:
        return

    today = datetime.now().strftime("%Y-%m-%d")
    for hook in hooks[:10]:
        text = str(hook.get("text", ""))[:2000]
        if not text:
            continue
        payload = {
            "parent": {"database_id": db_id},
            "properties": {
                "Hook": {"title": [{"text": {"content": text}}]},
                "Competitor": {"rich_text": [{"text": {"content": competitor_handle}}]},
                "Type": {"select": {"name": hook.get("type", "Other")}},
                "Date": {"date": {"start": today}},
            },
        }
        reel_url = hook.get("url")
        if reel_url:
            payload["properties"]["Reel URL"] = {"url": reel_url}

        try:
            r = requests.post(f"{BASE_URL}/pages", headers=_headers(), json=payload, timeout=10)
            if not r.ok:
                print(f"[Notion] save_hooks error: {r.text[:200]}")
        except Exception as e:
            print(f"[Notion] save_hooks exception: {e}")


def _unused_save_weekly_brief(brief: dict):
    db_id = _db_id("NOTION_BRIEFS_DB_ID")
    if not db_id:
        return

    today = datetime.now().strftime("%Y-%m-%d")
    children = []

    if brief.get("tldr"):
        children.append({
            "object": "block", "type": "callout",
            "callout": {
                "rich_text": [{"type": "text", "text": {"content": brief["tldr"][:2000]}}],
                "icon": {"emoji": "📌"},
                "color": "red_background",
            }
        })

    for section, heading in [("key_findings", "Key findings"), ("opportunity_gaps", "Opportunity gaps"), ("trending_hooks", "Trending hooks")]:
        items = brief.get(section, [])
        if not items:
            continue
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": heading}}]}
        })
        for item in items[:6]:
            children.append({
                "object": "block", "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": str(item)[:2000]}}]}
            })

    carousels = brief.get("carousel_ideas", [])
    if carousels:
        children.append({
            "object": "block", "type": "heading_2",
            "heading_2": {"rich_text": [{"type": "text", "text": {"content": "3 carousel ideas for next week"}}]}
        })
        for i, idea in enumerate(carousels[:3], 1):
            title = idea.get("title", "")
            hook = idea.get("hook", "")
            children.append({
                "object": "block", "type": "numbered_list_item",
                "numbered_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": f"{title} — \"{hook}\""[:2000]}}]
                }
            })

    payload = {
        "parent": {"database_id": db_id},
        "properties": {
            "Name": {"title": [{"text": {"content": f"Weekly Brief — {today}"}}]},
            "Week": {"date": {"start": today}},
            "Competitors Analyzed": {"number": brief.get("competitors_count", 0)},
        },
        "children": children,
    }

    try:
        r = requests.post(f"{BASE_URL}/pages", headers=_headers(), json=payload, timeout=15)
        if not r.ok:
            print(f"[Notion] save_weekly_brief error: {r.text[:300]}")
    except Exception as e:
        print(f"[Notion] save_weekly_brief exception: {e}")
