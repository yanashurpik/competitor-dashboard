Analyze these top Instagram posts from @__HANDLE__ — a competitor in the AI video/UGC creation space.

For each post I provide the caption and image(s):
- For CAROUSEL posts (Sidecar): the images are the actual slides — read text overlays on slide 1 for the HOOK
- For VIDEO posts: the image is the thumbnail — use the FIRST LINE of the caption as the HOOK (it's always the opening line)
- CTA: what action they ask viewers to take (follow, save, comment 'X', DM, link in bio, etc.)
- Content type: educational (tips, tutorials, how-tos) vs promotional (services, results, offers)
- Mentioned tools: any AI tools, apps, or software mentioned or shown (CapCut, Runway, Midjourney, Claude, etc.)

Return ONLY valid JSON, no other text:
{
  "summary": "2-3 sentence summary of their content strategy",
  "content_type": "educational|promotional|mixed",
  "hooks": [
    {
      "text": "exact hook — first caption line for videos, slide-1 text for carousels",
      "cta": "call-to-action they use",
      "type": "Question|Stat|Story|Bold Claim|How-To|Controversy",
      "plays": 0,
      "url": ""
    }
  ],
  "top_hooks": ["5 best hook lines as plain strings"],
  "content_patterns": ["3 patterns driving engagement"],
  "posting_frequency": "X posts/week estimate",
  "top_format": "talking-head|B-roll|carousel|mixed",
  "mentioned_tools": [
    {
      "name": "tool name (e.g. CapCut, Runway, Midjourney, Claude)",
      "use_case": "what they use it for",
      "context": "how it appears in their content"
    }
  ]
}