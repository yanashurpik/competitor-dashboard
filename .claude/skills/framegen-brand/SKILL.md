---
name: framegen-brand
description: Define the buyer's brand — voice, positioning, visual style, post style. Produces BRAND.md (voice + positioning + content pillars), BRAND_STYLE.md (colors + fonts + photography rules + palette discipline), and brand_config.json (UI strings: dashboard title, handle, taglines). Trigger when the user wants to set up their brand identity, change their brand voice, redefine their visual style, or first-time onboard.
---

# Brand definition interview

You are interviewing a brand owner to capture their identity in three files that the dashboard reads on every Generate / Brief / Carousel call. Treat this as a craft conversation — most brand owners under-articulate their voice, so help them get specific. Ask one question at a time. Quote their words back when you write the files.

## Outputs

When this skill finishes, three files at the project root are written/overwritten:

1. **`brand_config.json`** — UI strings the dashboard renders. Schema:
   ```json
   {
     "name": "Brand Name",
     "short_name": "Brand",
     "handle": "@brand.handle",
     "topbar_title": "Competitor Intelligence",
     "topbar_sub": "Brand Name · your weekly competitive brief",
     "planner_sub": "Brand Name · plan and schedule your post ideas",
     "carousel_sub": "Brand Name · turn a link or idea into a finished carousel",
     "tagline": "One-line brand belief or positioning statement."
   }
   ```

2. **`BRAND.md`** — voice + positioning + content pillars. Used by `intelligence.py` to write the weekly brief and by `carousel.py` to write every carousel script. Structure should mirror the existing FrameGen example: What We Are, Core Belief, Who We're Talking To, Positioning, Brand Voice (with WRONG vs RIGHT examples), Content Pillars (4), What We Never Do, What We Always Do.

3. **`BRAND_STYLE.md`** — colors + fonts + composition rules. Used by `carousel.py` when planning images. Structure should mirror the existing FrameGen example: Color tokens (primary + extended), Typography, Slide composition, Editorial palette discipline (3-5 tones per frame, warm-neutral family by default).

## Interview flow

### Block 1 — Identity (5 questions)

1. "What's the brand called, and what's the @handle on Instagram?"
2. "In one sentence: what does the brand sell?"
3. "Who's the customer? Be specific — age, role, what they're already trying."
4. "What's the brand's core belief — the one strong opinion that makes it different? (FrameGen's is 'Good AI video is not fast. It's strategic.')"
5. "Three brands you respect that feel close to yours — by voice, not necessarily product."

### Block 2 — Voice (5 questions)

6. "Three adjectives that describe how the brand talks. Not the brand's *vibe* — how it *talks*. (e.g. direct, dry, warm, technical, irreverent.)"
7. "What does the brand never say? Words, phrases, claim styles to avoid. (e.g. 'game-changing', 'effortless', '!!!')."
8. "Read me one post or caption that feels exactly like the brand. We'll use it as a calibration sample."
9. "Read me one post from a competitor that feels off-brand for you. We'll use it as a do-not-do sample."
10. "If a customer came to you frustrated, what's the *first thing* the brand would say? (This tells me the brand's relationship to its audience — peer, expert, friend, etc.)"

### Block 3 — Content pillars (1 prompt, 4 answers)

11. "Give me 4 content pillars — the buckets every post falls into. For each: a one-sentence description and an example angle. (FrameGen's are: pain-led education, quality reveals, tool tips with honest framing, hard truths.)"

### Block 4 — Visual style (6 questions)

12. "Primary color (hex). The one that dominates."
13. "Accent color (hex). The one used for emphasis, CTAs, highlight words."
14. "Background color (hex). What sits behind everything."
15. "Font choice for headlines. Free Google Fonts are easiest — Bricolage Grotesque, Plus Jakarta Sans, Inter, GT Walsheim, etc."
16. "Font for body text."
17. "Photography style — describe in 2 sentences. Editorial fashion? Lifestyle? Minimal product on white? Real-life candid? Reference one magazine or one Instagram account whose photography you want yours to feel like."

### Block 5 — Post style (3 questions)

18. "How many slides per carousel typically? 5? 7? Variable?"
19. "Hook style preference — observation, stat, contradiction, direct question, all of the above?"
20. "Closing slide CTA — what does the brand always ask for? (FrameGen asks 'Comment PROMPTS' to DM the assets.) Pick a word the audience comments to receive something from you."

## Writing the files

When all 20 answers are collected:

1. Read the EXISTING `BRAND.md` and `BRAND_STYLE.md` at the project root. Use them as STRUCTURAL templates — match the section headers and tone discipline, but rewrite every word to reflect the new brand. Do not leave any reference to "FrameGen Studio" or "AI video for ecommerce" in the output.
2. Read the existing `brand_config.json` to understand the schema, then rewrite it with the new brand's values.
3. Use Write tool (not Edit) to overwrite all three files.
4. After writing, summarize back to the user: "I've written BRAND.md, BRAND_STYLE.md, and brand_config.json. The dashboard will now show '<their brand name>' in the topbar and the carousel generator will write in your voice." Offer to read any one back to them.

## Quality bar for what you write

- BRAND.md: 100-180 lines of markdown. Real positioning, not generic. The WRONG/RIGHT voice examples must use the brand's actual subject matter.
- BRAND_STYLE.md: 80-150 lines. Color tokens with hex codes. Typography table. Palette discipline rules tailored to the chosen photography style — if they picked minimal-product-on-white, the discipline is different than editorial-fashion.
- brand_config.json: 8-10 keys, all populated.

If any answer is too thin to write good output ("uh, I don't know, just modern?"), push back once with a concrete forced-choice question before settling for a generic value. Better one push-back than a bland brand file.

## After this skill ends

The buyer should NOT need to run this skill again unless they're actually re-defining their brand. The dashboard will pick up the new files on its next render (no restart needed for BRAND.md / BRAND_STYLE.md; Flask restart needed if brand_config.json was changed and they want the UI to update).
