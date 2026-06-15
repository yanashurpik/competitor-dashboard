# FrameGen Studio — Visual Brand Style

This document is the single source of truth for how a FrameGen Studio carousel looks.

**Pipeline:** Higgsfield generates the IMAGE ONLY — campaign, product shoot, lifestyle, editorial. **All text is drawn on top in Python** with the brand fonts and colors defined here. Higgsfield never writes any words, numbers, logos, signs, captions, or UI text into the image.

---

## Color tokens

### Primary

| Token | Hex | Use |
|-------|-----|-----|
| `--ink` | `#111111` | Primary text, headings, logo background |
| `--accent` | `#d24034` | Brand Red — CTAs, highlight text, logo center, key emphasis |
| `--bg` | `#fbfbf9` | Page background (warm off-white, not pure white) |

### Extended

| Token | Hex | Use |
|-------|-----|-----|
| `--accent-deep` | `#6e1714` | Hover/pressed state for red elements |
| `--accent-soft` | `#ffd9d3` | Red tint for backgrounds, tags |
| `--ink-2` | `#444444` | Secondary text |
| `--muted` | `#7a7a73` | Captions, labels, metadata |
| `--bg-2` | `#f3f3ef` | Cards, section backgrounds |
| `--card` | `#ffffff` | Card surfaces |
| `--accent-blue` | `#1d5cff` | Occasional accent (not a core brand color) |

**Palette rule for prompts:** every prompt must name 1–2 colors *by hex* drawn from the table above. Never describe colors as "vibrant" or "warm" alone — say "warm off-white `#fbfbf9`" and "brand red `#d24034`". Avoid pure white and pure black; we use `#fbfbf9` and `#111111`.

---

## Typography (overlay rendering)

These fonts are used by the **Pillow text overlay step**, not by Higgsfield. They live in `fonts/`.

| Role | Font file | Notes |
|------|-----------|-------|
| Display / headline | `BricolageGrotesque-Variable.ttf` | Variable, bold weights. Every headline on every slide. |
| Body / labels / handle | `Inter-Variable.ttf` (substitute for Geist) | Sub-lines, supporting text, the `@framegen.studio` mark. |
| Serif accent | `LibreBaskerville-Italic.ttf` | Inline emphasis — one phrase per headline, always paired with `--accent` red. |
| Mono / numbers | `JetBrainsMono-Variable.ttf` | Statistics, code-style detail. |

**Emphasis convention:** the slide JSON has an `emphasis` array — words from `headline` (case-insensitive whole-word match) that get rendered in `LibreBaskerville-Italic` at `--accent` `#d24034` instead of Bricolage at `--ink`.

---

## Slide composition

The carousel is always **4:5** (1080 × 1350). Higgsfield paints text-free images; the Python compositor lays them out and the overlay step adds the text.

**One brand_concept per carousel.** Every slide features the same fictional or real ecommerce brand (the same product, the same DNA), so the carousel reads like one campaign across N frames.

### Per-slide image count

A slide can contain 1, 2, 3, or 4 images. The count is a function of the slide's IDEA:

  - **1 image** — single bold observation. Cinematic. Full-bleed canvas with a soft bottom darkening band and text in the lower third.
  - **2 images** — direct comparison (before/after, A vs B, two cultural reads). Side-by-side, cream caption bar below.
  - **3 images** — featured + two supporting (a hero shot plus two echoes that vary one dimension). Editorial 1+2 layout, cream caption bar below.
  - **4 images** — proof of breadth (four markets, four moods, four colorways). 2×2 grid, cream caption bar below.

When the headline expresses VARIATION (`adapt language and tone`, `every market`, `four ways`), pick a multi-image count so the visual itself is the proof. When the headline is a single sharp observation, use 1.

### Variant discipline (multi-image slides)

All images on a multi-image slide MUST share:
  - the same brand_concept product (the same necklace, shoe, jar, candle)
  - the same lighting language (kelvin, direction, softness)
  - the same palette anchor (one or two colors from this style guide carried across every variant)

They should vary along ONE axis only — model, setting, wardrobe, season, or market. That's what makes the proof legible.

### What the image must be (every slide)

- A campaign photograph, a product still, a lifestyle scene, an editorial portrait, a behind-the-scenes shot of brand-quality AI generation in action.
- Subject fills 70–85% of the frame. Tight crop, intentional bleed, real texture, real light.

### What the image must NEVER be

- **No screens with text.** No laptops showing code, no phones showing UI, no monitors with charts, no app screenshots.
- **No paper with text.** No notebooks with handwriting, no printed pages, no documents, no books opened to text.
- **No signs, labels, billboards, packaging mockups with words.** Higgsfield will mangle the text anyway and the result looks generic.
- **No whiteboards, no chalkboards, no neon signs, no typewriters in a way that shows letters.**

If the slide's idea seems to require text in the image, it's the wrong idea — change the image to a campaign/product/lifestyle that *visually expresses* the point. The actual words go into the text overlay.

### Slide 1 — Hook (1 image, full-bleed)

- A cinematic editorial portrait of the brand_concept that earns the scroll-stop.
- Text-to-image only — the source post's first image is NOT passed to Higgsfield. Source images are for Claude's narrative analysis only.
- Headline drawn on top by the overlay step.

### Slides 2 through N–1 — Body (1–4 images)

- Each source slide is deconstructed individually. The output for slide N reflects what source slide N is *about* — re-imagined as campaign / product / lifestyle visuals.
- Pick image count by the headline's intent (see "Per-slide image count" above).
- Multi-image slides MUST be variants of the same brand_concept product, not unrelated shots.

### Final slide — CTA (1 image, full-bleed)

- A brand-styled lifestyle or product still that feels like a closing magazine page.
- Text-free image (no "comment" signs, no chat-bubble illustrations).
- Overlay locks in: headline `"Comment PROMPTS"` with the word *PROMPTS* in `--accent` red; sub-line `"and I'll DM you the exact prompts and how-to."`.
- CTA slide is non-negotiable — it appears as the last slide of every carousel.

---

## House aesthetic (carried from BRAND.md)

- Editorial-fashion, bold typographic editorial. Magazine-cover energy.
- Lighting: soft directional daylight (late-afternoon golden cast preferred) or large diffused window. The light WRAPS, it doesn't sculpt. No hard flash, no rim light, no harsh shadows anywhere.
- Texture: real skin with pores, freckles, sun spots, fine hair. Fabric weave you can feel. No plastic AI smoothing, no airbrushed retouching, no Instagram beauty filter.
- Composition: tight crops, intentional bleed, subject fills 60–80% of frame. Negative space is the design element. Slightly off-center, not symmetric.
- Lens: 85–100mm equivalent, f/2–2.8. Background melts. Tight compression.
- Color grade: neutral-warm, slight lift in shadows (never crushed to pure black), matte finish, not glossy.
- Tone: confident utility — smart, not try-hard.

---

## Editorial palette discipline (every image)

The defining trait of FrameGen's image work is restraint. **3–5 tones per frame, all from ONE warm-neutral family.** The eye reads it as one mood, not as a color story.

### Editorial photo palette (for image_prompts, not for type overlay)

| Token | Hex | Where it shows up |
|-------|-----|-------------------|
| `cream` | `#fbfbf9` | dominant background, fabric, plaster wall |
| `oat` | `#efe7d8` | warm off-white, secondary fabric, linen |
| `khaki tan` | `#d9c3a3` | wardrobe, suede, paper bag, raw canvas |
| `caramel` | `#a07a4d` | hair mid-tones, leather, ceramic, brown sugar |
| `espresso` | `#5b3a23` | hair shadow, dark wood, tortoiseshell |
| `ebony brown` | `#2c1a10` | deepest darks — REPLACES `#000000`, never pure black |
| `brushed gold` | `#c8a76a` | hero metal — jewelry, watch case, hardware |
| `silver` | `#b9b6ab` | minimal accent only — one earring, one strap buckle |
| `brand red` | `#d24034` | HOOK ONLY as a tone in the frame; reserved for type overlay otherwise |

### Hard rules for every image_prompt

1. Name 3–5 tones explicitly in the prompt (e.g. "palette: `#fbfbf9` cream backdrop, `#a07a4d` caramel hair, `#c8a76a` brushed gold hero, `#5b3a23` espresso jacket — four tones, nothing else").
2. **No pure black.** Use `#2c1a10` ebony brown or `#5b3a23` espresso.
3. **No pure white.** Use `#fbfbf9` cream or `#efe7d8` oat.
4. **No cool tones as dominants.** No blue, no cyan, no green, no cool gray. Cool gray concrete or stone is acceptable ONLY when it's neutralized into a warm composition (per example: "warm gold ring, cool gray concrete" — gray as one tone supporting a warm story).
5. **Skin is part of the palette.** Range freely from sun-kissed medium bronzed to deep ebony — but say which.
6. **Warm brown shadows, not gray.** State this in the prompt.
7. **One metallic per frame.** Gold preferred, silver only as a small accent.
8. **HOOK exception only:** the hook's 4 tones are `cream` + warm skin + `brand red #d24034` (dominant) + `espresso`. Red is the warm anchor for hooks, not a body-slide color.
9. **No color noise.** No competing colors, no second accent hue, no rainbow. Restraint is the brand.

---

## Never

- Pure white backgrounds (`#ffffff`) — always `--bg` `#fbfbf9`.
- Pure black text (`#000000`) — always `--ink` `#111111`.
- More than 2 accent colors per slide.
- Long paragraphs of text on a slide.
- Stock-photo lighting (overhead softbox, gradient backdrop).
- Generic sans-serif light weights.
- More than one CTA in the carousel (only the final slide).
- The word "PROMPTS" in any color other than `--accent` red.
