# Prompt catalog

Every Claude prompt lives in `prompts/`, one `.md` file each. Placeholders use `__KEY__` and are filled with plain string replace (`render_prompt(name, key=value)` in `intelligence/prompt_loader.py` and `carousel_generation/prompt_loader.py`) — safe for templates containing JSON braces. Files are cached with `lru_cache`, so restart the server after editing a prompt.

## Intelligence pipeline

| Prompt | Placeholders | Model (env var) | Used by |
|---|---|---|---|
| `competitor_analysis.md` | `__HANDLE__` | `ANALYSIS_MODEL` | `intelligence/analysis.py` — per-competitor vision analysis (post images attached) |
| `weekly_brief.md` | `__BRAND_GUIDE__` `__PREV_SECTION__` `__TODAY__` `__COMPETITOR_CONTEXT__` `__DOMINANT_TYPE__` `__TOOLS_CONTEXT__` `__COMPETITORS_COUNT__` | `BRIEF_MODEL` | `intelligence/brief.py` — the weekly brief + carousel ideas |
| `weekly_brief_novelty.md` | `__PREV_CONTEXT__` | (rendered into `__PREV_SECTION__`) | `intelligence/brief.py` — injected when previous briefs exist so ideas aren't repeated |

## Carousel pipeline

| Prompt | Placeholders | Model (env var) | Used by |
|---|---|---|---|
| `carousel_plan_system.md` | `__BRAND_GUIDE__` `__BRAND_STYLE__` `__IMAGE_STYLE__` | `CAROUSEL_PLANNER_MODEL` | `carousel_generation/planning.py` — system prompt for the plan |
| `carousel_content_idea.md` | `__USER_INPUT__` | 〃 | 〃 — carries the user's hook text (slide 1 verbatim) |
| `carousel_reference_photo.md` | `__SUBJECT_WORD__` | 〃 | 〃 — attaches the product/clothing reference photo |

## Web layer

| Prompt | Placeholders | Model (env var) | Used by |
|---|---|---|---|
| `scheduler_caption.md` | `__BRAND_VOICE__` `__CTA_SENTENCE__` `__HOOK_TEXT__` `__ANGLE__` | `CAPTION_MODEL` | `routes/scheduler.py` — Instagram captions |
| `hook_templatize.md` | `__HOOK_TEXT__` | `HOOK_TEMPLATIZE_MODEL` | `routes/hook_bank.py` — template extraction (regex fallback on failure) |

## Editing rules

- Keep the `__KEY__` placeholders exactly as they are — they are replaced by simple string substitution, so a typo means the raw placeholder leaks into the prompt.
- Prompts that demand JSON output also specify "no markdown"; the callers still strip code fences defensively.
- Brand voice/positioning content comes from `BRAND.md` / `BRAND_STYLE.md` at render time — edit those, not the prompt files, to change brand facts.

## Quick check that all placeholders render

```bash
.venv/bin/python -c "
from intelligence.prompt_loader import load_prompt
import re, glob, os
for f in sorted(glob.glob('prompts/*.md')):
    name = os.path.basename(f)[:-3]
    keys = sorted(set(re.findall(r'__[A-Z_]+__', load_prompt(name))))
    print(f'{name}: {keys}')
"
```
