"""Seed the dashboard with realistic demo data for FrameGen Studio.

Non-destructive: adds a NEW intelligence run (the dashboard always reads the
latest run), appends hook-bank / planner / scheduler rows, and reuses the
slides from the latest generated carousel as image thumbnails.

Run:  .venv/bin/python seed_demo.py
All rows are tagged (urls contain "demo", planner notes = "demo seed") so
they can be found and removed later.
"""

import glob
import json
import os
import random
import shutil
from datetime import date, datetime, timedelta, timezone

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=True)

import db
from db.connection import get_conn

random.seed(42)

TODAY = date.today()
NOW = datetime.now(timezone.utc)
ROOT = os.path.dirname(os.path.abspath(__file__))


# ── Reuse latest carousel slides as demo imagery ──────────────────────────────

def find_latest_carousel_job():
    out = os.path.join(ROOT, "carousel_gen", "out")
    jobs = [d for d in glob.glob(os.path.join(out, "*")) if glob.glob(os.path.join(d, "slide-01.png"))]
    if not jobs:
        return None, []
    latest = max(jobs, key=os.path.getmtime)
    slides = sorted(os.path.basename(f) for f in glob.glob(os.path.join(latest, "slide-??.png")))
    return os.path.basename(latest), slides


def copy_thumbs(job_id, slides, n=6):
    """Copy carousel slides into briefs/<today>/ so /briefs URLs serve them."""
    dest_dir = os.path.join(ROOT, "briefs", str(TODAY))
    os.makedirs(dest_dir, exist_ok=True)
    urls = []
    for i in range(n):
        src_name = slides[i % len(slides)]
        dest_name = f"demo-{i + 1:02d}.png"
        shutil.copyfile(
            os.path.join(ROOT, "carousel_gen", "out", job_id, src_name),
            os.path.join(dest_dir, dest_name),
        )
        urls.append(f"/briefs/{TODAY}/{dest_name}")
    return urls


# ── Competitor content (fake but sensible) ─────────────────────────────────────

COMPETITOR_CONTENT = {
    0: {
        "summary": (
            "Leans hard on speed-to-output messaging: one-click UGC ads, avatar presenters, "
            "bulk variations. High posting volume but shallow engagement per post — comments "
            "frequently ask why results look generic. Never mentions human review anywhere "
            "in the pipeline, which is the exact gap FrameGen's positioning attacks."
        ),
        "content_type": "reels",
        "posting_frequency": "5-6 posts/week",
        "top_format": "Avatar UGC demo reels",
        "top_hooks": [
            "We made 50 ad variations in 10 minutes",
            "Your competitors are already using AI actors",
            "This ad was made without a single human on camera",
        ],
        "content_patterns": [
            "Screen-recorded product demos with trending audio",
            "Before/after splits: brief in, finished ad out",
            "Volume claims (50 ads, 100 variations) as the main proof point",
            "Zero mention of editing, review, or brand guidelines",
        ],
        "posts": [
            ("We made 50 ad variations in 10 minutes.\nPick a product, pick an avatar, done.\nLink in bio.", 48200, 1840, "Reel"),
            ("Your competitors are already using AI actors.\nHere's what that means for your CAC.", 39400, 1210, "Reel"),
            ("This ad was made without a single human on camera.\nCan you tell?", 61800, 2350, "Reel"),
            ("POV: your whole Q4 creative calendar, generated on a Tuesday.", 28700, 960, "Reel"),
            ("Stop paying $2k per UGC video.\nDo this instead.", 45100, 1520, "Reel"),
            ("New avatar drop. 40 new presenters, 32 languages.", 19300, 640, "Carousel"),
        ],
        "hooks": [
            ("We made 50 ad variations in 10 minutes", "save this", "Stat", 48200),
            ("Your competitors are already using AI actors", "link in bio", "Bold Claim", 39400),
            ("This ad was made without a single human on camera", "comment GUESS", "Question", 61800),
            ("Stop paying $2k per UGC video", "follow for more", "Bold Claim", 45100),
            ("POV: your whole Q4 creative calendar, generated on a Tuesday", "save this", "Story", 28700),
        ],
    },
    1: {
        "summary": (
            "Positions around avatar realism and enterprise trust — case studies, G2 badges, "
            "team features. Content is polished but corporate; engagement comes from feature "
            "launches, not education. Their audience skews B2B marketing teams rather than "
            "ecommerce founders, leaving the DTC education lane open."
        ),
        "content_type": "mixed",
        "posting_frequency": "3-4 posts/week",
        "top_format": "Feature launch walkthroughs",
        "top_hooks": [
            "Your team is sitting on 100 hours of unrecorded video",
            "We tested our avatars against real presenters. Watch",
            "Localization used to take 6 weeks. Now it's 6 minutes",
        ],
        "content_patterns": [
            "Launch-day walkthroughs with captions and chapters",
            "Enterprise social proof: logos, G2 badges, case-study clips",
            "Side-by-side realism tests against real footage",
            "Educational content is thin — mostly product-led",
        ],
        "posts": [
            ("Your team is sitting on 100 hours of unrecorded video.\nTurn docs into talking-head video in minutes.", 22400, 730, "Reel"),
            ("We tested our avatars against real presenters.\nWatch people fail to spot the difference.", 54600, 2100, "Reel"),
            ("Localization used to take 6 weeks. Now it's 6 minutes.\n32 languages, same presenter.", 31200, 1080, "Reel"),
            ("How Shopify brands use avatar video for product FAQs.", 15800, 490, "Carousel"),
            ("New: PowerPoint to video. Upload a deck, get a narrated walkthrough.", 12100, 380, "Reel"),
            ("The 4 avatar mistakes that make your video look AI-generated.", 27900, 870, "Carousel"),
        ],
        "hooks": [
            ("Your team is sitting on 100 hours of unrecorded video", "link in bio", "Stat", 22400),
            ("We tested our avatars against real presenters. Watch", "comment RESULTS", "Controversy", 54600),
            ("Localization used to take 6 weeks. Now it's 6 minutes", "save this", "Stat", 31200),
            ("The 4 avatar mistakes that make your video look AI-generated", "save this", "How-To", 27900),
        ],
    },
    2: {
        "summary": (
            "Fully automated ad-generation pitch aimed at performance marketers. Strong hooks, "
            "aggressive claims, heavy meme usage. Weakness: output quality complaints are "
            "visible in comments and they never show the raw-vs-final gap — a proof-of-quality "
            "opportunity FrameGen can own with human-in-the-loop showcases."
        ),
        "content_type": "reels",
        "posting_frequency": "4-5 posts/week",
        "top_format": "Meme-style performance marketing reels",
        "top_hooks": [
            "Media buyers are quietly replacing their creative team with this",
            "We spent $100k testing AI ads so you don't have to",
            "Why your winning ad dies after 2 weeks",
        ],
        "content_patterns": [
            "Meme formats repurposed for media-buyer pain points",
            "Spend numbers in hooks ($100k tested, $1M scaled)",
            "Fast cuts, subtitle-first editing, no polish",
            "Comments show quality complaints going unanswered",
        ],
        "posts": [
            ("Media buyers are quietly replacing their creative team with this.\nAnd the CFO loves it.", 71300, 2680, "Reel"),
            ("We spent $100k testing AI ads so you don't have to.\nHere are the 3 formats that printed.", 58900, 2240, "Reel"),
            ("Why your winning ad dies after 2 weeks.\nAnd how to resurrect it with 20 variations.", 43700, 1490, "Reel"),
            ("UGC agencies hate this one trick.", 36500, 1170, "Reel"),
            ("Your ad account doesn't need more budget.\nIt needs more creative. Here's the math.", 29800, 950, "Carousel"),
            ("3 AI ad formats that outperformed human UGC in our tests.", 24600, 800, "Carousel"),
        ],
        "hooks": [
            ("Media buyers are quietly replacing their creative team with this", "follow for more", "Controversy", 71300),
            ("We spent $100k testing AI ads so you don't have to", "save this", "Stat", 58900),
            ("Why your winning ad dies after 2 weeks", "comment AD", "Question", 43700),
            ("Your ad account doesn't need more budget. It needs more creative", "save this", "Bold Claim", 29800),
            ("3 AI ad formats that outperformed human UGC in our tests", "save this", "How-To", 24600),
        ],
    },
    3: {
        "summary": (
            "Creator-first editing tool with the strongest organic reach of the set. Content "
            "teaches editing and hook craft, then soft-sells the app. Very good at trend "
            "surfing; almost nothing for ecommerce product video specifically, so their "
            "audience overlap with FrameGen is partial."
        ),
        "content_type": "reels",
        "posting_frequency": "6-7 posts/week",
        "top_format": "Editing tutorial reels",
        "top_hooks": [
            "Your video isn't boring. Your first 3 seconds are",
            "The caption style that doubled our watch time",
            "Delete these 4 things from your reels immediately",
        ],
        "content_patterns": [
            "Teach-first content: hooks, captions, pacing tutorials",
            "App demo hidden in the last 20% of each reel",
            "Consistent branded caption style as a signature",
            "Daily posting with trend-reactive topics",
        ],
        "posts": [
            ("Your video isn't boring. Your first 3 seconds are.\nFix the open, fix the reel.", 88200, 3410, "Reel"),
            ("The caption style that doubled our watch time.\nSteal the exact settings.", 64100, 2490, "Reel"),
            ("Delete these 4 things from your reels immediately.", 52800, 1930, "Reel"),
            ("How we script a hook in 90 seconds. Full process.", 41500, 1380, "Reel"),
            ("Trending audio is not a strategy.\nHere's what to do instead.", 37900, 1260, "Reel"),
            ("The 5 caption fonts that stop the scroll (tested on 2M views).", 33400, 1050, "Carousel"),
        ],
        "hooks": [
            ("Your video isn't boring. Your first 3 seconds are", "follow for more", "Bold Claim", 88200),
            ("The caption style that doubled our watch time", "save this", "Stat", 64100),
            ("Delete these 4 things from your reels immediately", "save this", "How-To", 52800),
            ("Trending audio is not a strategy", "comment WHY", "Controversy", 37900),
        ],
    },
}


WEEKLY_BRIEF = {
    "tldr": (
        "Competitors doubled down on speed-and-volume messaging this week — 50 ads in 10 minutes, "
        "creative calendars in a day — while their comment sections fill with complaints about "
        "generic output. Nobody in the set names human review as part of their process. That gap "
        "is FrameGen's whole positioning: this week, publish proof-of-quality content that shows "
        "the raw AI output next to the directed final, and say out loud who made the difference."
    ),
    "key_findings": [
        "All four competitors lead with volume claims (50 variations, 100 hours saved) — none lead with output quality, and comment sections show buyers noticing.",
        "Avatar realism side-by-sides are the highest-engagement format of the week (54K+ plays) — audiences want proof, not promises.",
        "Editing-education content (hooks, captions, pacing) consistently outperforms product demos 2:1 on plays across the set.",
        "Spend-number hooks ('we spent $100k testing') pull the strongest saves — specificity is doing the work, not the budget.",
        "Nobody is serving ecommerce product video specifically — competitor content splits between generic UGC ads and B2B enterprise video.",
    ],
    "trending_hooks": [
        "We tested our avatars against real presenters. Watch people fail to spot the difference",
        "We spent $100k testing AI ads so you don't have to",
        "Your video isn't boring. Your first 3 seconds are",
        "Media buyers are quietly replacing their creative team with this",
    ],
    "opportunity_gaps": [
        "Raw-vs-directed comparisons: show the same product brief run through DIY AI and through FrameGen's directed process — nobody in the set shows their failures.",
        "Ecommerce-specific product video education — competitors teach generic reels craft, not product photography direction.",
        "Human-in-the-loop as a feature, not an apology: name the person who art-directs each shot; no competitor can copy this without breaking their automation pitch.",
        "Credit-burn empathy content: speak to founders who already wasted budget on DIY AI tools — competitors can't address this without indicting themselves.",
    ],
    "trending_tools": [
        {"name": "Higgsfield", "use_case": "Product-consistent image generation for carousel campaigns", "framing": "Powerful for locked brand palettes — but only with a human writing the shot list."},
        {"name": "ElevenLabs", "use_case": "Voiceover for product reels in 30+ languages", "framing": "Great for localization passes; scripts still need a founder's voice, not a template."},
        {"name": "Runway Gen-4", "use_case": "Short product motion loops from stills", "framing": "Competitors use it raw; the difference shows. Direct every shot."},
    ],
}

CAROUSEL_IDEAS = [
    {
        "title": "The $400 credit burn: anatomy of a DIY AI product shoot",
        "hook": "You didn't waste money on AI. You wasted it on undirected AI.",
        "content_type": "pain-led",
        "description": "Walk through a real (anonymized) DIY attempt: the prompts, the credits, the off-brand results — then diagnose the missing ingredient at each step. Empathy first, no tool-bashing.",
        "slides": [
            "Hook: You didn't waste money on AI. You wasted it on undirected AI.",
            "The setup: 1 perfume product, $400 in credits, 3 tools",
            "Attempt 1: generic prompt, catalog-looking result",
            "Attempt 2: style words added, palette drifted off-brand",
            "Attempt 3: model shots — six fingers, wrong bottle",
            "What was missing: a shot list, a palette lock, an editor",
            "CTA: This is the part we do with you, not for you",
        ],
        "inspired_by": "quality complaints under competitor volume-claim posts",
    },
    {
        "title": "Raw output vs directed output: same product, same tool",
        "hook": "Same tool. Same product. One had a human directing it.",
        "content_type": "project-showcase",
        "description": "Side-by-side reveal carousel: undirected generation on the left, FrameGen-directed frame on the right, for 4 shot types. Ends with the full campaign grid.",
        "slides": [
            "Hook: Same tool. Same product. One had a human directing it.",
            "Shot 1 — catalog: raw vs directed",
            "Shot 2 — lifestyle scene: raw vs directed",
            "Shot 3 — model interaction: raw vs directed",
            "Shot 4 — detail macro: raw vs directed",
            "The full campaign grid, palette locked",
            "CTA: Good AI video is not fast. It's strategic.",
        ],
        "inspired_by": "avatar realism side-by-side format (54K plays this week)",
    },
    {
        "title": "One task, one tool: locking a palette across 20 images",
        "hook": "Your AI images drift off-brand by image four. Here's the fix.",
        "content_type": "tools-process",
        "description": "Scoped tool tip: exactly how we lock 3 HEX values across a whole campaign in Higgsfield — settings, reference frames, and where a human still checks every frame.",
        "slides": [
            "Hook: Your AI images drift off-brand by image four. Here's the fix.",
            "Why palettes drift: every generation resamples style",
            "Step 1: reference frame with your 3 HEX values",
            "Step 2: image-to-image, not text-to-image, for slides 2+",
            "Step 3: the 10-second human check per frame (what we look for)",
            "Result: 20 frames, one palette, zero drift",
            "CTA: Save this for your next campaign",
        ],
        "inspired_by": "editing-education content outperforming demos 2:1",
    },
]

HOOK_BANK = [
    ("Stop hiring photographers for every product drop", "Stop VERBing X for every Y", "Contrarian", "ecommerce", 412000, "@dtc.creative", "https://instagram.com/reel/demo-hb-01/"),
    ("I tested every AI product photo tool for 30 days", "I tested every X for NUMBER days", "Story", "AI tools", 287000, "@ai.playbook", "https://instagram.com/reel/demo-hb-02/"),
    ("5 mistakes brands make with AI product video", "NUMBER mistakes X make with Y", "Listicle", "ecommerce", 254000, "@brandfuel", "https://instagram.com/reel/demo-hb-03/"),
    ("Your product photos are why your ads don't convert", "Your X is why your Y doesn't Z", "Bold Claim", "ecommerce", 231000, "@dtc.creative", "https://instagram.com/reel/demo-hb-04/"),
    ("How we shot a full campaign without a studio", "How we did X without Y", "How-To", "beauty", 198000, "@glowlab.studio", "https://instagram.com/reel/demo-hb-05/"),
    ("The $12k product shoot vs the $200 one — guess which is AI", "The $X vs the $Y — guess which is Z", "Question", "beauty", 176000, "@glowlab.studio", "https://instagram.com/reel/demo-hb-06/"),
    ("Nobody tells you this about AI-generated models", "Nobody tells you this about X", "Curiosity", "AI tools", 154000, "@ai.playbook", "https://instagram.com/reel/demo-hb-07/"),
    ("We deleted our entire content calendar. Here's what we post now", "We deleted our entire X. Here's what we do now", "Story", "content strategy", 143000, "@founder.notes", "https://instagram.com/reel/demo-hb-08/"),
    ("93% of AI product images fail this one brand test", "NUMBER% of X fail this one Y test", "Stat", "AI tools", 121000, "@brandfuel", "https://instagram.com/reel/demo-hb-09/"),
    ("Why luxury brands will never tell you they use AI", "Why X will never tell you they Y", "Contrarian", "beauty", 98000, "@founder.notes", "https://instagram.com/reel/demo-hb-10/"),
]

PLANNER_ROTATION = [
    ("Reel",     "Raw vs directed: perfume campaign side-by-side reveal"),
    ("Carousel", "5 mistakes brands make with AI product video"),
    ("Story",    "Behind the scenes: art-directing today's shot list"),
    ("Reel",     "One-task tool tip: locking a palette across 20 images"),
    ("Static",   "Client quote card: 'It finally looks like OUR brand'"),
    ("Carousel", "The $400 credit burn: anatomy of a DIY AI shoot"),
    ("Reel",     "Founder POV: why good AI video is not fast"),
    ("Story",    "Poll: which frame was directed by a human?"),
    ("Reel",     "New AI tool test — with the human check named"),
    ("Carousel", "Same tool, same product: what direction changes"),
    ("Static",   "Before/after grid: undirected vs FrameGen"),
    ("Story",    "Q&A: what we actually do in the loop"),
    ("Reel",     "Diagnosing an off-brand AI image in 30 seconds"),
    ("Carousel", "Ecommerce product video: shot list template"),
]

SCHEDULED_POSTS = [
    {
        "hook_text": "Same tool. Same product. One had a human directing it.",
        "angle": "Raw vs directed side-by-side for the mirror perfume campaign — proof of quality over speed",
        "cta": "save",
        "caption": (
            "Same tool. Same product. One had a human directing it.\n\n"
            "Left: one-line prompt, default settings, first output.\n"
            "Right: shot list, palette locked to 3 HEX values, image-to-image from a reference frame, "
            "and a 10-second human check before it shipped.\n\n"
            "The tool didn't change. The direction did.\n\n"
            "Good AI video is not fast. It's strategic.\n\n"
            "Save this for your next product drop.\n\n"
            "#aiproductphotography #ecommercebrand #productphotography #aivideo #dtcbrand"
        ),
        "offset_days": -1, "hour": 9, "status": "posted", "slide": 0,
    },
    {
        "hook_text": "You didn't waste money on AI. You wasted it on undirected AI.",
        "angle": "Empathy post for founders who burned credits on DIY AI tools — diagnose, don't blame",
        "cta": "comment",
        "caption": (
            "You didn't waste money on AI. You wasted it on undirected AI.\n\n"
            "Every founder we talk to has the same story: $300-500 in credits, "
            "a folder of images that almost work, and a product that still looks off-brand.\n\n"
            "The tools are fine. What was missing:\n"
            "— a shot list before generating\n"
            "— a locked palette (3 HEX values, not 'aesthetic')\n"
            "— a human checking every frame against the brand\n\n"
            "That's the part that doesn't automate.\n\n"
            "Been there? Tell us which tool ate your budget.\n\n"
            "#aiforecommerce #dtcfounder #productcontent #aitools"
        ),
        "offset_days": 2, "hour": 9, "status": "scheduled", "slide": 1,
    },
    {
        "hook_text": "Your AI images drift off-brand by image four. Here's the fix.",
        "angle": "Scoped tool tip: palette locking workflow in Higgsfield, human check named",
        "cta": "save",
        "caption": (
            "Your AI images drift off-brand by image four. Here's the fix.\n\n"
            "Palette drift is the #1 reason AI campaigns look inconsistent. "
            "Every text-to-image generation resamples style from scratch.\n\n"
            "The workflow we use:\n"
            "1. Build one reference frame with your exact 3 HEX values\n"
            "2. Generate slides 2+ as image-to-image from that reference\n"
            "3. Human check per frame: palette, product fidelity, hands\n\n"
            "20 frames, one palette, zero drift.\n\n"
            "Save this for your next campaign.\n\n"
            "#higgsfield #aiworkflow #ecommercecontent #brandconsistency"
        ),
        "offset_days": 5, "hour": 18, "status": "scheduled", "slide": 2,
    },
]


# ── Seeding ────────────────────────────────────────────────────────────────────

def seed_intelligence(conn, handles, thumbs):
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO runs (run_at, brief_date, competitors_analyzed) VALUES (%s, %s, %s) RETURNING id",
                (NOW, TODAY, len(handles)),
            )
            run_id = cur.fetchone()[0]

            comp_ids = {}
            for handle, name, url in handles:
                cur.execute(
                    "INSERT INTO competitors (handle, name, instagram_url) VALUES (%s, %s, %s) "
                    "ON CONFLICT (handle) DO UPDATE SET name = EXCLUDED.name RETURNING id",
                    (handle, name, url),
                )
                comp_ids[handle] = cur.fetchone()[0]

            thumb_i = 0
            for idx, (handle, name, url) in enumerate(handles):
                content = COMPETITOR_CONTENT[idx % len(COMPETITOR_CONTENT)]
                comp_id = comp_ids[handle]

                cur.execute(
                    "INSERT INTO competitor_analyses (run_id, competitor_id, summary, content_type, "
                    "posting_frequency, top_format, top_hooks, content_patterns) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, comp_id, content["summary"], content["content_type"],
                     content["posting_frequency"], content["top_format"],
                     json.dumps(content["top_hooks"]), json.dumps(content["content_patterns"])),
                )

                for p_i, (caption, plays, likes, post_type) in enumerate(content["posts"]):
                    short_code = f"demo-{handle[:8]}-{p_i}"
                    post_url = f"https://instagram.com/p/{short_code}/"
                    thumb = thumbs[thumb_i % len(thumbs)]
                    thumb_i += 1
                    cur.execute(
                        "INSERT INTO posts (run_id, competitor_id, post_url, short_code, caption, "
                        "likes, comments, plays, post_type, thumbnail_url, posted_at) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (run_id, comp_id, post_url, short_code, caption,
                         likes, int(likes * 0.06), plays, post_type, thumb,
                         NOW - timedelta(days=random.randint(1, 7), hours=random.randint(0, 20))),
                    )

                for h_i, (text, cta, hook_type, plays) in enumerate(content["hooks"]):
                    post_url = f"https://instagram.com/p/demo-{handle[:8]}-{h_i}/"
                    cur.execute(
                        "INSERT INTO hooks (run_id, competitor_id, post_url, text, cta, hook_type, plays) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (run_id, comp_id, post_url, text, cta, hook_type, plays),
                    )

            for handle, tool in zip([h for h, _, _ in handles], WEEKLY_BRIEF["trending_tools"]):
                cur.execute(
                    "INSERT INTO tools (run_id, competitor_id, name, use_case, context) VALUES (%s,%s,%s,%s,%s)",
                    (run_id, comp_ids[handle], tool["name"], tool["use_case"], tool["framing"]),
                )

            cur.execute(
                "INSERT INTO weekly_briefs (run_id, brief_date, tldr, key_findings, trending_hooks, "
                "opportunity_gaps, trending_tools, competitors_count) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (run_id, TODAY, WEEKLY_BRIEF["tldr"],
                 json.dumps(WEEKLY_BRIEF["key_findings"]),
                 json.dumps(WEEKLY_BRIEF["trending_hooks"]),
                 json.dumps(WEEKLY_BRIEF["opportunity_gaps"]),
                 json.dumps(WEEKLY_BRIEF["trending_tools"]),
                 len(handles)),
            )
            brief_id = cur.fetchone()[0]

            for idea in CAROUSEL_IDEAS:
                cur.execute(
                    "INSERT INTO carousel_ideas (brief_id, title, hook, content_type, description, slides, inspired_by) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (brief_id, idea["title"], idea["hook"], idea["content_type"],
                     idea["description"], json.dumps(idea["slides"]), idea["inspired_by"]),
                )
    print(f"Intelligence: run {run_id}, {len(handles)} competitors, brief + {len(CAROUSEL_IDEAS)} carousel ideas")


def seed_hook_bank():
    n = 0
    for hook_text, template, hook_type, niche, views, creator, url in HOOK_BANK:
        saved = db.save_hook_bank_entry({
            "hook_text": hook_text, "template": template, "hook_type": hook_type,
            "niche": niche, "view_count": views, "creator_handle": creator, "url": url,
        })
        n += bool(saved)
    print(f"Hook bank: {n} hooks")


def seed_planner():
    first = TODAY.replace(day=1)
    next_month = (first + timedelta(days=32)).replace(day=1)
    n = 0
    d = first
    i = 0
    while d < next_month:
        idea_type, text = PLANNER_ROTATION[i % len(PLANNER_ROTATION)]
        if db.create_planner_idea(str(d), text, idea_type, "demo seed"):
            n += 1
        d += timedelta(days=1)
        i += 1
    print(f"Planner: {n} ideas ({first} → {next_month - timedelta(days=1)})")


def seed_scheduler(job_id, slides):
    n = 0
    for post in SCHEDULED_POSTS:
        when = datetime.combine(TODAY + timedelta(days=post["offset_days"]),
                                datetime.min.time(), tzinfo=timezone.utc).replace(hour=post["hour"])
        media = None
        if job_id and slides:
            media = f"/carousel-output/{job_id}/{slides[post['slide'] % len(slides)]}"
        saved = db.save_scheduled_post({
            "hook_text": post["hook_text"],
            "angle": post["angle"],
            "cta": post["cta"],
            "caption": post["caption"],
            "account_id": "demo-account",
            "account_label": "framegen.studio",
            "scheduled_for": when.isoformat(),
            "publish_now": False,
            "zernio_post_id": "demo",
            "status": post["status"],
            "media_url": media,
            "media_filename": os.path.basename(media) if media else None,
        })
        n += bool(saved)
    print(f"Scheduler: {n} posts")


def main():
    job_id, slides = find_latest_carousel_job()
    if job_id:
        thumbs = copy_thumbs(job_id, slides)
        print(f"Using carousel job {job_id} ({len(slides)} slides) for imagery")
    else:
        thumbs = [""]
        print("No carousel job found — thumbnails will show placeholders")

    from notion_db import get_competitors
    notion_comps = get_competitors()[:4]
    handles = [(c["handle"], c.get("name") or c["handle"], c.get("url") or "") for c in notion_comps if c.get("handle")]
    if not handles:
        raise SystemExit("No competitors available to attach demo data to")
    print("Competitors:", ", ".join("@" + h for h, _, _ in handles))

    conn = get_conn()
    if not conn:
        raise SystemExit("No DB connection")
    try:
        seed_intelligence(conn, handles, thumbs)
    finally:
        conn.close()

    seed_hook_bank()
    seed_planner()
    seed_scheduler(job_id, slides)
    print("Done. Hard-refresh the dashboard.")


if __name__ == "__main__":
    main()
