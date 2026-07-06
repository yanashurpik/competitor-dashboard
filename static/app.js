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
const HOOKS_PER_PAGE = 10;
let _allHooks = [];
let _hooksPage = 0;

function renderHooks(hooks) {
  _allHooks = hooks || [];
  _hooksPage = 0;
  _renderHooksPage();
}

function hooksPageMove(delta) {
  const maxPage = Math.max(0, Math.ceil(_allHooks.length / HOOKS_PER_PAGE) - 1);
  _hooksPage = Math.min(maxPage, Math.max(0, _hooksPage + delta));
  _renderHooksPage();
}

function _renderHooksPage() {
  const tbody = document.getElementById('hooks-tbody');
  const meta  = document.getElementById('hooks-meta');
  const pager = document.getElementById('hooks-pager');
  const hooks = _allHooks;
  if (!hooks.length) { if (pager) pager.style.display = 'none'; return; }

  if (meta) meta.textContent = `${hooks.length} hook${hooks.length !== 1 ? 's' : ''} collected`;

  const start = _hooksPage * HOOKS_PER_PAGE;
  const pageHooks = hooks.slice(start, start + HOOKS_PER_PAGE);

  if (pager) {
    if (hooks.length > HOOKS_PER_PAGE) {
      pager.style.display = 'flex';
      const info = document.getElementById('hooks-pager-info');
      if (info) info.textContent = `${start + 1}–${start + pageHooks.length} of ${hooks.length}`;
      const prev = document.getElementById('hooks-prev');
      const next = document.getElementById('hooks-next');
      if (prev) prev.disabled = _hooksPage === 0;
      if (next) next.disabled = start + HOOKS_PER_PAGE >= hooks.length;
    } else {
      pager.style.display = 'none';
    }
  }

  const typeClass = {
    'Question':    'question',
    'Stat':        'stat',
    'Story':       'story',
    'Bold Claim':  'bold-claim',
    'How-To':      'how-to',
    'Controversy': 'controversy',
  };

  tbody.innerHTML = pageHooks.map(h => {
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

  // Switch views — hide ALL other views (user may be coming from the
  // planner/carousel/scheduler tabs, not just the overview)
  _resetNav('nav-intel-btn');
  const view = document.getElementById('competitor-view');
  view.style.display = 'flex';
  document.getElementById('topbar-actions').style.display = '';
  setText('topbar-title', 'Competitor Intelligence');
  setText('topbar-sub', 'FrameGen Studio · your weekly competitive brief');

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
      _cvTopPosts = topPosts;
      postsCard.style.display = '';
      postsGrid.className = 'post-cards-list';
      postsGrid.innerHTML = topPosts.map((p, i) => {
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

        const typeClass = p.hook_type ? p.hook_type.toLowerCase().replace(/\s/g, '-') : '';
        const linkAttr = p.url ? `href="${esc(p.url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()"` : '';

        return `<div class="post-card-row post-card-clickable" onclick="openPostCaptionModal(${i})">
          <a class="post-card-thumb" ${linkAttr}>
            ${thumb}
            ${stats ? `<div class="post-card-stats">${stats}</div>` : ''}
          </a>
          <div class="post-card-info">
            ${hookText ? `<div class="post-card-hook">"${esc(hookText)}"</div>` : ''}
            <div class="post-card-foot">
              ${p.cta ? `<span class="post-card-cta">CTA: ${esc(p.cta)}</span>` : ''}
              ${p.hook_type ? `<span class="type-badge ${typeClass}">${esc(p.hook_type)}</span>` : ''}
              ${p.caption ? `<span class="post-card-more">Read caption →</span>` : ''}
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
  _resetNav('nav-intel-btn');
  document.getElementById('overview-view').style.display  = 'flex';
  document.getElementById('topbar-actions').style.display = '';
  setText('topbar-title', 'Competitor Intelligence');
  setText('topbar-sub', 'FrameGen Studio · your weekly competitive brief');
  document.querySelectorAll('.comp-item').forEach(el => el.classList.remove('active'));
}

document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  const ideaModal = document.getElementById('idea-modal');
  if (ideaModal && ideaModal.style.display !== 'none') { closeIdeaModal(); return; }
  showOverview();
});

// ─── VIEW SWITCHING (Intelligence vs Carousel Generator) ──
const _ALL_NAV_BTNS  = ['nav-intel-btn', 'nav-carousel-btn', 'nav-planner-btn', 'nav-hookbank-btn', 'nav-scheduler-btn'];
const _ALL_VIEWS     = ['overview-view', 'competitor-view', 'carousel-view', 'planner-view', 'hookbank-view', 'scheduler-view'];

function _resetNav(activeId) {
  _ALL_NAV_BTNS.forEach(id => document.getElementById(id)?.classList.remove('active'));
  document.getElementById(activeId)?.classList.add('active');
  _ALL_VIEWS.forEach(id => { const el = document.getElementById(id); if (el) el.style.display = 'none'; });
}

function showIntelligenceView() {
  _resetNav('nav-intel-btn');
  document.getElementById('overview-view').style.display  = 'flex';
  document.getElementById('topbar-actions').style.display = '';
  setText('topbar-title', 'Competitor Intelligence');
  setText('topbar-sub', 'FrameGen Studio · your weekly competitive brief');
}

function showCarouselView() {
  _resetNav('nav-carousel-btn');
  document.getElementById('carousel-view').style.display  = 'flex';
  document.getElementById('topbar-actions').style.display = 'none';
  setText('topbar-title', 'Carousel Generator');
  setText('topbar-sub', 'FrameGen Studio · turn a link or idea into a finished carousel');
}

function showPlannerView() {
  _resetNav('nav-planner-btn');
  document.getElementById('planner-view').style.display = 'flex';
  document.getElementById('topbar-actions').style.display = 'none';
  setText('topbar-title', 'Content Planner');
  setText('topbar-sub', 'Plan and schedule your content ideas');
  if (!_plannerLoaded) {
    _plannerLoaded = true;
    (async () => {
      await _plannerMigrateOnce();
      await _plannerRefresh();
    })();
  } else {
    _plannerRefresh();
  }
}

// ─── PLANNER ─────────────────────────────────────────
const _PLANNER_LS_KEY = 'framegen_planner_ideas';
const _PLANNER_MIGRATED_KEY = 'framegen_planner_migrated_v1';
const _TYPE_CLASS = { 'Reel': 'reel', 'Carousel': 'carousel', 'Story': 'story-fmt', 'Static': 'static-post' };
let _calView = new Date();
let _editingId = null;
let _ideas = [];
let _scheduledPosts = [];
let _plannerLoaded = false;

function _ymd(d) {
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}

async function _plannerFetchIdeas() {
  try {
    const r = await fetch('/api/planner/ideas');
    const j = await r.json();
    if (j && j.ok && Array.isArray(j.ideas)) return j.ideas;
  } catch (e) { console.error('[planner] fetch failed', e); }
  return [];
}

async function _plannerMigrateOnce() {
  if (localStorage.getItem(_PLANNER_MIGRATED_KEY) === '1') return;
  let legacy = [];
  try { legacy = JSON.parse(localStorage.getItem(_PLANNER_LS_KEY)) || []; } catch (_) { legacy = []; }
  if (!legacy.length) { localStorage.setItem(_PLANNER_MIGRATED_KEY, '1'); return; }
  let migrated = 0;
  for (const it of legacy) {
    if (!it || !it.text || !it.date) continue;
    try {
      const r = await fetch('/api/planner/ideas', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: it.text, date: it.date, type: it.type || 'Reel', notes: it.notes || '' }),
      });
      if (r.ok) migrated++;
    } catch (e) { console.warn('[planner] migrate one failed', e); }
  }
  if (migrated === legacy.length) localStorage.removeItem(_PLANNER_LS_KEY);
  localStorage.setItem(_PLANNER_MIGRATED_KEY, '1');
}

async function _plannerRefresh() {
  [_ideas] = await Promise.all([
    _plannerFetchIdeas(),
    fetch('/api/scheduler/posts').then(r => r.json()).then(j => { _scheduledPosts = (j.posts || []); }).catch(() => {}),
  ]);
  renderCalendar();
}

function renderCalendar() {
  const grid = document.getElementById('cal-grid');
  const label = document.getElementById('cal-month');
  if (!grid) return;
  const year = _calView.getFullYear(), month = _calView.getMonth();
  label.textContent = _calView.toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
  const first = new Date(year, month, 1);
  const startOffset = (first.getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const todayStr = _ymd(new Date());
  let cells = '';
  for (let i = 0; i < startOffset; i++) cells += '<div class="cal-cell blank"></div>';
  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = _ymd(new Date(year, month, d));
    const dayIdeas = _ideas.filter(i => i.date === dateStr);
    const dayPosts = _scheduledPosts.filter(p => {
      const ref = p.scheduled_for || p.created_at || '';
      return ref && _ymd(new Date(ref)) === dateStr;
    });
    const isToday = dateStr === todayStr;
    const ideaChips = dayIdeas.slice(0, 3).map(i =>
      `<div class="cal-chip ${_TYPE_CLASS[i.type] || ''}" onclick="event.stopPropagation();openIdeaModal('${dateStr}',${i.id})" title="${esc(i.text)}"><span class="cal-chip-dot"></span><span class="cal-chip-text">${esc(i.text)}</span></div>`
    ).join('');
    const postChips = dayPosts.map(p => {
      const isPublished = p.status === 'published';
      const label = isPublished ? '[Posted]' : '[Scheduled]';
      const cls = isPublished ? 'cal-chip--posted' : 'cal-chip--scheduled';
      return `<div class="cal-chip ${cls}" onclick="event.stopPropagation();openPostPreview(${p.id})" title="${esc(p.hook_text || p.caption || '')}"><span class="cal-chip-dot"></span><span class="cal-chip-text">${label} ${esc(p.hook_text || 'Reel')}</span></div>`;
    }).join('');
    const allCount = dayIdeas.length + dayPosts.length;
    const shownCount = dayIdeas.slice(0, 3).length + dayPosts.length;
    const more = allCount > shownCount ? `<div class="cal-more">+${allCount - shownCount} more</div>` : '';
    cells += `<div class="cal-cell${isToday ? ' today' : ''}" onclick="openIdeaModal('${dateStr}')"><div class="cal-date"><span class="cal-daynum">${d}</span><span class="cal-add">+</span></div><div class="cal-chips">${ideaChips}${postChips}${more}</div></div>`;
  }
  const total = startOffset + daysInMonth;
  const trailing = (7 - (total % 7)) % 7;
  for (let i = 0; i < trailing; i++) cells += '<div class="cal-cell blank"></div>';
  grid.innerHTML = cells;
}

function calMove(delta) { _calView = new Date(_calView.getFullYear(), _calView.getMonth() + delta, 1); renderCalendar(); }
function calToday() { _calView = new Date(); renderCalendar(); }

function openPostPreview(postId) {
  const p = _scheduledPosts.find(x => x.id === postId);
  if (!p) return;
  const modal = document.getElementById('post-preview-modal');
  const isPublished = p.status === 'published';
  const isVideo = (p.media_url || '').match(/\.(mp4|mov|webm)/i);
  const dateRef = p.scheduled_for || p.created_at || '';
  const dtStr = dateRef ? new Date(dateRef).toLocaleString('en-US', { weekday: 'short', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—';

  let mediaHtml = '';
  if (p.media_url && isVideo) {
    mediaHtml = `<video src="${esc(p.media_url)}" class="pp-media" controls playsinline></video>`;
  } else if (p.media_url) {
    mediaHtml = `<img src="${esc(p.media_url)}" class="pp-media" alt="">`;
  }

  document.getElementById('pp-status').textContent = isPublished ? 'Posted' : 'Scheduled';
  document.getElementById('pp-status').className = 'pp-status ' + (isPublished ? 'pp-status--posted' : 'pp-status--scheduled');
  document.getElementById('pp-date').textContent = dtStr;
  document.getElementById('pp-acct').textContent = p.account_label ? '@' + p.account_label : '';
  document.getElementById('pp-hook').textContent = p.hook_text || '';
  document.getElementById('pp-caption').textContent = p.caption || '';
  document.getElementById('pp-media-wrap').innerHTML = mediaHtml;
  modal.style.display = 'flex';
}
function closePostPreview() { document.getElementById('post-preview-modal').style.display = 'none'; }

function openIdeaModal(dateStr, ideaId) {
  _editingId = (ideaId === undefined || ideaId === null || ideaId === '') ? null : Number(ideaId);
  const modal = document.getElementById('idea-modal');
  const delBtn = document.getElementById('idea-delete');
  if (_editingId) {
    const idea = _ideas.find(i => i.id === _editingId);
    if (idea) {
      setText('modal-title', 'Edit post idea');
      document.getElementById('idea-text').value = idea.text || '';
      document.getElementById('idea-date').value = idea.date || dateStr || _ymd(new Date());
      document.getElementById('idea-type').value = idea.type || 'Reel';
      document.getElementById('idea-notes').value = idea.notes || '';
      delBtn.style.display = '';
    }
  } else {
    setText('modal-title', 'New post idea');
    document.getElementById('idea-text').value = '';
    document.getElementById('idea-date').value = dateStr || _ymd(new Date());
    document.getElementById('idea-type').value = 'Reel';
    document.getElementById('idea-notes').value = '';
    delBtn.style.display = 'none';
  }
  modal.style.display = 'flex';
  setTimeout(() => document.getElementById('idea-text').focus(), 50);
}

function closeIdeaModal() { document.getElementById('idea-modal').style.display = 'none'; _editingId = null; }

async function saveIdea() {
  const text = document.getElementById('idea-text').value.trim();
  const date = document.getElementById('idea-date').value;
  const type = document.getElementById('idea-type').value;
  const notes = document.getElementById('idea-notes').value.trim();
  if (!text) { document.getElementById('idea-text').focus(); return; }
  if (!date) { document.getElementById('idea-date').focus(); return; }
  const saveBtn = document.querySelector('.planner-btn-save');
  if (saveBtn) saveBtn.disabled = true;
  try {
    const url = _editingId ? `/api/planner/ideas/${_editingId}` : '/api/planner/ideas';
    const method = _editingId ? 'PUT' : 'POST';
    const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, date, type, notes }) });
    const j = await r.json();
    if (!r.ok || !j.ok) { alert('Save failed: ' + (j && j.error ? j.error : 'unknown error')); return; }
    const dObj = new Date(date + 'T00:00:00');
    if (!isNaN(dObj)) _calView = new Date(dObj.getFullYear(), dObj.getMonth(), 1);
    closeIdeaModal();
    await _plannerRefresh();
  } finally {
    if (saveBtn) saveBtn.disabled = false;
  }
}

async function deleteIdea() {
  if (!_editingId) return;
  const delBtn = document.getElementById('idea-delete');
  if (delBtn) delBtn.disabled = true;
  try {
    const r = await fetch(`/api/planner/ideas/${_editingId}`, { method: 'DELETE' });
    const j = await r.json();
    if (!r.ok || !j.ok) { alert('Delete failed: ' + (j && j.error ? j.error : 'unknown error')); return; }
    closeIdeaModal();
    await _plannerRefresh();
  } finally {
    if (delBtn) delBtn.disabled = false;
  }
}

// ─── CAROUSEL GENERATOR ──────────────────────────────
let _carouselPollTimer = null;
let _carouselJobId = null;
let _carouselPlan = null;
let _carouselCategory = 'product'; // 'product' uses /product + Gen Z Beauty; 'fashion' uses /clothes + Gen Z Streetwear
let _carouselSections = [];        // body template sections in click order; empty = Claude decides

function selectCarouselCategory(cat) {
  if (cat !== 'product' && cat !== 'fashion') return;
  _carouselCategory = cat;
  const sel = document.getElementById('carousel-category');
  if (sel && sel.value !== cat) sel.value = cat;
  // Fashion is a fixed 6-slide template — the section picker only applies to product mode.
  const wrap = document.getElementById('carousel-sections-wrap');
  if (wrap) wrap.style.display = cat === 'fashion' ? 'none' : '';
}

function toggleSectionsDropdown(e) {
  if (e) e.stopPropagation();
  const panel = document.getElementById('carousel-sections-panel');
  const btn   = document.getElementById('carousel-sections-btn');
  if (!panel) return;
  const open = panel.style.display !== 'none';
  panel.style.display = open ? 'none' : 'flex';
  if (btn) btn.setAttribute('aria-expanded', String(!open));
}

document.addEventListener('click', (e) => {
  const panel = document.getElementById('carousel-sections-panel');
  const wrap  = document.getElementById('carousel-sections-wrap');
  if (panel && panel.style.display !== 'none' && wrap && !wrap.contains(e.target)) {
    panel.style.display = 'none';
    document.getElementById('carousel-sections-btn')?.setAttribute('aria-expanded', 'false');
  }
});

function toggleCarouselSection(s) {
  const i = _carouselSections.indexOf(s);
  if (i >= 0) _carouselSections.splice(i, 1); else _carouselSections.push(s);
  document.querySelectorAll('.sec-dd-item').forEach(item => {
    const id  = parseInt(item.dataset.section, 10);
    const pos = _carouselSections.indexOf(id);
    const cb  = item.querySelector('input[type="checkbox"]');
    if (cb) cb.checked = pos >= 0;
    const badge = item.querySelector('.sec-dd-num');
    if (badge) badge.textContent = pos >= 0 ? String(pos + 2) : '';
  });
  const label = document.getElementById('carousel-slide-count');
  if (label) {
    label.textContent = _carouselSections.length
      ? `${_carouselSections.length + 2} slides (hook + ${_carouselSections.length} + CTA)`
      : 'auto — Claude picks 5–8 slides';
  }
}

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
  meta.textContent = `${slides.length} slides · ${imageCount} images · product anchored by random photo from /product/`;
  const conceptLine = plan.brand_concept ? `brand_concept — ${plan.brand_concept}` : '';
  concept.innerHTML = conceptLine ? `<div>${_escHtml(conceptLine)}</div>` : '';

  list.innerHTML = slides.map((s, i) => {
    const role = s.role || 'body';
    const layout = s.layout || 'image';
    const headline = _escHtml(s.headline || '');
    const emphasis = (s.emphasis || []).map(_escHtml).join(', ');
    const support = s.support ? `<div style="margin-top:4px; color:#7a7a73; font-size:13.5px">${_escHtml(s.support)}</div>` : '';
    const tagColor = role === 'hook' ? '#CC3325' : role === 'cta' ? '#1d5cff' : '#444';
    const layoutBadge = `<span style="font-family:ui-monospace,Menlo,monospace; font-size:11px; padding:2px 8px; border-radius:10px; background:#f3f3ef; color:#444; margin-left:8px">${layout}</span>`;

    // FrameGen template section badge + slot-vs-image sanity check
    const FG_SLOTS = [1, 5, 1, 3, 2, 2, 3, 3, 1];
    const FG_NAMES = ['Cover', 'Refine', 'Full Image', 'Store Images', 'Turn Any Image', 'Consistent Shoots', 'Ad Campaigns', 'Scale', 'CTA'];
    const secIdx = Number.isInteger(s.template_section) ? s.template_section : -1;
    const nImgs = (s.images || []).length;
    const slotOk = secIdx >= 0 && secIdx < FG_SLOTS.length && FG_SLOTS[secIdx] === nImgs;
    const secBadge = secIdx >= 0
      ? `<span style="font-family:ui-monospace,Menlo,monospace; font-size:11px; padding:2px 8px; border-radius:10px; background:${slotOk ? '#e3f0e7' : '#fce4ec'}; color:${slotOk ? '#3f7a59' : '#c2185b'}; margin-left:6px" title="Template section ${secIdx} · ${FG_SLOTS[secIdx]} slots">§${secIdx} ${FG_NAMES[secIdx]} (${nImgs}/${FG_SLOTS[secIdx]})</span>`
      : `<span style="font-family:ui-monospace,Menlo,monospace; font-size:11px; padding:2px 8px; border-radius:10px; background:#fce4ec; color:#c2185b; margin-left:6px" title="No template_section — plan predates the FrameGen catalog">no §</span>`;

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
        <div style="display:flex; align-items:center; gap:8px; margin-bottom:6px; flex-wrap:wrap">
          <span style="font-family:ui-monospace,Menlo,monospace; font-size:12px; color:#7a7a73">${String(i + 1).padStart(2, '0')}</span>
          <span style="text-transform:uppercase; font-size:11px; letter-spacing:.08em; color:${tagColor}; font-weight:600">${role}</span>
          ${layoutBadge}
          ${secBadge}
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
      body: JSON.stringify({
        input,
        category: _carouselCategory,
        sections: _carouselCategory === 'product' && _carouselSections.length ? _carouselSections : undefined,
      }),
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

// ─── SCHEDULER ───────────────────────────────────────

let _schAccounts = [];
let _pickerHooks = [];

function showSchedulerView() {
  _resetNav('nav-scheduler-btn');
  document.getElementById('scheduler-view').style.display = 'flex';
  document.getElementById('topbar-actions').style.display = 'none';

  setText('topbar-title', 'Scheduler');
  setText('topbar-sub', 'Generate caption → schedule to Instagram in one click');

  loadSchedulerAccounts();
  loadSchedulerQueue();
}

// ─── MEDIA UPLOAD ────────────────────────────────────

let _schMediaUrl      = '';
let _schMediaFilename = '';
let _schUploading     = false;

const _SCH_DZ_STATES = ['sch-dz-empty', 'sch-dz-uploading', 'sch-dz-large', 'sch-dz-preview', 'sch-dz-error'];

function _schDzShow(stateId) {
  _SCH_DZ_STATES.forEach(id => {
    const el = document.getElementById(id);
    if (el) el.style.display = id === stateId ? 'flex' : 'none';
  });
}

function schDragOver(e) {
  e.preventDefault();
  document.getElementById('sch-dropzone')?.classList.add('sch-dropzone--over');
}
function schDragLeave(e) {
  document.getElementById('sch-dropzone')?.classList.remove('sch-dropzone--over');
}
function schDrop(e) {
  e.preventDefault();
  document.getElementById('sch-dropzone')?.classList.remove('sch-dropzone--over');
  const file = e.dataTransfer?.files?.[0];
  if (file) _schUploadFile(file);
}

function schFileSelected(input) {
  const file = input.files?.[0];
  if (file) _schUploadFile(file);
  input.value = '';
}

function schRemoveMedia(e) {
  if (e) e.stopPropagation();
  _schMediaUrl      = '';
  _schMediaFilename = '';
  _schUploading     = false;
  const img = document.getElementById('sch-preview-img');
  if (img) img.src = '';
  _schDzShow('sch-dz-empty');
  schCheckReady();
}

function _schFmtSize(bytes) {
  return bytes > 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${(bytes / 1024).toFixed(0)} KB`;
}

function _schSetPreview(file, url, filename) {
  const isVideo = file.type.startsWith('video/');
  const imgEl   = document.getElementById('sch-preview-img');
  const vidEl   = document.getElementById('sch-preview-video');
  if (imgEl) { imgEl.style.display = isVideo ? 'none' : 'block'; imgEl.src = isVideo ? '' : URL.createObjectURL(file); }
  if (vidEl) vidEl.style.display = isVideo ? 'flex' : 'none';
  const nameEl = document.getElementById('sch-preview-name');
  const sizeEl = document.getElementById('sch-preview-size');
  if (nameEl) nameEl.textContent = filename || file.name;
  if (sizeEl) sizeEl.textContent = _schFmtSize(file.size);
  _schMediaUrl      = url;
  _schMediaFilename = filename || file.name;
  _schDzShow('sch-dz-preview');
  schCheckReady();
}

async function _schUploadFile(file) {
  const ALLOWED = ['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'video/mp4', 'video/quicktime', 'video/webm'];
  if (!ALLOWED.includes(file.type)) {
    _schDzShow('sch-dz-error');
    const errEl = document.getElementById('sch-dz-error-msg');
    if (errEl) errEl.textContent = `Unsupported format: ${file.type || file.name.split('.').pop()}`;
    return;
  }

  _schUploading     = true;
  _schMediaUrl      = '';
  _schMediaFilename = '';

  const isVideo    = file.type.startsWith('video/');
  const DIRECT_MAX = 4 * 1024 * 1024;

  // Large videos → presign + direct PUT to Cloudflare R2 (no serverless size limit)
  if (isVideo && file.size > DIRECT_MAX) {
    await _schPresignUpload(file);
    return;
  }

  // Small files (and images) → proxy through Flask (Pillow compresses images automatically)
  const nameEl = document.getElementById('sch-dz-upload-name');
  if (nameEl) nameEl.textContent = file.name;
  _schDzShow('sch-dz-uploading');

  const fd = new FormData();
  fd.append('file', file);

  try {
    const r    = await fetch('/api/scheduler/media', { method: 'POST', body: fd });
    const resp = await r.json();
    if (!resp.ok) throw new Error(resp.error || 'Upload failed');
    _schSetPreview(file, resp.url, resp.filename || file.name);
  } catch (e) {
    _schDzShow('sch-dz-error');
    const errEl = document.getElementById('sch-dz-error-msg');
    if (errEl) errEl.textContent = e.message || 'Upload failed';
  } finally {
    _schUploading = false;
  }
}

async function _schPresignUpload(file) {
  const nameEl = document.getElementById('sch-dz-large-name');
  const pctEl  = document.getElementById('sch-dz-large-pct');
  if (nameEl) nameEl.textContent = `${file.name} · ${_schFmtSize(file.size)}`;
  if (pctEl)  pctEl.textContent  = 'Getting upload URL…';
  _schDzShow('sch-dz-large');

  try {
    // Step 1: get pre-signed R2 URL from Zernio
    const params = new URLSearchParams({ filename: file.name, contentType: file.type });
    const pr = await fetch(`/api/scheduler/media/presign?${params}`);
    const pj = await pr.json();
    if (!pj.ok) throw new Error(pj.error || 'Could not get upload URL');

    // Step 2: PUT file directly to Cloudflare R2 (no size limit)
    if (pctEl) pctEl.textContent = 'Uploading…';

    const xhr = new XMLHttpRequest();
    await new Promise((resolve, reject) => {
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && pctEl)
          pctEl.textContent = `Uploading… ${Math.round(e.loaded / e.total * 100)}%`;
      };
      xhr.onload = () => (xhr.status >= 200 && xhr.status < 300) ? resolve() : reject(new Error(`R2 upload failed: ${xhr.status}`));
      xhr.onerror = () => reject(new Error('Network error during upload'));
      xhr.open('PUT', pj.uploadUrl);
      xhr.setRequestHeader('Content-Type', file.type);
      xhr.send(file);
    });

    // Step 3: use the public CDN URL returned by presign
    _schSetPreview(file, pj.publicUrl, file.name);
  } catch (e) {
    _schDzShow('sch-dz-error');
    const errEl = document.getElementById('sch-dz-error-msg');
    if (errEl) errEl.textContent = e.message || 'Upload failed';
  } finally {
    _schUploading = false;
  }
}

async function loadSchedulerAccounts() {
  const sel    = document.getElementById('sch-account');
  const status = document.getElementById('sch-account-status');
  if (!sel) return;

  try {
    const { ok, accounts, error } = await fetch('/api/scheduler/accounts').then(r => r.json());
    if (!ok) {
      sel.innerHTML = '<option value="">No accounts — check ZERNIO key</option>';
      if (status) { status.textContent = error || 'Zernio not connected'; status.style.color = '#e53935'; }
      return;
    }
    _schAccounts = accounts || [];
    if (!_schAccounts.length) {
      sel.innerHTML = '<option value="">No Instagram accounts found</option>';
      if (status) { status.textContent = 'Connect Instagram at zernio.com'; status.style.color = 'var(--muted)'; }
      return;
    }
    sel.innerHTML = _schAccounts.map(a =>
      `<option value="${esc(a.id)}" data-label="${esc(a.label)}">@${esc(a.label)}</option>`
    ).join('');
    if (status) { status.textContent = `${_schAccounts.length} account${_schAccounts.length !== 1 ? 's' : ''} connected`; status.style.color = 'var(--mint-ink)'; }
  } catch (e) {
    sel.innerHTML = '<option value="">Failed to load accounts</option>';
    if (status) { status.textContent = 'Error: ' + e.message; status.style.color = '#e53935'; }
  }
}

function schCheckReady() {
  const hook  = document.getElementById('sch-hook')?.value.trim();
  const angle = document.getElementById('sch-angle')?.value.trim();
  const btn   = document.getElementById('sch-gen-btn');
  if (btn) btn.disabled = !(hook && angle);
}

function schUpdateCharCount() {
  const ta  = document.getElementById('sch-caption');
  const el  = document.getElementById('sch-char-count');
  if (!ta || !el) return;
  const len = ta.value.length;
  el.textContent = `${len} char${len !== 1 ? 's' : ''}`;
  el.style.color = len > 2200 ? '#e53935' : 'var(--muted)';
}

async function generateCaption() {
  const hook  = document.getElementById('sch-hook')?.value.trim();
  const angle = document.getElementById('sch-angle')?.value.trim();
  const cta   = document.getElementById('sch-cta')?.value || 'follow';
  if (!hook || !angle) return;

  const btn = document.getElementById('sch-gen-btn');
  btn.disabled = true;
  btn.innerHTML = `${_SPIN_SVG} Writing…`;

  try {
    const { ok, caption, error } = await fetch('/api/scheduler/caption', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hook_text: hook, angle, cta }),
    }).then(r => r.json());

    if (!ok) throw new Error(error || 'Generation failed');

    const wrap = document.getElementById('sch-caption-wrap');
    const ta   = document.getElementById('sch-caption');
    wrap.style.display = '';
    ta.value = caption;
    schUpdateCharCount();
    ta.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } catch (e) {
    const msg = document.getElementById('sch-post-msg');
    if (msg) { msg.textContent = e.message; msg.style.color = '#e53935'; }
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.5 4.5H18l-3.75 2.7 1.5 4.5L12 12l-3.75 2.7 1.5-4.5L6 7.5h4.5z"/></svg> Generate caption`;
    schCheckReady();
  }
}

async function schedulePost(publishNow = false) {
  const caption    = document.getElementById('sch-caption')?.value.trim();
  const accountSel = document.getElementById('sch-account');
  const account_id = accountSel?.value || '';
  const account_label = accountSel?.selectedOptions[0]?.dataset.label || accountSel?.selectedOptions[0]?.text?.replace(/^@/, '') || '';
  const msg     = document.getElementById('sch-post-msg');
  const postBtn = document.getElementById('sch-post-btn');
  const nowBtn  = document.getElementById('sch-now-btn');

  const clearMsg = () => { if (msg) { msg.textContent = ''; msg.style.color = ''; } };
  clearMsg();

  if (!caption) {
    if (msg) { msg.textContent = 'Generate a caption first.'; msg.style.color = '#e53935'; } return;
  }
  if (!account_id) {
    if (msg) { msg.textContent = 'Select an Instagram account.'; msg.style.color = '#e53935'; } return;
  }

  let scheduled_for = null;
  if (!publishNow) {
    const dateVal = document.getElementById('sch-date')?.value;
    const timeVal = document.getElementById('sch-time')?.value || '09:00';
    if (!dateVal) {
      if (msg) { msg.textContent = 'Pick a date to schedule.'; msg.style.color = '#e53935'; } return;
    }
    scheduled_for = new Date(`${dateVal}T${timeVal}`).toISOString();
  }

  const activeBtn = publishNow ? nowBtn : postBtn;
  if (activeBtn) { activeBtn.disabled = true; activeBtn.innerHTML = `${_SPIN_SVG} ${publishNow ? 'Publishing…' : 'Scheduling…'}`; }
  if (postBtn && publishNow) postBtn.disabled = true;
  if (nowBtn && !publishNow) nowBtn.disabled = true;

  try {
    const resp = await fetch('/api/scheduler/posts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        caption,
        account_id,
        account_label,
        publish_now: publishNow,
        scheduled_for,
        hook_text:      document.getElementById('sch-hook')?.value.trim() || '',
        angle:          document.getElementById('sch-angle')?.value.trim() || '',
        cta:            document.getElementById('sch-cta')?.value || 'follow',
        media_url:      _schMediaUrl || '',
        media_filename: _schMediaFilename || '',
      }),
    }).then(r => r.json());

    if (!resp.ok) throw new Error(resp.error || 'Failed');

    if (msg) {
      msg.style.color = 'var(--mint-ink)';
      msg.textContent = publishNow ? 'Posted to Instagram!' : 'Scheduled!';
      setTimeout(clearMsg, 4000);
    }

    ['sch-hook', 'sch-angle', 'sch-caption', 'sch-date'].forEach(id => {
      const el = document.getElementById(id); if (el) el.value = '';
    });
    const timeEl = document.getElementById('sch-time'); if (timeEl) timeEl.value = '09:00';
    document.getElementById('sch-caption-wrap').style.display = 'none';
    document.getElementById('sch-char-count').textContent = '';
    schRemoveMedia();
    schCheckReady();
    loadSchedulerQueue();

  } catch (e) {
    if (msg) { msg.textContent = e.message; msg.style.color = '#e53935'; }
  } finally {
    if (postBtn) { postBtn.disabled = false; postBtn.innerHTML = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg> Schedule post`; }
    if (nowBtn)  { nowBtn.disabled = false;  nowBtn.innerHTML  = `<svg width="10" height="10" viewBox="0 0 10 10"><polygon points="2,1 9,5 2,9" fill="currentColor"/></svg> Post now`; }
  }
}

async function loadSchedulerQueue() {
  const wrap = document.getElementById('sch-queue');
  try {
    const r = await fetch('/api/scheduler/posts');
    const j = await r.json();
    if (j.ok) { renderSchedulerQueue(j.posts || []); return; }
    if (wrap) wrap.innerHTML = `<div class="hb-empty" style="color:#e53935">Error loading queue: ${esc(j.error || 'unknown')}</div>`;
  } catch (e) {
    if (wrap) wrap.innerHTML = `<div class="hb-empty" style="color:#e53935">Could not reach server: ${esc(e.message)}</div>`;
  }
}

let _schQueuePosts = [];

function renderSchedulerQueue(posts) {
  const wrap = document.getElementById('sch-queue');
  const meta = document.getElementById('sch-queue-meta');
  if (!wrap) return;

  const upcoming = posts.filter(p => p.status !== 'deleted');
  _schQueuePosts = upcoming;
  if (meta) meta.textContent = upcoming.length ? `${upcoming.length} post${upcoming.length !== 1 ? 's' : ''}` : '';

  if (!upcoming.length) {
    wrap.innerHTML = '<div class="hb-empty">No posts scheduled yet — compose one above.</div>';
    return;
  }

  const statusColor = { scheduled: { bg: '#e3f0e7', ink: '#3f7a59' }, posted: { bg: '#e8eaf6', ink: '#283593' }, published: { bg: '#e8eaf6', ink: '#283593' }, failed: { bg: '#fce4ec', ink: '#c2185b' } };

  wrap.innerHTML = upcoming.map(p => {
    const sc    = statusColor[p.status] || statusColor.scheduled;
    const dtStr = p.scheduled_for
      ? new Date(p.scheduled_for).toLocaleString('en-US', { weekday: 'short', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
      : 'Posting now';
    const preview = (p.caption || '').slice(0, 120) + ((p.caption || '').length > 120 ? '…' : '');
    const canDelete = p.status === 'scheduled';

    const isVideo   = (p.media_filename || '').match(/\.(mp4|mov|webm)$/i);
    const mediaThumb = p.media_url
      ? (isVideo
          ? `<div class="sch-card-media-video"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/></svg></div>`
          : `<img class="sch-card-media-img" src="${esc(p.media_url)}" alt="" loading="lazy" onerror="this.style.display='none'">`)
      : '';

    return `
    <div class="sch-card" onclick="openSchPostDetail(${p.id})">
      ${mediaThumb ? `<div class="sch-card-thumb">${mediaThumb}</div>` : ''}
      <div class="sch-card-time">
        <div class="sch-card-dt">${esc(dtStr)}</div>
        ${p.account_label ? `<div class="sch-card-acct">@${esc(p.account_label)}</div>` : ''}
        <span class="sch-status-badge" style="background:${sc.bg}; color:${sc.ink}">${esc(p.status)}</span>
      </div>
      <div class="sch-card-body">
        ${p.hook_text ? `<div class="sch-card-hook">"${esc(p.hook_text.slice(0, 80))}${p.hook_text.length > 80 ? '…' : ''}"</div>` : ''}
        <div class="sch-card-caption">${esc(preview)}</div>
      </div>
      <div class="sch-card-actions">
        ${canDelete ? `<button class="hb-del-btn" onclick="event.stopPropagation(); deleteScheduledPost(${p.id})" title="Remove from queue">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
        </button>` : ''}
      </div>
    </div>`;
  }).join('');
}

async function deleteScheduledPost(id) {
  try {
    const resp = await fetch(`/api/scheduler/posts/${id}`, { method: 'DELETE' }).then(r => r.json());
    if (resp.ok) loadSchedulerQueue();
  } catch (_) {}
}

// ─── SCHEDULED POST DETAIL MODAL ─────────────────────

let _cvTopPosts = [];

function openPostCaptionModal(i) {
  const p = _cvTopPosts[i];
  const modal = document.getElementById('post-caption-modal');
  const body  = document.getElementById('post-caption-modal-body');
  if (!p || !modal || !body) return;

  const src = resolveImg(p.thumbnail);
  const stats = [
    p.plays ? `▶ ${fmtNum(p.plays)}` : '',
    p.likes ? `♥ ${fmtNum(p.likes)}` : '',
  ].filter(Boolean).join('  ');
  const typeClass = p.hook_type ? p.hook_type.toLowerCase().replace(/\s/g, '-') : '';
  const capLines = (p.caption || '').split('\n').map(l => l.trim()).filter(Boolean);
  const hookText = p.hook_text || capLines[0] || '';

  body.innerHTML = `
    <div style="display:flex; gap:14px; align-items:flex-start; margin-bottom:14px">
      ${src ? `<img src="${src}" alt="" style="width:110px; flex-shrink:0; border-radius:10px; border:1.5px solid var(--border)" onerror="this.style.display='none'">` : ''}
      <div style="display:flex; flex-direction:column; gap:8px; min-width:0">
        ${hookText ? `<div class="post-card-hook">"${esc(hookText)}"</div>` : ''}
        <div style="display:flex; gap:10px; align-items:center; flex-wrap:wrap">
          ${p.hook_type ? `<span class="type-badge ${typeClass}">${esc(p.hook_type)}</span>` : ''}
          ${stats ? `<span style="font-size:12px; color:var(--muted)">${stats}</span>` : ''}
          ${p.cta ? `<span class="post-card-cta">CTA: ${esc(p.cta)}</span>` : ''}
        </div>
        ${p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener" style="font-size:12px; color:var(--accent)">↗ View on Instagram</a>` : ''}
      </div>
    </div>
    <div class="sch-detail-caption">${esc(p.caption || 'No caption available.')}</div>`;
  modal.style.display = 'flex';
}

function closePostCaptionModal() {
  const modal = document.getElementById('post-caption-modal');
  if (modal) modal.style.display = 'none';
}

function openSchPostDetail(id) {
  const p = _schQueuePosts.find(x => x.id === id);
  const modal = document.getElementById('sch-post-modal');
  const body  = document.getElementById('sch-post-modal-body');
  if (!p || !modal || !body) return;

  const statusColor = { scheduled: { bg: '#e3f0e7', ink: '#3f7a59' }, posted: { bg: '#e8eaf6', ink: '#283593' }, published: { bg: '#e8eaf6', ink: '#283593' }, failed: { bg: '#fce4ec', ink: '#c2185b' } };
  const sc = statusColor[p.status] || statusColor.scheduled;
  const fmtDT = iso => iso ? new Date(iso).toLocaleString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';

  const isVideo = (p.media_filename || '').match(/\.(mp4|mov|webm)$/i);
  const media = p.media_url
    ? (isVideo
        ? `<video class="sch-detail-media" src="${esc(p.media_url)}" controls muted></video>`
        : `<img class="sch-detail-media" src="${esc(p.media_url)}" alt="" onerror="this.style.display='none'">`)
    : '';

  const row = (label, val) => val ? `<div class="sch-detail-row"><div class="sch-detail-label">${label}</div><div class="sch-detail-val">${val}</div></div>` : '';

  body.innerHTML = `
    ${row('Status', `<span class="sch-status-badge" style="background:${sc.bg}; color:${sc.ink}">${esc(p.status)}</span>`)}
    ${row(p.status === 'scheduled' ? 'Scheduled for' : 'Posted', p.scheduled_for ? esc(fmtDT(p.scheduled_for)) : 'Posted immediately')}
    ${row('Account', p.account_label ? '@' + esc(p.account_label) : '')}
    ${row('Hook', p.hook_text ? `"${esc(p.hook_text)}"` : '')}
    ${row('Angle', esc(p.angle || ''))}
    ${row('CTA', esc(p.cta || ''))}
    ${row('Creative', media)}
    ${row('Created', p.created_at ? esc(fmtDT(p.created_at)) : '')}
    <div class="sch-detail-row" style="flex-direction:column; gap:6px">
      <div class="sch-detail-label" style="width:auto">Full caption</div>
      <div class="sch-detail-caption">${esc(p.caption || '—')}</div>
    </div>
  `;
  modal.style.display = 'flex';
}

function closeSchPostModal() {
  const modal = document.getElementById('sch-post-modal');
  if (modal) modal.style.display = 'none';
}

// ─── HOOK PICKER MODAL ───────────────────────────────

async function openHookPicker() {
  const modal = document.getElementById('hook-picker-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  document.getElementById('hook-picker-search').value = '';

  try {
    const { ok, entries } = await fetch('/api/hook-bank').then(r => r.json());
    _pickerHooks = ok ? (entries || []) : [];
  } catch (_) { _pickerHooks = []; }

  filterPickerHooks();
  document.getElementById('hook-picker-search').focus();
}

function closeHookPicker(event) {
  if (event && event.target !== document.getElementById('hook-picker-modal')) return;
  document.getElementById('hook-picker-modal').style.display = 'none';
}

function filterPickerHooks() {
  const q    = (document.getElementById('hook-picker-search')?.value || '').toLowerCase();
  const list = document.getElementById('hook-picker-list');
  if (!list) return;

  const filtered = q
    ? _pickerHooks.filter(h =>
        (h.hook_text || '').toLowerCase().includes(q) ||
        (h.template  || '').toLowerCase().includes(q) ||
        (h.hook_type || '').toLowerCase().includes(q) ||
        (h.niche     || '').toLowerCase().includes(q)
      )
    : _pickerHooks;

  if (!filtered.length) {
    list.innerHTML = '<div style="padding:20px; text-align:center; color:var(--muted); font-size:13px">No hooks match — save some in Hook Bank first.</div>';
    return;
  }

  list.innerHTML = filtered.map(h => {
    const views = h.view_count ? fmtNum(h.view_count) + ' views' : '';
    return `
    <div class="hook-picker-item" onclick="pickHook(${h.id})">
      <div class="hook-picker-text">"${esc((h.hook_text || '').slice(0, 100))}${(h.hook_text || '').length > 100 ? '…' : ''}"</div>
      <div class="hook-picker-meta">
        ${h.template ? `<span class="hb-template" style="font-size:10.5px; padding:2px 7px">${esc(h.template)}</span>` : ''}
        ${views ? `<span style="font-size:11px; color:var(--muted)">${views}</span>` : ''}
      </div>
    </div>`;
  }).join('');
}

function pickHook(id) {
  const hook = _pickerHooks.find(h => h.id === id);
  if (!hook) return;
  const ta = document.getElementById('sch-hook');
  if (ta) { ta.value = hook.hook_text; schCheckReady(); }
  document.getElementById('hook-picker-modal').style.display = 'none';
}

// ─── HOOK BANK ───────────────────────────────────────

const _HB_TYPE_COLORS = {
  'Contrarian':    { bg: '#fbe6d4', ink: '#c5603a' },
  'List':          { bg: '#e3f0e7', ink: '#3f7a59' },
  'Conspiracy':    { bg: '#f8e7ea', ink: '#b5677c' },
  'Revelation':    { bg: '#ede8ff', ink: '#6b47c4' },
  'Proof':         { bg: '#e3f0e7', ink: '#3f7a59' },
  'Callout':       { bg: '#fff3e0', ink: '#e65100' },
  'Curiosity Gap': { bg: '#e8f4fd', ink: '#1565c0' },
  'FOMO':          { bg: '#fce4ec', ink: '#c2185b' },
  'Identity':      { bg: '#f3e5f5', ink: '#7b1fa2' },
  'Story':         { bg: '#e8f5e9', ink: '#2e7d32' },
  'Question':      { bg: '#e0f2f1', ink: '#00695c' },
  'Stat':          { bg: '#e8eaf6', ink: '#283593' },
};

function _toggleFormSection(bodyId, chevronId, toggleId) {
  const body    = document.getElementById(bodyId);
  const chevron = document.getElementById(chevronId);
  const toggle  = document.getElementById(toggleId);
  const open    = !body.classList.contains('collapsed');
  body.classList.toggle('collapsed', open);
  chevron.classList.toggle('collapsed', open);
  toggle.setAttribute('aria-expanded', String(!open));
}

function toggleHbForm()  { _toggleFormSection('hb-form-body', 'hb-chevron', 'hb-form-toggle'); }
function toggleSchForm() { _toggleFormSection('sch-form-body', 'sch-chevron', 'sch-form-toggle'); }

function showHookBankView() {
  _resetNav('nav-hookbank-btn');
  document.getElementById('hookbank-view').style.display  = 'flex';
  document.getElementById('topbar-actions').style.display = 'none';
  setText('topbar-title', 'Hook Bank');
  setText('topbar-sub', 'Viral hook templates — save, search, steal');
  loadHookBank();
}

async function loadHookBank() {
  const niche    = document.getElementById('hb-filter-niche')?.value || '';
  const hookType = document.getElementById('hb-filter-type')?.value || '';
  const sort     = document.getElementById('hb-filter-sort')?.value || 'views';

  const params = new URLSearchParams();
  if (niche)    params.set('niche', niche);
  if (hookType) params.set('type', hookType);
  params.set('sort', sort);

  const grid = document.getElementById('hb-grid');
  try {
    const r = await fetch(`/api/hook-bank?${params}`);
    const j = await r.json();
    if (!j.ok) {
      if (grid) grid.innerHTML = `<div class="hb-empty" style="color:#e53935">Error loading hooks: ${esc(j.error || 'unknown')}</div>`;
      return;
    }
    _populateHBFacets(j.facets, niche, hookType);
    renderHookBank(j.entries);
  } catch (e) {
    if (grid) grid.innerHTML = `<div class="hb-empty" style="color:#e53935">Could not reach server: ${esc(e.message)}</div>`;
  }
}

function _populateHBFacets(facets, selectedNiche, selectedType) {
  const nicheEl = document.getElementById('hb-filter-niche');
  const typeEl  = document.getElementById('hb-filter-type');
  if (!nicheEl || !typeEl) return;

  const nicheVal = selectedNiche || nicheEl.value;
  nicheEl.innerHTML = '<option value="">All niches</option>' +
    (facets.niches || []).map(n => `<option value="${esc(n)}" ${n === nicheVal ? 'selected' : ''}>${esc(n)}</option>`).join('');

  const typeVal = selectedType || typeEl.value;
  typeEl.innerHTML = '<option value="">All types</option>' +
    (facets.hook_types || []).map(t => `<option value="${esc(t)}" ${t === typeVal ? 'selected' : ''}>${esc(t)}</option>`).join('');
}

function renderHookBank(entries) {
  const grid    = document.getElementById('hb-grid');
  const countEl = document.getElementById('hb-count');
  if (!grid) return;

  if (countEl) countEl.textContent = entries.length
    ? `${entries.length} hook${entries.length !== 1 ? 's' : ''}`
    : '';

  if (!entries.length) {
    grid.innerHTML = '<div class="hb-empty">No hooks match these filters.</div>';
    return;
  }

  grid.innerHTML = entries.map(e => {
    const tc     = _HB_TYPE_COLORS[e.hook_type] || { bg: '#f3f3ef', ink: '#444' };
    const views  = e.view_count ? fmtNum(e.view_count) : null;
    const link   = e.url ? `href="${esc(e.url)}" target="_blank" rel="noopener"` : '';

    return `
    <div class="hb-card" data-id="${e.id}">
      <div class="hb-card-body">
        <div class="hb-hook-text">"${esc(e.hook_text)}"</div>
        ${e.template ? `<div class="hb-template">${esc(e.template)}</div>` : ''}
      </div>
      <div class="hb-card-meta">
        <div style="display:flex; gap:7px; align-items:center; flex-wrap:wrap">
          ${e.hook_type ? `<span class="hb-type-badge" style="background:${tc.bg}; color:${tc.ink}">${esc(e.hook_type)}</span>` : ''}
          ${e.niche     ? `<span class="hb-niche-badge">${esc(e.niche)}</span>` : ''}
        </div>
        <div class="hb-card-right">
          ${e.creator_handle ? `<a class="hb-creator" ${link}>@${esc(e.creator_handle)}</a>` : ''}
          ${views ? `<span class="hb-views"><svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>${esc(views)}</span>` : ''}
        </div>
      </div>
      <div class="hb-card-actions">
        <button class="hb-use-btn" onclick="useHook(${e.id}, this)">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>
          Use this
        </button>
        <button class="hb-del-btn" onclick="deleteHookBankEntry(${e.id})" title="Delete">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
        </button>
      </div>
    </div>`;
  }).join('');
}

// Track last previewed template so save can show it without a second Claude call
let _hbPreviewedTemplate = '';
let _hbPreviewedType = '';

function _hbMsg(text, isError) {
  const el = document.getElementById('hb-save-msg');
  if (!el) return;
  el.textContent = text;
  el.style.color = isError ? '#e53935' : 'var(--mint-ink)';
  if (!isError && text) setTimeout(() => { el.textContent = ''; el.style.color = ''; }, 5000);
}

async function previewHookTemplate() {
  const hookText = document.getElementById('hb-hook-text')?.value.trim();
  if (!hookText) { _hbMsg('Paste the hook text first.', true); return; }

  const btn  = document.getElementById('hb-preview-btn');
  const wrap = document.getElementById('hb-template-preview');
  if (btn) { btn.disabled = true; btn.innerHTML = `${_SPIN_SVG} Thinking…`; }
  _hbMsg('', false);

  try {
    const r    = await fetch('/api/hook-bank/preview-template', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hook_text: hookText }),
    });
    const resp = await r.json();

    if (!resp.ok) throw new Error(resp.error || `Server error ${r.status}`);

    _hbPreviewedTemplate = resp.template || '';
    _hbPreviewedType     = resp.hook_type || '';

    if (wrap) {
      wrap.style.display = 'flex';
      const tplEl  = document.getElementById('hb-tpl-text');
      const typeEl = document.getElementById('hb-tpl-type');
      if (tplEl)  { tplEl.textContent = _hbPreviewedTemplate; tplEl.style.color = ''; }
      if (typeEl) typeEl.textContent = _hbPreviewedType ? `· ${_hbPreviewedType}` : '';
    }
  } catch (e) {
    _hbMsg('Template error: ' + (e.message || 'unknown'), true);
    if (wrap) {
      wrap.style.display = 'none';
    }
    _hbPreviewedTemplate = '';
    _hbPreviewedType = '';
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.5 4.5H18l-3.75 2.7 1.5 4.5L12 12l-3.75 2.7 1.5-4.5L6 7.5h4.5z"/></svg> Generate template`;
    }
  }
}

async function saveHookBankEntry() {
  const hookText = document.getElementById('hb-hook-text')?.value.trim();
  if (!hookText) { _hbMsg('Paste the hook text first.', true); return; }

  const btn = document.getElementById('hb-save-btn');
  btn.disabled = true;
  btn.innerHTML = `${_SPIN_SVG} Saving…`;
  _hbMsg('', false);

  try {
    const r = await fetch('/api/hook-bank', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        hook_text:      hookText,
        url:            document.getElementById('hb-url')?.value.trim() || '',
        creator_handle: document.getElementById('hb-creator')?.value.trim() || '',
        view_count:     parseInt(document.getElementById('hb-views')?.value || '0', 10) || 0,
        niche:          document.getElementById('hb-niche')?.value.trim() || '',
      }),
    });
    const resp = await r.json();

    if (!resp.ok) throw new Error(resp.error || `Server error ${r.status}`);

    ['hb-hook-text', 'hb-url', 'hb-creator', 'hb-views', 'hb-niche'].forEach(id => {
      const el = document.getElementById(id); if (el) el.value = '';
    });
    const wrap = document.getElementById('hb-template-preview');
    if (wrap) wrap.style.display = 'none';
    _hbPreviewedTemplate = '';
    _hbPreviewedType = '';

    const tpl = resp.entry?.template || '';
    const typ = resp.entry?.hook_type || '';
    _hbMsg(tpl ? `Saved — "${tpl}" (${typ})` : 'Saved!', false);
    loadHookBank();
  } catch (e) {
    _hbMsg(e.message || 'Error saving', true);
  } finally {
    btn.disabled = false;
    btn.innerHTML = `<svg width="10" height="10" viewBox="0 0 10 10"><path d="M5 2v6M2 5h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" fill="none"/></svg> Save to bank`;
  }
}

async function deleteHookBankEntry(id) {
  try {
    const r    = await fetch(`/api/hook-bank/${id}`, { method: 'DELETE' });
    const resp = await r.json();
    if (resp.ok) { loadHookBank(); return; }
    _hbMsg('Delete failed: ' + (resp.error || 'unknown'), true);
  } catch (e) {
    _hbMsg('Delete error: ' + e.message, true);
  }
}

function useHook(id, btn) {
  const card     = btn.closest('.hb-card');
  const hookText = card?.querySelector('.hb-hook-text')?.textContent?.replace(/^"|"$/g, '') || '';
  if (!hookText) return;

  navigator.clipboard.writeText(hookText).catch(() => {});

  const orig = btn.innerHTML;
  btn.innerHTML = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg> Copied!`;
  btn.style.background = '#e3f0e7';
  btn.style.color      = 'var(--mint-ink)';

  setTimeout(() => {
    btn.innerHTML = orig;
    btn.style.background = '';
    btn.style.color      = '';
  }, 2000);
}

async function renderCarouselSlides(result) {
  const results = document.getElementById('carousel-results');
  const grid = document.getElementById('carousel-slides-grid');
  const meta = document.getElementById('carousel-results-meta');
  if (!result?.slides?.length) return;

  _lastCarouselResult = result;
  try { if (result.job_id) localStorage.setItem('framegen_last_carousel_job', result.job_id); } catch (_) {}
  meta.innerHTML = `${result.slides.length} slides &nbsp;·&nbsp; <button class="carousel-slide-edit" onclick="openCarouselEditor()">Open editor</button>`;

  // Render each slide via the FrameGen template so the pre-editor grid matches
  // what the user sees in the editor. This uses the same template rendering
  // pipeline but at a small scale, no editing enabled.
  const slideImgs = result.slide_images || [];
  const plan = _carouselPlan || { slides: [] };
  try { await _ceLoadTemplate(); } catch (e) { console.warn('[grid] template load failed:', e); }

  grid.innerHTML = '';
  const slides = plan.slides || [];
  let bodyCounter = 0;
  for (let i = 0; i < result.slides.length; i++) {
    const filename = result.slides[i];
    const rawList = (slideImgs[i] && slideImgs[i].length) ? slideImgs[i] : [filename];
    const imgUrls = rawList.map(fn => `/carousel-output/${result.job_id}/${fn}`);
    const planSlide = slides[i] || {};
    const role = planSlide.role || (i === 0 ? 'hook' : (i === result.slides.length - 1 ? 'cta' : 'body'));
    const savedEdits = Array.isArray(result.edits) ? result.edits : [];
    const savedEdit = savedEdits[i];
    const sectionIdx = savedEdit && Number.isInteger(savedEdit.sectionIdx)
      ? savedEdit.sectionIdx
      : _cePickSectionIdx(planSlide, role, bodyCounter);
    if (role === 'body') bodyCounter++;

    const card = document.createElement('div');
    card.className = 'carousel-slide-card';
    const previewFrame = document.createElement('div');
    previewFrame.className = 'carousel-slide-preview';
    card.appendChild(previewFrame);

    if (_ceTemplate && _ceTemplate.sections) {
      let wrap;
      if (savedEdit && savedEdit.html) {
        // Restore saved edits — no editor behavior wired (read-only preview)
        const tmp = document.createElement('div');
        tmp.innerHTML = savedEdit.html;
        wrap = tmp.querySelector('.fg-slide') || _ceBuildSlideEl(sectionIdx, imgUrls, planSlide, i);
      } else {
        wrap = _ceBuildSlideEl(sectionIdx, imgUrls, planSlide, i);
      }
      wrap.style.width  = '1080px';
      wrap.style.height = '1350px';
      wrap.style.transformOrigin = 'top left';
      previewFrame.appendChild(wrap);
      // Compute scale after mount (card width defined by grid)
      requestAnimationFrame(() => {
        const w = previewFrame.clientWidth || 260;
        const scale = w / 1080;
        wrap.style.transform = `scale(${scale})`;
        previewFrame.style.height = (1350 * scale) + 'px';
      });
    } else {
      // Fallback: just show the first raw image
      const img = document.createElement('img');
      img.src = imgUrls[0]; img.alt = 'Slide ' + (i + 1);
      previewFrame.appendChild(img);
    }

    const foot = document.createElement('div');
    foot.className = 'carousel-slide-foot';
    foot.innerHTML = `
      <span class="carousel-slide-num">Slide ${i + 1}</span>
      <button class="carousel-slide-edit" onclick="openCarouselEditor(${i})">Edit</button>
      <a class="carousel-slide-dl" href="/carousel-output/${result.job_id}/${filename}" download="${filename}">Download</a>
    `;
    card.appendChild(foot);
    grid.appendChild(card);
  }

  results.style.display = '';
}

// Rehydrate the last-generated carousel from disk after a page reload so the
// user's assets don't disappear. Also refreshes _carouselPlan so the editor
// can be re-opened without regenerating.
async function restoreLastCarousel() {
  let jobId;
  try { jobId = localStorage.getItem('framegen_last_carousel_job'); } catch (_) {}

  // Fallback: no pointer in localStorage → ask the server for the newest job on disk.
  if (!jobId) {
    try {
      const latest = await fetch('/api/carousel/latest').then(r => r.ok ? r.json() : null);
      if (latest && latest.ok && latest.job_id) jobId = latest.job_id;
    } catch (_) {}
  }
  if (!jobId) return;

  try {
    const r = await fetch(`/api/carousel/job/${jobId}`);
    if (!r.ok) {
      if (r.status === 404) { try { localStorage.removeItem('framegen_last_carousel_job'); } catch (_) {} }
      return;
    }
    const j = await r.json();
    if (!j.ok || !j.slides || !j.slides.length) return;
    _carouselPlan = j.plan || null;
    renderCarouselSlides({ job_id: j.job_id, slides: j.slides, slide_images: j.slide_images, edits: j.edits });
    // Persist so subsequent reloads skip the /latest lookup.
    try { localStorage.setItem('framegen_last_carousel_job', j.job_id); } catch (_) {}
  } catch (e) {
    console.warn('[restoreLastCarousel] failed:', e);
  }
}

// ─── CAROUSEL EDITOR ────────────────────────────────
// FrameGen HTML template-based editor. Slides are the template's <section>s;
// images and text are the only editable parts. Export via html2canvas.

let _lastCarouselResult = null;
let _ceTemplate = null;      // { sections: [html...], styles: [css...] }
let _ceSlideEls = [];        // array of DOM elements (one per slide)
let _ceSlideMap = [];        // per-slide {sectionIdx, imgUrl, edits: {...}}
let _ceActiveIdx = 0;

const CE_STAGE_W = 1080;
const CE_STAGE_H = 1350;

async function _ceLoadTemplate() {
  if (_ceTemplate) return _ceTemplate;
  const r = await fetch('/static/framegen_template.json');
  _ceTemplate = await r.json();
  return _ceTemplate;
}

// Template section slot counts — must match static/framegen_template.json.
const CE_SECTION_SLOTS = [1, 5, 1, 3, 2, 2, 3, 3, 1];

// Prefer the plan's explicit template_section field (Claude now selects one
// per slide). Fall back to a role-based guess for legacy plans that lack it.
function _cePickSectionIdx(planSlide, role, bodyIdx) {
  if (planSlide && Number.isInteger(planSlide.template_section)
      && planSlide.template_section >= 0 && planSlide.template_section <= 8) {
    return planSlide.template_section;
  }
  if (role === 'hook') return 0;
  if (role === 'cta')  return 8;
  const bodySections = [1, 3, 4, 5, 6, 7, 2];
  return bodySections[bodyIdx % bodySections.length];
}

async function openCarouselEditor(slideIdx = 0) {
  const result = _lastCarouselResult;
  const plan   = _carouselPlan;
  console.log('[editor] open — result:', result, 'plan:', plan);
  if (!result || !plan) {
    alert('Generate a carousel first, then open the editor.');
    return;
  }
  document.getElementById('carousel-editor').style.display = 'flex';
  await _ceLoadTemplate();
  console.log('[editor] template loaded — sections:', _ceTemplate.sections.length);
  await ceBuildSlides(result, plan);
  console.log('[editor] built', _ceSlideEls.length, 'slides');
  ceSetActive(Math.min(slideIdx, _ceSlideEls.length - 1));
  document.addEventListener('keydown', ceKeydown);
  // Click on canvas background (not on text/image) → deselect
  const host = document.getElementById('ce-stage-host');
  host.onclick = (e) => {
    if (e.target === host) ceSelectText(null);
  };
}

async function closeCarouselEditor() {
  // Auto-save current state so pending edits aren't lost, then refresh the
  // pre-editor grid so it reflects the changes the user just made.
  const hasSlides = _ceSlideEls && _ceSlideEls.length;
  const jobId    = _lastCarouselResult && _lastCarouselResult.job_id;
  if (hasSlides && jobId) {
    try { await ceSaveEdits(); } catch (e) { console.warn('[close] auto-save failed:', e); }
  }
  document.getElementById('carousel-editor').style.display = 'none';
  document.removeEventListener('keydown', ceKeydown);
  _ceHideResizeHandles();
  _ceSlideEls = []; _ceSlideMap = []; _ceSelectedEl = null;
  document.getElementById('ce-stage-host').innerHTML = '';
  document.getElementById('ce-slidebar').innerHTML = '';
  const sel = document.getElementById('ce-layout-select');
  if (sel) sel.innerHTML = '';
  // Refresh the pre-editor grid so it picks up any state changes
  if (_lastCarouselResult) { try { await renderCarouselSlides(_lastCarouselResult); } catch (_) {} }
}

function ceKeydown(e) {
  const inField = e.target.matches('[contenteditable="true"],input,textarea,select');
  if (e.key === 'Escape' && !inField) { closeCarouselEditor(); return; }
  if ((e.key === 'Delete' || e.key === 'Backspace') && _ceSelectedEl && !inField) {
    ceDeleteSelected();
    e.preventDefault();
    return;
  }
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
    ceSaveEdits();
    e.preventDefault();
  }
}

async function ceBuildSlides(result, plan) {
  const host    = document.getElementById('ce-stage-host');
  const sidebar = document.getElementById('ce-slidebar');
  host.innerHTML = '';
  sidebar.innerHTML = '';
  _ceSlideEls = []; _ceSlideMap = [];

  // Populate layout selector
  const layoutSel = document.getElementById('ce-layout-select');
  layoutSel.innerHTML = _ceTemplate.sections.map((s, i) => {
    const m = s.match(/data-label="([^"]+)"/);
    return `<option value="${i}">${m ? m[1] : 'Layout ' + (i + 1)}</option>`;
  }).join('');

  const slides = plan.slides || [];
  const slideImages = result.slide_images || [];
  const savedEdits  = Array.isArray(result.edits) ? result.edits : [];
  let bodyCounter = 0;
  for (let i = 0; i < result.slides.length; i++) {
    const filename = result.slides[i];
    const rawList = (slideImages[i] && slideImages[i].length) ? slideImages[i] : [filename];
    const imgUrls = rawList.map(fn => `/carousel-output/${result.job_id}/${fn}`);
    const planSlide = slides[i] || {};
    const role = planSlide.role || (i === 0 ? 'hook' : (i === result.slides.length - 1 ? 'cta' : 'body'));
    const savedEdit = savedEdits[i];
    const sectionIdx = savedEdit && Number.isInteger(savedEdit.sectionIdx)
      ? savedEdit.sectionIdx
      : _cePickSectionIdx(planSlide, role, bodyCounter);
    if (role === 'body') bodyCounter++;

    const wrap = savedEdit && savedEdit.html
      ? _ceRestoreSlideEl(savedEdit.html, i)
      : _ceBuildSlideEl(sectionIdx, imgUrls, planSlide, i);
    wrap.dataset.idx = i;
    const frame = document.createElement('div');
    frame.className = 'ce-scaled-frame';
    frame.style.display = 'none';
    _ceScaleSlide(wrap, frame);
    frame.appendChild(wrap);
    host.appendChild(frame);
    _ceSlideEls.push(wrap);
    _ceSlideMap.push({ sectionIdx, imgUrls, planSlide });

    // Thumbnail — render the full slide (template + all images) at ~150px wide
    const thumb = document.createElement('div');
    thumb.className = 'ce-thumb';
    thumb.dataset.idx = i;
    _ceRenderThumb(thumb, wrap, i);
    thumb.onclick = () => ceSetActive(i);
    sidebar.appendChild(thumb);
  }
}

// Render (or re-render) a sidebar thumb showing a scaled snapshot of the slide.
function _ceRenderThumb(thumbEl, sourceSlideEl, idx) {
  const thumbW = 150;
  const scale = thumbW / CE_STAGE_W;
  thumbEl.innerHTML = '';
  const numEl = document.createElement('span');
  numEl.className = 'ce-thumb-num';
  numEl.textContent = idx + 1;
  thumbEl.appendChild(numEl);
  const frame = document.createElement('div');
  frame.className = 'ce-thumb-frame';
  frame.style.width  = thumbW + 'px';
  frame.style.height = (CE_STAGE_H * scale) + 'px';
  const clone = sourceSlideEl.cloneNode(true);
  // Strip editor-only markers from the clone
  clone.querySelectorAll('.ce-resize-handle').forEach(h => h.remove());
  clone.querySelectorAll('.ce-selected').forEach(el => el.classList.remove('ce-selected'));
  clone.querySelectorAll('[contenteditable]').forEach(el => el.removeAttribute('contenteditable'));
  clone.style.transform = `scale(${scale})`;
  clone.style.transformOrigin = 'top left';
  clone.style.width  = CE_STAGE_W + 'px';
  clone.style.height = CE_STAGE_H + 'px';
  clone.style.pointerEvents = 'none';
  frame.appendChild(clone);
  thumbEl.appendChild(frame);
}

// Refresh every sidebar thumb from the current live slide state. Call after
// significant edits (e.g. after Save) so the sidebar mirrors the editor.
function _ceRefreshThumbs() {
  const sidebar = document.getElementById('ce-slidebar');
  if (!sidebar) return;
  const thumbs = sidebar.querySelectorAll('.ce-thumb');
  thumbs.forEach((thumb, i) => {
    const wrap = _ceSlideEls[i];
    if (wrap) _ceRenderThumb(thumb, wrap, i);
  });
}

// Restore a slide from previously saved HTML. Re-wires image click + text
// edit/drag handlers so the restored DOM behaves like a freshly built one.
function _ceRestoreSlideEl(html, slideIdx) {
  const tmp = document.createElement('div');
  tmp.innerHTML = html;
  const wrap = tmp.querySelector('.fg-slide');
  if (!wrap) {
    // Malformed — fall back to a blank .fg-slide so we don't crash
    const w = document.createElement('div');
    w.className = 'fg-slide';
    return w;
  }
  // Re-attach editor behavior
  wrap.querySelectorAll('.ph').forEach(ph => _ceMakeMovable(ph, { kind: 'ph' }));
  wrap.querySelectorAll('.tape, .arrow').forEach(el => _ceMakeMovable(el, { kind: 'deco' }));
  wrap.querySelectorAll('.swatch').forEach(el => _ceMakeMovable(el, { kind: 'swatch' }));
  wrap.querySelectorAll('.hl, .serif, .cap, .ey').forEach(el => _ceMakeEditable(el));
  return wrap;
}

function _ceBuildSlideEl(sectionIdx, imgUrls, planSlide, slideIdx) {
  // Support legacy single-URL calls
  if (typeof imgUrls === 'string') imgUrls = [imgUrls];
  const wrap = document.createElement('div');
  wrap.className = 'fg-slide';
  wrap.innerHTML = _ceTemplate.sections[sectionIdx];

  // The template ships a full <section>; unwrap so its children live directly in .fg-slide.
  const sec = wrap.querySelector('section');
  if (sec) {
    if (sec.getAttribute('style')) {
      const existing = wrap.getAttribute('style') || '';
      wrap.setAttribute('style', existing + ';' + sec.getAttribute('style'));
    }
    while (sec.firstChild) wrap.appendChild(sec.firstChild);
    sec.remove();
  }

  // Distribute images across .ph boxes: one image per box. If the template has
  // more boxes than we have raw images, cycle through the images so each box
  // still gets ONE image (no double-composited grids inside a single box).
  const phBoxes = wrap.querySelectorAll('.ph');
  phBoxes.forEach((ph, idx) => {
    const url = imgUrls[idx % imgUrls.length];
    _ceFillImage(ph, url);
    _ceMakeMovable(ph, { kind: 'ph' });
  });

  // Tape and arrow decorations — draggable + resizable overlays
  wrap.querySelectorAll('.tape, .arrow').forEach(el => _ceMakeMovable(el, { kind: 'deco' }));
  wrap.querySelectorAll('.swatch').forEach(el => _ceMakeMovable(el, { kind: 'swatch' }));

  // NOTE: we intentionally do NOT auto-populate template text with plan
  // headline/emphasis/support. The FrameGen sections ship with carefully
  // positioned demo copy ("Refine / Every / shot detail") and mixing plan
  // text into that layout produces overlap. The user can click any text
  // to edit it in place. Plan text is still available in the review UI.

  // Make text nodes editable + draggable
  const editableSelectors = '.hl, .serif, .cap, .ey';
  wrap.querySelectorAll(editableSelectors).forEach(el => _ceMakeEditable(el));

  // Caller is responsible for wrapping + scaling via _ceScaleSlide
  return wrap;
}

function _ceFillImage(phEl, imgUrl) {
  // Remove any existing photo <img> children — but keep tape/arrow decorations
  // the template nests inside the box.
  phEl.querySelectorAll('img:not(.tape):not(.arrow)').forEach(n => n.remove());
  phEl.classList.remove('empty');
  const img = document.createElement('img');
  img.alt = '';
  img.onload  = () => { /* console.debug('[editor] img loaded:', imgUrl); */ };
  img.onerror = () => {
    console.warn('[editor] img FAILED to load:', imgUrl);
    phEl.classList.add('empty');
    img.remove();
  };
  img.src = imgUrl;
  // Insert before decorations so the photo sits underneath (tape/arrow are z-index:5)
  phEl.insertBefore(img, phEl.firstChild);
}

function _cePopulateText(wrap, planSlide) {
  const headline = (planSlide.headline || '').trim();
  const emphasis = planSlide.emphasis || [];
  const support  = (planSlide.support || '').trim();
  if (!headline && !support) return;

  const emphSet = new Set(emphasis.map(e => e.toLowerCase()));
  const words = headline.split(/\s+/);
  const sansPart  = words.filter(w => !emphSet.has(w.toLowerCase().replace(/[.,;:!?]/g, ''))).join(' ');
  const serifPart = words.filter(w =>  emphSet.has(w.toLowerCase().replace(/[.,;:!?]/g, ''))).join(' ');

  // Overwrite in-order: first .hl gets sansPart, first .serif gets serifPart, first .cap gets support
  const hls = wrap.querySelectorAll('.hl');
  const serifs = wrap.querySelectorAll('.serif');
  const caps = wrap.querySelectorAll('.cap');

  if (hls[0] && sansPart) {
    // Preserve any nested .serif inside the .hl — replace only the .hl's own text nodes
    _cePatchTopLevelText(hls[0], sansPart);
  }
  if (serifs[0] && serifPart) {
    _cePatchTopLevelText(serifs[0], serifPart);
  }
  if (caps[0] && support) {
    _cePatchTopLevelText(caps[0], support);
  }
}

function _cePatchTopLevelText(el, newText) {
  // Replace only direct text-node children so nested element structure survives.
  const nodes = Array.from(el.childNodes);
  const textNodes = nodes.filter(n => n.nodeType === 3);
  if (textNodes.length === 0) {
    // Insert a text node at the start
    el.insertBefore(document.createTextNode(newText), el.firstChild);
    return;
  }
  textNodes[0].textContent = newText;
  for (let i = 1; i < textNodes.length; i++) textNodes[i].textContent = '';
}

function _ceMakeEditable(el) {
  el.classList.add('ce-editable', 'ce-draggable');
  if (!el.dataset.tx) el.dataset.tx = '0';
  if (!el.dataset.ty) el.dataset.ty = '0';

  // Single click → select (show inspector). Does NOT enter edit mode.
  el.addEventListener('click', (e) => {
    if (el.getAttribute('contenteditable') === 'true') return;
    e.stopPropagation();
    ceSelectText(el);
  });

  // Double click → enter edit mode + select all text for quick replace.
  el.addEventListener('dblclick', (e) => {
    e.stopPropagation();
    el.setAttribute('contenteditable', 'true');
    el.focus();
    const sel = window.getSelection();
    const rng = document.createRange();
    rng.selectNodeContents(el);
    sel.removeAllRanges();
    sel.addRange(rng);
  });

  el.addEventListener('blur', () => {
    el.setAttribute('contenteditable', 'false');
  });

  // Drag on mousedown when not currently editing text
  el.addEventListener('mousedown', (e) => {
    if (el.getAttribute('contenteditable') === 'true') return;
    if (e.button !== 0) return;
    if (e.target.classList && e.target.classList.contains('ce-resize-handle')) return;
    e.preventDefault();
    e.stopPropagation();
    ceSelectText(el);
    const slideWrap = el.closest('.fg-slide');
    const scale = parseFloat(slideWrap.dataset.scale || '1');
    const startX = e.clientX;
    const startY = e.clientY;
    const initTx = parseFloat(el.dataset.tx || '0');
    const initTy = parseFloat(el.dataset.ty || '0');
    _ceInitTransformState(el);
    let moved = false;
    el.classList.add('ce-dragging');
    const onMove = (ev) => {
      const dx = (ev.clientX - startX) / scale;
      const dy = (ev.clientY - startY) / scale;
      if (Math.abs(dx) > 1 || Math.abs(dy) > 1) moved = true;
      const nx = initTx + dx;
      const ny = initTy + dy;
      el.dataset.tx = nx;
      el.dataset.ty = ny;
      _ceComposeTransform(el);
    };
    const onUp = () => {
      el.classList.remove('ce-dragging');
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  });
}

function _ceOpenImagePicker(phEl) {
  const inp = document.createElement('input');
  inp.type = 'file'; inp.accept = 'image/*';
  inp.onchange = () => {
    const f = inp.files?.[0]; if (!f) return;
    const reader = new FileReader();
    reader.onload = () => _ceFillImage(phEl, reader.result);
    reader.readAsDataURL(f);
  };
  inp.click();
}

// Make images / tape / arrow / any non-text element draggable + resizable.
// - single click → select (shows resize handles + inspector when applicable)
// - drag body → moves (via transform: translate)
// - drag corner handle → resizes (width/height in px)
// - double click on .ph → open image picker to swap the image
function _ceMakeMovable(el, opts = {}) {
  el.classList.add('ce-movable', 'ce-draggable');
  el.dataset.kind = opts.kind || 'deco';
  if (!el.dataset.tx) el.dataset.tx = '0';
  if (!el.dataset.ty) el.dataset.ty = '0';

  el.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    if (e.target.classList && e.target.classList.contains('ce-resize-handle')) return;
    e.preventDefault();
    e.stopPropagation();
    ceSelectText(el);
    // Drag
    const slideWrap = el.closest('.fg-slide');
    const scale = parseFloat(slideWrap.dataset.scale || '1');
    const startX = e.clientX;
    const startY = e.clientY;
    const initTx = parseFloat(el.dataset.tx || '0');
    const initTy = parseFloat(el.dataset.ty || '0');
    _ceInitTransformState(el);
    el.classList.add('ce-dragging');
    const onMove = (ev) => {
      const nx = initTx + (ev.clientX - startX) / scale;
      const ny = initTy + (ev.clientY - startY) / scale;
      el.dataset.tx = nx;
      el.dataset.ty = ny;
      _ceComposeTransform(el);
    };
    const onUp = () => {
      el.classList.remove('ce-dragging');
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  });

  if (opts.kind === 'ph') {
    el.addEventListener('dblclick', (e) => {
      e.stopPropagation();
      _ceOpenImagePicker(el);
    });
  }
}

// ─── Transform state ───────────────────────────────
// Template decorations ship inline transforms like "scaleY(-1) rotate(-32deg)"
// or "translateX(-50%) rotate(2deg)". We decompose those once into dataset
// fields (baseT / rot / fx / fy) and always recompose the full transform, so
// dragging, rotating and flipping never destroy each other.
function _ceInitTransformState(el) {
  if (el.dataset.tfInit) return;
  el.dataset.tfInit = '1';
  const t = el.style.transform || '';
  // Keep percentage-based centering (e.g. translateX(-50%)) as an opaque base
  el.dataset.baseT = (t.match(/translate[XY]?\([^)]*%[^)]*\)/g) || []).join(' ');
  const rotM = t.match(/rotate\((-?[\d.]+)deg\)/);
  el.dataset.rot = rotM ? rotM[1] : '0';
  el.dataset.fx = /scaleX\(\s*-1\s*\)|scale\(\s*-1\s*,/.test(t) ? '-1' : '1';
  el.dataset.fy = /scaleY\(\s*-1\s*\)|scale\([^,)]+,\s*-1\s*\)/.test(t) ? '-1' : '1';
}

function _ceComposeTransform(el) {
  _ceInitTransformState(el);
  const tx  = parseFloat(el.dataset.tx || '0');
  const ty  = parseFloat(el.dataset.ty || '0');
  const rot = parseFloat(el.dataset.rot || '0');
  const fx  = el.dataset.fx === '-1' ? -1 : 1;
  const fy  = el.dataset.fy === '-1' ? -1 : 1;
  const parts = [];
  if (tx || ty) parts.push(`translate(${tx}px, ${ty}px)`);
  if (el.dataset.baseT) parts.push(el.dataset.baseT);
  if (rot) parts.push(`rotate(${rot}deg)`);
  if (fx !== 1 || fy !== 1) parts.push(`scale(${fx}, ${fy})`);
  el.style.transform = parts.join(' ');
}

// Add resize handles to the currently-selected element. Called from ceSelectText.
function _ceShowResizeHandles(el) {
  _ceHideResizeHandles();
  if (!el) return;
  const kind = el.dataset.kind || (el.classList.contains('hl') || el.classList.contains('serif') || el.classList.contains('cap') || el.classList.contains('ey') ? 'text' : 'deco');
  const positions = ['nw', 'ne', 'sw', 'se'];
  // Void elements (<img>) can't have children. For those, mount handles as
  // siblings inside a floating overlay tracking the element's box instead.
  const isVoid = el.tagName === 'IMG';
  if (isVoid) {
    const overlay = document.createElement('div');
    overlay.className = 'ce-handle-overlay';
    overlay.dataset.for = 'floating';
    // Position overlay to exactly cover el, in el's offsetParent coord space.
    const parent = el.parentElement;
    if (parent && getComputedStyle(parent).position === 'static') parent.style.position = 'relative';
    overlay.style.position = 'absolute';
    overlay.style.left   = el.offsetLeft + 'px';
    overlay.style.top    = el.offsetTop  + 'px';
    overlay.style.width  = el.offsetWidth  + 'px';
    overlay.style.height = el.offsetHeight + 'px';
    overlay.style.pointerEvents = 'none';
    positions.forEach(pos => {
      const h = document.createElement('div');
      h.className = 'ce-resize-handle ce-resize-handle--' + pos;
      h.dataset.pos = pos;
      h.style.pointerEvents = 'auto';
      h.addEventListener('mousedown', (e) => {
        e.preventDefault(); e.stopPropagation();
        _ceStartResize(el, pos, e, kind);
      });
      overlay.appendChild(h);
    });
    parent.appendChild(overlay);
    // Store back-ref so we can move the overlay when the element is dragged
    el._ceHandleOverlay = overlay;
  } else {
    positions.forEach(pos => {
      const h = document.createElement('div');
      h.className = 'ce-resize-handle ce-resize-handle--' + pos;
      h.dataset.pos = pos;
      h.addEventListener('mousedown', (e) => {
        e.preventDefault(); e.stopPropagation();
        _ceStartResize(el, pos, e, kind);
      });
      el.appendChild(h);
    });
  }
  el.classList.add('ce-has-handles');
}

function _ceHideResizeHandles() {
  document.querySelectorAll('.ce-resize-handle').forEach(h => h.remove());
  document.querySelectorAll('.ce-handle-overlay').forEach(el => el.remove());
  document.querySelectorAll('.ce-has-handles').forEach(el => {
    el.classList.remove('ce-has-handles');
    if (el._ceHandleOverlay) el._ceHandleOverlay = null;
  });
}

function _ceStartResize(el, pos, downEvent, kind) {
  const slideWrap = el.closest('.fg-slide');
  const scale = parseFloat(slideWrap.dataset.scale || '1');
  const startX = downEvent.clientX;
  const startY = downEvent.clientY;
  const rect = el.getBoundingClientRect();
  const startW = rect.width / scale;
  const startH = rect.height / scale;
  const startFS = parseFloat(window.getComputedStyle(el).fontSize) || 16;
  const dirX = pos.endsWith('e') ? 1 : -1;
  const dirY = pos.startsWith('s') ? 1 : -1;
  const onMove = (ev) => {
    const dx = (ev.clientX - startX) / scale * dirX;
    const dy = (ev.clientY - startY) / scale * dirY;
    const newW = Math.max(24, startW + dx);
    const newH = Math.max(24, startH + dy);
    if (kind === 'text') {
      // Scale font-size by the greater of horizontal/vertical delta ratio
      const ratio = Math.max(newW / startW, newH / startH);
      el.style.fontSize = Math.max(6, startFS * ratio) + 'px';
    } else {
      el.style.width  = newW + 'px';
      el.style.height = newH + 'px';
    }
  };
  const onUp = () => {
    window.removeEventListener('mousemove', onMove);
    window.removeEventListener('mouseup', onUp);
    // Refresh inspector values
    if (_ceSelectedEl === el) ceSelectText(el);
  };
  window.addEventListener('mousemove', onMove);
  window.addEventListener('mouseup', onUp);
}

function _ceScaleSlide(wrap, frame) {
  const maxH = Math.min(window.innerHeight - 180, 900);
  const scale = maxH / CE_STAGE_H;
  wrap.dataset.scale = scale;
  wrap.style.transform = `scale(${scale})`;
  wrap.style.width  = CE_STAGE_W + 'px';
  wrap.style.height = CE_STAGE_H + 'px';
  if (frame) {
    frame.style.width  = (CE_STAGE_W * scale) + 'px';
    frame.style.height = (CE_STAGE_H * scale) + 'px';
    frame.style.position = 'relative';
  }
}

function ceSetActive(idx) {
  if (idx < 0 || idx >= _ceSlideEls.length) return;
  _ceActiveIdx = idx;
  ceSelectText(null); // clear selection when switching slides
  document.querySelectorAll('.ce-thumb').forEach((el, i) => el.classList.toggle('active', i === idx));
  document.querySelectorAll('.ce-scaled-frame').forEach((el, i) => el.style.display = i === idx ? 'block' : 'none');
  // Update layout selector
  const map = _ceSlideMap[idx];
  const sel = document.getElementById('ce-layout-select');
  if (map && sel) sel.value = map.sectionIdx;
}

// ─── Text selection + inspector ────────────────────
let _ceSelectedEl = null;

// Cache of the original text-inspector innerHTML so we can restore it after
// swapping in the compact image inspector.
let _ceTextInspectorHtml = null;

function ceSelectText(el) {
  if (_ceSelectedEl && _ceSelectedEl !== el) _ceSelectedEl.classList.remove('ce-selected');
  _ceHideResizeHandles();
  _ceSelectedEl = el;
  const insp = document.getElementById('ce-inspector');
  if (!el) { if (insp) insp.style.display = 'none'; return; }
  el.classList.add('ce-selected');
  _ceShowResizeHandles(el);

  if (insp && _ceTextInspectorHtml === null) _ceTextInspectorHtml = insp.innerHTML;

  const isText = el.classList.contains('hl') || el.classList.contains('serif') || el.classList.contains('cap') || el.classList.contains('ey');
  if (!isText) {
    _ceShowImageInspector(el);
    return;
  }
  // Restore text inspector controls if we previously replaced them
  if (insp && _ceTextInspectorHtml && insp.querySelector('#ce-font-size') === null) {
    insp.innerHTML = _ceTextInspectorHtml;
  }
  if (!insp) return;
  insp.style.display = 'flex';
  const cs = window.getComputedStyle(el);
  const sizeEl    = document.getElementById('ce-font-size');
  const colorEl   = document.getElementById('ce-font-color');
  const weightEl  = document.getElementById('ce-font-weight');
  const familyEl  = document.getElementById('ce-font-family');
  const trackEl   = document.getElementById('ce-letter-spacing');
  const leadEl    = document.getElementById('ce-line-height');
  const italicBtn = document.getElementById('ce-style-italic');
  if (sizeEl)   sizeEl.value   = Math.round(parseFloat(cs.fontSize) || 16);
  if (colorEl)  colorEl.value  = _rgbToHex(cs.color) || '#111111';
  if (weightEl) weightEl.value = String(parseInt(cs.fontWeight, 10) || 400);
  if (familyEl) {
    const fam = cs.fontFamily || '';
    const match = Array.from(familyEl.options).find(o => fam.toLowerCase().includes(o.value.split(',')[0].toLowerCase().replace(/["']/g, '')));
    familyEl.value = match ? match.value : familyEl.options[0].value;
  }
  if (trackEl) {
    const ls = cs.letterSpacing;
    trackEl.value = (ls && ls !== 'normal') ? parseFloat(ls).toFixed(1) : '0';
  }
  if (leadEl) {
    const lh = cs.lineHeight;
    if (lh && lh !== 'normal') {
      const fs = parseFloat(cs.fontSize) || 16;
      leadEl.value = (parseFloat(lh) / fs).toFixed(2);
    } else {
      leadEl.value = '1.2';
    }
  }
  if (italicBtn) italicBtn.classList.toggle('active', cs.fontStyle === 'italic');
}

function ceApplyStyle(prop, value) {
  if (!_ceSelectedEl) return;
  _ceSelectedEl.style[prop] = value;
}

// Compact inspector for non-text elements (image placeholders, tape, arrow).
// Shows width/height + a Replace button for .ph.
function _ceShowImageInspector(el) {
  const insp = document.getElementById('ce-inspector');
  if (!insp) return;
  const rect = el.getBoundingClientRect();
  const slideWrap = el.closest('.fg-slide');
  const scale = parseFloat(slideWrap?.dataset.scale || '1');
  const w = Math.round(rect.width / scale);
  const h = Math.round(rect.height / scale);
  const isPh = el.dataset.kind === 'ph' || el.classList.contains('ph');
  const isSwatch = el.dataset.kind === 'swatch' || el.classList.contains('swatch');
  _ceInitTransformState(el);
  const rot = parseFloat(el.dataset.rot || '0');
  const fillHex = _rgbToHex(getComputedStyle(el).backgroundColor) || '#cccccc';
  insp.innerHTML = `
    <div class="ce-insp-label">${isPh ? 'Image box' : isSwatch ? 'Color dot' : 'Decoration'}</div>
    ${isSwatch ? `
    <div class="ce-insp-row">
      <label>Fill</label>
      <input type="color" value="${fillHex}"
        oninput="ceApplyStyle('background', this.value)">
    </div>
    ` : ''}
    <div class="ce-insp-row">
      <label>Width</label>
      <input type="number" min="10" max="2000" step="2" value="${w}"
        oninput="ceApplyStyle('width', this.value + 'px')">
    </div>
    <div class="ce-insp-row">
      <label>Height</label>
      <input type="number" min="10" max="2000" step="2" value="${h}"
        oninput="ceApplyStyle('height', this.value + 'px')">
    </div>
    ${isSwatch ? '' : `
    <div class="ce-insp-row">
      <label>Rotate</label>
      <input type="number" step="1" min="-180" max="180" value="${rot}"
        oninput="ceApplyRotate(this.value)">
    </div>
    <div class="ce-insp-row">
      <label>Flip</label>
      <div style="display:flex;gap:6px;flex:1">
        <button id="ce-flip-h" class="ce-tool${el.dataset.fx === '-1' ? ' active' : ''}" style="flex:1" onclick="ceFlip('h')" title="Flip horizontal">&#8596; H</button>
        <button id="ce-flip-v" class="ce-tool${el.dataset.fy === '-1' ? ' active' : ''}" style="flex:1" onclick="ceFlip('v')" title="Flip vertical">&#8597; V</button>
      </div>
    </div>
    `}
    ${isPh ? `
    <div class="ce-insp-row">
      <label>Corners</label>
      <input type="number" min="0" max="400" step="2" value="${Math.round(parseFloat(getComputedStyle(el).borderRadius) || 33)}"
        oninput="ceApplyStyle('borderRadius', this.value + 'px')">
    </div>
    <div style="border-top:1px solid #2a2a2a;padding-top:10px;margin-top:2px;display:flex;flex-direction:column;gap:6px">
      <button class="ce-tool" style="width:100%" onclick="_ceOpenImagePicker(_ceSelectedEl)">Replace image…</button>
      <button class="ce-tool" style="width:100%" onclick="ceResetPosition()">Reset drag offset</button>
    </div>
    ` : `
    <div style="border-top:1px solid #2a2a2a;padding-top:10px;margin-top:2px">
      <button class="ce-tool" style="width:100%" onclick="ceResetPosition()">Reset drag offset</button>
      <button class="ce-tool" style="width:100%;margin-top:6px;background:#8a1c14;border-color:#8a1c14;color:#fff" onclick="ceDeleteSelected()">Delete</button>
    </div>
    `}
  `;
  insp.style.display = 'flex';
}

function ceApplyRotate(deg) {
  if (!_ceSelectedEl) return;
  _ceInitTransformState(_ceSelectedEl);
  _ceSelectedEl.dataset.rot = String(parseFloat(deg) || 0);
  _ceComposeTransform(_ceSelectedEl);
}

function ceFlip(axis) {
  if (!_ceSelectedEl) return;
  const el = _ceSelectedEl;
  _ceInitTransformState(el);
  const key = axis === 'v' ? 'fy' : 'fx';
  el.dataset[key] = el.dataset[key] === '-1' ? '1' : '-1';
  _ceComposeTransform(el);
  const btn = document.getElementById(axis === 'v' ? 'ce-flip-v' : 'ce-flip-h');
  if (btn) btn.classList.toggle('active', el.dataset[key] === '-1');
}

function ceToggleItalic() {
  if (!_ceSelectedEl) return;
  const cur = window.getComputedStyle(_ceSelectedEl).fontStyle;
  const next = cur === 'italic' ? 'normal' : 'italic';
  _ceSelectedEl.style.fontStyle = next;
  document.getElementById('ce-style-italic').classList.toggle('active', next === 'italic');
}

function ceResetPosition() {
  if (!_ceSelectedEl) return;
  _ceInitTransformState(_ceSelectedEl);
  _ceSelectedEl.dataset.tx = '0';
  _ceSelectedEl.dataset.ty = '0';
  _ceComposeTransform(_ceSelectedEl);
}

function ceDeleteSelected() {
  if (!_ceSelectedEl) return;
  _ceSelectedEl.remove();
  _ceSelectedEl = null;
  const insp = document.getElementById('ce-inspector');
  if (insp) insp.style.display = 'none';
}

function ceAddText(kind = 'hl') {
  const slide = _ceSlideEls[_ceActiveIdx];
  if (!slide) return;
  const el = document.createElement('div');
  el.className = kind;                       // .hl / .serif / .cap / .ey
  const presets = {
    hl:    { text: 'New headline', size: 96, style: '' },
    serif: { text: 'accent',       size: 72, style: '' },
    cap:   { text: 'New caption',  size: 26, style: '' },
    ey:    { text: 'EYEBROW',      size: 12, style: '' },
  };
  const p = presets[kind] || presets.hl;
  el.textContent = p.text;
  el.setAttribute('style', `position:absolute;left:80px;top:120px;font-size:${p.size}px;z-index:10`);
  slide.appendChild(el);
  _ceMakeEditable(el);
  ceSelectText(el);
}

// ─── Persistence (Save button) ─────────────────────
// Serialize a live .fg-slide DOM to a portable HTML string that can be
// restored later. Strips editor-only markers (selection, contenteditable,
// data-tx/data-ty) but keeps computed transforms, image src, and inline
// styles the user has applied.
function _ceSerializeSlide(wrap) {
  const clone = wrap.cloneNode(true);
  // Strip all editor-only handles that would confuse the preview render
  clone.querySelectorAll('.ce-resize-handle').forEach(el => el.remove());
  clone.querySelectorAll('.ce-selected').forEach(el => el.classList.remove('ce-selected'));
  clone.querySelectorAll('.ce-dragging').forEach(el => el.classList.remove('ce-dragging'));
  clone.querySelectorAll('.ce-has-handles').forEach(el => el.classList.remove('ce-has-handles'));
  clone.querySelectorAll('[contenteditable]').forEach(el => el.removeAttribute('contenteditable'));
  clone.querySelectorAll('.ce-editable').forEach(el => el.classList.remove('ce-editable'));
  clone.querySelectorAll('.ce-draggable').forEach(el => el.classList.remove('ce-draggable'));
  clone.querySelectorAll('.ce-movable').forEach(el => el.classList.remove('ce-movable'));
  // Remove the scaling transform on the outer .fg-slide (viewport-fit scale).
  // Individual children may have translate()/rotate() from drags — keep those.
  clone.style.transform = '';
  clone.style.width  = '';
  clone.style.height = '';
  return clone.outerHTML;
}

async function ceSaveEdits() {
  const btn = document.getElementById('ce-save-btn');
  const jobId = _lastCarouselResult && _lastCarouselResult.job_id;
  if (!jobId) { alert('No job to save to.'); return; }
  const edits = _ceSlideEls.map((wrap, i) => ({
    sectionIdx: (_ceSlideMap[i] && _ceSlideMap[i].sectionIdx) ?? 0,
    html: _ceSerializeSlide(wrap),
  }));
  if (btn) { btn.disabled = true; btn.textContent = 'Saving…'; }
  try {
    const r = await fetch(`/api/carousel/job/${jobId}/edits`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ edits }),
    });
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || 'save failed');
    // Cache edits locally so the pre-editor grid picks them up without a re-fetch
    if (_lastCarouselResult) _lastCarouselResult.edits = edits;
    // Refresh the sidebar thumbs so they reflect the just-saved slide state
    _ceRefreshThumbs();
    // Re-render the pre-editor results grid with the new edits applied
    if (_lastCarouselResult) { try { await renderCarouselSlides(_lastCarouselResult); } catch (_) {} }
    if (btn) { btn.textContent = 'Saved ✓'; setTimeout(() => { btn.textContent = 'Save'; btn.disabled = false; }, 1500); }
  } catch (e) {
    console.error('[save] failed', e);
    if (btn) { btn.textContent = 'Save failed'; setTimeout(() => { btn.textContent = 'Save'; btn.disabled = false; }, 2000); }
  }
}

function ceSwitchLayout(newIdx) {
  const idx = _ceActiveIdx;
  const map = _ceSlideMap[idx];
  if (!map) return;
  const newSectionIdx = parseInt(newIdx, 10);
  if (newSectionIdx === map.sectionIdx) return;
  map.sectionIdx = newSectionIdx;
  const old = _ceSlideEls[idx];
  const frame = old.parentElement;
  const rebuilt = _ceBuildSlideEl(newSectionIdx, map.imgUrls || [map.imgUrl], map.planSlide, idx);
  rebuilt.dataset.idx = idx;
  _ceScaleSlide(rebuilt, frame);
  frame.innerHTML = '';
  frame.appendChild(rebuilt);
  _ceSlideEls[idx] = rebuilt;
}

async function ceExportSlide() {
  const wrap = _ceSlideEls[_ceActiveIdx];
  if (!wrap) return;
  const canvas = await html2canvas(wrap, {
    width: CE_STAGE_W, height: CE_STAGE_H,
    windowWidth: CE_STAGE_W, windowHeight: CE_STAGE_H,
    scale: 1, useCORS: true, allowTaint: true, backgroundColor: '#ffffff',
    onclone: (doc) => {
      const clone = doc.querySelector(`.fg-slide[data-idx="${_ceActiveIdx}"]`) || doc.querySelectorAll('.fg-slide')[_ceActiveIdx];
      if (clone) clone.style.transform = 'none';
    },
  });
  const a = document.createElement('a');
  a.href = canvas.toDataURL('image/png');
  a.download = `slide-${String(_ceActiveIdx + 1).padStart(2, '0')}.png`;
  a.click();
}

async function ceExportAll() {
  if (typeof JSZip === 'undefined') { alert('JSZip not loaded'); return; }
  const zip = new JSZip();
  for (let i = 0; i < _ceSlideEls.length; i++) {
    const wrap = _ceSlideEls[i];
    const canvas = await html2canvas(wrap, {
      width: CE_STAGE_W, height: CE_STAGE_H,
      windowWidth: CE_STAGE_W, windowHeight: CE_STAGE_H,
      scale: 1, useCORS: true, allowTaint: true, backgroundColor: '#ffffff',
      onclone: (doc) => {
        const clones = doc.querySelectorAll('.fg-slide');
        if (clones[i]) clones[i].style.transform = 'none';
      },
    });
    const b64 = canvas.toDataURL('image/png').split(',')[1];
    zip.file(`slide-${String(i + 1).padStart(2, '0')}.png`, b64, { base64: true });
  }
  const blob = await zip.generateAsync({ type: 'blob' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `carousel-${_lastCarouselResult?.job_id || 'export'}.zip`;
  a.click();
}

function _rgbToHex(c) {
  if (!c) return '#000000';
  if (c.startsWith('#')) return c.length === 4 ? '#' + c[1] + c[1] + c[2] + c[2] + c[3] + c[3] : c;
  const m = c.match(/\d+/g); if (!m || m.length < 3) return '#000000';
  return '#' + m.slice(0, 3).map(n => parseInt(n, 10).toString(16).padStart(2, '0')).join('');
}
