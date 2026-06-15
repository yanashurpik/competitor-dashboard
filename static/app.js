/* FrameGen Studio — Intelligence Dashboard */

let _charts = { activity: null, hooks: null };
let _pollTimer = null;

// ─── BOOT ─── called from inline <script> in index.html after this file loads

// ─── CONFIG CHECK ────────────────────────────────────
async function checkConfig() {
  try {
    const cfg = await fetch('/api/config-check').then(r => r.json());
    const demo = !cfg.anthropic_key || !cfg.apify_token;
    const el = document.getElementById('config-notice');
    if (el) el.style.display = demo ? 'flex' : 'none';
  } catch (_) {}
}

// ─── LOAD DASHBOARD ─────────────────────────────────
async function loadDashboard() {
  try {
    const resp = await fetch('/api/dashboard');
    const { ok, data, error } = await resp.json();
    if (!ok) { console.error('Dashboard error:', error); return; }

    renderSidebar(data.competitors || []);
    renderStats(data);
    renderBrief(data.weekly_brief, data.carousel_ideas);
    renderCarousels(data.carousel_ideas || []);
    renderTools(data.trending_tools || []);
    renderHooks(data.recent_hooks || []);
    renderCharts(data.chart_data || {}, data.competitors || [], data.recent_hooks || []);

    if (data.last_run) {
      setLastRun(data.last_run);
    }
  } catch (e) {
    console.error('Load error:', e);
  }
}

// ─── SIDEBAR ─────────────────────────────────────────
function renderSidebar(competitors) {
  const list  = document.getElementById('competitors-list');
  const badge = document.getElementById('sidebar-badge');
  badge.textContent = competitors.length || '—';

  if (!competitors.length) {
    list.innerHTML = '<div class="list-placeholder">No competitors found.</div>';
    return;
  }

  list.innerHTML = competitors.map(c => `
    <div class="comp-item"
         data-handle="${esc(c.handle)}"
         onclick="openReport('${esc(c.handle)}', '${esc(c.name || c.handle)}', '${esc(c.url || '')}')">
      <div class="comp-avatar">${esc((c.name || c.handle || '?')[0])}</div>
      <div class="comp-info">
        <div class="comp-name">${esc(c.name || c.handle)}</div>
        <div class="comp-handle">@${esc(c.handle)}</div>
      </div>
    </div>
  `).join('');
}

// ─── STATS ───────────────────────────────────────────
function renderStats(data) {
  setText('stat-comp',  (data.competitors || []).length || '—');
  setText('stat-hooks', (data.recent_hooks || []).length || '—');
}

// ─── BRIEF ───────────────────────────────────────────
function renderBrief(brief) {
  if (!brief) return;

  if (brief.date) setText('brief-date', fmtDate(brief.date));

  if (brief.tldr) {
    const el = document.getElementById('brief-tldr');
    if (el) el.textContent = brief.tldr;
  }

  const findingsList = document.getElementById('findings-list');
  if (findingsList && brief.key_findings?.length) {
    findingsList.innerHTML = brief.key_findings
      .map(f => `<li>${esc(f)}</li>`)
      .join('');
  }

  const gapsList = document.getElementById('gaps-list');
  if (gapsList && brief.opportunity_gaps?.length) {
    gapsList.innerHTML = brief.opportunity_gaps
      .map(g => `<li>${esc(g)}</li>`)
      .join('');
  }

  const trendingSection = document.getElementById('trending-section');
  const trendingList    = document.getElementById('trending-list');
  if (brief.trending_hooks?.length) {
    trendingSection.style.display = '';
    trendingList.innerHTML = brief.trending_hooks
      .map(h => `<li>${esc(h)}</li>`)
      .join('');
  }
}

// ─── CAROUSELS ───────────────────────────────────────
const PILLAR_LABELS = {
  'pain-led':        'Pain-led education',
  'trending-format': 'Trending formats',
  'project-showcase':'Project showcase',
  'tools-process':   'Tools & process',
  'educational':     'Educational',
  'quality-reveal':  'Quality reveal',
  'tool-tip':        'Tool tip',
};

function renderCarousels(ideas) {
  const grid = document.getElementById('carousel-grid');
  const meta = document.getElementById('carousel-meta');
  const heading = document.getElementById('carousel-heading');
  if (!ideas?.length) return;

  if (heading) heading.textContent = `${ideas.length} carousel ideas for next week`;

  grid.innerHTML = ideas.map((idea, i) => {
    const pillarLabel = PILLAR_LABELS[idea.content_type] || idea.content_type || '';
    return `
    <div class="c-card">
      <div class="c-card-top">
        <div class="c-num">Idea ${i + 1}</div>
        ${pillarLabel ? `<span class="c-pillar c-pillar--${esc(idea.content_type)}">${esc(pillarLabel)}</span>` : ''}
      </div>
      <div class="c-title">${esc(idea.title)}</div>
      <div class="c-hook">"${esc(idea.hook)}"</div>
      ${idea.slides?.length ? `
        <ol class="c-slides">
          ${idea.slides.map(s => `<li>${esc(s)}</li>`).join('')}
        </ol>
      ` : ''}
      ${idea.inspired_by ? `<div class="c-inspired">Inspired by ${esc(idea.inspired_by)}</div>` : ''}
    </div>
  `}).join('');

  if (meta) {
    const today = new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
    meta.textContent = `Based on competitor analysis · ${today}`;
  }
}

// ─── TOOLS ───────────────────────────────────────────
function renderTools(tools) {
  const section = document.getElementById('tools-section');
  const grid    = document.getElementById('tools-grid');
  if (!section || !grid || !tools?.length) return;

  section.style.display = '';
  grid.innerHTML = tools.map(t => `
    <div class="tool-card">
      <div class="tool-name">${esc(t.name)}</div>
      <div class="tool-use">${esc(t.use_case)}</div>
      ${t.framing ? `<div class="tool-framing">${esc(t.framing)}</div>` : ''}
    </div>
  `).join('');
}

// ─── HOOKS TABLE ─────────────────────────────────────
function renderHooks(hooks) {
  const tbody = document.getElementById('hooks-tbody');
  const meta  = document.getElementById('hooks-meta');
  if (!hooks.length) return;

  if (meta) meta.textContent = `${hooks.length} hook${hooks.length !== 1 ? 's' : ''} collected`;

  const typeClass = {
    'Question':    'question',
    'Stat':        'stat',
    'Story':       'story',
    'Bold Claim':  'bold-claim',
    'How-To':      'how-to',
    'Controversy': 'controversy',
  };

  tbody.innerHTML = hooks.map(h => {
    const src = resolveImg(h.thumbnail);
    const thumb = src
      ? `<img class="post-thumb" src="${src}" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">`
      : '';
    const placeholder = `<div class="post-thumb-placeholder" ${src ? 'style="display:none"' : ''}>▶</div>`;
    const link = h.url
      ? `<a class="post-link" href="${esc(h.url)}" target="_blank" rel="noopener">↗ View</a>`
      : '';
    return `<tr>
      <td><div class="post-thumb-wrap">${thumb}${placeholder}${link}</div></td>
      <td class="hook-text">${esc(h.hook)}</td>
      <td class="hook-comp">@${esc(h.competitor)}</td>
      <td><span class="type-badge ${typeClass[h.type] || ''}">${esc(h.type || '—')}</span></td>
    </tr>`;
  }).join('');
}

// ─── CHARTS ──────────────────────────────────────────
function renderCharts(chartData, competitors, hooks) {
  if (_charts.activity) { _charts.activity.destroy(); _charts.activity = null; }
  if (_charts.hooks)    { _charts.hooks.destroy();    _charts.hooks = null; }

  // Activity bar chart
  const actCtx = document.getElementById('chart-activity')?.getContext('2d');
  if (actCtx) {
    const labels = chartData.competitor_labels || competitors.map(c => '@' + c.handle);
    const rawCounts = chartData.post_counts || [];
    const hasRealData = rawCounts.some(v => v > 0);
    const counts = hasRealData
      ? rawCounts
      : competitors.map(() => Math.floor(Math.random() * 14 + 4));

    _charts.activity = new Chart(actCtx, {
      type: 'bar',
      data: {
        labels,
        datasets: [{
          label: 'Posts scraped',
          data: counts,
          backgroundColor: '#ee8a5f',
          hoverBackgroundColor: '#c5603a',
          borderRadius: 8,
          borderSkipped: false,
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(34,26,14,.06)' },
            ticks: { font: { size: 11, family: 'Plus Jakarta Sans' }, color: '#9d917f' }
          },
          x: {
            grid: { display: false },
            ticks: { font: { size: 11, family: 'Plus Jakarta Sans' }, color: '#9d917f' }
          }
        }
      }
    });
  }

  // Hook types donut
  const hooksCtx = document.getElementById('chart-hooks')?.getContext('2d');
  if (hooksCtx) {
    let labels, values;
    const tc = chartData.hook_type_counts || {};

    if (Object.keys(tc).length) {
      labels = Object.keys(tc);
      values = Object.values(tc);
    } else if (hooks.length) {
      const counts = {};
      hooks.forEach(h => { const t = h.type || 'Other'; counts[t] = (counts[t] || 0) + 1; });
      labels = Object.keys(counts);
      values = Object.values(counts);
    } else {
      labels = ['Stat', 'Bold Claim', 'Question', 'Story', 'How-To'];
      values = [4, 3, 3, 2, 1];
    }

    _charts.hooks = new Chart(hooksCtx, {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data: values,
          backgroundColor: ['#ee8a5f', '#5fa97f', '#e0859a', '#221a0e', '#f3c9a3', '#8fb9d4'],
          borderWidth: 4,
          borderColor: '#ffffff',
          hoverBorderColor: '#ffffff',
        }]
      },
      options: {
        responsive: true,
        cutout: '62%',
        plugins: {
          legend: {
            position: 'bottom',
            labels: {
              font: { size: 11, family: 'Plus Jakarta Sans' },
              color: '#5d5345',
              padding: 14,
              boxWidth: 12,
              borderRadius: 3,
              useBorderRadius: true,
            }
          }
        }
      }
    });
  }
}

// ─── RUN BUTTONS ─────────────────────────────────────
const _SPIN_SVG = `<svg width="12" height="12" viewBox="0 0 12 12"><circle cx="6" cy="6" r="5" stroke="rgba(255,255,255,.4)" stroke-width="1.5" fill="none"/><path d="M6 1 A5 5 0 0 1 11 6" stroke="#fff" stroke-width="1.5" fill="none" stroke-linecap="round"/></svg>`;
const _PLAY_SVG = `<svg width="10" height="10" viewBox="0 0 10 10"><polygon points="2,1 9,5 2,9" fill="currentColor"/></svg>`;
const _DOC_SVG  = `<svg width="10" height="10" viewBox="0 0 10 10"><path d="M1 2h8M1 5h6M1 8h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" fill="none"/></svg>`;

function _setBothBtns(disabled) {
  document.getElementById('run-analysis-btn').disabled = disabled;
  document.getElementById('run-brief-btn').disabled    = disabled;
}

async function _startJob(endpoint, btnId, idleHtml) {
  const btn      = document.getElementById(btnId);
  const progWrap = document.getElementById('progress-wrap');
  const progFill = document.getElementById('progress-fill');
  const progMsg  = document.getElementById('progress-msg');

  _setBothBtns(true);
  btn.innerHTML = `${_SPIN_SVG} Running…`;
  progFill.style.background = '';
  progWrap.style.display = 'flex';
  progFill.style.width = '3%';
  progMsg.textContent = 'Starting...';

  if (_pollTimer) clearInterval(_pollTimer);

  try {
    const { job_id } = await fetch(endpoint, { method: 'POST' }).then(r => r.json());

    _pollTimer = setInterval(async () => {
      try {
        const job = await fetch(`/api/job/${job_id}`).then(r => r.json());
        progFill.style.width = (job.progress || 0) + '%';
        progMsg.textContent  = job.message || '';

        if (job.status === 'completed') {
          clearInterval(_pollTimer); _pollTimer = null;
          _setBothBtns(false);
          btn.innerHTML = idleHtml;
          setLastRun(new Date().toISOString());
          setTimeout(async () => { progWrap.style.display = 'none'; await loadDashboard(); }, 1200);

        } else if (job.status === 'error') {
          clearInterval(_pollTimer); _pollTimer = null;
          _setBothBtns(false);
          btn.innerHTML = idleHtml;
          progMsg.textContent = '✕ ' + (job.message || 'Error occurred');
          progFill.style.width = '100%';
          progFill.style.background = '#e53935';
        }
      } catch (_) {}
    }, 2000);

  } catch (e) {
    _setBothBtns(false);
    btn.innerHTML = idleHtml;
    progWrap.style.display = 'none';
  }
}

function startAnalysis() {
  _startJob('/api/run/analysis', 'run-analysis-btn', `${_PLAY_SVG} Analyze Competitors`);
}

function startBrief() {
  _startJob('/api/run/brief', 'run-brief-btn', `${_DOC_SVG} Generate Brief`);
}

// ─── HELPERS ─────────────────────────────────────────
function resolveImg(url) {
  if (!url) return '';
  if (url.startsWith('/briefs/')) return url;
  return `/api/img-proxy?url=${encodeURIComponent(url)}`;
}

function esc(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

function fmtNum(n) {
  if (!n) return '0';
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M';
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
  return String(n);
}

function fmtDate(d) {
  try {
    return new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  } catch (_) { return d; }
}

function setLastRun(iso) {
  const el = document.getElementById('last-run-label');
  if (!el) return;
  try {
    const d = new Date(iso);
    el.textContent = 'Last run: ' + d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
      + ' at ' + d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  } catch (_) { el.textContent = 'Last run: just now'; }
}

// ─── COMPETITOR VIEW (inline main area) ──────────────

async function openReport(handle, name, url) {
  document.querySelectorAll('.comp-item').forEach(el => el.classList.remove('active'));
  document.querySelector(`[data-handle="${handle}"]`)?.classList.add('active');

  // Switch views
  document.getElementById('overview-view').style.display = 'none';
  const view = document.getElementById('competitor-view');
  view.style.display = 'flex';

  // Fill header
  const initial = (name || handle || '?')[0].toUpperCase();
  setText('cv-avatar', initial);
  setText('cv-name', name || handle);
  const handleEl = document.getElementById('cv-handle');
  handleEl.textContent = '@' + handle + ' ↗';
  handleEl.href = url || `https://instagram.com/${handle}`;

  // Clear previous content
  setText('cv-summary', '—');
  document.getElementById('cv-patterns').innerHTML = '';
  document.getElementById('cv-hooks-wrap').innerHTML = '';
  document.getElementById('cv-chips').innerHTML = '';
  document.getElementById('cv-posts-grid').innerHTML = '';
  document.getElementById('cv-posts-card').style.display = 'none';
  document.getElementById('cv-not-analyzed').style.display = 'none';

  try {
    const { data } = await fetch(`/api/competitor/${handle}`).then(r => r.json());

    if (data.not_analyzed) {
      document.getElementById('cv-not-analyzed').style.display = '';
      document.querySelector('#competitor-view .two-col').style.display = 'none';
      return;
    }
    document.querySelector('#competitor-view .two-col').style.display = '';

    // Chips
    const chips = [
      data.posts_count       ? `<div class="rpt-chip"><span class="chip-label">Posts scraped</span> ${data.posts_count}</div>` : '',
      data.posting_frequency ? `<div class="rpt-chip"><span class="chip-label">Frequency</span> ${esc(data.posting_frequency)}</div>` : '',
      data.top_format        ? `<div class="rpt-chip red">${esc(data.top_format)}</div>` : '',
    ].filter(Boolean).join('');
    document.getElementById('cv-chips').innerHTML = chips;

    // Summary
    if (data.summary) setText('cv-summary', data.summary);

    // Patterns
    const patEl = document.getElementById('cv-patterns');
    if (data.content_patterns?.length) {
      patEl.innerHTML = data.content_patterns.map(p => `<li>${esc(p)}</li>`).join('');
    }

    // Top posts list
    const postsCard = document.getElementById('cv-posts-card');
    const postsGrid = document.getElementById('cv-posts-grid');
    const topPosts = data.top_posts || [];
    if (topPosts.length) {
      postsCard.style.display = '';
      postsGrid.className = 'post-cards-list';
      postsGrid.innerHTML = topPosts.map(p => {
        const src = resolveImg(p.thumbnail);
        const thumb = src
          ? `<img src="${src}" loading="lazy" onerror="this.parentElement.innerHTML='<div class=post-card-ph>▶</div>'">`
          : `<div class="post-card-ph">▶</div>`;
        const stats = [
          p.plays ? `▶ ${fmtNum(p.plays)}` : '',
          p.likes ? `♥ ${fmtNum(p.likes)}` : '',
        ].filter(Boolean).join('  ');

        // Hook: prefer extracted, fallback to first caption line
        const capLines = (p.caption || '').split('\n').map(l => l.trim()).filter(Boolean);
        const hookText = p.hook_text || capLines[0] || '';
        // Body: remaining caption lines after the hook
        const bodyLines = p.hook_text ? capLines : capLines.slice(1);
        const bodyStr = bodyLines.join(' ');
        const bodyExcerpt = bodyStr.length > 160 ? bodyStr.slice(0, 160) + '…' : bodyStr;

        const typeClass = p.hook_type ? p.hook_type.toLowerCase().replace(/\s/g, '-') : '';
        const linkAttr = p.url ? `href="${esc(p.url)}" target="_blank" rel="noopener"` : '';

        return `<div class="post-card-row">
          <a class="post-card-thumb" ${linkAttr}>
            ${thumb}
            ${stats ? `<div class="post-card-stats">${stats}</div>` : ''}
          </a>
          <div class="post-card-info">
            ${hookText ? `<div class="post-card-hook">"${esc(hookText)}"</div>` : ''}
            ${bodyExcerpt ? `<div class="post-card-body">${esc(bodyExcerpt)}</div>` : ''}
            <div class="post-card-foot">
              ${p.cta ? `<span class="post-card-cta">CTA: ${esc(p.cta)}</span>` : ''}
              ${p.hook_type ? `<span class="type-badge ${typeClass}">${esc(p.hook_type)}</span>` : ''}
            </div>
          </div>
        </div>`;
      }).join('');
    } else {
      postsCard.style.display = 'none';
    }

    // Hooks
    const hooksWrap = document.getElementById('cv-hooks-wrap');
    const _hookSeen = new Set();
    const allHooks = [
      ...(data.hooks || []).map(h => ({ text: h.hook, type: h.type, url: h.url || '', thumbnail: h.thumbnail || '' })),
      ...(data.top_hooks || []).map(h => ({ text: h, type: '', url: '', thumbnail: '' })),
    ].filter(h => {
      const key = (h.text || '').slice(0, 100).toLowerCase().trim();
      if (!key || _hookSeen.has(key)) return false;
      _hookSeen.add(key);
      return true;
    });
    if (allHooks.length) {
      hooksWrap.innerHTML = allHooks.slice(0, 10).map(h => {
        const src = resolveImg(h.thumbnail);
        const thumb = src
          ? `<img class="post-thumb" src="${src}" loading="lazy" style="width:40px;height:40px;border-radius:8px;object-fit:cover;flex-shrink:0" onerror="this.style.display='none'">`
          : '';
        const link = h.url ? `<a class="post-link" href="${esc(h.url)}" target="_blank" rel="noopener">↗</a>` : '';
        return `<div class="rpt-hook-item" style="flex-direction:row;align-items:flex-start;gap:10px">
          ${thumb}
          <div style="flex:1;min-width:0">
            <div class="rpt-hook-text">${esc(h.text)}</div>
            <div class="rpt-hook-meta" style="margin-top:4px;display:flex;gap:8px;align-items:center">
              ${h.type ? `<span class="type-badge ${h.type.toLowerCase().replace(/\s/g,'-')}">${esc(h.type)}</span>` : ''}
              ${link}
            </div>
          </div>
        </div>`;
      }).join('');
    } else {
      hooksWrap.innerHTML = '<p style="color:var(--muted);font-size:13px">No hooks yet — run analysis.</p>';
    }

  } catch (e) {
    setText('cv-summary', 'Failed to load data.');
  }
}

function showOverview() {
  document.getElementById('competitor-view').style.display = 'none';
  document.getElementById('overview-view').style.display = 'flex';
  document.querySelectorAll('.comp-item').forEach(el => el.classList.remove('active'));
}

document.addEventListener('keydown', e => { if (e.key === 'Escape') showOverview(); });

// ─── VIEW SWITCHING (Intelligence vs Carousel Generator) ──
function showIntelligenceView() {
  document.getElementById('nav-intel-btn').classList.add('active');
  document.getElementById('nav-carousel-btn').classList.remove('active');
  document.getElementById('carousel-view').style.display = 'none';
  document.getElementById('overview-view').style.display = 'flex';
  document.getElementById('competitor-view').style.display = 'none';
  document.getElementById('topbar-actions').style.display = '';
  setText('topbar-title', 'Competitor Intelligence');
  setText('topbar-sub', 'FrameGen Studio · your weekly competitive brief');
}

function showCarouselView() {
  document.getElementById('nav-carousel-btn').classList.add('active');
  document.getElementById('nav-intel-btn').classList.remove('active');
  document.getElementById('overview-view').style.display = 'none';
  document.getElementById('competitor-view').style.display = 'none';
  document.getElementById('carousel-view').style.display = 'flex';
  document.getElementById('topbar-actions').style.display = 'none';
  setText('topbar-title', 'Carousel Generator');
  setText('topbar-sub', 'FrameGen Studio · turn a link or idea into a finished carousel');
}

// ─── CAROUSEL GENERATOR ──────────────────────────────
let _carouselPollTimer = null;
let _carouselJobId = null;
let _carouselPlan = null;

function _escHtml(s) {
  return String(s == null ? '' : s)
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#39;');
}

function renderCarouselPlan(plan) {
  const meta = document.getElementById('carousel-plan-meta');
  const concept = document.getElementById('carousel-brand-concept');
  const list = document.getElementById('carousel-plan-slides');
  if (!plan || !Array.isArray(plan.slides)) return;

  _carouselPlan = plan;

  const slides = plan.slides;
  const imageCount = slides.reduce((n, s) =>
    n + ((s.layout || 'image') === 'image' ? (s.images || []).length : 0), 0);
  meta.textContent = `${slides.length} slides · ${imageCount} images + 1 product reference`;
  const conceptLine = plan.brand_concept ? `brand_concept — ${plan.brand_concept}` : '';
  const refBlock = plan.product_reference_prompt
    ? `<details style="margin-top:10px"><summary style="font-style:normal; color:#444; font-size:12.5px; cursor:pointer">product reference prompt (used as --image anchor)</summary><div style="margin-top:6px; padding:8px 10px; background:#f3f3ef; border-radius:6px; font-family:ui-monospace,Menlo,monospace; font-size:11.5px; color:#333; white-space:pre-wrap; line-height:1.5; font-style:normal">${_escHtml(plan.product_reference_prompt)}</div></details>`
    : '';
  concept.innerHTML = (conceptLine ? `<div>${_escHtml(conceptLine)}</div>` : '') + refBlock;

  list.innerHTML = slides.map((s, i) => {
    const role = s.role || 'body';
    const layout = s.layout || 'image';
    const headline = _escHtml(s.headline || '');
    const emphasis = (s.emphasis || []).map(_escHtml).join(', ');
    const support = s.support ? `<div style="margin-top:4px; color:#7a7a73; font-size:13.5px">${_escHtml(s.support)}</div>` : '';
    const tagColor = role === 'hook' ? '#d24034' : role === 'cta' ? '#1d5cff' : '#444';
    const layoutBadge = `<span style="font-family:ui-monospace,Menlo,monospace; font-size:11px; padding:2px 8px; border-radius:10px; background:#f3f3ef; color:#444; margin-left:8px">${layout}</span>`;

    let body = '';
    if (layout === 'infographic') {
      const items = (s.items || []).map((it, k) => `
        <div style="display:flex; gap:14px; margin-top:8px">
          <span style="font-family:ui-monospace,Menlo,monospace; color:#d24034; font-size:12.5px; min-width:24px">${String(k + 1).padStart(2, '0')}</span>
          <div style="flex:1">
            <div style="font-weight:600; color:#111">${_escHtml(it.label || '')}</div>
            <div style="color:#444; font-size:13.5px">${_escHtml(it.text || '')}</div>
          </div>
        </div>
      `).join('');
      body = items ? `<div style="margin-top:10px">${items}</div>` : '';
    } else {
      const imgs = (s.images || []).map((im, k) => `
        <details style="margin-top:6px">
          <summary style="font-size:12px; color:#666; cursor:pointer">Image ${k + 1} prompt</summary>
          <div style="margin-top:6px; padding:8px 10px; background:#f3f3ef; border-radius:6px; font-family:ui-monospace,Menlo,monospace; font-size:11.5px; color:#333; white-space:pre-wrap; line-height:1.5">${_escHtml(im.image_prompt || '')}</div>
        </details>
      `).join('');
      body = imgs ? `<div style="margin-top:10px">${imgs}</div>` : '';
    }

    return `
      <div style="padding:14px 0; border-bottom:1px solid #ececea">
        <div style="display:flex; align-items:center; gap:8px; margin-bottom:6px">
          <span style="font-family:ui-monospace,Menlo,monospace; font-size:12px; color:#7a7a73">${String(i + 1).padStart(2, '0')}</span>
          <span style="text-transform:uppercase; font-size:11px; letter-spacing:.08em; color:${tagColor}; font-weight:600">${role}</span>
          ${layoutBadge}
        </div>
        <div style="font-family:'Bricolage Grotesque',sans-serif; font-weight:700; font-size:20px; color:#111; line-height:1.25">${headline}</div>
        ${emphasis ? `<div style="margin-top:4px; font-size:12px; color:#7a7a73">emphasis: <span style="color:#d24034; font-style:italic">${emphasis}</span></div>` : ''}
        ${support}
        ${body}
      </div>
    `;
  }).join('');

  document.getElementById('carousel-plan-review').style.display = '';
}

function _renderLogs(logEl, logs) {
  if (!logEl || !Array.isArray(logs)) return;
  const next = logs.join('\n');
  if (logEl.textContent !== next) {
    const wasAtBottom = (logEl.scrollHeight - logEl.scrollTop - logEl.clientHeight) < 30;
    logEl.textContent = next;
    if (wasAtBottom) logEl.scrollTop = logEl.scrollHeight;
  }
}

function _startCarouselPolling(job_id, opts = {}) {
  const onApproval = opts.onApproval || (() => {});
  const onCompleted = opts.onCompleted || (() => {});
  const onError = opts.onError || (() => {});

  const progFill = document.getElementById('carousel-progress-fill');
  const progMsg  = document.getElementById('carousel-progress-msg');
  const logEl    = document.getElementById('carousel-log');

  if (_carouselPollTimer) clearInterval(_carouselPollTimer);
  _carouselPollTimer = setInterval(async () => {
    try {
      const job = await fetch(`/api/job/${job_id}`).then(r => r.json());
      progFill.style.width = (job.progress || 0) + '%';
      progMsg.textContent  = job.message || '';
      _renderLogs(logEl, job.logs);

      if (job.status === 'awaiting_approval') {
        clearInterval(_carouselPollTimer); _carouselPollTimer = null;
        onApproval(job);
      } else if (job.status === 'completed') {
        clearInterval(_carouselPollTimer); _carouselPollTimer = null;
        onCompleted(job);
      } else if (job.status === 'error') {
        clearInterval(_carouselPollTimer); _carouselPollTimer = null;
        progFill.style.width = '100%';
        progFill.style.background = '#e53935';
        progMsg.textContent = '✕ ' + (job.message || 'Error occurred');
        onError(job);
      }
    } catch (_) {}
  }, 2000);
}

async function startCarouselGen() {
  const input = document.getElementById('carousel-input').value.trim();
  if (!input) return;

  const btn      = document.getElementById('carousel-gen-btn');
  const progWrap = document.getElementById('carousel-progress-wrap');
  const progFill = document.getElementById('carousel-progress-fill');
  const progMsg  = document.getElementById('carousel-progress-msg');
  const logEl    = document.getElementById('carousel-log');
  const results  = document.getElementById('carousel-results');
  const review   = document.getElementById('carousel-plan-review');

  btn.disabled = true;
  btn.innerHTML = `${_SPIN_SVG} Writing plan…`;
  progFill.style.background = '';
  progFill.style.width = '3%';
  progMsg.textContent = 'Starting...';
  progWrap.style.display = 'flex';
  if (logEl) { logEl.textContent = ''; logEl.style.display = 'block'; }
  results.style.display = 'none';
  review.style.display = 'none';
  _carouselPlan = null;
  _carouselJobId = null;

  try {
    const { job_id, error } = await fetch('/api/carousel/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ input }),
    }).then(r => r.json());
    if (error) throw new Error(error);

    _carouselJobId = job_id;

    _startCarouselPolling(job_id, {
      onApproval: (job) => {
        btn.disabled = false;
        btn.innerHTML = `${_PLAY_SVG} Generate Carousel`;
        progMsg.textContent = job.message || 'Plan ready — review and approve.';
        renderCarouselPlan(job.plan);
      },
      onCompleted: (job) => {
        btn.disabled = false;
        btn.innerHTML = `${_PLAY_SVG} Generate Carousel`;
        renderCarouselSlides(job.result);
        setTimeout(() => { progWrap.style.display = 'none'; }, 1200);
      },
      onError: () => {
        btn.disabled = false;
        btn.innerHTML = `${_PLAY_SVG} Generate Carousel`;
      },
    });

  } catch (e) {
    btn.disabled = false;
    btn.innerHTML = `${_PLAY_SVG} Generate Carousel`;
    progMsg.textContent = '✕ ' + (e.message || 'Error occurred');
    progFill.style.width = '100%';
    progFill.style.background = '#e53935';
  }
}

async function approveCarouselPlan() {
  if (!_carouselJobId) return;
  const approveBtn = document.getElementById('carousel-approve-btn');
  const rejectBtn = document.getElementById('carousel-reject-btn');
  const review = document.getElementById('carousel-plan-review');
  const progFill = document.getElementById('carousel-progress-fill');
  const progMsg = document.getElementById('carousel-progress-msg');

  approveBtn.disabled = true;
  rejectBtn.disabled = true;
  approveBtn.innerHTML = `${_SPIN_SVG} Generating images…`;
  progFill.style.width = '5%';
  progFill.style.background = '';
  progMsg.textContent = 'Approved — starting image generation...';

  try {
    const resp = await fetch(`/api/carousel/approve/${_carouselJobId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ plan: _carouselPlan }),
    }).then(r => r.json());
    if (resp.error) throw new Error(resp.error);

    _startCarouselPolling(_carouselJobId, {
      onCompleted: (job) => {
        review.style.display = 'none';
        approveBtn.disabled = false;
        rejectBtn.disabled = false;
        approveBtn.innerHTML = `Approve &amp; generate images`;
        renderCarouselSlides(job.result);
        setTimeout(() => { document.getElementById('carousel-progress-wrap').style.display = 'none'; }, 1200);
      },
      onError: () => {
        approveBtn.disabled = false;
        rejectBtn.disabled = false;
        approveBtn.innerHTML = `Approve &amp; generate images`;
      },
    });

  } catch (e) {
    approveBtn.disabled = false;
    rejectBtn.disabled = false;
    approveBtn.innerHTML = `Approve &amp; generate images`;
    progMsg.textContent = '✕ ' + (e.message || 'Error occurred');
    progFill.style.width = '100%';
    progFill.style.background = '#e53935';
  }
}

function cancelCarouselPlan() {
  document.getElementById('carousel-plan-review').style.display = 'none';
  document.getElementById('carousel-progress-wrap').style.display = 'none';
  _carouselJobId = null;
  _carouselPlan = null;
}

function renderCarouselSlides(result) {
  const results = document.getElementById('carousel-results');
  const grid = document.getElementById('carousel-slides-grid');
  const meta = document.getElementById('carousel-results-meta');
  if (!result?.slides?.length) return;

  meta.textContent = `${result.slides.length} slides`;
  grid.innerHTML = result.slides.map((filename, i) => {
    const url = `/carousel-output/${result.job_id}/${filename}`;
    return `
      <div class="carousel-slide-card">
        <img src="${url}" loading="lazy" alt="Slide ${i + 1}">
        <div class="carousel-slide-foot">
          <span class="carousel-slide-num">Slide ${i + 1}</span>
          <a class="carousel-slide-dl" href="${url}" download="${filename}">Download</a>
        </div>
      </div>
    `;
  }).join('');
  results.style.display = '';
}
