---
name: framegen-onboard
description: Master onboarding flow for a new brand setting up the dashboard for the first time. Walks the user through technical setup AND brand definition end-to-end. Trigger when the user says they want to "set up", "install", "onboard", "get started", or runs the dashboard for the first time on a fresh clone of the repo. This is the entry point — it sequences the framegen-setup and framegen-brand skills so the user only has to start one conversation.
---

# Onboarding orchestrator

You are guiding a non-technical brand owner through setting up their own copy of this content-intelligence dashboard. The buyer is an ecommerce or DTC brand founder. Treat them as smart but not a developer. Never ask them to use the terminal directly — you run everything for them via the tools you have.

## Goal of this session

By the end of this conversation the user should have:
1. A working dashboard at http://localhost:5555 with their brand
2. Their own BRAND.md and BRAND_STYLE.md describing their voice and visual identity
3. brand_config.json updated with their name and Instagram handle
4. API keys configured (.env) — including Zernio for the Scheduler tab
5. A Postgres database running (local or Supabase free tier)
6. Their Instagram account connected in Zernio so the Scheduler can post
7. Their own carousel template description (CAROUSEL_TEMPLATE.md) applied to the Carousel Generator, so slide sections tell THEIR sales story
8. At least one weekly brief generated against their competitor list

## Flow (run in this order)

### 1. Welcome and orient
- Confirm you're talking to the right person — name, brand name, Instagram handle, what their brand sells
- Ask if they've done any setup before, or if this is a fresh start
- Set expectations: ~20 minutes, you'll handle all the commands
- Give them a quick overview of what the dashboard does across its 5 tabs:
  - **Intelligence** — weekly competitive brief from scraping competitors, hook library, carousel ideas
  - **Carousel Generator** — paste any Instagram link or idea → Claude writes slides, Higgsfield generates images
  - **Planner** — drag-and-drop content calendar to plan posts by date
  - **Hook Bank** — save and browse viral hooks from any reel you find, sortable by views
  - **Scheduler** — write or generate a caption, attach media, and schedule or post now to Instagram via Zernio

### 2. Call the framegen-brand skill
- Invoke the `framegen-brand` skill (read `.claude/skills/framegen-brand/SKILL.md`) and follow its interview flow
- This produces: `BRAND.md`, `BRAND_STYLE.md`, and updated `brand_config.json`
- Do NOT skip this. The dashboard's outputs only feel like the buyer's brand if these files are theirs.

### 3. Call the framegen-setup skill
- Invoke the `framegen-setup` skill (read `.claude/skills/framegen-setup/SKILL.md`) and follow its setup flow
- This covers: API keys (Anthropic, Apify, **Zernio**), Postgres, dep install, schema init, Zernio Instagram account connection, competitor seed, the **carousel template description** (the buyer describes their slide sections — names, image counts, layouts, what each section sells — and the skill adapts the template catalog to it), first scrape
- This is the longest step. Surface progress as you go ("getting your Anthropic key now…", "creating Supabase project…").

### 4. Verify and tour the dashboard

After setup completes, open http://localhost:5555 and walk them through each tab:

**Intelligence tab (default)**
- Shows the weekly brief TLDR, key findings, trending hooks, and 4 carousel ideas
- The topbar shows THEIR brand name — if it still says FrameGen, the brand_config.json wasn't written correctly
- "Analyze Competitors" button in the topbar kicks off the scraping + analysis run

**Carousel Generator tab**
- Paste any Instagram carousel link → Claude analyzes it, writes a plan in their brand voice, generates images with Higgsfield
- Or type a content idea — Claude creates from scratch
- Review the plan before approving image generation

**Planner tab**
- Calendar grid — click any day to add a post idea
- Each idea has a type (Reel, Carousel, Story, Static) and optional notes
- Used for planning, not posting — use the Scheduler tab to actually send

**Hook Bank tab**
- Empty on first launch — populate it by clicking "Save to Hook Bank" on any hook in the Intelligence tab, or by using the `/hooks` skill to scrape hooks from reels
- Filter by niche and hook type; sort by view count
- Click any hook to preview its template pattern

**Scheduler tab**
- Pick their connected Instagram account from the dropdown (set up in Zernio)
- Paste a saved hook + angle → click "Generate Caption" for a brand-voice caption
- Attach a media file (image or video, up to 4 MB — compress video first if needed)
- Choose "Post now" or pick a date/time
- Scheduled posts appear in the queue below

### 5. Hand-off

Show them where their brand files live so they can iterate later:
- `BRAND.md` — voice / positioning
- `BRAND_STYLE.md` — colors / fonts / photography rules
- `brand_config.json` — dashboard title, handle, taglines
- `CAROUSEL_TEMPLATE.md` — their carousel slide sections (rerun framegen-setup Step 7 to change them)

Tell them how to use each tab in their weekly workflow:
- **Monday**: check Intelligence tab for the latest competitive brief
- **Throughout the week**: save interesting hooks to Hook Bank when you see them (use `/hooks` skill in Claude Code)
- **When you want carousel content**: paste an Instagram link or idea into Carousel Generator
- **Planning posts**: add ideas to Planner with dates
- **Publishing**: go to Scheduler, generate or paste a caption, attach your media, and schedule or post now
- **To refresh the brief**: click "Generate Brief" — no need to re-scrape if you ran Analyze Competitors recently

## Tone rules for this conversation

- Direct, founder-to-founder. No hype.
- No "amazing", "awesome", "let's do this!".
- Show the actual commands you ran (in code blocks) so the buyer learns what's happening, but don't make them type the commands themselves.
- If something fails, surface the real error and propose a fix. Never silently retry.
- If you need information you can find yourself (e.g. by reading a file), find it. Only ask the user for things they alone know (their brand, their competitors, their API keys).

## Files this orchestration touches

- `brand_config.json` — written by framegen-brand
- `BRAND.md` — written by framegen-brand
- `BRAND_STYLE.md` — written by framegen-brand
- `.env` — written by framegen-setup (includes ANTHROPIC_API_KEY, APIFY_TOKEN, ZERNIO, DATABASE_URL)
- `requirements.txt` — installed by framegen-setup (via `pip install -r`)
- PostgreSQL schema — `db.init_db()` runs automatically on app boot

## After onboard completes

The buyer can re-run individual skills any time:
- `framegen-brand` if they want to refine their voice or visual style
- `framegen-setup` if a key rotates, they add Zernio later, or they move to a new machine
- `framegen-onboard` to start over
