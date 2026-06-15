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
4. API keys configured (.env)
5. A Postgres database running (local or Supabase free tier)
6. At least one weekly brief generated against their competitor list

## Flow (run in this order)

### 1. Welcome and orient
- Confirm you're talking to the right person — name, brand name, Instagram handle, what their brand sells
- Ask if they've done any setup before, or if this is a fresh start
- Set expectations: ~15 minutes, you'll handle all the commands

### 2. Call the framegen-brand skill
- Invoke the `framegen-brand` skill (read `.claude/skills/framegen-brand/SKILL.md`) and follow its interview flow
- This produces: `BRAND.md`, `BRAND_STYLE.md`, and updated `brand_config.json`
- Do NOT skip this. The dashboard's outputs only feel like the buyer's brand if these files are theirs.

### 3. Call the framegen-setup skill
- Invoke the `framegen-setup` skill (read `.claude/skills/framegen-setup/SKILL.md`) and follow its setup flow
- This produces: working `.env`, running Postgres, installed deps, schema initialized, first scrape complete
- This is the longest step. Surface progress as you go ("getting your Anthropic key now…", "creating Supabase project…").

### 4. Verify and open the dashboard
- Run `python app.py &` (in the project's venv) — or instruct the buyer to keep one terminal running with the dev server
- Open http://localhost:5555 in their browser (use the `open` shell command on macOS)
- Walk them through what they're seeing: sidebar nav (Intelligence / Carousel Generator / Planner), the topbar shows THEIR brand name, the brief shows real data from their competitors

### 5. Hand-off
- Show them where their brand files live so they can iterate later:
  - `BRAND.md` — voice / positioning
  - `BRAND_STYLE.md` — colors / fonts / photography rules
  - `brand_config.json` — dashboard title, handle, taglines
- Tell them: every Friday, run "Generate Brief" for a fresh weekly read. Every time they paste an Instagram link in Carousel Generator, the slides come out in their brand voice using their style anchors.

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
- `.env` — written by framegen-setup
- `requirements.txt` — installed by framegen-setup (via `pip install -r`)
- PostgreSQL schema — `db.init_db()` runs automatically on app boot

## After onboard completes

The buyer can re-run individual skills any time:
- `framegen-brand` if they want to refine their voice or visual style
- `framegen-setup` if a key rotates or they move to a new machine
- `framegen-onboard` to start over
