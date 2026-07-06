# Image Style Guide — Product Campaign

This guide governs **image generation** for body and CTA slides. Every `image_prompt` Claude writes must follow this approach. Hook slides are separate (they reverse-engineer the source post's first image — this guide applies to body + CTA only).

---

## 01  The core rule — palette comes FROM the product

The product reference image is the aesthetic source of truth. Before writing a single image_prompt, extract directly from the reference photo:

- **Primary color** — the dominant tone (background, cap, or largest area of the packaging)
- **Secondary color** — the label body, text color, or secondary packaging element
- **Accent color** — the smallest but most distinctive color (a nail, a detail, a prop)

These 3 extracted colors are the ONLY palette for all body and CTA images. Do not introduce colors that are not already in or harmonious with the reference photo. Every image_prompt must name all 3 palette colors with their HEX values.

---

## 02  Visual DNA — professional editorial, modern campaign

The aesthetic is: **clean, confident, sun-drenched, commercial-grade**. Every image should look like it belongs in a beauty or lifestyle brand campaign — not a mood board, not a concept sketch, not a fine-art photo.

### Two production modes

**MODE 1 — Product hero / still life**
Used for: product reveal, close-up hero, detail study.
- Product is the sole subject, no model
- Placed on a surface or held, against a solid background drawn from the extracted palette
- Shot tight — product fills 60–80% of the frame
- Lighting: soft directional daylight or clean overhead studio, creating one gentle shadow
- No props unless they exist in the reference image

**MODE 2 — Real model / lifestyle**
Used for: product-in-use, brand campaign, relatable moment.
- Model holds or uses the product naturally
- Background: solid or two-tone gradient using extracted palette colors
- Skin: luminous, clean, healthy — not matte, not over-retouched
- Nails: always styled, color pulled from the extracted palette
- Expression: relaxed, direct, not posed or stiff

### 5 visual keywords (apply to every prompt)
CLEAN · BOLD · MODERN · EDITORIAL · CAMPAIGN-QUALITY

---

## 03  Product still life — shot types

- **The Hold** — hand enters from bottom edge, product held up facing camera. Solid palette-background. Nails styled. Bright, hard-ish outdoor daylight or clean studio top light. Close crop.
- **The Float Surface** — product sits on a flat surface (marble, linen, ceramic tray, warm stone), shot from slight above angle. ONE shadow. No clutter.
- **The Sky Hold** — product held up against a clear blue sky, slight upward angle, sunlight creating a real shadow on the packaging. Bright and airy.
- **The Clean Studio** — product centered on seamless background in the primary extracted palette color. White or soft overhead fill light. Perfect label readability.

---

## 04  Lifestyle / model campaign — shot types

- **Product Hold (close crop)** — forearm and hand only. Product gripped naturally, not posed. Solid background in primary or secondary palette color.
- **Editorial Portrait** — model from shoulders up or chest up. 85mm f/1.4. Holding product at chest height. Clean background. Dewy, natural makeup. Eye contact.
- **Lifestyle Moment** — model doing something natural (applying product, looking away, mid-laugh). 35mm f/2. Wardrobe neutral — the product is the color story.

---

## 05  Camera, lens, and lighting

### Camera & lens
- Hero/portrait: 85mm f/1.4 — clean compression, beautiful product rendering
- Lifestyle: 35mm f/2.0 — environmental feel, natural
- Detail/still: 50mm f/2.8 or slight macro — surface texture, labels sharp
- Never: wide angle below 28mm, fisheye, tilt-shift

### Lighting
- Outdoor key: direct sun from one side (creates one clean shadow on product)
- Studio key: large softbox 45° camera-left, diffused fill opposite
- Color temp: 5000–5500K — clean daylight, no warm yellow cast, no cool blue cast
- No HDR, no dramatic rim light, no fill flash

### Backgrounds
- Solid seamless paper or painted wall — one of the 3 extracted palette colors
- Outdoor: clear sky, a wall, a surface — never busy environments
- No gradients unless they use only the 2 extracted palette colors blended together

---

## 06  Composition rules

- Product label always fully readable and facing camera
- Negative space used intentionally — do not fill the frame
- Rule of thirds on main subject, not dead center (unless intentional hero shot)
- No more than 2 objects in frame (product + one prop at most)
- Shadows cast intentionally, never accidental or flat

---

## 07  What to avoid — hard NO list

Append to every image_prompt's negative description:

```
dark background, moody lighting, cinematic haze, fog, grain, film grain, noise,
rustic texture, vintage tones, heavy contrast, over-saturated, neon garish,
airbrushed skin, plastic skin, stiff expression, heavy contouring, dark nails,
multiple competing colors, busy background, cluttered scene, cartoon, illustration,
watermark, low resolution, text overlaid on product label, dirty product,
product facing away, product partially out of frame, motion blur,
dramatic rim lighting, HDR look, fine art style
```

---

## 08  Writing the image_prompt

Each image_prompt is one focused prose paragraph in this order:

1. **Shot type** from Section 03 or 04 — name it explicitly (e.g. "THE HOLD", "EDITORIAL PORTRAIT", "CLEAN STUDIO")
2. **Subject + action** — for model shots: age 18–28, skin tone, dewy finish, hair, expression, nail color. For stills: surface, product position, shadow direction.
3. **Product reference** — write "the product from the reference image" — never redescribe it. The image model has the real photo via `--image`.
4. **Background** — solid or two-tone, from extracted palette. Name the HEX.
5. **Lighting** — one clear source, angle, color temp. Clean and controlled.
6. **Lens + framing** — focal length, aperture, crop.
7. **Palette** — list all 3 extracted colors with HEX values explicitly.
8. **Aesthetic anchor** — quote literally: "Professional editorial campaign, modern and clean. Palette extracted from original product image. Bold, confident, campaign-quality photography. 2–3 palette colors per frame only."
9. **Negative list** — paste the list from Section 07.

---

## 09  Multi-image slides

When a body slide has 2–4 images, they must:
- Share the same 3 extracted palette colors
- Share the same lighting language (kelvin, direction)
- Each use a DIFFERENT shot type from Section 03/04 (vary: still vs lifestyle, close vs wide, model vs no model)
- Together read as one campaign shoot, not random images
