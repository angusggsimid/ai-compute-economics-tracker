/* Unified Native SVG Chart Engine — AI Compute Economics Monitor v4 */
(function (global) {
  'use strict';

  const PALETTE = [
    '#16425b', // Archival Navy
    '#b85d19', // Burnt Ochre
    '#1b5e3f', // Deep Forest
    '#9e2a2b', // Editorial Claret
    '#5c4d7d', // Muted Plum
    '#155e63', // Petrol Teal
    '#8b2635', // FT Bordeaux
    '#575249', // Warm Slate
  ];

  const SVG_NS = 'http://www.w3.org/2000/svg';

  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function fmtVal(v, opts) {
    if (v == null || Number.isNaN(v)) return '—';
    const num = Number(v);
    let d;
    if (opts && opts.decimals != null) {
      d = opts.decimals;
    } else if (Math.abs(num) >= 100) {
      d = 1;
    } else if (Math.abs(num) > 0 && Math.abs(num) < 0.1) {
      d = 3;
    } else {
      d = 2;
    }
    const p = (opts && opts.prefix) || '';
    const s = (opts && opts.suffix) || '';
    return `${p}${num.toFixed(d)}${s}`;
  }

  function fmtLogTick(v, opts) {
    if (v == null || !Number.isFinite(v)) return '—';
    const p = (opts && opts.prefix) || '';
    const s = (opts && opts.suffix) || '';
    let str;
    if (v >= 10) str = v.toFixed(0);
    else if (v >= 1) str = Number.isInteger(v) ? v.toFixed(0) : v.toFixed(1);
    else if (v >= 0.1) str = v.toFixed(2).replace(/0$/, '');
    else if (v >= 0.01) str = v.toFixed(2);
    else str = v.toFixed(3);
    return `${p}${str}${s}`;
  }

  function parseDateMs(str) {
    if (!str) return NaN;
    const s = String(str).trim();
    const qMatch = s.match(/^(\d{2,4})-?Q([1-4])$/i);
    if (qMatch) {
      const yr = qMatch[1].length === 2 ? `20${qMatch[1]}` : qMatch[1];
      const mo = String(Number(qMatch[2]) * 3).padStart(2, '0');
      return Date.parse(`${yr}-${mo}-01T00:00:00Z`);
    }
    if (/^\d{4}-\d{2}$/.test(s)) return Date.parse(`${s}-01T00:00:00Z`);
    return Date.parse(`${s}T00:00:00Z`);
  }

  function niceTicks(minVal, maxVal, count) {
    if (!Number.isFinite(minVal) || !Number.isFinite(maxVal)) return [0, 1];
    if (minVal === maxVal) {
      const pad = Math.abs(minVal) * 0.1 || 1;
      minVal -= pad;
      maxVal += pad;
    }
    const span = maxVal - minVal;
    const rawStep = span / Math.max(2, count - 1);
    const mag = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const norm = rawStep / mag;
    const step = (norm <= 1.5 ? 1 : norm <= 3 ? 2 : norm <= 7 ? 5 : 10) * mag;
    const lo = Math.floor(minVal / step) * step;
    const hi = Math.ceil(maxVal / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step * 0.25; v += step) {
      ticks.push(Number(v.toFixed(8)));
    }
    return ticks;
  }

  function logTicks(minVal, maxVal) {
    const minExp = Math.floor(Math.log10(minVal));
    const maxExp = Math.ceil(Math.log10(maxVal));
    const decades = maxExp - minExp;
    const mults = decades > 3 ? [1, 3] : [1, 2, 5];
    const all = [];
    for (let e = minExp; e <= maxExp; e++) {
      const base = Math.pow(10, e);
      for (const m of mults) {
        all.push(Number((m * base).toPrecision(6)));
      }
    }
    let lo = all[0];
    let hi = all[all.length - 1];
    for (const v of all) {
      if (v <= minVal) lo = v;
    }
    for (const v of all) {
      if (v >= maxVal) { hi = v; break; }
    }
    const picked = all.filter(v => v >= lo - 1e-12 && v <= hi + 1e-12);
    return picked.length >= 2 ? picked : [lo, hi];
  }

  function elSvg(tag, attrs, text) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v != null) node.setAttribute(k, String(v));
      }
    }
    if (text != null) node.textContent = String(text);
    return node;
  }

  function getTooltip() {
    return document.getElementById('chart-tooltip');
  }

  function showTooltip(evt, html) {
    const tt = getTooltip();
    if (!tt) return;
    const I18N = global.MonitorI18n;
    tt.innerHTML = (I18N && I18N.getLang() === 'en') ? I18N.translateHtml(html) : html;
    tt.hidden = false;
    const pad = 14;
    const w = tt.offsetWidth || 220;
    const h = tt.offsetHeight || 80;
    let x = evt.clientX + pad;
    let y = evt.clientY - h - 10;
    if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
    if (y < 8) y = evt.clientY + pad;
    tt.style.left = `${Math.max(8, x)}px`;
    tt.style.top = `${Math.max(8, y)}px`;
  }

  function hideTooltip() {
    const tt = getTooltip();
    if (tt) tt.hidden = true;
  }

  function renderEmpty(container, message) {
    container.innerHTML = `<div class="chart-empty">${esc(message || '暂无可绘制数据')}</div>`;
  }

  function inferYTitle(cfg) {
    if (cfg && cfg.yTitle) return cfg.yTitle;
    const p = (cfg && cfg.prefix) || '';
    const s = (cfg && cfg.suffix) || '';
    if (p === '$' && s === '/hr') return '纵轴：算力价格 ($/卡·小时)';
    if (p === '$' && s === '/1M') return '纵轴：Token 价格 ($/百万)';
    if (p === '$' && s === 'B') return '纵轴：金额 (十亿美元 $B)';
    if (p === '$' && s === 'M') return '纵轴：估算周消费 (百万美元 $M)';
    if (s === '%') return '纵轴：百分比 (%)';
    if (s === ' GW' || s === 'GW') return '纵轴：电力功率 (GW)';
    if (s === 'T') return '纵轴：周用量 (万亿 Tokens)';
    if (s === 'x' || s === '倍') return '纵轴：倍数 (×)';
    if (s === '天') return '纵轴：周转天数 (天)';
    if (s === '个月') return '纵轴：回本周期 (个月)';
    return '';
  }

  function inferFrequency(dates) {
    if (!dates || dates.length < 2) return '';
    const sample = String(dates[dates.length - 1] || '');
    if (/^\d{2,4}-?Q[1-4]$/i.test(sample)) return '季频';
    if (/^\d{4}-\d{2}$/.test(sample)) return '月频';
    const d0 = parseDateMs(dates[0]);
    const d1 = parseDateMs(dates[dates.length - 1]);
    if (Number.isFinite(d0) && Number.isFinite(d1) && dates.length >= 3) {
      const avgDays = (d1 - d0) / 86400000 / Math.max(1, dates.length - 1);
      if (avgDays <= 3.5) return '日频';
      if (avgDays <= 11) return '周频';
      if (avgDays <= 45) return '月频';
      return '季频';
    }
    return '';
  }

  function renderChartMeta(container, cfg, dates) {
    const yTitle = inferYTitle(cfg);
    const ratioFormula = (cfg && cfg.ratioFormula) || '';
    const meta = (cfg && cfg.meta) || {};
    const kind = meta.kind || '';
    const freq = meta.freq || inferFrequency(dates);
    const span = meta.span || (dates && dates.length >= 2 ? `${dates[0]} 至 ${dates[dates.length - 1]}` : (dates && dates.length === 1 ? String(dates[0]) : ''));
    if (!yTitle && !ratioFormula && !kind && !freq && !span) return null;

    const kindCls = kind === '实测' ? 'ev-measured' : (kind === '推算' ? 'ev-estimated' : (kind === '判断' ? 'ev-judgment' : ''));
    const kindHtml = kind ? `<span class="ev-badge ${kindCls}">${esc(kind)}</span>` : '';
    const leftParts = [];
    if (yTitle) leftParts.push(`<span class="cm-ytitle">${esc(yTitle)}</span>`);
    if (ratioFormula) leftParts.push(`<span class="cm-formula">${esc(ratioFormula)}</span>`);
    const rightParts = [];
    if (kindHtml) rightParts.push(kindHtml);
    const timeText = [freq, span].filter(Boolean).join(' · ');
    if (timeText) rightParts.push(`<span class="cm-span">${esc(timeText)}</span>`);

    const div = document.createElement('div');
    div.className = 'chart-meta-bar';
    div.innerHTML = `<span class="cm-left">${leftParts.join('')}</span><span class="cm-right">${rightParts.join('')}</span>`;
    container.appendChild(div);
    return div;
  }

  function renderLegend(container, items) {
    if (!items || !items.length) return null;
    const div = document.createElement('div');
    div.className = 'chart-legend';
    div.innerHTML = items.map(it =>
      `<span class="legend-item"><span class="legend-swatch${it.box ? ' box' : ''}" style="background:${it.color}${it.dashed ? ';border-top:2px dashed ' + it.color + ';background:none' : ''}"></span>${esc(it.label)}</span>`
    ).join('');
    container.appendChild(div);
    return div;
  }

  function chartBox(container, legendHeight) {
    const w = Math.max(240, Math.floor(container.clientWidth || 600));
    const totalH = Math.max(120, Math.floor(container.clientHeight || 245));
    const h = Math.max(100, totalH - (legendHeight || 0));
    return { w, h, m: { top: 12, right: 16, bottom: 26, left: 52 } };
  }

  function drawRefLines(svg, refLines, m, w, yOf, yLo, yHi, opts) {
    if (!refLines || !refLines.length) return;
    const mode = (opts && opts.mode) || 'both';
    const endLabelsActive = Boolean(opts && opts.endLabelsActive);
    for (const rl of refLines) {
      if (rl.value == null || !Number.isFinite(rl.value)) continue;
      if (rl.value < yLo - 1e-9 || rl.value > yHi + 1e-9) continue;
      const y = yOf(rl.value);
      const col = rl.color || '#9e2a2b';
      if (mode !== 'labels') {
        svg.appendChild(elSvg('line', {
          x1: m.left, x2: w - m.right, y1: y, y2: y,
          stroke: col, 'stroke-width': 1.3,
          'stroke-dasharray': rl.dashed === false ? null : '5 3',
          opacity: 0.85,
        }));
      }
      if (mode !== 'lines' && rl.label) {
        const alignLeft = rl.align === 'left' || (endLabelsActive && rl.align !== 'right');
        svg.appendChild(elSvg('text', {
          x: alignLeft ? m.left + 6 : w - m.right - 2,
          y: Math.max(m.top + 10, y - 4),
          'text-anchor': alignLeft ? 'start' : 'end', fill: col,
          'font-size': 10, 'font-weight': 600, 'font-family': 'var(--font-mono)',
          'paint-order': 'stroke',
          stroke: '#fbf8f1',
          'stroke-width': 3,
          'stroke-linejoin': 'round',
        }, rl.label));
      }
    }
  }

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function estimateTextWidth(text, fontSize) {
    const s = String(text == null ? '' : text);
    let em = 0;
    for (let i = 0; i < s.length; i++) {
      const code = s.charCodeAt(i);
      if (code >= 0x2e80 || (code >= 0x2190 && code <= 0x27bf)) {
        em += 1.04;
      } else if ('WM%$×—@#'.indexOf(s[i]) >= 0) {
        em += 0.76;
      } else if (".,:;!' ()/-il|".indexOf(s[i]) >= 0) {
        em += 0.38;
      } else if (code >= 65 && code <= 90) {
        em += 0.68;
      } else {
        em += 0.58;
      }
    }
    return em * fontSize;
  }

  function truncateToWidth(text, maxPx, fontSize) {
    const s = String(text == null ? '' : text);
    if (maxPx <= fontSize * 2) return s.slice(0, 2);
    if (estimateTextWidth(s, fontSize) <= maxPx) return s;
    const ellW = estimateTextWidth('…', fontSize);
    let out = '';
    for (let i = 0; i < s.length; i++) {
      const next = out + s[i];
      if (estimateTextWidth(next, fontSize) + ellW > maxPx) break;
      out = next;
    }
    return out + '…';
  }

  function rectsOverlap(a, b, pad) {
    const p = pad || 0;
    return !(
      a.x + a.width + p <= b.x ||
      b.x + b.width + p <= a.x ||
      a.y + a.height + p <= b.y ||
      b.y + b.height + p <= a.y
    );
  }

  function ensureArrowMarker(svg, defsHolder, uid, color) {
    const safeColor = color || '#16425b';
    const key = safeColor.replace(/[^a-zA-Z0-9]/g, '');
    const id = `arrow-${uid}-${key}`;
    if (!defsHolder.el) {
      defsHolder.el = elSvg('defs');
      svg.insertBefore(defsHolder.el, svg.firstChild);
    }
    if (!defsHolder.markers[id]) {
      const marker = elSvg('marker', {
        id,
        viewBox: '0 0 8 8',
        refX: 6.5,
        refY: 4,
        markerWidth: 6.5,
        markerHeight: 6.5,
        orient: 'auto',
      });
      marker.appendChild(elSvg('path', {
        d: 'M0.8,1.2 L7.2,4 L0.8,6.8 L2.2,4 Z',
        fill: safeColor,
      }));
      defsHolder.el.appendChild(marker);
      defsHolder.markers[id] = true;
    }
    return id;
  }

  function placePillBox(rawX, rawY, boxW, boxH, bounds, placedBoxes) {
    const minX = bounds.xMin;
    const maxX = Math.max(minX, bounds.xMax - boxW);
    const minY = bounds.yMin;
    const maxY = Math.max(minY, bounds.yMax - boxH);
    const bx = clamp(rawX, minX, maxX);
    let by = clamp(rawY, minY, maxY);

    if (placedBoxes && placedBoxes.length) {
      const cand = { x: bx, y: by, width: boxW, height: boxH };
      if (placedBoxes.some(b => rectsOverlap(cand, b, 3))) {
        const step = boxH + 4;
        let resolved = false;
        for (let k = 1; k <= 6 && !resolved; k++) {
          for (const dir of [-1, 1]) {
            const tryY = clamp(by + dir * k * step, minY, maxY);
            const test = { x: bx, y: tryY, width: boxW, height: boxH };
            if (!placedBoxes.some(b => rectsOverlap(test, b, 3))) {
              by = tryY;
              resolved = true;
              break;
            }
          }
        }
        if (!resolved) {
          for (const dx of [-boxW * 0.65, boxW * 0.65, -boxW, boxW]) {
            const tryX = clamp(bx + dx, minX, maxX);
            const test = { x: tryX, y: by, width: boxW, height: boxH };
            if (!placedBoxes.some(b => rectsOverlap(test, b, 3))) {
              return { x: tryX, y: by, width: boxW, height: boxH, cx: tryX + boxW / 2, cy: by + boxH / 2 };
            }
          }
        }
      }
    }
    return { x: bx, y: by, width: boxW, height: boxH, cx: bx + boxW / 2, cy: by + boxH / 2 };
  }

  function drawEditorialPill(svg, anchorX, anchorY, rawText, opts) {
    const col = opts.color || '#16425b';
    const fontSize = opts.fontSize || 10.2;
    const padX = opts.padX != null ? opts.padX : 6.5;
    const padY = opts.padY != null ? opts.padY : 3.5;
    const bounds = opts.bounds;
    const availW = Math.max(60, (bounds.xMax - bounds.xMin) - 4);
    const lines = String(rawText == null ? '' : rawText).split('\n').slice(0, 2);
    const maxTextW = Math.max(40, availW - padX * 2);
    const clippedLines = lines.map(l => truncateToWidth(l.trim(), maxTextW, fontSize));
    const contentW = Math.max(...clippedLines.map(l => estimateTextWidth(l, fontSize)), 16);
    const lineH = fontSize + 3.2;
    const boxW = Math.min(availW, Math.ceil(contentW + padX * 2 + 2));
    const boxH = Math.ceil(clippedLines.length * lineH + padY * 2 - 2);

    const align = opts.align || 'center';
    let rawX;
    if (align === 'left') rawX = anchorX;
    else if (align === 'right') rawX = anchorX - boxW;
    else rawX = anchorX - boxW / 2;
    const rawY = anchorY - boxH / 2;

    const box = placePillBox(rawX, rawY, boxW, boxH, bounds, opts.placedBoxes);
    if (opts.placedBoxes) opts.placedBoxes.push(box);

    const g = elSvg('g', { class: 'editorial-callout-pill' });
    g.appendChild(elSvg('rect', {
      x: box.x.toFixed(1),
      y: box.y.toFixed(1),
      width: box.width.toFixed(1),
      height: box.height.toFixed(1),
      rx: opts.rx != null ? opts.rx : 2,
      fill: opts.bg || '#fbf9f4',
      'fill-opacity': 0.96,
      stroke: col,
      'stroke-width': opts.strokeWidth || 1.1,
    }));

    clippedLines.forEach((ln, idx) => {
      const ty = box.y + padY + fontSize - 1 + idx * lineH;
      g.appendChild(elSvg('text', {
        x: (box.x + box.width / 2).toFixed(1),
        y: ty.toFixed(1),
        'text-anchor': 'middle',
        fill: opts.textColor || col,
        'font-size': fontSize,
        'font-weight': opts.fontWeight || 600,
        'font-family': opts.fontFamily || 'var(--font-sans)',
      }, ln));
    });

    svg.appendChild(g);
    return box;
  }

  function drawLineCallouts(svg, callouts, ctx) {
    if (!callouts || !callouts.length) return;
    const { w, h, m, pw, ph, minMs, maxMs, xOf, yOf, useLog, defsHolder, uid } = ctx;
    const bounds = {
      xMin: Math.max(4, m.left - 8),
      xMax: Math.min(w - 6, m.left + pw),
      yMin: 2,
      yMax: m.top + ph - 2,
    };
    const fontSize = w < 440 ? 9.4 : 10.4;
    const placedBoxes = (ctx.reservedBoxes || []).slice();

    // Draw span/arc callouts, vertical double-arrow gap callouts, then point callouts on top
    const spans = callouts.filter(c => c && c.type === 'span');
    const vgaps = callouts.filter(c => c && c.type === 'vgap');
    const points = callouts.filter(c => c && c.type !== 'span' && c.type !== 'vgap');

    for (const c of vgaps) {
      if (!c.text || c.topValue == null || c.bottomValue == null) continue;
      const dMs = parseDateMs(c.date);
      if (!Number.isFinite(dMs)) continue;
      if (dMs < minMs - 86400000 || dMs > maxMs + 86400000) continue;
      if (useLog && (c.topValue <= 0 || c.bottomValue <= 0)) continue;

      const col = c.color || '#9e2a2b';
      const x = clamp(xOf(c.date), m.left + 2, m.left + pw - 2);
      const yA = clamp(yOf(c.topValue), m.top + 3, m.top + ph - 3);
      const yB = clamp(yOf(c.bottomValue), m.top + 3, m.top + ph - 3);
      const yTop = Math.min(yA, yB);
      const yBot = Math.max(yA, yB);
      const spanPx = yBot - yTop;
      const g = elSvg('g', { class: 'editorial-vgap-callout', opacity: c.opacity != null ? c.opacity : 0.95 });

      if (spanPx >= 18) {
        const shaftTop = yTop + 6;
        const shaftBot = yBot - 6;
        g.appendChild(elSvg('line', {
          x1: x.toFixed(1), y1: shaftTop.toFixed(1),
          x2: x.toFixed(1), y2: shaftBot.toFixed(1),
          stroke: col,
          'stroke-width': c.strokeWidth || 1.5,
          'stroke-dasharray': c.dashed ? '3 2.5' : 'none',
        }));
        // Crisp upward & downward arrowheads at both ends
        const aw = 3.8, ah = 6.2;
        g.appendChild(elSvg('polygon', {
          points: `${x.toFixed(1)},${(yTop + 1.5).toFixed(1)} ${(x - aw).toFixed(1)},${(yTop + 1.5 + ah).toFixed(1)} ${(x + aw).toFixed(1)},${(yTop + 1.5 + ah).toFixed(1)}`,
          fill: col,
        }));
        g.appendChild(elSvg('polygon', {
          points: `${x.toFixed(1)},${(yBot - 1.5).toFixed(1)} ${(x - aw).toFixed(1)},${(yBot - 1.5 - ah).toFixed(1)} ${(x + aw).toFixed(1)},${(yBot - 1.5 - ah).toFixed(1)}`,
          fill: col,
        }));
      }
      // Small anchor dots on both endpoints
      g.appendChild(elSvg('circle', { cx: x.toFixed(1), cy: yTop.toFixed(1), r: 2.6, fill: '#fbf9f4', stroke: col, 'stroke-width': 1.4 }));
      g.appendChild(elSvg('circle', { cx: x.toFixed(1), cy: yBot.toFixed(1), r: 2.6, fill: '#fbf9f4', stroke: col, 'stroke-width': 1.4 }));
      svg.appendChild(g);

      const align = c.align || (x > m.left + pw * 0.58 ? 'right' : 'left');
      const dx = c.dx != null ? c.dx : (align === 'right' ? -8 : 8);
      const midY = (yTop + yBot) / 2 + (c.dy || 0);
      drawEditorialPill(svg, x + dx, midY, c.text, {
        color: col,
        fontSize: c.fontSize || fontSize,
        align,
        bounds,
        placedBoxes,
      });
    }

    for (const c of spans) {
      if (!c.text || c.fromValue == null || c.toValue == null) continue;
      const fMs = parseDateMs(c.fromDate);
      const tMs = parseDateMs(c.toDate);
      if (!Number.isFinite(fMs) || !Number.isFinite(tMs)) continue;
      if (fMs < minMs - 86400000 || fMs > maxMs + 86400000 || tMs < minMs - 86400000 || tMs > maxMs + 86400000) continue;
      if (useLog && (c.fromValue <= 0 || c.toValue <= 0)) continue;

      const col = c.color || '#b85d19';
      const x1 = clamp(xOf(c.fromDate), m.left, m.left + pw);
      const y1 = clamp(yOf(c.fromValue), m.top + 2, m.top + ph - 2);
      const x2 = clamp(xOf(c.toDate), m.left, m.left + pw);
      const y2 = clamp(yOf(c.toValue), m.top + 2, m.top + ph - 2);
      const dist = Math.hypot(x2 - x1, y2 - y1);

      const mx = (x1 + x2) / 2;
      const my = (y1 + y2) / 2;
      let arch = c.curve != null ? c.curve : -clamp(Math.abs(x2 - x1) * 0.22, 18, 46);
      // If arching upward would push curve apex too close to top edge, flip below chord
      const testApexY = 0.25 * y1 + 0.5 * (my + arch) + 0.25 * y2;
      if (c.curve == null && testApexY < m.top + 14) {
        arch = Math.abs(arch) * 0.85;
      }
      const cy = clamp(my + arch, m.top + 6, m.top + ph - 6);
      const cx = mx;

      if (dist >= 14) {
        const markerId = ensureArrowMarker(svg, defsHolder, uid, col);
        // Shorten end by ~5px along Bezier end tangent so arrowhead kisses the marker cleanly
        const tx = x2 - cx;
        const ty = y2 - cy;
        const tLen = Math.hypot(tx, ty) || 1;
        const ex = x2 - (tx / tLen) * 5.5;
        const ey = y2 - (ty / tLen) * 5.5;

        svg.appendChild(elSvg('path', {
          d: `M${x1.toFixed(1)},${y1.toFixed(1)} Q${cx.toFixed(1)},${cy.toFixed(1)} ${ex.toFixed(1)},${ey.toFixed(1)}`,
          fill: 'none',
          stroke: col,
          'stroke-width': 1.4,
          'stroke-dasharray': '4 3',
          'marker-end': `url(#${markerId})`,
          opacity: 0.9,
        }));
      }

      // Origin & destination crisp anchor rings
      svg.appendChild(elSvg('circle', {
        cx: x1.toFixed(1), cy: y1.toFixed(1), r: 3.2,
        fill: '#fbf9f4', stroke: col, 'stroke-width': 1.5,
      }));
      svg.appendChild(elSvg('circle', {
        cx: x2.toFixed(1), cy: y2.toFixed(1), r: 4.0,
        fill: col, stroke: '#fbf9f4', 'stroke-width': 1.2,
      }));

      // Bezier midpoint (t = 0.5)
      const lx = 0.25 * x1 + 0.5 * cx + 0.25 * x2 + (c.dx || 0);
      const ly = 0.25 * y1 + 0.5 * cy + 0.25 * y2 + (c.dy || 0);
      drawEditorialPill(svg, lx, ly, c.text, {
        color: col,
        fontSize,
        align: c.align || 'center',
        bounds,
        placedBoxes,
      });
    }

    for (const c of points) {
      if (!c.text || c.value == null || !Number.isFinite(c.value)) continue;
      const pMs = parseDateMs(c.date);
      if (!Number.isFinite(pMs)) continue;
      if (pMs < minMs - 86400000 || pMs > maxMs + 86400000) continue;
      if (useLog && c.value <= 0) continue;

      const col = c.color || '#9e2a2b';
      const px = clamp(xOf(c.date), m.left, m.left + pw);
      const py = clamp(yOf(c.value), m.top + 2, m.top + ph - 2);

      // Smart default offset & alignment based on quadrant
      let align = c.align;
      let dx = c.dx;
      let dy = c.dy;
      if (dx == null) {
        if (px > m.left + pw * 0.62) { dx = -14; if (!align) align = 'right'; }
        else if (px < m.left + pw * 0.34) { dx = 14; if (!align) align = 'left'; }
        else { dx = 0; if (!align) align = 'center'; }
      } else if (!align) {
        align = dx < 0 ? 'right' : (dx > 0 ? 'left' : 'center');
      }
      if (dy == null) {
        dy = py < m.top + ph * 0.36 ? 22 : -22;
      }

      // Draw pill first to know exact clamped box coordinates for leader line
      const pillAnchorX = px + dx;
      const pillAnchorY = py + dy;
      // Reserve subtle group order: insert leader line right before the pill
      const leaderEl = elSvg('line', {
        stroke: col,
        'stroke-width': 1.15,
        'stroke-dasharray': '2.5 2',
        opacity: 0.85,
      });
      svg.appendChild(leaderEl);

      const box = drawEditorialPill(svg, pillAnchorX, pillAnchorY, c.text, {
        color: col,
        fontSize,
        align,
        bounds,
        placedBoxes,
      });

      // Connect marker edge cleanly to nearest point on pill border
      const nearX = clamp(px, box.x, box.x + box.width);
      const nearY = clamp(py, box.y, box.y + box.height);
      const ldx = nearX - px;
      const ldy = nearY - py;
      const lDist = Math.hypot(ldx, ldy);
      if (lDist > 7.5) {
        const sx = px + (ldx / lDist) * 6.5;
        const sy = py + (ldy / lDist) * 6.5;
        leaderEl.setAttribute('x1', sx.toFixed(1));
        leaderEl.setAttribute('y1', sy.toFixed(1));
        leaderEl.setAttribute('x2', nearX.toFixed(1));
        leaderEl.setAttribute('y2', nearY.toFixed(1));
      } else {
        leaderEl.setAttribute('visibility', 'hidden');
      }

      // Crisp double-ring highlight marker at (px, py)
      svg.appendChild(elSvg('circle', {
        cx: px.toFixed(1), cy: py.toFixed(1), r: 6.2,
        fill: '#fbf9f4', 'fill-opacity': 0.78,
        stroke: col, 'stroke-width': 1.5,
      }));
      svg.appendChild(elSvg('circle', {
        cx: px.toFixed(1), cy: py.toFixed(1), r: 3.1,
        fill: col, stroke: '#fbf9f4', 'stroke-width': 1,
      }));
    }
  }

  function drawTopCallout(svg, tc, ctx) {
    if (!tc || !tc.text) return;
    const { w, m, stepW, groupCount, defsHolder, uid } = ctx;
    if (!groupCount) return;
    const col = tc.color || '#9e2a2b';
    const fi = clamp(Math.round(tc.fromIndex != null ? tc.fromIndex : 0), 0, groupCount - 1);
    const ti = clamp(Math.round(tc.toIndex != null ? tc.toIndex : groupCount - 1), 0, groupCount - 1);
    const xStart = m.left + fi * stepW + stepW / 2;
    const xEnd = m.left + ti * stepW + stepW / 2;
    const yLine = 13;
    const fontSize = w < 440 ? 9.4 : 10.4;

    const bounds = {
      xMin: Math.max(4, m.left - 4),
      xMax: w - 4,
      yMin: 1,
      yMax: Math.max(24, m.top - 2),
    };

    if (fi !== ti && Math.abs(xEnd - xStart) > 28) {
      const markerId = ensureArrowMarker(svg, defsHolder, uid, col);
      const dir = xEnd > xStart ? 1 : -1;
      // Subtle vertical drop ticks anchoring the span to the two bars
      svg.appendChild(elSvg('line', {
        x1: xStart.toFixed(1), x2: xStart.toFixed(1),
        y1: yLine, y2: m.top - 1,
        stroke: col, 'stroke-width': 1, 'stroke-dasharray': '2 2', opacity: 0.65,
      }));
      svg.appendChild(elSvg('line', {
        x1: xEnd.toFixed(1), x2: xEnd.toFixed(1),
        y1: yLine, y2: m.top - 1,
        stroke: col, 'stroke-width': 1, 'stroke-dasharray': '2 2', opacity: 0.65,
      }));
      svg.appendChild(elSvg('line', {
        x1: xStart.toFixed(1), x2: (xEnd - dir * 3).toFixed(1),
        y1: yLine, y2: yLine,
        stroke: col, 'stroke-width': 1.35, 'stroke-dasharray': '4 3',
        'marker-end': `url(#${markerId})`,
        opacity: 0.9,
      }));
      svg.appendChild(elSvg('circle', {
        cx: xStart.toFixed(1), cy: yLine, r: 2.5,
        fill: '#fbf9f4', stroke: col, 'stroke-width': 1.3,
      }));
      drawEditorialPill(svg, (xStart + xEnd) / 2, yLine, tc.text, {
        color: col,
        fontSize,
        padX: 7,
        padY: 2.5,
        align: 'center',
        bounds,
      });
    } else {
      svg.appendChild(elSvg('line', {
        x1: xStart.toFixed(1), x2: xStart.toFixed(1),
        y1: yLine + 7, y2: m.top - 1,
        stroke: col, 'stroke-width': 1, 'stroke-dasharray': '2 2', opacity: 0.7,
      }));
      drawEditorialPill(svg, xStart, yLine, tc.text, {
        color: col,
        fontSize,
        padX: 7,
        padY: 2.5,
        align: 'center',
        bounds,
      });
    }
  }

  function shortenSeriesName(s) {
    if (s && s.endLabel != null && String(s.endLabel).trim() !== '') {
      return String(s.endLabel).trim();
    }
    let name = String((s && s.name) || '').trim();
    if (!name) return '';
    // Strip trailing parenthetical qualifiers such as " (%)", "（$/hr）", " (同频)"
    name = name.replace(/\s*[\(（][^)）]*[\)）]\s*$/g, '').trim();
    // Trim redundant trailing unit tokens when value already carries the unit
    const stripped = name.replace(/\s*(?:\$\/hr|\$\/1M|%|GW|OAS)$/i, '').trim();
    return stripped || name;
  }

  function fmtEndVal(v, cfg, showSign) {
    if (v == null || !Number.isFinite(Number(v))) return '—';
    const num = Number(v);
    let d;
    if (cfg && cfg.endLabelDecimals != null) {
      d = cfg.endLabelDecimals;
    } else if (cfg && cfg.decimals != null) {
      d = cfg.decimals;
    } else if (Math.abs(num) >= 100) {
      d = 1;
    } else if (Math.abs(num) > 0 && Math.abs(num) < 0.1) {
      d = 3;
    } else {
      d = 2;
    }
    const p = (cfg && cfg.prefix) || '';
    let s = (cfg && cfg.suffix) || '';
    // Keep end labels concise when '$' prefix + Y-axis already clarify '/hr' or '/1M'
    if (!(cfg && cfg.endLabelKeepSuffix) && p === '$' && (s === '/hr' || s === '/1M')) {
      s = '';
    }
    const sign = num < 0 ? '-' : (showSign && num > 0 ? '+' : '');
    return `${sign}${p}${Math.abs(num).toFixed(d)}${s}`;
  }

  function resolveVerticalCollisions(items, minGap, yMin, yMax) {
    const n = items.length;
    if (!n) return [];
    const sorted = items.slice().sort((a, b) => (a.rawY - b.rawY) || (a.idx - b.idx));
    const span = Math.max(0, yMax - yMin);
    const gap = n > 1 ? Math.min(minGap, span / (n - 1)) : 0;

    // Pool Adjacent Violators: deterministic minimum-displacement relaxation
    const blocks = [];
    for (let i = 0; i < n; i++) {
      const z = sorted[i].rawY - i * gap;
      blocks.push({ start: i, end: i, sum: z, count: 1 });
      while (blocks.length >= 2) {
        const cur = blocks[blocks.length - 1];
        const prev = blocks[blocks.length - 2];
        if (prev.sum / prev.count > cur.sum / cur.count) {
          prev.end = cur.end;
          prev.sum += cur.sum;
          prev.count += cur.count;
          blocks.pop();
        } else {
          break;
        }
      }
    }
    for (const blk of blocks) {
      const mean = blk.sum / blk.count;
      for (let i = blk.start; i <= blk.end; i++) {
        sorted[i].y = mean + i * gap;
      }
    }

    // Strict bounds clamping preserving >= gap vertical separation
    if (sorted[0].y < yMin) {
      sorted[0].y = yMin;
      for (let i = 1; i < n; i++) {
        if (sorted[i].y < sorted[i - 1].y + gap) sorted[i].y = sorted[i - 1].y + gap;
      }
    }
    if (sorted[n - 1].y > yMax) {
      sorted[n - 1].y = yMax;
      for (let i = n - 2; i >= 0; i--) {
        if (sorted[i].y > sorted[i + 1].y - gap) sorted[i].y = sorted[i + 1].y - gap;
      }
    }
    for (let i = 0; i < n; i++) {
      sorted[i].y = clamp(sorted[i].y, yMin, yMax);
    }
    return sorted;
  }

  function drawEndLabels(svg, endItems, ctx) {
    if (!endItems || !endItems.length) return;
    const { w, m, pw, ph, endFont } = ctx;
    const yMin = m.top + 6;
    const yMax = Math.max(yMin, m.top + ph - 4);
    const minGap = (endFont && endFont < 10.2) ? 15 : 17;
    const placed = resolveVerticalCollisions(endItems, minGap, yMin, yMax);
    const labelStartX = m.left + pw + 10;
    const availW = Math.max(36, (w - 4) - labelStartX);
    const g = elSvg('g', { class: 'chart-end-labels' });

    for (const it of placed) {
      if (!Number.isFinite(it.lastX) || !Number.isFinite(it.rawY) || !Number.isFinite(it.y)) continue;
      const dy = Math.abs(it.y - it.rawY);
      const dx = (labelStartX - 3.5) - (it.lastX + 4.2);

      // Subtle hairline leader when vertically shifted > 4px or series ends before plot right edge
      if (dy > 4 || dx > 8) {
        const sx = it.lastX + 4.2;
        const sy = it.rawY;
        const ex = labelStartX - 3.5;
        const ey = it.y;
        const isLongLag = (m.left + pw) - it.lastX > pw * 0.35;
        let pathD;
        if (ex - sx > 10) {
          const elbow1 = sx + Math.min(4, (ex - sx) * 0.3);
          const elbow2 = ex - Math.min(4, (ex - sx) * 0.3);
          pathD = `M${sx.toFixed(1)},${sy.toFixed(1)} L${elbow1.toFixed(1)},${sy.toFixed(1)} L${elbow2.toFixed(1)},${ey.toFixed(1)} L${ex.toFixed(1)},${ey.toFixed(1)}`;
        } else {
          pathD = `M${sx.toFixed(1)},${sy.toFixed(1)} L${ex.toFixed(1)},${ey.toFixed(1)}`;
        }
        g.appendChild(elSvg('path', {
          d: pathD,
          fill: 'none',
          stroke: it.color,
          'stroke-width': isLongLag ? 0.9 : 1,
          'stroke-dasharray': isLongLag ? '2 3' : null,
          'stroke-linecap': 'round',
          'stroke-linejoin': 'round',
          opacity: isLongLag ? 0.38 : 0.55,
        }));
      }

      // Crisp endpoint dot sitting above lines
      g.appendChild(elSvg('circle', {
        cx: it.lastX.toFixed(1),
        cy: it.rawY.toFixed(1),
        r: 3.6,
        fill: it.color,
        stroke: '#fbf9f4',
        'stroke-width': 1.4,
      }));

      // Keep numeric value intact; truncate only the series prefix if tight against SVG right edge
      const valStr = it.valText || '';
      const valW = estimateTextWidth((it.shortName ? ' ' : '') + valStr, endFont) * 1.07;
      const maxNameW = Math.max(0, availW - valW);
      let displayName = it.shortName || '';
      if (displayName && estimateTextWidth(displayName, endFont) * 1.06 > maxNameW) {
        displayName = maxNameW >= endFont * 2.1
          ? truncateToWidth(displayName, maxNameW / 1.06, endFont)
          : '';
      }

      const txt = elSvg('text', {
        x: labelStartX.toFixed(1),
        y: (it.y + 3.4).toFixed(1),
        'text-anchor': 'start',
        fill: it.color,
        'font-size': endFont,
        'paint-order': 'stroke',
        stroke: 'rgba(251, 249, 244, 0.92)',
        'stroke-width': 2.6,
        'stroke-linejoin': 'round',
        class: 'chart-end-label',
      });
      if (displayName) {
        txt.appendChild(elSvg('tspan', {
          'font-family': 'var(--font-sans)',
          'font-weight': 600,
        }, `${displayName} `));
      }
      txt.appendChild(elSvg('tspan', {
        'font-family': 'var(--font-mono)',
        'font-weight': 700,
      }, valStr));
      g.appendChild(txt);
    }

    svg.appendChild(g);
  }

  /**
   * Multi-series date-axis line chart with optional log10 Y-axis, hard gap breaks,
   * gap bridging, shaded bands, horizontal reference lines, danger zones (below/above),
   * direct right-hand endLabels, event pins, editorial callouts, and hover crosshair.
   */
  function renderLineChart(container, cfg) {
    if (!container) return;
    container.innerHTML = '';
    const seriesList = (cfg.series || []).filter(s => s && s.points && s.points.length);
    if (!seriesList.length) {
      renderEmpty(container, cfg.emptyText || '当前窗口暂无有效序列数据');
      return;
    }

    const preDatesSet = new Set();
    for (const s of seriesList) {
      for (const pt of s.points) {
        if (pt && pt.value != null && Number.isFinite(pt.value) && pt.date) preDatesSet.add(pt.date);
      }
    }
    const preDates = Array.from(preDatesSet).sort((a, b) => parseDateMs(a) - parseDateMs(b));
    const metaEl = renderChartMeta(container, cfg, preDates);
    const legendItems = seriesList.map((s, i) => ({
      label: s.name,
      color: s.color || PALETTE[i % PALETTE.length],
      dashed: Boolean(s.dashed),
    }));
    const legendEl = renderLegend(container, legendItems);
    const headerH = (metaEl ? metaEl.offsetHeight + 4 : 0) + (legendEl ? legendEl.offsetHeight + 6 : 0);
    const { w, h, m } = chartBox(container, headerH);
    if (cfg.callouts && cfg.callouts.length) m.top = 18;
    const ph = h - m.top - m.bottom;

    const allDates = new Set();
    let minY = Infinity;
    let maxY = -Infinity;
    let hasNonPositive = false;
    for (const s of seriesList) {
      for (const pt of s.points) {
        if (pt.value == null || !Number.isFinite(pt.value)) continue;
        allDates.add(pt.date);
        if (pt.value <= 0) hasNonPositive = true;
        if (pt.value < minY) minY = pt.value;
        if (pt.value > maxY) maxY = pt.value;
        if (pt.low != null && Number.isFinite(pt.low)) {
          if (pt.low <= 0) hasNonPositive = true;
          if (pt.low < minY) minY = pt.low;
        }
        if (pt.high != null && Number.isFinite(pt.high)) {
          if (pt.high <= 0) hasNonPositive = true;
          if (pt.high > maxY) maxY = pt.high;
        }
      }
    }
    if (cfg.band) {
      for (const b of cfg.band) {
        if (b.low != null && Number.isFinite(b.low)) {
          if (b.low <= 0) hasNonPositive = true;
          if (b.low < minY) minY = b.low;
        }
        if (b.high != null && Number.isFinite(b.high)) {
          if (b.high <= 0) hasNonPositive = true;
          if (b.high > maxY) maxY = b.high;
        }
      }
    }
    if (cfg.refLines) {
      for (const rl of cfg.refLines) {
        if (rl.value != null && Number.isFinite(rl.value) && rl.includeInDomain !== false) {
          if (rl.value <= 0) hasNonPositive = true;
          if (rl.value < minY) minY = rl.value;
          if (rl.value > maxY) maxY = rl.value;
        }
      }
    }
    const rawDzVal = cfg.dangerZoneBelow
      ? (cfg.dangerZoneBelow.value != null ? cfg.dangerZoneBelow.value : cfg.dangerZoneBelow.threshold)
      : null;
    const dz = (rawDzVal != null && rawDzVal !== '' && typeof rawDzVal !== 'boolean' && Number.isFinite(Number(rawDzVal)))
      ? {
          value: Number(rawDzVal),
          fill: cfg.dangerZoneBelow.fill || 'rgba(158, 42, 43, 0.085)',
          label: cfg.dangerZoneBelow.label || '',
          labelColor: cfg.dangerZoneBelow.labelColor || cfg.dangerZoneBelow.color || '#9e2a2b',
          includeInDomain: cfg.dangerZoneBelow.includeInDomain !== false,
        }
      : null;
    if (dz && dz.includeInDomain) {
      if (dz.value <= 0) hasNonPositive = true;
      if (dz.value < minY) minY = dz.value;
      if (dz.value > maxY) maxY = dz.value;
    }

    const rawDzaVal = cfg.dangerZoneAbove
      ? (cfg.dangerZoneAbove.threshold != null ? cfg.dangerZoneAbove.threshold : cfg.dangerZoneAbove.value)
      : null;
    const dza = (rawDzaVal != null && rawDzaVal !== '' && typeof rawDzaVal !== 'boolean' && Number.isFinite(Number(rawDzaVal)))
      ? {
          threshold: Number(rawDzaVal),
          fill: cfg.dangerZoneAbove.fill || 'rgba(158, 42, 43, 0.08)',
          label: cfg.dangerZoneAbove.label || '',
          color: cfg.dangerZoneAbove.color || cfg.dangerZoneAbove.labelColor || '#9e2a2b',
          includeInDomain: cfg.dangerZoneAbove.includeInDomain !== false,
        }
      : null;
    if (dza && dza.includeInDomain) {
      if (dza.threshold <= 0) hasNonPositive = true;
      if (dza.threshold < minY) minY = dza.threshold;
      if (dza.threshold > maxY) maxY = dza.threshold;
    }

    if (!allDates.size || !Number.isFinite(minY)) {
      renderEmpty(container, cfg.emptyText || '当前窗口暂无有效数值');
      return;
    }

    const useLog = cfg.yScale === 'log' && !hasNonPositive && minY > 0;

    if (!useLog) {
      if (cfg.yMin != null) minY = Math.min(minY, cfg.yMin);
      if (cfg.yMax != null) maxY = Math.max(maxY, cfg.yMax);
      if (cfg.zeroLine) {
        minY = Math.min(minY, 0);
        maxY = Math.max(maxY, 0);
      }
    }

    const ticks = useLog ? logTicks(minY, maxY) : niceTicks(minY, maxY, 5);
    if (dz && !useLog && dz.value >= ticks[0] - 1e-9 && dz.value <= ticks[ticks.length - 1] + 1e-9) {
      if (!ticks.some(t => Math.abs(t - dz.value) < 1e-6)) {
        ticks.push(dz.value);
        ticks.sort((a, b) => a - b);
      }
    }
    if (dza && !useLog && dza.threshold >= ticks[0] - 1e-9 && dza.threshold <= ticks[ticks.length - 1] + 1e-9) {
      if (!ticks.some(t => Math.abs(t - dza.threshold) < 1e-6)) {
        ticks.push(dza.threshold);
        ticks.sort((a, b) => a - b);
      }
    }
    const yLo = ticks[0];
    const yHi = ticks[ticks.length - 1];
    const yTickLbl = tv => (useLog
      ? fmtLogTick(tv, cfg)
      : fmtVal(tv, { prefix: cfg.prefix, suffix: cfg.suffix, decimals: cfg.axisDecimals != null ? cfg.axisDecimals : (Math.abs(yHi - yLo) < 2 ? 2 : 1) }));
    let maxTickW = 0;
    for (const tv of ticks) {
      const lbl = yTickLbl(tv);
      const wEst = Math.max(estimateTextWidth(lbl, 11.5), lbl.length * 11.5 * 0.66);
      if (wEst > maxTickW) maxTickW = wEst;
    }
    m.left = Math.min(Math.floor(w * 0.32), Math.max(m.left, Math.ceil(maxTickW + 14)));

    // Opt-in direct right-hand end labels (skipped on narrow/mobile viewports < 460px)
    const showEndLabels = Boolean(cfg.endLabels) && w >= 460;
    const endFont = w < 560 ? 10 : 10.6;
    const endLabelSigned = cfg.endLabelsSigned != null
      ? Boolean(cfg.endLabelsSigned)
      : (Boolean(cfg.zeroLine) || (!useLog && yLo < 0 && yHi > 0));
    const endLabelCandidates = [];
    if (showEndLabels) {
      const maxEndSeries = (cfg.endLabels && typeof cfg.endLabels === 'object' && Number.isFinite(Number(cfg.endLabels.maxSeries)))
        ? clamp(Math.round(Number(cfg.endLabels.maxSeries)), 1, 8)
        : 6;
      let maxEndW = 0;
      for (let idx = 0; idx < seriesList.length && endLabelCandidates.length < maxEndSeries; idx++) {
        const s = seriesList[idx];
        const validPts = s.points
          .filter(p => p && p.date && p.value != null && Number.isFinite(Number(p.value))
            && Number.isFinite(parseDateMs(p.date)) && (!useLog || Number(p.value) > 0))
          .slice()
          .sort((a, b) => parseDateMs(a.date) - parseDateMs(b.date));
        if (!validPts.length) continue;
        const last = validPts[validPts.length - 1];
        const lastVal = Number(last.value);
        const shortName = shortenSeriesName(s);
        const valText = s.endValue != null
          ? String(s.endValue)
          : (typeof cfg.endLabelFormatter === 'function'
            ? String(cfg.endLabelFormatter(lastVal, s))
            : fmtEndVal(lastVal, cfg, endLabelSigned));
        const combinedW = estimateTextWidth(shortName ? `${shortName} ${valText}` : valText, endFont) * 1.07;
        if (combinedW > maxEndW) maxEndW = combinedW;
        endLabelCandidates.push({
          idx,
          series: s,
          color: s.color || PALETTE[idx % PALETTE.length],
          lastDate: last.date,
          lastVal,
          shortName,
          valText,
        });
      }
      if (endLabelCandidates.length) {
        const minRight = 112;
        const maxRightCap = (cfg.endLabels && typeof cfg.endLabels === 'object' && Number.isFinite(Number(cfg.endLabels.maxRight)))
          ? Number(cfg.endLabels.maxRight)
          : 176;
        const maxRight = Math.max(
          minRight,
          Math.min(maxRightCap, Math.floor(w * 0.28), Math.floor(w - m.left - Math.max(200, w * 0.50)))
        );
        m.right = clamp(Math.max(m.right, Math.ceil(maxEndW + 20)), minRight, maxRight);
      }
    }
    const endLabelsActive = showEndLabels && endLabelCandidates.length > 0;
    const pw = Math.max(40, w - m.left - m.right);

    const sortedDates = Array.from(allDates).sort((a, b) => parseDateMs(a) - parseDateMs(b));
    const minMs = parseDateMs(sortedDates[0]);
    const maxMs = parseDateMs(sortedDates[sortedDates.length - 1]);
    const spanMs = Math.max(1, maxMs - minMs);
    const xOf = d => {
      if (sortedDates.length === 1) return m.left + pw / 2;
      return m.left + ((parseDateMs(d) - minMs) / spanMs) * pw;
    };

    const logLo = useLog ? Math.log10(yLo) : 0;
    const logHi = useLog ? Math.log10(yHi) : 1;
    const yOf = useLog
      ? v => m.top + ph - ((Math.log10(Math.max(v, yLo)) - logLo) / Math.max(1e-9, logHi - logLo)) * ph
      : v => m.top + ph - ((v - yLo) / Math.max(1e-9, yHi - yLo)) * ph;

    const svg = elSvg('svg', { viewBox: `0 0 ${w} ${h}`, width: w, height: h });

    // Optional dangerZoneBelow shaded rect (drawn behind gridlines & series)
    let dzTopY = null;
    let dzHeight = 0;
    if (dz && dz.value >= yLo - 1e-9) {
      const clampedVal = Math.min(dz.value, yHi);
      dzTopY = yOf(clampedVal);
      dzHeight = Math.max(0, (m.top + ph) - dzTopY);
      if (dzHeight >= 1) {
        svg.appendChild(elSvg('rect', {
          x: m.left,
          y: dzTopY.toFixed(1),
          width: pw,
          height: dzHeight.toFixed(1),
          fill: dz.fill,
        }));
      }
    }

    // Optional dangerZoneAbove shaded rect (drawn behind gridlines & series)
    let dzaBotY = null;
    let dzaLineY = null;
    let dzaHeight = 0;
    if (dza && dza.threshold >= yLo - 1e-9 && dza.threshold <= yHi + 1e-9) {
      dzaLineY = yOf(dza.threshold);
    }
    if (dza && dza.threshold < yHi - 1e-9) {
      const clampedVal = Math.max(dza.threshold, yLo);
      dzaBotY = yOf(clampedVal);
      dzaHeight = Math.max(0, dzaBotY - m.top);
      if (dzaHeight >= 1) {
        svg.appendChild(elSvg('rect', {
          x: m.left,
          y: m.top.toFixed(1),
          width: pw,
          height: dzaHeight.toFixed(1),
          fill: dza.fill,
        }));
      }
    }

    // Optional shaded vertical date ranges (e.g. C3 Top-9 truncation band) drawn behind gridlines & series
    const shadedRangeLabels = [];
    if (cfg.shadedRanges && cfg.shadedRanges.length && sortedDates.length > 1) {
      for (const sr of cfg.shadedRanges) {
        if (!sr || !sr.from || !sr.to) continue;
        const fMs = parseDateMs(sr.from);
        const tMs = parseDateMs(sr.to);
        if (!Number.isFinite(fMs) || !Number.isFinite(tMs) || tMs < minMs || fMs > maxMs) continue;
        const cFrom = Math.max(minMs, fMs);
        const cTo = Math.min(maxMs, tMs);
        if (cTo <= cFrom) continue;
        const rx1 = m.left + ((cFrom - minMs) / spanMs) * pw;
        const rx2 = m.left + ((cTo - minMs) / spanMs) * pw;
        const rw = Math.max(2, rx2 - rx1);
        svg.appendChild(elSvg('rect', {
          x: rx1.toFixed(1),
          y: m.top.toFixed(1),
          width: rw.toFixed(1),
          height: ph.toFixed(1),
          fill: sr.color || 'rgba(184, 93, 25, 0.085)',
        }));
        const bCol = sr.borderColor || 'rgba(184, 93, 25, 0.36)';
        svg.appendChild(elSvg('line', {
          x1: rx1.toFixed(1), x2: rx1.toFixed(1), y1: m.top, y2: m.top + ph,
          stroke: bCol, 'stroke-width': 1, 'stroke-dasharray': '3 3',
        }));
        svg.appendChild(elSvg('line', {
          x1: rx2.toFixed(1), x2: rx2.toFixed(1), y1: m.top, y2: m.top + ph,
          stroke: bCol, 'stroke-width': 1, 'stroke-dasharray': '3 3',
        }));
        if (sr.label && rw >= 26) {
          shadedRangeLabels.push({
            rx1, rx2, rw,
            label: sr.label,
            textColor: sr.textColor || '#9a4d12',
            position: sr.labelPosition || (dz && dzHeight >= 10 ? 'top' : 'bottom'),
          });
        }
      }
    }

    // Gridlines + Y labels
    for (const tv of ticks) {
      const y = yOf(tv);
      const isDz = Boolean(dz && !useLog && Math.abs(tv - dz.value) < 1e-6);
      const isDza = Boolean(dza && !useLog && Math.abs(tv - dza.threshold) < 1e-6);
      const isZero = !useLog && cfg.zeroLine && Math.abs(tv) < 1e-9;
      const isBase = Math.abs(tv - yLo) < 1e-9;
      const highlightDz = isDz && dzHeight >= 1;
      const highlightDza = isDza && dzaHeight >= 1;

      let strokeCol = isBase ? '#cfc6b6' : '#e6dfd1';
      let strokeW = isBase ? 1.05 : 0.9;
      let strokeDash = null;
      let strokeOp = isBase ? 0.95 : 0.92;
      if (highlightDza) {
        strokeCol = dza.color;
        strokeW = 1.3;
        strokeDash = '5 3';
        strokeOp = 0.72;
      } else if (highlightDz) {
        strokeCol = 'rgba(158, 42, 43, 0.62)';
        strokeW = 1.25;
        strokeDash = '4 3';
        strokeOp = 1;
      } else if (isZero) {
        strokeCol = '#948c7e';
        strokeW = 1.2;
        strokeDash = '4 3';
        strokeOp = 1;
      }

      svg.appendChild(elSvg('line', {
        x1: m.left, x2: w - m.right, y1: y, y2: y,
        stroke: strokeCol,
        'stroke-width': strokeW,
        'stroke-dasharray': strokeDash,
        opacity: strokeOp,
      }));
      if (dz && !isDz && dzTopY != null && dzHeight >= 1 && Math.abs(y - dzTopY) < 13) continue;
      if (dza && !isDza && dzaLineY != null && dzaHeight >= 1 && Math.abs(y - dzaLineY) < 13) continue;
      const lbl = yTickLbl(tv);
      svg.appendChild(elSvg('text', {
        x: m.left - 7, y: y + 3.5, 'text-anchor': 'end',
        fill: highlightDza ? dza.color : (highlightDz ? dz.labelColor : '#575146'),
        'font-weight': (highlightDza || highlightDz) ? 700 : null,
        'font-size': 11.5, 'font-family': 'var(--font-mono)',
      }, lbl));
    }

    // Crisp dashed threshold line for dangerZoneAbove on log scales (where threshold is not in log ticks)
    if (dza && useLog && dzaHeight >= 1 && dzaBotY != null && dza.threshold > yLo) {
      svg.appendChild(elSvg('line', {
        x1: m.left, x2: w - m.right, y1: dzaBotY.toFixed(1), y2: dzaBotY.toFixed(1),
        stroke: dza.color, 'stroke-width': 1.3, 'stroke-dasharray': '5 3', opacity: 0.72,
      }));
    }

    // X ticks (time-proportional for multi-year/uneven series so historical ranges like 2023–25 always show intermediate ticks)
    const maxXTicks = Math.max(2, Math.min(6, Math.floor(pw / 88)));
    const xCount = Math.min(sortedDates.length, maxXTicks);
    const useTimeTicks = sortedDates.length > 2 && spanMs > 380 * 86400000;
    let lastX = -Infinity;
    for (let i = 0; i < xCount; i++) {
      let x;
      let tickTxt;
      if (useTimeTicks) {
        if (i === 0) {
          const d0 = sortedDates[0];
          x = xOf(d0);
          tickTxt = d0.length === 10 ? d0.slice(2) : d0;
        } else if (i === xCount - 1) {
          const dN = sortedDates[sortedDates.length - 1];
          x = xOf(dN);
          tickTxt = dN.length === 10 ? dN.slice(2) : dN;
        } else {
          const targetMs = minMs + (i / (xCount - 1)) * spanMs;
          let nearest = sortedDates[0];
          let bestDist = Infinity;
          for (const cand of sortedDates) {
            const dist = Math.abs(parseDateMs(cand) - targetMs);
            if (dist < bestDist) { bestDist = dist; nearest = cand; }
          }
          if (bestDist <= spanMs * 0.045) {
            x = xOf(nearest);
            tickTxt = nearest.length === 10 ? nearest.slice(2) : nearest;
          } else {
            x = m.left + ((targetMs - minMs) / spanMs) * pw;
            const dt = new Date(targetMs);
            tickTxt = `${String(dt.getUTCFullYear()).slice(2)}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}`;
          }
        }
      } else {
        const idx = xCount === 1 ? 0 : Math.round((i / (xCount - 1)) * (sortedDates.length - 1));
        const d = sortedDates[idx];
        x = xOf(d);
        tickTxt = d.length === 10 ? d.slice(2) : d;
      }
      if (i > 0 && i < xCount - 1 && x - lastX < 64) continue;
      if (i === xCount - 1 && xCount > 1 && x - lastX < 54) continue;
      lastX = x;
      svg.appendChild(elSvg('text', {
        x, y: h - 6, 'text-anchor': i === 0 ? 'start' : (i === xCount - 1 ? 'end' : 'middle'),
        fill: '#575146', 'font-size': 11, 'font-family': 'var(--font-mono)',
      }, tickTxt));
    }

    // Reserve top-left span of dangerZoneAbove label so event labels never collide with it
    const dzaFont = w < 440 ? 9.5 : 10.5;
    let dzaLabelRightX = -Infinity;
    if (dza && dza.label && dzaHeight >= 10) {
      const maxDzaLblW = Math.max(80, pw - 16);
      const dzaEstW = Math.min(maxDzaLblW, estimateTextWidth(dza.label, dzaFont));
      dzaLabelRightX = m.left + 8 + dzaEstW + 10;
    }

    // Optional industry event vertical lines + 2-tier staggered collision-free top labels (<75px auto-stagger)
    if (cfg.events && cfg.events.length && sortedDates.length > 1) {
      const sortedEvs = cfg.events
        .map(ev => ({ ev, ms: parseDateMs(ev.date) }))
        .filter(x => Number.isFinite(x.ms) && x.ms >= minMs && x.ms <= maxMs)
        .sort((a, b) => a.ms - b.ms);
      const tierEndX = [Math.max(m.left + 4, dzaLabelRightX), m.left + 4];
      const tierY = [m.top + 10, m.top + 22];
      let lastEvX = -Infinity;
      let lastTier = 0;
      const evMaxRightX = m.left + pw - 2;
      for (const { ev, ms } of sortedEvs) {
        const x = m.left + ((ms - minMs) / spanMs) * pw;
        svg.appendChild(elSvg('line', {
          x1: x, x2: x, y1: m.top, y2: m.top + ph,
          stroke: 'rgba(184,93,25,0.40)', 'stroke-width': 1, 'stroke-dasharray': '3 3',
        }));
        const rawLbl = String(ev.shortLabel || ev.label || '').trim();
        if (!rawLbl) continue;
        const shortLbl = rawLbl.length > 18 ? rawLbl.slice(0, 18) : rawLbl;
        const lblW = estimateTextWidth(shortLbl, 9.5) * 1.06;
        const isTightNeighbor = (x - lastEvX) < 75;
        const tryOrder = isTightNeighbor ? [1 - lastTier, lastTier] : [0, 1];
        let chosen = null;
        for (const tier of tryOrder) {
          const minLeftX = Math.max(m.left + 4, tier === 0 ? dzaLabelRightX : -Infinity, tierEndX[tier] + 8);
          if (x + 3 >= minLeftX && x + 3 + lblW <= evMaxRightX) {
            chosen = { tier, placedX: x + 3, anchor: 'start', endX: x + 3 + lblW };
            break;
          }
          if (x - 3 - lblW >= minLeftX && x - 3 <= evMaxRightX) {
            chosen = { tier, placedX: x - 3, anchor: 'end', endX: x - 3 };
            break;
          }
        }
        if (chosen) {
          svg.appendChild(elSvg('text', {
            x: chosen.placedX.toFixed(1), y: tierY[chosen.tier], 'text-anchor': chosen.anchor, fill: '#9a4d12',
            'font-size': 9.5, 'font-weight': 600, 'font-family': 'var(--font-sans)',
            'paint-order': 'stroke',
            stroke: 'rgba(251, 249, 244, 0.90)',
            'stroke-width': 2.4,
            'stroke-linejoin': 'round',
            opacity: 0.9,
          }, shortLbl));
          tierEndX[chosen.tier] = chosen.endX;
          lastEvX = x;
          lastTier = chosen.tier;
        }
      }
    }

    const hardBreakDays = (cfg.breakGapDays != null && cfg.breakGapDays > 0) ? Number(cfg.breakGapDays) : null;

    // Optional shaded band (split across breakGapDays if set)
    if (cfg.band && cfg.band.length >= 2) {
      const validBand = cfg.band
        .filter(b => b.low != null && b.high != null && Number.isFinite(b.low) && Number.isFinite(b.high))
        .slice()
        .sort((a, b) => parseDateMs(a.date) - parseDateMs(b.date));
      const bandChunks = [];
      let cur = [];
      for (let i = 0; i < validBand.length; i++) {
        if (cur.length && hardBreakDays != null) {
          const gd = (parseDateMs(validBand[i].date) - parseDateMs(cur[cur.length - 1].date)) / 86400000;
          if (gd > hardBreakDays) {
            bandChunks.push(cur);
            cur = [];
          }
        }
        cur.push(validBand[i]);
      }
      if (cur.length) bandChunks.push(cur);

      for (const chunk of bandChunks) {
        if (chunk.length < 2) continue;
        const upper = chunk.map(b => `${xOf(b.date).toFixed(1)},${yOf(b.high).toFixed(1)}`).join(' ');
        const lower = chunk.slice().reverse().map(b => `${xOf(b.date).toFixed(1)},${yOf(b.low).toFixed(1)}`).join(' ');
        svg.appendChild(elSvg('polygon', {
          points: `${upper} ${lower}`,
          fill: cfg.bandColor || 'rgba(22, 66, 91, 0.10)',
        }));
      }
    }

    // Optional horizontal reference lines (dashed rules behind series; labels painted above series below)
    drawRefLines(svg, cfg.refLines, m, w, yOf, yLo, yHi, { endLabelsActive, mode: 'lines' });

    // Series lines & gap breaks/bridges
    const pointOnly = Boolean(cfg.pointOnly) || sortedDates.length < 2;
    seriesList.forEach((s, idx) => {
      const color = s.color || PALETTE[idx % PALETTE.length];
      const valid = s.points
        .filter(p => p.value != null && Number.isFinite(p.value) && (!useLog || p.value > 0))
        .slice()
        .sort((a, b) => parseDateMs(a.date) - parseDateMs(b.date));
      if (!valid.length) return;

      let bridgeThresholdDays = Infinity;
      if (hardBreakDays == null && cfg.bridgeGaps && valid.length >= 3) {
        const diffs = [];
        for (let i = 1; i < valid.length; i++) {
          const dd = (parseDateMs(valid[i].date) - parseDateMs(valid[i - 1].date)) / 86400000;
          if (dd > 0) diffs.push(dd);
        }
        diffs.sort((a, b) => a - b);
        const medDiff = diffs[Math.floor(diffs.length / 2)] || 1;
        bridgeThresholdDays = Math.max(medDiff * 3.5, 4);
      }

      if (!pointOnly && valid.length >= 2) {
        if (hardBreakDays != null) {
          // Single path using M to lift pen cleanly across gaps > breakGapDays
          const cmds = [];
          for (let i = 0; i < valid.length; i++) {
            const p = valid[i];
            let cmd = 'L';
            if (i === 0) {
              cmd = 'M';
            } else {
              const gapDays = (parseDateMs(p.date) - parseDateMs(valid[i - 1].date)) / 86400000;
              if (gapDays > hardBreakDays) cmd = 'M';
            }
            cmds.push(`${cmd}${xOf(p.date).toFixed(1)},${yOf(p.value).toFixed(1)}`);
          }
          svg.appendChild(elSvg('path', {
            d: cmds.join(' '), fill: 'none', stroke: color,
            'stroke-width': s.width || 2,
            'stroke-dasharray': s.dashed ? '5 4' : null,
            'stroke-linejoin': 'round', 'stroke-linecap': 'round',
          }));
        } else {
          let seg = [valid[0]];
          const flushSeg = pts => {
            if (pts.length < 2) return;
            const dStr = pts.map((p, k) => `${k === 0 ? 'M' : 'L'}${xOf(p.date).toFixed(1)},${yOf(p.value).toFixed(1)}`).join(' ');
            svg.appendChild(elSvg('path', {
              d: dStr, fill: 'none', stroke: color,
              'stroke-width': s.width || 2,
              'stroke-dasharray': s.dashed ? '5 4' : null,
              'stroke-linejoin': 'round', 'stroke-linecap': 'round',
            }));
          };
          for (let i = 1; i < valid.length; i++) {
            const gapDays = (parseDateMs(valid[i].date) - parseDateMs(valid[i - 1].date)) / 86400000;
            if (gapDays > bridgeThresholdDays) {
              flushSeg(seg);
              svg.appendChild(elSvg('line', {
                x1: xOf(valid[i - 1].date), y1: yOf(valid[i - 1].value),
                x2: xOf(valid[i].date), y2: yOf(valid[i].value),
                stroke: color, 'stroke-width': 1.3, 'stroke-dasharray': '3 4', opacity: 0.65,
              }));
              seg = [valid[i]];
            } else {
              seg.push(valid[i]);
            }
          }
          flushSeg(seg);
        }
      }

      if (pointOnly || valid.length <= 24) {
        for (const p of valid) {
          svg.appendChild(elSvg('circle', {
            cx: xOf(p.date), cy: yOf(p.value), r: pointOnly ? 4 : 2.6,
            fill: color, stroke: '#fbf9f4', 'stroke-width': 1,
          }));
        }
      } else {
        const last = valid[valid.length - 1];
        svg.appendChild(elSvg('circle', {
          cx: xOf(last.date), cy: yOf(last.value), r: 3.4,
          fill: color, stroke: '#fbf9f4', 'stroke-width': 1.2,
        }));
      }
    });

    // Horizontal reference line labels painted above series curves with subtle warm-cream halo
    drawRefLines(svg, cfg.refLines, m, w, yOf, yLo, yHi, { endLabelsActive, mode: 'labels' });

    // Optional provider composition annotations
    if (cfg.annotations && cfg.annotations.length) {
      for (const ann of cfg.annotations.slice(-4)) {
        const ms = parseDateMs(ann.date);
        if (ms < minMs || ms > maxMs) continue;
        const x = m.left + ((ms - minMs) / spanMs) * pw;
        svg.appendChild(elSvg('line', {
          x1: x, x2: x, y1: m.top, y2: m.top + ph,
          stroke: 'rgba(92,77,125,0.38)', 'stroke-width': 1, 'stroke-dasharray': '2 2',
        }));
        svg.appendChild(elSvg('text', {
          x: x + 3, y: m.top + 11, fill: '#5c4d7d',
          'font-size': 9.5, 'font-family': 'var(--font-mono)',
        }, ann.label));
      }
    }

    // Optional dangerZoneBelow crisp inside label (anchored near bottom-left, clear of y=0 crossings)
    const reservedBoxes = [];
    if (dz && dz.label && dzHeight >= 10) {
      const dzFont = w < 440 ? 9.5 : 10.5;
      const maxLblW = Math.max(80, pw - 16);
      const dzText = truncateToWidth(dz.label, maxLblW, dzFont);
      const lblY = dzHeight >= 22
        ? (m.top + ph - 7)
        : Math.min(m.top + ph - 3, dzTopY + dzHeight * 0.78);
      svg.appendChild(elSvg('text', {
        x: m.left + 8,
        y: lblY.toFixed(1),
        'text-anchor': 'start',
        fill: dz.labelColor,
        'font-size': dzFont,
        'font-weight': 700,
        'font-family': 'var(--font-sans)',
        'paint-order': 'stroke',
        stroke: 'rgba(251, 249, 244, 0.90)',
        'stroke-width': 3.5,
        'stroke-linejoin': 'round',
      }, dzText));
      reservedBoxes.push({
        x: m.left + 6,
        y: lblY - dzFont - 2,
        width: estimateTextWidth(dzText, dzFont) + 6,
        height: dzFont + 6,
      });
    }

    // Optional dangerZoneAbove crisp inside label (anchored near top-left of upper danger band)
    if (dza && dza.label && dzaHeight >= 10) {
      const maxLblW = Math.max(80, pw - 16);
      const dzaText = truncateToWidth(dza.label, maxLblW, dzaFont);
      const lblY = dzaHeight >= 22
        ? (m.top + 13)
        : Math.min(dzaBotY - 3, m.top + Math.max(10.5, dzaHeight * 0.72));
      svg.appendChild(elSvg('text', {
        x: m.left + 8,
        y: lblY.toFixed(1),
        'text-anchor': 'start',
        fill: dza.color,
        'font-size': dzaFont,
        'font-weight': 700,
        'font-family': 'var(--font-sans)',
        'paint-order': 'stroke',
        stroke: 'rgba(251, 249, 244, 0.92)',
        'stroke-width': 3.5,
        'stroke-linejoin': 'round',
      }, dzaText));
      reservedBoxes.push({
        x: m.left + 6,
        y: lblY - dzaFont - 2,
        width: estimateTextWidth(dzaText, dzaFont) + 6,
        height: dzaFont + 6,
      });
    }

    // Subtle shadedRanges labels painted above series with warm-cream halo
    if (shadedRangeLabels.length) {
      const srFont = w < 440 ? 9 : 9.6;
      for (const srl of shadedRangeLabels) {
        const srTxt = truncateToWidth(srl.label, Math.max(24, srl.rw - 8), srFont);
        const srY = srl.position === 'top' ? (m.top + 13) : (m.top + ph - 7);
        svg.appendChild(elSvg('text', {
          x: ((srl.rx1 + srl.rx2) / 2).toFixed(1),
          y: srY.toFixed(1),
          'text-anchor': 'middle',
          fill: srl.textColor,
          'font-size': srFont,
          'font-weight': 600,
          'font-family': 'var(--font-sans)',
          'paint-order': 'stroke',
          stroke: 'rgba(251, 249, 244, 0.92)',
          'stroke-width': 3,
          'stroke-linejoin': 'round',
        }, srTxt));
        reservedBoxes.push({
          x: srl.rx1 + 2,
          y: srY - srFont - 2,
          width: Math.max(24, srl.rw - 4),
          height: srFont + 5,
        });
      }
    }

    // Optional direct editorial callouts (point highlights + span arcs)
    if (cfg.callouts && cfg.callouts.length) {
      const uid = Math.random().toString(36).slice(2, 8);
      drawLineCallouts(svg, cfg.callouts, {
        w, h, m, pw, ph, minMs, maxMs, xOf, yOf, useLog,
        defsHolder: { el: null, markers: {} },
        uid,
        endLabelsActive,
        reservedBoxes,
      });
    }

    // Optional direct right-hand end labels (collision-free FT / Economist direct labeling)
    if (endLabelsActive) {
      const endItems = endLabelCandidates
        .map(c => ({
          idx: c.idx,
          color: c.color,
          shortName: c.shortName,
          valText: c.valText,
          lastX: clamp(xOf(c.lastDate), m.left, m.left + pw),
          rawY: clamp(yOf(c.lastVal), m.top, m.top + ph),
        }))
        .filter(c => Number.isFinite(c.lastX) && Number.isFinite(c.rawY));
      drawEndLabels(svg, endItems, { w, m, pw, ph, endFont });
    }

    // Hover crosshair & overlay
    const hoverLine = elSvg('line', {
      x1: 0, x2: 0, y1: m.top, y2: m.top + ph,
      stroke: '#999183', 'stroke-width': 1, 'stroke-dasharray': '3 3', visibility: 'hidden',
    });
    svg.appendChild(hoverLine);

    const byDateMap = new Map();
    for (const s of seriesList) {
      for (const p of s.points) {
        if (p.value == null) continue;
        if (!byDateMap.has(p.date)) byDateMap.set(p.date, []);
        byDateMap.get(p.date).push({ name: s.name, value: p.value, color: s.color, extra: p.extra });
      }
    }
    const overlay = elSvg('rect', {
      x: m.left, y: m.top, width: pw, height: ph, fill: 'transparent', style: 'cursor:crosshair',
    });
    overlay.addEventListener('mousemove', evt => {
      const rect = svg.getBoundingClientRect();
      const relX = evt.clientX - rect.left;
      const ratio = Math.max(0, Math.min(1, (relX - m.left) / Math.max(1, pw)));
      const targetMs = minMs + ratio * spanMs;
      let bestDate = sortedDates[0];
      let bestDist = Infinity;
      for (const d of sortedDates) {
        const dist = Math.abs(parseDateMs(d) - targetMs);
        if (dist < bestDist) { bestDist = dist; bestDate = d; }
      }
      const x = xOf(bestDate);
      hoverLine.setAttribute('x1', x);
      hoverLine.setAttribute('x2', x);
      hoverLine.setAttribute('visibility', 'visible');
      const items = byDateMap.get(bestDate) || [];
      let html = `<div class="tt-date">${esc(bestDate)}</div>`;
      for (const it of items) {
        html += `<div class="tt-row"><span>${esc(it.name)}</span><span class="tt-val">${esc(fmtVal(it.value, cfg))}${it.extra ? ' ' + esc(it.extra) : ''}</span></div>`;
      }
      if (cfg.events && cfg.events.length) {
        const nearby = cfg.events.filter(e => Math.abs(parseDateMs(e.date) - parseDateMs(bestDate)) <= 4 * 86400000);
        for (const ev of nearby.slice(0, 2)) {
          html += `<div style="margin-top:4px;color:#fbbf24;font-size:11px">★ ${esc(ev.title || ev.label)}</div>`;
        }
      }
      showTooltip(evt, html);
    });
    overlay.addEventListener('mouseleave', () => {
      hoverLine.setAttribute('visibility', 'hidden');
      hideTooltip();
    });
    svg.appendChild(overlay);
    container.appendChild(svg);
  }

  /**
   * Stacked vertical bar chart (Epoch AI shipments, Hyperscaler CAPEX stack, OpenRouter 52W)
   */
  function renderStackedBarChart(container, cfg) {
    if (!container) return;
    container.innerHTML = '';
    const groups = cfg.groups || [];
    const series = cfg.series || [];
    if (!groups.length || !series.length) {
      renderEmpty(container, cfg.emptyText || '暂无堆叠柱状图数据');
      return;
    }

    const metaEl = renderChartMeta(container, cfg, groups);
    const legendEl = renderLegend(container, series.map((s, i) => ({
      label: s.name, color: s.color || PALETTE[i % PALETTE.length], box: true,
    })));
    const headerH = (metaEl ? metaEl.offsetHeight + 4 : 0) + (legendEl ? legendEl.offsetHeight + 6 : 0);
    const { w, h, m } = chartBox(container, headerH);
    if (cfg.topCallout && cfg.topCallout.text) m.top = 28;
    const ph = h - m.top - m.bottom;

    const totals = groups.map((g, gi) => series.reduce((acc, s) => acc + Math.max(0, Number(s.values[gi]) || 0), 0));
    const maxY = cfg.yMax != null ? cfg.yMax : Math.max(...totals, 1);
    const ticks = niceTicks(0, maxY, 5);
    const yHi = ticks[ticks.length - 1];
    const yTickLbl = tv => fmtVal(tv, { prefix: cfg.prefix, suffix: cfg.suffix, decimals: cfg.axisDecimals != null ? cfg.axisDecimals : 1 });
    let maxTickW = 0;
    for (const tv of ticks) {
      const lbl = yTickLbl(tv);
      const wEst = Math.max(estimateTextWidth(lbl, 11.5), lbl.length * 11.5 * 0.66);
      if (wEst > maxTickW) maxTickW = wEst;
    }
    m.left = Math.min(Math.floor(w * 0.32), Math.max(m.left, Math.ceil(maxTickW + 14)));
    const pw = w - m.left - m.right;
    const yOf = v => m.top + ph - (v / Math.max(1e-9, yHi)) * ph;

    const svg = elSvg('svg', { viewBox: `0 0 ${w} ${h}`, width: w, height: h });

    // Hatch pattern for partial/incomplete bars (e.g. 26Q3 非NV待补)
    const uid = Math.random().toString(36).slice(2, 8);
    const patId = `hatch-${uid}`;
    const defs = elSvg('defs');
    const pat = elSvg('pattern', { id: patId, width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' });
    pat.appendChild(elSvg('line', { x1: 0, y1: 0, x2: 0, y2: 6, stroke: 'rgba(28,26,23,0.28)', 'stroke-width': 2 }));
    defs.appendChild(pat);
    svg.appendChild(defs);

    for (const tv of ticks) {
      const y = yOf(tv);
      svg.appendChild(elSvg('line', { x1: m.left, x2: w - m.right, y1: y, y2: y, stroke: '#e2dacb' }));
      svg.appendChild(elSvg('text', {
        x: m.left - 7, y: y + 3.5, 'text-anchor': 'end',
        fill: '#575146', 'font-size': 11.5, 'font-family': 'var(--font-mono)',
      }, yTickLbl(tv)));
    }

    drawRefLines(svg, cfg.refLines, m, w, yOf, 0, yHi);

    const stepW = pw / groups.length;
    const barW = Math.max(2, Math.min(28, stepW * 0.72));
    const incompleteSet = new Set(cfg.incompleteGroups || []);
    const incompleteLabels = cfg.incompleteLabels || {};
    const labelEvery = Math.max(1, Math.ceil(groups.length / (w < 420 ? 5 : 9)));

    groups.forEach((g, gi) => {
      const cx = m.left + gi * stepW + stepW / 2;
      const x = cx - barW / 2;
      const isInc = incompleteSet.has(g);
      let cum = 0;

      series.forEach((s, si) => {
        const val = Math.max(0, Number(s.values[gi]) || 0);
        if (val <= 0) return;
        const yTop = yOf(cum + val);
        const yBot = yOf(cum);
        cum += val;
        const rect = elSvg('rect', {
          x, y: yTop, width: barW, height: Math.max(0.5, yBot - yTop),
          fill: s.color || PALETTE[si % PALETTE.length],
          'fill-opacity': isInc ? 0.55 : 0.88,
          stroke: isInc ? '#575249' : null,
          'stroke-dasharray': isInc ? '3 2' : null,
          rx: 1,
        });
        svg.appendChild(rect);
        if (isInc) {
          svg.appendChild(elSvg('rect', {
            x, y: yTop, width: barW, height: Math.max(0.5, yBot - yTop),
            fill: `url(#${patId})`, rx: 1,
          }));
        }
      });

      if (isInc && incompleteLabels[g]) {
        const topY = Math.max(m.top + 8, yOf(totals[gi]) - 4);
        svg.appendChild(elSvg('text', {
          x: cx, y: topY, 'text-anchor': 'middle',
          fill: '#9a4d12', 'font-size': 9, 'font-weight': 700, 'font-family': 'var(--font-mono)',
        }, incompleteLabels[g]));
      }

      const hit = elSvg('rect', {
        x: m.left + gi * stepW, y: m.top, width: stepW, height: ph, fill: 'transparent', style: 'cursor:pointer',
      });
      hit.addEventListener('mousemove', evt => {
        const incTag = isInc ? ` (${incompleteLabels[g] || '不完整季度'})` : '';
        let html = `<div class="tt-date">${esc(g)}${esc(incTag)}</div>`;
        series.forEach((s) => {
          const v = s.values[gi];
          if (v != null && v > 0) {
            html += `<div class="tt-row"><span>${esc(s.name)}</span><span class="tt-val">${esc(fmtVal(v, cfg))}</span></div>`;
          }
        });
        html += `<div class="tt-row" style="border-top:1px solid #444;margin-top:4px;padding-top:3px"><span>合计</span><span class="tt-val">${esc(fmtVal(totals[gi], cfg))}</span></div>`;
        if (cfg.groupNotes && cfg.groupNotes[gi]) {
          html += `<div style="margin-top:3px;color:#b4b4aa;font-size:11px">${esc(cfg.groupNotes[gi])}</div>`;
        }
        showTooltip(evt, html);
      });
      hit.addEventListener('mouseleave', hideTooltip);
      svg.appendChild(hit);

      const isLast = gi === groups.length - 1;
      const tooCloseToLast = !isLast && (groups.length - 1 - gi) < Math.max(2, Math.floor(labelEvery * 0.65));
      if ((gi % labelEvery === 0 && !tooCloseToLast) || isLast) {
        svg.appendChild(elSvg('text', {
          x: cx, y: h - 6, 'text-anchor': 'middle',
          fill: '#575146', 'font-size': 11, 'font-family': 'var(--font-mono)',
        }, String(g).length === 10 ? String(g).slice(2, 7) : g));
      }
    });

    if (cfg.topCallout && cfg.topCallout.text) {
      drawTopCallout(svg, cfg.topCallout, {
        w, m, stepW, groupCount: groups.length,
        defsHolder: { el: defs, markers: {} },
        uid,
      });
    }

    container.appendChild(svg);
  }

  /**
   * Grouped vertical bar chart (supports negative values, refLines, and topCallout)
   */
  function renderGroupedBarChart(container, cfg) {
    if (!container) return;
    container.innerHTML = '';
    const groups = cfg.groups || [];
    const series = cfg.series || [];
    if (!groups.length || !series.length) {
      renderEmpty(container, cfg.emptyText || '暂无分组柱状图数据');
      return;
    }

    const metaEl = renderChartMeta(container, cfg, groups);
    const legendEl = renderLegend(container, series.map((s, i) => ({
      label: s.name, color: s.color || PALETTE[i % PALETTE.length], box: true,
    })));
    const headerH = (metaEl ? metaEl.offsetHeight + 4 : 0) + (legendEl ? legendEl.offsetHeight + 6 : 0);
    const { w, h, m } = chartBox(container, headerH);
    const showBarLabels = cfg.showBarLabels === true
      || (cfg.showBarLabels !== false && series.length === 1 && groups.length <= 8);
    if (cfg.topCallout && cfg.topCallout.text) m.top = 28;
    else if (showBarLabels && m.top < 18) m.top = 18;
    const ph = h - m.top - m.bottom;

    let minY = 0;
    let maxY = 0;
    for (const s of series) {
      for (const v of s.values) {
        if (v == null || !Number.isFinite(v)) continue;
        if (v < minY) minY = v;
        if (v > maxY) maxY = v;
      }
    }
    if (cfg.refLines) {
      for (const rl of cfg.refLines) {
        if (rl.value != null && rl.includeInDomain !== false) {
          if (rl.value < minY) minY = rl.value;
          if (rl.value > maxY) maxY = rl.value;
        }
      }
    }
    if (cfg.yMax != null) maxY = Math.max(maxY, cfg.yMax);

    // Optional Y-axis floor clamp (explicit cfg.yMinClamp or auto -150% guard for extreme negative % outliers like C2)
    let clampFloor = null;
    if (cfg.yMinClamp === false) {
      clampFloor = null;
    } else if (cfg.yMinClamp != null && Number.isFinite(Number(cfg.yMinClamp))) {
      clampFloor = Number(cfg.yMinClamp);
    } else if (cfg.suffix === '%' && maxY > 0 && minY < -150) {
      clampFloor = -150;
    }
    if (clampFloor != null && minY < clampFloor) {
      minY = clampFloor;
    }

    const ticks = niceTicks(minY, Math.max(maxY, minY + 1), 5);
    const yLo = ticks[0];
    const yHi = ticks[ticks.length - 1];
    const yTickLbl = tv => fmtVal(tv, { prefix: cfg.prefix, suffix: cfg.suffix, decimals: cfg.axisDecimals != null ? cfg.axisDecimals : 0 });
    let maxTickW = 0;
    for (const tv of ticks) {
      const lbl = yTickLbl(tv);
      const wEst = Math.max(estimateTextWidth(lbl, 11.5), lbl.length * 11.5 * 0.66);
      if (wEst > maxTickW) maxTickW = wEst;
    }
    m.left = Math.min(Math.floor(w * 0.32), Math.max(m.left, Math.ceil(maxTickW + 14)));
    const pw = w - m.left - m.right;
    const yOf = v => m.top + ph - ((v - yLo) / Math.max(1e-9, yHi - yLo)) * ph;
    const yZero = yOf(0);

    const svg = elSvg('svg', { viewBox: `0 0 ${w} ${h}`, width: w, height: h });

    for (const tv of ticks) {
      const y = yOf(tv);
      const isZero = Math.abs(tv) < 1e-9;
      svg.appendChild(elSvg('line', {
        x1: m.left, x2: w - m.right, y1: y, y2: y,
        stroke: isZero ? '#999183' : '#e2dacb',
        'stroke-width': isZero ? 1.2 : 1,
      }));
      svg.appendChild(elSvg('text', {
        x: m.left - 7, y: y + 3.5, 'text-anchor': 'end',
        fill: '#575146', 'font-size': 11.5, 'font-family': 'var(--font-mono)',
      }, yTickLbl(tv)));
    }

    drawRefLines(svg, cfg.refLines, m, w, yOf, yLo, yHi);

    const gStep = pw / groups.length;
    const innerW = gStep * 0.78;
    const barW = Math.max(3, innerW / Math.max(1, series.length) - 1.5);
    const labelEvery = Math.max(1, Math.ceil(groups.length / (w < 420 ? 5 : 10)));
    const clampedPills = [];

    const fmtDirectBarLabel = v => {
      if (cfg.suffix === '个月' || cfg.suffix === ' mo') {
        const dec = cfg.decimals != null ? cfg.decimals : 1;
        return `${v.toFixed(dec)}m`;
      }
      return fmtVal(v, cfg);
    };

    groups.forEach((g, gi) => {
      const gx = m.left + gi * gStep + (gStep - innerW) / 2;
      series.forEach((s, si) => {
        const v = s.values[gi];
        if (v == null || !Number.isFinite(v)) return;
        const bx = gx + si * (innerW / series.length);
        const isClampedLow = clampFloor != null && v < yLo;
        const drawV = isClampedLow ? yLo : v;
        const yVal = yOf(drawV);
        const top = Math.min(yVal, yZero);
        const height = Math.max(1, Math.abs(yZero - yVal));
        const fillCol = (s.colors && s.colors[gi]) || s.color || PALETTE[si % PALETTE.length];
        svg.appendChild(elSvg('rect', {
          x: bx, y: top, width: barW, height,
          fill: fillCol,
          rx: 1, opacity: 0.9,
        }));

        if (isClampedLow) {
          svg.appendChild(elSvg('rect', {
            x: bx, y: (m.top + ph - 2.5).toFixed(1), width: barW, height: 2.5,
            fill: '#1c1a17',
          }));
          clampedPills.push({
            cx: bx + barW / 2,
            text: `▼ ${v.toFixed(cfg.decimals != null ? cfg.decimals : 1)}${cfg.suffix || ''}`,
          });
        } else if (showBarLabels) {
          const lbl = fmtDirectBarLabel(v);
          const ly = v >= 0 ? Math.max(m.top + 9, top - 4) : Math.min(m.top + ph - 3, top + height + 11);
          svg.appendChild(elSvg('text', {
            x: (bx + barW / 2).toFixed(1),
            y: ly.toFixed(1),
            'text-anchor': 'middle',
            fill: fillCol,
            'font-size': 10.5,
            'font-weight': 700,
            'font-family': 'var(--font-mono)',
            'paint-order': 'stroke',
            stroke: '#fbf9f4',
            'stroke-width': 3,
            'stroke-linejoin': 'round',
          }, lbl));
        }
      });

      const hit = elSvg('rect', {
        x: m.left + gi * gStep, y: m.top, width: gStep, height: ph, fill: 'transparent', style: 'cursor:pointer',
      });
      hit.addEventListener('mousemove', evt => {
        let html = `<div class="tt-date">${esc(g)}</div>`;
        series.forEach(s => {
          const v = s.values[gi];
          if (v != null && Number.isFinite(v)) {
            html += `<div class="tt-row"><span>${esc(s.name)}</span><span class="tt-val">${esc(fmtVal(v, cfg))}</span></div>`;
          }
        });
        if (cfg.groupNotes && cfg.groupNotes[gi]) {
          html += `<div style="margin-top:3px;color:#b4b4aa;font-size:11px">${esc(cfg.groupNotes[gi])}</div>`;
        }
        showTooltip(evt, html);
      });
      hit.addEventListener('mouseleave', hideTooltip);
      svg.appendChild(hit);

      if (gi % labelEvery === 0 || gi === groups.length - 1) {
        svg.appendChild(elSvg('text', {
          x: m.left + gi * gStep + gStep / 2, y: h - 6, 'text-anchor': 'middle',
          fill: '#575146', 'font-size': 11, 'font-family': 'var(--font-mono)',
        }, g));
      }
    });

    // Render crisp claret callout pills for any Y-floor clamped extreme negative bars (e.g. C2 ▼ -439.5%)
    if (clampedPills.length) {
      const pFont = 9.2;
      const pH = 14;
      let prevRight = -Infinity;
      let prevRow = 0;
      for (const cp of clampedPills) {
        const pW = Math.ceil(estimateTextWidth(cp.text, pFont) + 9);
        const px = clamp(cp.cx - pW / 2, m.left + 2, Math.max(m.left + 2, w - m.right - pW - 2));
        const row = (px < prevRight + 4) ? (1 - prevRow) : 0;
        const py = m.top + ph - pH - 4 - row * (pH + 3);
        svg.appendChild(elSvg('rect', {
          x: px.toFixed(1), y: py.toFixed(1), width: pW, height: pH,
          rx: 2, fill: '#6f1a1b', 'pointer-events': 'none',
        }));
        svg.appendChild(elSvg('text', {
          x: (px + pW / 2).toFixed(1), y: (py + pH - 3.6).toFixed(1),
          'text-anchor': 'middle', fill: '#fbf9f4',
          'font-size': pFont, 'font-weight': 700, 'font-family': 'var(--font-mono)',
          'pointer-events': 'none',
        }, cp.text));
        prevRight = px + pW;
        prevRow = row;
      }
    }

    if (cfg.topCallout && cfg.topCallout.text) {
      const uid = Math.random().toString(36).slice(2, 8);
      drawTopCallout(svg, cfg.topCallout, {
        w, m, stepW: gStep, groupCount: groups.length,
        defsHolder: { el: null, markers: {} },
        uid,
      });
    }

    container.appendChild(svg);
  }

  /**
   * Single-series vertical bar chart (convenience wrapper over renderGroupedBarChart)
   */
  function renderBarChart(container, cfg) {
    renderGroupedBarChart(container, {
      groups: cfg.groups || [],
      series: [{
        name: cfg.label || '数值',
        color: cfg.color || PALETTE[0],
        colors: cfg.colors,
        values: cfg.values || [],
      }],
      prefix: cfg.prefix,
      suffix: cfg.suffix,
      decimals: cfg.decimals,
      axisDecimals: cfg.axisDecimals,
      refLines: cfg.refLines,
      topCallout: cfg.topCallout,
      groupNotes: cfg.groupNotes,
      yMax: cfg.yMax,
      yMinClamp: cfg.yMinClamp,
      showBarLabels: cfg.showBarLabels,
      yTitle: cfg.yTitle,
      ratioFormula: cfg.ratioFormula,
      meta: cfg.meta,
      emptyText: cfg.emptyText,
    });
  }

  /**
   * High-Low Survey Contract Band chart (SemiAnalysis H100 1Y contract survey + optional live overlay).
   */
  function renderRangeBandChart(container, cfg) {
    const rows = (cfg.rows || []).filter(r => r.low != null && r.high != null);
    if (!rows.length) {
      renderEmpty(container, '暂无合约调查区间数据');
      return;
    }
    const series = [{
      name: cfg.label || '1Y 合约中位 (High–Low 带)',
      color: '#16425b',
      width: 2.2,
      points: rows.map(r => ({
        date: r.date,
        value: (r.low + r.high) / 2,
        low: r.low,
        high: r.high,
        extra: `[${r.low.toFixed(2)}–${r.high.toFixed(2)}]`,
      })),
    }];
    if (cfg.extraSeries && cfg.extraSeries.length) {
      for (const s of cfg.extraSeries) series.push(s);
    }
    renderLineChart(container, {
      series,
      band: rows,
      prefix: cfg.prefix || '$',
      suffix: cfg.suffix || '/hr',
      decimals: 2,
      events: cfg.events,
      refLines: cfg.refLines,
      dangerZoneBelow: cfg.dangerZoneBelow,
      dangerZoneAbove: cfg.dangerZoneAbove,
      endLabels: cfg.endLabels,
      callouts: cfg.callouts,
      yTitle: cfg.yTitle,
      ratioFormula: cfg.ratioFormula,
      meta: cfg.meta,
      bridgeGaps: true,
    });
  }

  /**
   * NYT-style "Per-$1 Token Revenue Profit/Loss" diverging horizontal bar chart
   * centered around a vertical $0 spine, with outlier capping badges & responsive mobile layout.
   */
  function renderLedgerBars(container, cfg) {
    if (!container) return;
    container.innerHTML = '';
    const rows = (cfg && cfg.rows || []).filter(r => r && r.label);
    if (!rows.length) {
      renderEmpty(container, (cfg && cfg.emptyText) || '暂无每美元盈亏账本数据');
      return;
    }

    // Prevent fixed-.chart height clipping multi-row ledgers
    if (container.style.height !== 'auto') container.style.height = 'auto';

    const ownedColor = '#1b5e3f';
    const rentalColor = '#b85d19';
    const lossTextColor = '#9e2a2b';
    const legendItems = [
      { label: (cfg && cfg.ownedLabel) || '买卡自建（上条 · 3年折旧）', color: ownedColor, box: true },
      { label: (cfg && cfg.rentalLabel) || '按需租卡（下条 · 云挂牌价）', color: rentalColor, box: true },
    ];
    renderChartMeta(container, {
      yTitle: (cfg && cfg.yTitle) || '横轴：每卖 $1 Token 的净盈亏 ($ · $0 左亏右赚)',
      ratioFormula: (cfg && cfg.ratioFormula) || '口径：(API 含缓存收入 − 推理算力成本) ÷ API 收入',
      meta: (cfg && cfg.meta) || { kind: '推算', freq: '周榜实测吞吐 · 自动追踪 Top-9' },
    }, []);
    renderLegend(container, legendItems);

    const w = Math.max(300, Math.floor(container.clientWidth || 640));
    const narrow = w < 520;
    const domMin = (cfg && cfg.domainMin != null && Number.isFinite(Number(cfg.domainMin))) ? Number(cfg.domainMin) : -120;
    const domMax = (cfg && cfg.domainMax != null && Number.isFinite(Number(cfg.domainMax))) ? Number(cfg.domainMax) : 100;
    const unitMode = (cfg && cfg.unitMode) === 'pct' ? 'pct' : 'dollar';

    const labelW = narrow ? 0 : Math.min(192, Math.max(134, Math.round(w * 0.28)));
    const trackLeft = narrow ? 10 : (labelW + 10);
    const trackRight = w - (narrow ? 14 : 24);
    const trackW = Math.max(120, trackRight - trackLeft);
    const xOf = pct => trackLeft + ((clamp(pct, domMin, domMax) - domMin) / Math.max(1e-9, domMax - domMin)) * trackW;
    const xZero = xOf(0);

    const headerH = 26;
    const rowH = narrow ? 58 : 44;
    const footerH = 22;
    const svgH = headerH + rows.length * rowH + footerH;
    const plotTop = headerH;
    const plotBot = headerH + rows.length * rowH;

    const svg = elSvg('svg', { viewBox: `0 0 ${w} ${svgH}`, width: w, height: svgH });

    // Subtle loss (left) and profit (right) zone washes
    if (xZero > trackLeft) {
      svg.appendChild(elSvg('rect', {
        x: trackLeft, y: plotTop,
        width: (xZero - trackLeft).toFixed(1),
        height: (plotBot - plotTop).toFixed(1),
        fill: 'rgba(158, 42, 43, 0.045)',
      }));
    }
    if (trackRight > xZero) {
      svg.appendChild(elSvg('rect', {
        x: xZero.toFixed(1), y: plotTop,
        width: (trackRight - xZero).toFixed(1),
        height: (plotBot - plotTop).toFixed(1),
        fill: 'rgba(27, 94, 63, 0.045)',
      }));
    }

    // Vertical gridlines & bottom axis labels
    const candidateTicks = [-100, -50, 0, 50, 100].filter(v => v >= domMin - 1e-6 && v <= domMax + 1e-6);
    const minTickGap = narrow ? 56 : 52;
    let lastTickX = -Infinity;
    for (const tv of candidateTicks) {
      const tx = xOf(tv);
      const isZero = tv === 0;
      svg.appendChild(elSvg('line', {
        x1: tx.toFixed(1), x2: tx.toFixed(1),
        y1: plotTop, y2: plotBot,
        stroke: isZero ? '#1c1a17' : '#e2dacb',
        'stroke-width': isZero ? 1.5 : 1,
        'stroke-dasharray': isZero ? null : '3 3',
      }));
      if (isZero || tx - lastTickX >= minTickGap) {
        const tickLbl = unitMode === 'pct'
          ? (tv > 0 ? `+${tv}%` : `${tv}%`)
          : (tv === 0 ? '$0' : `${tv > 0 ? '+$' : '-$'}${(Math.abs(tv) / 100).toFixed(2)}`);
        const tickAnchor = (trackRight - tx < 24) ? 'end' : ((tx - trackLeft < 24) ? 'start' : 'middle');
        svg.appendChild(elSvg('text', {
          x: tx.toFixed(1), y: plotBot + 15,
          'text-anchor': tickAnchor,
          fill: isZero ? '#1c1a17' : '#575146',
          'font-size': isZero ? 11 : 10.2,
          'font-weight': isZero ? 700 : 500,
          'font-family': 'var(--font-mono)',
        }, tickLbl));
        lastTickX = tx;
      }
    }

    // Header flanking directional labels around the $0 spine
    svg.appendChild(elSvg('text', {
      x: xZero.toFixed(1), y: 16, 'text-anchor': 'middle',
      fill: '#1c1a17', 'font-size': 10.5, 'font-weight': 700, 'font-family': 'var(--font-mono)',
    }, '$0'));

    const leftSpace = xZero - 18 - trackLeft;
    if (leftSpace >= 28) {
      const leftHead = leftSpace >= 102 ? '◀ 每卖 $1 倒亏' : (leftSpace >= 50 ? '◀ 倒亏' : '◀ 亏');
      svg.appendChild(elSvg('text', {
        x: (xZero - 16).toFixed(1), y: 16, 'text-anchor': 'end',
        fill: lossTextColor, 'font-size': 10, 'font-weight': 700, 'font-family': 'var(--font-sans)',
      }, leftHead));
    }

    const rightSpace = trackRight - (xZero + 18);
    if (rightSpace >= 28) {
      const rightHead = rightSpace >= 102 ? '每卖 $1 净赚 ▶' : (rightSpace >= 50 ? '净赚 ▶' : '赚 ▶');
      svg.appendChild(elSvg('text', {
        x: (xZero + 16).toFixed(1), y: 16, 'text-anchor': 'start',
        fill: ownedColor, 'font-size': 10, 'font-weight': 700, 'font-family': 'var(--font-sans)',
      }, rightHead));
    }

    // Top & bottom crisp editorial hairlines
    svg.appendChild(elSvg('line', {
      x1: trackLeft, x2: trackRight, y1: plotTop, y2: plotTop,
      stroke: '#b8ae9b', 'stroke-width': 1,
    }));
    svg.appendChild(elSvg('line', {
      x1: trackLeft, x2: trackRight, y1: plotBot, y2: plotBot,
      stroke: '#b8ae9b', 'stroke-width': 1,
    }));

    function fmtShortVal(pct, dollarOverride) {
      if (unitMode === 'pct') return `${pct >= 0 ? '+' : ''}${pct.toFixed(0)}%`;
      const d = (dollarOverride != null && Number.isFinite(Number(dollarOverride)))
        ? Number(dollarOverride)
        : (pct / 100);
      return `${d >= 0 ? '+$' : '-$'}${Math.abs(d).toFixed(2)}`;
    }

    function fmtTipPhrase(kind, pct, dollarOverride) {
      if (pct == null || !Number.isFinite(Number(pct))) return '—';
      const p = Number(pct);
      const d = (dollarOverride != null && Number.isFinite(Number(dollarOverride)))
        ? Number(dollarOverride)
        : (p / 100);
      const verb = d >= 0 ? '赚' : '亏';
      return `每卖 $1 ${verb} $${Math.abs(d).toFixed(2)} (${p >= 0 ? '+' : ''}${p.toFixed(1)}%)`;
    }

    function drawSubBar(barY, barH, rawPct, dollarOverride, isOwned) {
      if (rawPct == null || !Number.isFinite(Number(rawPct))) {
        svg.appendChild(elSvg('text', {
          x: (xZero + 5).toFixed(1), y: (barY + barH - 2.5).toFixed(1),
          'text-anchor': 'start', fill: '#8a8275',
          'font-size': 9.2, 'font-family': 'var(--font-mono)',
        }, '—'));
        return;
      }
      const pct = Number(rawPct);
      const isCappedLow = pct < domMin;
      const isCappedHigh = pct > domMax;
      const xVal = xOf(pct);
      const barColor = isOwned ? ownedColor : rentalColor;
      const valTextColor = pct < 0 ? lossTextColor : barColor;
      const barOpacity = isOwned ? (pct < 0 ? 0.72 : 0.92) : 0.90;

      const xLeft = Math.min(xZero, xVal);
      const bw = Math.max(2, Math.abs(xVal - xZero));
      svg.appendChild(elSvg('rect', {
        x: xLeft.toFixed(1),
        y: barY.toFixed(1),
        width: bw.toFixed(1),
        height: barH,
        fill: barColor,
        'fill-opacity': barOpacity,
        rx: 1,
      }));

      // Outlier capped badges: match active unitMode ($ in dollar mode, % in pct mode)
      if (isCappedLow) {
        svg.appendChild(elSvg('rect', {
          x: trackLeft.toFixed(1), y: barY.toFixed(1),
          width: 2.5, height: barH, fill: '#1c1a17',
        }));
        const capD = (dollarOverride != null && Number.isFinite(Number(dollarOverride)))
          ? Number(dollarOverride)
          : (pct / 100);
        const badgeTxt = unitMode === 'dollar'
          ? `◀ -$${Math.abs(capD).toFixed(2)}`
          : `◀ ${Math.round(pct)}%`;
        const bFont = 9;
        const bW = Math.min(bw - 4, Math.ceil(estimateTextWidth(badgeTxt, bFont) + 8));
        if (bW >= 34) {
          svg.appendChild(elSvg('rect', {
            x: (trackLeft + 4).toFixed(1),
            y: (barY + 0.8).toFixed(1),
            width: bW.toFixed(1),
            height: (barH - 1.6).toFixed(1),
            rx: 1.5,
            fill: '#6f1a1b',
          }));
          svg.appendChild(elSvg('text', {
            x: (trackLeft + 4 + bW / 2).toFixed(1),
            y: (barY + barH - 2.6).toFixed(1),
            'text-anchor': 'middle',
            fill: '#fbf9f4',
            'font-size': bFont,
            'font-weight': 700,
            'font-family': 'var(--font-mono)',
          }, badgeTxt));
        }
        return;
      }

      if (isCappedHigh) {
        svg.appendChild(elSvg('rect', {
          x: (trackRight - 2.5).toFixed(1), y: barY.toFixed(1),
          width: 2.5, height: barH, fill: '#1c1a17',
        }));
        const capD = (dollarOverride != null && Number.isFinite(Number(dollarOverride)))
          ? Number(dollarOverride)
          : (pct / 100);
        const badgeTxt = unitMode === 'dollar'
          ? `▶ +$${Math.abs(capD).toFixed(2)}`
          : `▶ +${Math.round(pct)}%`;
        const bFont = 9;
        const bW = Math.min(bw - 4, Math.ceil(estimateTextWidth(badgeTxt, bFont) + 8));
        if (bW >= 34) {
          svg.appendChild(elSvg('rect', {
            x: (trackRight - 4 - bW).toFixed(1),
            y: (barY + 0.8).toFixed(1),
            width: bW.toFixed(1),
            height: (barH - 1.6).toFixed(1),
            rx: 1.5,
            fill: '#12462e',
          }));
          svg.appendChild(elSvg('text', {
            x: (trackRight - 4 - bW / 2).toFixed(1),
            y: (barY + barH - 2.6).toFixed(1),
            'text-anchor': 'middle',
            fill: '#fbf9f4',
            'font-size': bFont,
            'font-weight': 700,
            'font-family': 'var(--font-mono)',
          }, badgeTxt));
        }
        return;
      }

      // Standard non-capped bar value label (outside when room allows, cleanly inside otherwise)
      const valTxt = fmtShortVal(pct, dollarOverride);
      const vFont = 9.4;
      const vW = estimateTextWidth(valTxt, vFont);
      if (pct >= 0) {
        if (xVal + 5 + vW <= trackRight) {
          svg.appendChild(elSvg('text', {
            x: (xVal + 5).toFixed(1), y: (barY + barH - 2.3).toFixed(1),
            'text-anchor': 'start', fill: valTextColor,
            'font-size': vFont, 'font-weight': 700, 'font-family': 'var(--font-mono)',
          }, valTxt));
        } else if (bw >= vW + 8) {
          svg.appendChild(elSvg('text', {
            x: (xVal - 4).toFixed(1), y: (barY + barH - 2.3).toFixed(1),
            'text-anchor': 'end', fill: '#fbf9f4',
            'font-size': vFont, 'font-weight': 700, 'font-family': 'var(--font-mono)',
          }, valTxt));
        }
      } else {
        if (xVal - 5 - vW >= trackLeft) {
          svg.appendChild(elSvg('text', {
            x: (xVal - 5).toFixed(1), y: (barY + barH - 2.3).toFixed(1),
            'text-anchor': 'end', fill: valTextColor,
            'font-size': vFont, 'font-weight': 700, 'font-family': 'var(--font-mono)',
          }, valTxt));
        } else if (bw >= vW + 8) {
          svg.appendChild(elSvg('text', {
            x: (xVal + 4).toFixed(1), y: (barY + barH - 2.3).toFixed(1),
            'text-anchor': 'start', fill: '#fbf9f4',
            'font-size': vFont, 'font-weight': 700, 'font-family': 'var(--font-mono)',
          }, valTxt));
        }
      }
    }

    rows.forEach((row, idx) => {
      const rowTop = plotTop + idx * rowH;

      // Subtle alternating hairline row divider
      if (idx > 0) {
        svg.appendChild(elSvg('line', {
          x1: narrow ? trackLeft : 0, x2: trackRight,
          y1: rowTop, y2: rowTop,
          stroke: '#e2dacb', 'stroke-width': 1,
        }));
      }

      // Row hover background highlight
      const rowBg = elSvg('rect', {
        x: 0, y: rowTop, width: w, height: rowH,
        fill: 'rgba(22, 66, 91, 0.055)', opacity: 0,
      });
      svg.appendChild(rowBg);

      if (narrow) {
        const subTxt = row.sub ? truncateToWidth(row.sub, w * 0.42, 9.5) : '';
        const subW = subTxt ? estimateTextWidth(subTxt, 9.5) + 10 : 0;
        const lblTxt = truncateToWidth(row.label, Math.max(80, trackW - subW), 11.2);
        svg.appendChild(elSvg('text', {
          x: trackLeft, y: rowTop + 14.5,
          'text-anchor': 'start', fill: '#1c1a17',
          'font-size': 11.2, 'font-weight': 700, 'font-family': 'var(--font-sans)',
        }, lblTxt));
        if (subTxt) {
          svg.appendChild(elSvg('text', {
            x: trackRight, y: rowTop + 14.5,
            'text-anchor': 'end', fill: '#5b554a',
            'font-size': 9.5, 'font-family': 'var(--font-mono)',
          }, subTxt));
        }
        drawSubBar(rowTop + 21, 12, row.ownedPct, row.ownedDollar, true);
        drawSubBar(rowTop + 36, 12, row.rentalPct, row.rentalDollar, false);
      } else {
        const maxLblPx = Math.max(80, labelW - 8);
        const lblTxt = truncateToWidth(row.label, maxLblPx, 11.5);
        const hasSub = Boolean(row.sub);
        svg.appendChild(elSvg('text', {
          x: 2, y: rowTop + (hasSub ? 18 : 26),
          'text-anchor': 'start', fill: '#1c1a17',
          'font-size': 11.5, 'font-weight': 700, 'font-family': 'var(--font-sans)',
        }, lblTxt));
        if (hasSub) {
          const subTxt = truncateToWidth(row.sub, maxLblPx, 9.8);
          svg.appendChild(elSvg('text', {
            x: 2, y: rowTop + 33,
            'text-anchor': 'start', fill: '#5b554a',
            'font-size': 9.8, 'font-family': 'var(--font-mono)',
          }, subTxt));
        }
        drawSubBar(rowTop + 8, 12, row.ownedPct, row.ownedDollar, true);
        drawSubBar(rowTop + 23, 12, row.rentalPct, row.rentalDollar, false);
      }

      // Full-row interactive hit target
      const hit = elSvg('rect', {
        x: 0, y: rowTop, width: w, height: rowH,
        fill: 'transparent', style: 'cursor:pointer',
      });
      hit.addEventListener('mouseenter', () => rowBg.setAttribute('opacity', '1'));
      hit.addEventListener('mousemove', evt => {
        const oValid = row.ownedPct != null && Number.isFinite(Number(row.ownedPct));
        const rValid = row.rentalPct != null && Number.isFinite(Number(row.rentalPct));
        let html = `<div class="tt-date">${esc(row.label)}${row.sub ? ' · ' + esc(row.sub) : ''}</div>`;
        html += `<div class="tt-row"><span style="color:#6ee7b7">买卡自建</span><span class="tt-val">${esc(fmtTipPhrase('owned', row.ownedPct, row.ownedDollar))}</span></div>`;
        html += `<div class="tt-row"><span style="color:#fbbf24">按需租卡</span><span class="tt-val">${esc(fmtTipPhrase('rental', row.rentalPct, row.rentalDollar))}</span></div>`;
        if (oValid && rValid) {
          const gap = Number(row.ownedPct) - Number(row.rentalPct);
          const isEnTt = Boolean(global.MonitorI18n && global.MonitorI18n.getLang() === 'en');
          html += `<div class="tt-row" style="border-top:1px solid #444;margin-top:4px;padding-top:3px"><span>${isEnTt ? 'Owned vs. Rental Spread' : '自建 vs 租卡价差'}</span><span class="tt-val">${gap >= 0 ? '+' : ''}${gap.toFixed(1)}${isEnTt ? ' pp' : ' 个百分点'}</span></div>`;
        }
        showTooltip(evt, html);
      });
      hit.addEventListener('mouseleave', () => {
        rowBg.setAttribute('opacity', '0');
        hideTooltip();
      });
      svg.appendChild(hit);
    });

    // Re-draw crisp $0 center spine on top of bars so it reads like a razor ledger line
    svg.appendChild(elSvg('line', {
      x1: xZero.toFixed(1), x2: xZero.toFixed(1),
      y1: plotTop, y2: plotBot,
      stroke: '#1c1a17', 'stroke-width': 1.5, 'pointer-events': 'none',
    }));

    container.appendChild(svg);
  }

  /**
   * FT-editorial Waterfall Chart (e.g. M1 Bennet 3-factor token deflation attribution
   * + right-side dashed-border Proxy/推算 caching bridge).
   *
   * opts = {
   *   steps: [{ label, value, start?, end?, type: 'start'|'delta'|'end'|'bridge', note?, badge? }],
   *   unit = '$',
   *   decimals = 2,
   *   isEn = false,
   *   footerNote = ''
   * }
   */
  function renderWaterfallChart(el, opts) {
    if (!el) return;
    el.innerHTML = '';
    const cfg = opts || {};
    const isEn = Boolean(cfg.isEn || (global.MonitorI18n && global.MonitorI18n.getLang() === 'en'));
    const unit = cfg.unit != null ? String(cfg.unit) : '$';
    const decimals = cfg.decimals != null && Number.isFinite(Number(cfg.decimals)) ? Number(cfg.decimals) : 2;
    const rawSteps = Array.isArray(cfg.steps) ? cfg.steps.filter(Boolean) : [];
    if (!rawSteps.length) {
      renderEmpty(el, isEn ? 'No waterfall attribution data available' : '暂无瀑布归因数据');
      return;
    }

    const fmtNum = (val, signed) => {
      if (val == null || !Number.isFinite(Number(val))) return '—';
      const n = Number(val);
      const sign = n < 0 ? '-' : (signed && n > 0 ? '+' : '');
      const absStr = Math.abs(n).toFixed(decimals);
      if (unit === '$') return `${sign}$${absStr}`;
      if (unit === '$B') return `${sign}$${absStr}B`;
      if (unit === '$M') return `${sign}$${absStr}M`;
      if (unit === '%' || unit === 'pp') return `${sign}${absStr}${unit}`;
      return `${sign}${absStr}${unit ? ' ' + unit : ''}`;
    };

    // Normalize running coordinates strictly with finite numbers (zero NaN guarantee)
    let running = 0;
    const items = [];
    let firstBridgeIdx = -1;
    rawSteps.forEach((s, idx) => {
      const type = String(s.type || 'delta').toLowerCase();
      const rawVal = Number.isFinite(Number(s.value)) ? Number(s.value) : null;
      const rawStart = s.start != null && Number.isFinite(Number(s.start)) ? Number(s.start) : null;
      const rawEnd = s.end != null && Number.isFinite(Number(s.end)) ? Number(s.end) : null;
      let y0 = 0;
      let y1 = 0;
      let dispVal = rawVal != null ? rawVal : 0;

      if (type === 'start') {
        const v = rawVal != null ? rawVal : (rawEnd != null ? rawEnd : 0);
        y0 = 0;
        y1 = v;
        dispVal = v;
        running = v;
      } else if (type === 'end') {
        const v = rawVal != null ? rawVal : (rawEnd != null ? rawEnd : running);
        y0 = 0;
        y1 = v;
        dispVal = v;
        running = v;
      } else if (type === 'bridge') {
        if (firstBridgeIdx < 0) firstBridgeIdx = idx;
        if (rawStart != null && rawEnd != null) {
          y0 = rawStart;
          y1 = rawEnd;
          dispVal = rawVal != null ? rawVal : (rawEnd - rawStart);
        } else if (rawVal != null && rawVal < 0) {
          y0 = running;
          y1 = running + rawVal;
          dispVal = rawVal;
        } else {
          const v = rawVal != null ? rawVal : (rawEnd != null ? rawEnd : 0);
          y0 = 0;
          y1 = v;
          dispVal = v;
        }
      } else {
        // delta
        const d = rawVal != null ? rawVal : ((rawStart != null && rawEnd != null) ? (rawEnd - rawStart) : 0);
        y0 = rawStart != null ? rawStart : running;
        y1 = rawEnd != null ? rawEnd : (y0 + d);
        dispVal = d;
        running = y1;
      }

      if (!Number.isFinite(y0)) y0 = 0;
      if (!Number.isFinite(y1)) y1 = 0;
      if (!Number.isFinite(dispVal)) dispVal = 0;

      items.push({
        idx,
        type,
        label: String(s.label || `Step ${idx + 1}`),
        y0,
        y1,
        value: dispVal,
        note: s.note ? String(s.note) : '',
        badge: s.badge != null ? String(s.badge) : (type === 'bridge' ? (isEn ? 'Proxy' : '推算') : ''),
      });
    });

    let minY = 0;
    let maxY = 0;
    items.forEach(it => {
      minY = Math.min(minY, it.y0, it.y1);
      maxY = Math.max(maxY, it.y0, it.y1);
    });
    if (maxY === minY) {
      maxY = minY + 1;
    }
    // Add headroom so top value labels and bridge badges never clip
    const spanRaw = maxY - minY;
    const ticks = niceTicks(minY, maxY + spanRaw * 0.12, 5);
    const yLo = ticks[0];
    const yHi = ticks[ticks.length - 1];

    const w = Math.max(300, Math.floor(el.clientWidth || 640));
    const narrow = w < 480;
    const h = narrow ? 250 : 265;
    const axisDec = Math.abs(yHi - yLo) < 2 ? Math.max(2, decimals) : (Math.abs(yHi - yLo) < 10 ? 1 : 0);
    const yTickLbl = tv => {
      const s = tv < 0 ? '-' : '';
      const a = Math.abs(tv).toFixed(axisDec);
      if (unit === '$') return `${s}$${a}`;
      if (unit === '$B') return `${s}$${a}B`;
      if (unit === '$M') return `${s}$${a}M`;
      return `${s}${a}${unit}`;
    };

    let maxTickW = 0;
    for (const tv of ticks) {
      const est = estimateTextWidth(yTickLbl(tv), 10.5);
      if (est > maxTickW) maxTickW = est;
    }
    const m = {
      top: firstBridgeIdx >= 0 ? 30 : 22,
      right: 16,
      bottom: narrow ? 48 : 44,
      left: Math.min(Math.floor(w * 0.24), Math.max(46, Math.ceil(maxTickW + 12))),
    };
    const pw = Math.max(120, w - m.left - m.right);
    const ph = Math.max(90, h - m.top - m.bottom);
    const yOf = v => m.top + (1 - (clamp(v, yLo, yHi) - yLo) / Math.max(1e-9, yHi - yLo)) * ph;
    const yZero = yOf(0);

    // Extra visual gap before first bridge bar so Measured vs Proxy is unmistakably separated
    const bridgeGap = (firstBridgeIdx > 0 && firstBridgeIdx < items.length) ? (narrow ? 12 : 20) : 0;
    const slotW = (pw - bridgeGap) / Math.max(1, items.length);
    const barW = clamp(slotW * 0.56, 16, 62);
    const colCenterX = i => {
      const extra = (bridgeGap > 0 && i >= firstBridgeIdx) ? bridgeGap : 0;
      return m.left + extra + i * slotW + slotW / 2;
    };

    const svg = elSvg('svg', {
      viewBox: `0 0 ${w} ${h}`,
      width: w,
      height: h,
      style: 'width:100%;height:auto;max-width:100%;display:block',
      role: 'img',
      'aria-label': isEn ? 'Waterfall decomposition chart' : '瀑布归因分解图',
    });

    // Horizontal gridlines & Y-axis labels
    ticks.forEach(tv => {
      const ty = yOf(tv);
      const isZero = Math.abs(tv) < 1e-9;
      svg.appendChild(elSvg('line', {
        x1: m.left, x2: m.left + pw,
        y1: ty.toFixed(1), y2: ty.toFixed(1),
        stroke: isZero ? '#1c1917' : '#e4ddcf',
        'stroke-width': isZero ? 1.2 : 1,
        'stroke-dasharray': isZero ? null : '3 3',
      }));
      svg.appendChild(elSvg('text', {
        x: (m.left - 7).toFixed(1),
        y: (ty + 3.5).toFixed(1),
        'text-anchor': 'end',
        fill: '#57534e',
        'font-size': 10.5,
        'font-family': 'var(--font-mono)',
      }, yTickLbl(tv)));
    });

    // Bridge zone backdrop & vertical divider
    if (firstBridgeIdx > 0) {
      const divX = m.left + firstBridgeIdx * slotW + bridgeGap / 2;
      svg.appendChild(elSvg('rect', {
        x: divX.toFixed(1),
        y: m.top,
        width: Math.max(0, m.left + pw - divX).toFixed(1),
        height: ph,
        fill: 'rgba(184, 93, 25, 0.055)',
      }));
      svg.appendChild(elSvg('line', {
        x1: divX.toFixed(1), x2: divX.toFixed(1),
        y1: m.top - 14, y2: m.top + ph,
        stroke: '#b85d19',
        'stroke-width': 1.2,
        'stroke-dasharray': '4 3',
      }));
      svg.appendChild(elSvg('text', {
        x: (divX + 6).toFixed(1),
        y: (m.top - 5).toFixed(1),
        'text-anchor': 'start',
        fill: '#b85d19',
        'font-size': 9.5,
        'font-weight': 700,
        'font-family': 'var(--font-mono)',
      }, isEn ? 'CACHE ESTIMATE' : '缓存降本测算'));
    }

    // Waterfall connector lines between sequential start/delta/end bars
    for (let i = 0; i < items.length - 1; i++) {
      const cur = items[i];
      const nxt = items[i + 1];
      if (cur.type === 'bridge' || nxt.type === 'bridge') continue;
      const x1 = colCenterX(i) + barW / 2;
      const x2 = colCenterX(i + 1) - barW / 2;
      const cy = yOf(cur.y1);
      if (x2 > x1 + 1) {
        svg.appendChild(elSvg('line', {
          x1: x1.toFixed(1), x2: x2.toFixed(1),
          y1: cy.toFixed(1), y2: cy.toFixed(1),
          stroke: '#a8a29e',
          'stroke-width': 1,
          'stroke-dasharray': '2.5 2.5',
        }));
      }
    }

    // Wrap X-axis label cleanly into max 2 lines
    function wrapStepLabel(text, maxPx, fontSize) {
      const s = String(text || '').trim();
      if (estimateTextWidth(s, fontSize) <= maxPx) return [s];
      const parts = s.split(/\s+/);
      if (parts.length >= 2) {
        let l1 = '';
        let cut = 0;
        for (let k = 0; k < parts.length; k++) {
          const cand = l1 ? `${l1} ${parts[k]}` : parts[k];
          if (estimateTextWidth(cand, fontSize) <= maxPx || !l1) {
            l1 = cand;
            cut = k + 1;
          } else {
            break;
          }
        }
        const rest = parts.slice(cut).join(' ');
        return rest ? [truncateToWidth(l1, maxPx, fontSize), truncateToWidth(rest, maxPx, fontSize)] : [truncateToWidth(l1, maxPx, fontSize)];
      }
      // CJK / single-token split near midpoint
      const mid = Math.ceil(s.length / 2);
      return [
        truncateToWidth(s.slice(0, mid), maxPx, fontSize),
        truncateToWidth(s.slice(mid), maxPx, fontSize),
      ];
    }

    const lblFont = narrow ? 9.2 : 10.2;
    const valFont = narrow ? 9.5 : 10.4;

    items.forEach((it, i) => {
      const cx = colCenterX(i);
      const bx = cx - barW / 2;
      const py0 = yOf(it.y0);
      const py1 = yOf(it.y1);
      const topY = Math.min(py0, py1);
      const barH = Math.max(2, Math.abs(py1 - py0));

      let fill = '#1c1917';
      let stroke = 'none';
      let dash = null;
      let fillOp = 0.92;
      let valColor = '#1c1917';

      if (it.type === 'start') {
        fill = '#1c1917';
        valColor = '#1c1917';
      } else if (it.type === 'end') {
        fill = '#16425b';
        valColor = '#16425b';
      } else if (it.type === 'bridge') {
        fill = 'rgba(184, 93, 25, 0.16)';
        stroke = '#b85d19';
        dash = '4 3';
        fillOp = 1;
        valColor = '#b85d19';
      } else {
        // delta
        const isNeg = it.value < 0;
        fill = isNeg ? '#155e63' : '#b85d19';
        valColor = isNeg ? '#155e63' : '#9e2a2b';
      }

      svg.appendChild(elSvg('rect', {
        x: bx.toFixed(1),
        y: topY.toFixed(1),
        width: barW.toFixed(1),
        height: barH.toFixed(1),
        rx: 1.5,
        fill,
        'fill-opacity': fillOp,
        stroke,
        'stroke-width': stroke !== 'none' ? 1.5 : 0,
        'stroke-dasharray': dash,
      }));

      // Value readout above bar
      const showSigned = it.type === 'delta' || (it.type === 'bridge' && it.value < 0);
      const valStr = fmtNum(it.value, showSigned);
      const valY = Math.max(m.top + 10, topY - 5);
      svg.appendChild(elSvg('text', {
        x: cx.toFixed(1),
        y: valY.toFixed(1),
        'text-anchor': 'middle',
        fill: valColor,
        'font-size': valFont,
        'font-weight': 700,
        'font-family': 'var(--font-mono)',
      }, valStr));

      // Optional compact badge (e.g. 推算 / Proxy)
      if (it.badge) {
        const bFont = 8.5;
        const bW = Math.min(slotW - 2, Math.ceil(estimateTextWidth(it.badge, bFont) + 8));
        const bY = Math.max(2, valY - 22);
        svg.appendChild(elSvg('rect', {
          x: (cx - bW / 2).toFixed(1),
          y: bY.toFixed(1),
          width: bW.toFixed(1),
          height: 12,
          rx: 2,
          fill: '#fbf0e1',
          stroke: '#b85d19',
          'stroke-width': 0.9,
        }));
        svg.appendChild(elSvg('text', {
          x: cx.toFixed(1),
          y: (bY + 9).toFixed(1),
          'text-anchor': 'middle',
          fill: '#b85d19',
          'font-size': bFont,
          'font-weight': 700,
          'font-family': 'var(--font-mono)',
        }, it.badge));
      }

      // 2-line X-axis label
      const lines = wrapStepLabel(it.label, Math.max(36, slotW - 4), lblFont);
      lines.forEach((ln, li) => {
        svg.appendChild(elSvg('text', {
          x: cx.toFixed(1),
          y: (m.top + ph + 15 + li * (lblFont + 3)).toFixed(1),
          'text-anchor': 'middle',
          fill: it.type === 'bridge' ? '#b85d19' : '#44403c',
          'font-size': lblFont,
          'font-weight': (it.type === 'start' || it.type === 'end') ? 700 : 500,
          'font-family': 'var(--font-sans)',
        }, ln));
      });

      // Column hover target
      const hit = elSvg('rect', {
        x: (cx - slotW / 2).toFixed(1),
        y: m.top,
        width: slotW.toFixed(1),
        height: ph + m.bottom,
        fill: 'transparent',
        style: 'cursor:pointer',
      });
      hit.addEventListener('mousemove', evt => {
        const typeLbl = it.type === 'start'
          ? (isEn ? 'Start Level' : '期初水平')
          : it.type === 'end'
            ? (isEn ? 'End Level' : '期末水平')
            : it.type === 'bridge'
              ? (isEn ? 'Parametric Bridge (Proxy)' : '参量敏感度桥 (推算)')
              : (isEn ? 'Attribution Step' : '归因变动');
        let html = `<div class="tt-date">${esc(it.label)}</div>`;
        html += `<div class="tt-row"><span>${esc(typeLbl)}</span><span class="tt-val">${esc(valStr)}</span></div>`;
        if (it.type === 'delta') {
          html += `<div class="tt-row"><span>${isEn ? 'Running Path' : '累计路径'}</span><span class="tt-val">${esc(fmtNum(it.y0, false))} → ${esc(fmtNum(it.y1, false))}</span></div>`;
        }
        if (it.badge) {
          html += `<div class="tt-row"><span>${isEn ? 'Tier' : '证据等级'}</span><span class="tt-val">${esc(it.badge)}</span></div>`;
        }
        if (it.note) {
          html += `<div style="margin-top:4px;color:#d6d3d1;font-size:11px;line-height:1.4">${esc(it.note)}</div>`;
        }
        showTooltip(evt, html);
      });
      hit.addEventListener('mouseleave', hideTooltip);
      svg.appendChild(hit);
    });

    // Crisp baseline over bars if zero sits inside plot
    if (yZero >= m.top && yZero <= m.top + ph) {
      svg.appendChild(elSvg('line', {
        x1: m.left, x2: m.left + pw,
        y1: yZero.toFixed(1), y2: yZero.toFixed(1),
        stroke: '#1c1917', 'stroke-width': 1.2, 'pointer-events': 'none',
      }));
    }

    el.appendChild(svg);

    if (cfg.footerNote) {
      const fn = document.createElement('div');
      fn.className = 'chart-footer-note';
      fn.style.cssText = 'margin-top:6px;font-size:11px;color:var(--ink-3,#57534e);line-height:1.45;';
      fn.textContent = String(cfg.footerNote);
      el.appendChild(fn);
    }
  }

  /**
   * FT-editorial Multi-Line Quarterly Chart helper shared by
   * renderDepreciationCliffChart and renderBullwhipChart.
   */
  function _renderQuarterlyMultiLine(el, cfg, mode) {
    if (!el) return;
    el.innerHTML = '';
    const isEn = Boolean(cfg.isEn || (global.MonitorI18n && global.MonitorI18n.getLang() === 'en'));
    const quarters = Array.isArray(cfg.quarters) ? cfg.quarters.map(q => String(q || '')) : [];
    const rawSeries = Array.isArray(cfg.series) ? cfg.series.filter(Boolean) : [];
    const unit = cfg.unit != null ? String(cfg.unit) : (mode === 'cliff' ? '$B' : '%');
    const anchorQuarter = cfg.anchorQuarter != null ? String(cfg.anchorQuarter) : '';
    const zeroLine = cfg.zeroLine != null ? Boolean(cfg.zeroLine) : (mode === 'bullwhip');

    const validSeries = rawSeries
      .map((s, idx) => {
        const vals = Array.isArray(s.values)
          ? s.values.map(v => (v != null && v !== '' && Number.isFinite(Number(v)) ? Number(v) : null))
          : [];
        const hasFinite = vals.some(v => v != null);
        return hasFinite ? {
          id: s.id || `s-${idx}`,
          label: String(s.label || s.name || s.id || `Series ${idx + 1}`),
          color: s.color || PALETTE[idx % PALETTE.length],
          dashed: Boolean(s.dashed),
          highlight: Boolean(s.highlight),
          values: vals,
        } : null;
      })
      .filter(Boolean);

    if (!quarters.length || !validSeries.length) {
      renderEmpty(
        el,
        mode === 'cliff'
          ? (isEn ? 'No depreciation cliff series available' : '暂无折旧悬崖推演数据')
          : (isEn ? 'No bullwhip momentum series available' : '暂无设备牛鞭动量数据')
      );
      return;
    }

    const fmtValUnit = (v, signed, forEnd) => {
      if (v == null || !Number.isFinite(Number(v))) return '—';
      const n = Number(v);
      const sign = n < 0 ? '-' : (signed && n > 0 ? '+' : '');
      if (unit === '$B') {
        const dec = forEnd || Math.abs(n) >= 100 ? 0 : 1;
        return `${sign}$${Math.abs(n).toFixed(dec)}B`;
      }
      if (unit === '$M') return `${sign}$${Math.abs(n).toFixed(Math.abs(n) >= 100 ? 0 : 1)}M`;
      if (unit === '$') return `${sign}$${Math.abs(n).toFixed(2)}`;
      if (unit === '%') return `${sign}${Math.abs(n).toFixed(1)}%`;
      if (unit === 'x' || unit === '×') return `${sign}${Math.abs(n).toFixed(2)}×`;
      return `${sign}${Math.abs(n).toFixed(1)}${unit}`;
    };

    const legendEl = renderLegend(el, validSeries.map(s => ({
      label: s.label,
      color: s.color,
      dashed: s.dashed,
    })));
    const headerH = legendEl ? legendEl.offsetHeight + 6 : 0;

    const w = Math.max(300, Math.floor(el.clientWidth || 640));
    const baseH = Math.max(210, Math.min(300, Math.floor(el.clientHeight || 260)));
    const h = Math.max(175, baseH - headerH);

    let minY = Infinity;
    let maxY = -Infinity;
    validSeries.forEach(s => {
      for (let i = 0; i < quarters.length; i++) {
        const v = s.values[i];
        if (v != null && Number.isFinite(v)) {
          if (v < minY) minY = v;
          if (v > maxY) maxY = v;
        }
      }
    });
    if (!Number.isFinite(minY) || !Number.isFinite(maxY)) {
      renderEmpty(el, isEn ? 'No finite numeric points' : '暂无有效数值');
      return;
    }
    if (mode === 'cliff' && minY > 0) {
      minY = 0;
    }
    if (zeroLine) {
      minY = Math.min(minY, 0);
      maxY = Math.max(maxY, 0);
    }
    const ticks = niceTicks(minY, maxY, 5);
    const yLo = ticks[0];
    const yHi = ticks[ticks.length - 1];

    const yTickLbl = tv => fmtValUnit(tv, false, unit === '$B');
    let maxTickW = 0;
    ticks.forEach(tv => {
      const est = estimateTextWidth(yTickLbl(tv), 10.5);
      if (est > maxTickW) maxTickW = est;
    });

    const showEndLabels = w >= 460;
    const endFont = w < 560 ? 9.8 : 10.5;
    const endSigned = mode === 'bullwhip' && unit === '%';
    const endCandidates = [];
    let maxEndW = 0;
    if (showEndLabels) {
      validSeries.forEach((s, idx) => {
        let lastIdx = -1;
        for (let i = Math.min(quarters.length, s.values.length) - 1; i >= 0; i--) {
          if (s.values[i] != null && Number.isFinite(s.values[i])) {
            lastIdx = i;
            break;
          }
        }
        if (lastIdx < 0) return;
        const lastVal = s.values[lastIdx];
        const shortName = shortenSeriesName({ name: s.label });
        const valText = fmtValUnit(lastVal, endSigned, true);
        const estW = estimateTextWidth(shortName ? `${shortName} ${valText}` : valText, endFont) * 1.06;
        if (estW > maxEndW) maxEndW = estW;
        endCandidates.push({
          idx,
          series: s,
          color: s.color,
          lastIdx,
          lastVal,
          shortName,
          valText,
        });
      });
    }

    const m = {
      top: mode === 'cliff' && anchorQuarter ? 24 : 16,
      right: showEndLabels && endCandidates.length
        ? clamp(Math.ceil(maxEndW + 20), 96, Math.min(168, Math.floor(w * 0.28)))
        : 16,
      bottom: 26,
      left: Math.min(Math.floor(w * 0.25), Math.max(48, Math.ceil(maxTickW + 12))),
    };
    const pw = Math.max(120, w - m.left - m.right);
    const ph = Math.max(90, h - m.top - m.bottom);

    const xOf = idx => {
      if (quarters.length <= 1) return m.left + pw / 2;
      return m.left + (idx / (quarters.length - 1)) * pw;
    };
    const yOf = v => m.top + (1 - (clamp(v, yLo, yHi) - yLo) / Math.max(1e-9, yHi - yLo)) * ph;

    const svg = elSvg('svg', {
      viewBox: `0 0 ${w} ${h}`,
      width: w,
      height: h,
      style: 'width:100%;height:auto;max-width:100%;display:block',
      role: 'img',
      'aria-label': mode === 'cliff'
        ? (isEn ? 'Depreciation cliff forecast chart' : '折旧悬崖前瞻图')
        : (isEn ? 'Supply-chain bullwhip momentum chart' : '供应链牛鞭动量图'),
    });

    // Optional shaded forecast zone (Depreciation Cliff)
    const anchorIdx = anchorQuarter ? quarters.indexOf(anchorQuarter) : -1;
    if (mode === 'cliff' && anchorIdx >= 0 && anchorIdx < quarters.length - 1) {
      const ax = xOf(anchorIdx);
      svg.appendChild(elSvg('rect', {
        x: ax.toFixed(1),
        y: m.top,
        width: Math.max(0, m.left + pw - ax).toFixed(1),
        height: ph,
        fill: 'rgba(184, 93, 25, 0.065)',
      }));
      svg.appendChild(elSvg('line', {
        x1: ax.toFixed(1), x2: ax.toFixed(1),
        y1: m.top - 10, y2: m.top + ph,
        stroke: '#9e2a2b',
        'stroke-width': 1.25,
        'stroke-dasharray': '4 3',
      }));
      if (ax - m.left > 46) {
        svg.appendChild(elSvg('text', {
          x: (ax - 6).toFixed(1),
          y: (m.top - 4).toFixed(1),
          'text-anchor': 'end',
          fill: '#57534e',
          'font-size': 9.5,
          'font-weight': 600,
          'font-family': 'var(--font-mono)',
        }, isEn ? 'Actual' : '已披露'));
      }
      svg.appendChild(elSvg('text', {
        x: (ax + 6).toFixed(1),
        y: (m.top - 4).toFixed(1),
        'text-anchor': 'start',
        fill: '#9e2a2b',
        'font-size': 9.5,
        'font-weight': 700,
        'font-family': 'var(--font-mono)',
      }, isEn ? `Forecast (${anchorQuarter}→)` : `8季推演 (${anchorQuarter}→)`));
    }

    // Optional negative wash below 0% for Bullwhip
    if (zeroLine && yLo < 0 && yHi > 0) {
      const yZ = yOf(0);
      svg.appendChild(elSvg('rect', {
        x: m.left,
        y: yZ.toFixed(1),
        width: pw,
        height: Math.max(0, m.top + ph - yZ).toFixed(1),
        fill: 'rgba(158, 42, 43, 0.04)',
      }));
    }

    // Horizontal gridlines & Y ticks
    ticks.forEach(tv => {
      const ty = yOf(tv);
      const isZ = zeroLine && Math.abs(tv) < 1e-9;
      svg.appendChild(elSvg('line', {
        x1: m.left, x2: m.left + pw,
        y1: ty.toFixed(1), y2: ty.toFixed(1),
        stroke: isZ ? '#1c1917' : '#e4ddcf',
        'stroke-width': isZ ? 1.25 : 1,
        'stroke-dasharray': isZ ? '4 3' : '2.5 3',
      }));
      svg.appendChild(elSvg('text', {
        x: (m.left - 7).toFixed(1),
        y: (ty + 3.5).toFixed(1),
        'text-anchor': 'end',
        fill: isZ ? '#1c1917' : '#57534e',
        'font-size': 10.5,
        'font-weight': isZ ? 700 : 400,
        'font-family': 'var(--font-mono)',
      }, yTickLbl(tv)));
    });

    // X-axis quarter ticks (exact bounding-box collision check accounting for start/middle/end anchors)
    const maxLabels = Math.max(3, Math.floor(pw / (w < 460 ? 58 : 66)));
    const stepLbl = Math.max(1, Math.ceil(quarters.length / maxLabels));
    const lastIdx = quarters.length - 1;
    const labelPad = 10;
    const tickBox = idx => {
      const q = quarters[idx];
      const qx = xOf(idx);
      const tw = estimateTextWidth(q, 10) * 1.06;
      const anchor = idx === 0 ? 'start' : (idx === lastIdx ? 'end' : 'middle');
      const left = anchor === 'start' ? qx : (anchor === 'end' ? qx - tw : qx - tw / 2);
      return { idx, q, qx, anchor, left, right: left + tw };
    };
    const boxesOverlap = (a, b) => !(a.right + labelPad <= b.left || b.right + labelPad <= a.left);

    const lastBox = tickBox(lastIdx);
    const hasAnchor = anchorIdx > 0 && anchorIdx < lastIdx;
    const anchorBox = hasAnchor ? tickBox(anchorIdx) : null;

    const chosenBoxes = [];
    for (let idx = 0; idx < quarters.length; idx++) {
      const box = tickBox(idx);
      if (idx === 0) {
        chosenBoxes.push(box);
      } else if (hasAnchor && idx === anchorIdx) {
        if (!boxesOverlap(chosenBoxes[chosenBoxes.length - 1], box) && !boxesOverlap(box, lastBox)) {
          chosenBoxes.push(box);
        }
      } else if (idx === lastIdx) {
        if (!boxesOverlap(chosenBoxes[chosenBoxes.length - 1], box)) {
          chosenBoxes.push(box);
        }
      } else if (idx % stepLbl === 0) {
        const prevHit = boxesOverlap(chosenBoxes[chosenBoxes.length - 1], box);
        const lastHit = boxesOverlap(box, lastBox);
        const anchorHit = anchorBox ? boxesOverlap(box, anchorBox) : false;
        if (!prevHit && !lastHit && !anchorHit) {
          chosenBoxes.push(box);
        }
      }
    }

    chosenBoxes.forEach(box => {
      svg.appendChild(elSvg('text', {
        x: box.qx.toFixed(1),
        y: (m.top + ph + 16).toFixed(1),
        'text-anchor': box.anchor,
        fill: box.idx === anchorIdx ? '#9e2a2b' : '#57534e',
        'font-size': 10,
        'font-weight': box.idx === anchorIdx ? 700 : 500,
        'font-family': 'var(--font-mono)',
      }, box.q));
    });

    // Helper to build SVG path segments over contiguous non-null indices
    const buildSegments = (vals, startIdx, endIdx) => {
      const segs = [];
      let cur = [];
      for (let i = startIdx; i <= endIdx; i++) {
        const v = vals[i];
        if (v != null && Number.isFinite(v)) {
          cur.push([xOf(i), yOf(v)]);
        } else if (cur.length) {
          segs.push(cur);
          cur = [];
        }
      }
      if (cur.length) segs.push(cur);
      return segs;
    };

    const drawSegs = (segs, attrs) => {
      segs.forEach(pts => {
        if (pts.length >= 2) {
          const d = pts.map((p, k) => `${k === 0 ? 'M' : 'L'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
          svg.appendChild(elSvg('path', Object.assign({
            d,
            fill: 'none',
            'stroke-linecap': 'round',
            'stroke-linejoin': 'round',
          }, attrs)));
        } else if (pts.length === 1) {
          svg.appendChild(elSvg('circle', {
            cx: pts[0][0].toFixed(1),
            cy: pts[0][1].toFixed(1),
            r: 3,
            fill: attrs.stroke,
          }));
        }
      });
    };

    // Plot series
    validSeries.forEach(s => {
      const strokeW = s.highlight ? 2.6 : 1.9;
      const op = mode === 'cliff' && validSeries.some(x => x.highlight) && !s.highlight ? 0.78 : 0.95;

      if (mode === 'cliff' && anchorIdx >= 0 && anchorIdx < quarters.length - 1) {
        // Historical (0..anchorIdx) solid, Forecast (anchorIdx..end) dashed
        const histSegs = buildSegments(s.values, 0, anchorIdx);
        const fcastSegs = buildSegments(s.values, anchorIdx, quarters.length - 1);
        drawSegs(histSegs, {
          stroke: s.color,
          'stroke-width': strokeW,
          'stroke-dasharray': s.dashed ? '5 3' : null,
          opacity: op,
        });
        drawSegs(fcastSegs, {
          stroke: s.color,
          'stroke-width': strokeW,
          'stroke-dasharray': s.highlight ? '6 2.5' : '4 3',
          opacity: op,
        });
      } else {
        const allSegs = buildSegments(s.values, 0, quarters.length - 1);
        drawSegs(allSegs, {
          stroke: s.color,
          'stroke-width': strokeW,
          'stroke-dasharray': s.dashed ? '5 3' : null,
          opacity: op,
        });
      }

      // Anchor point ring on cliff divider
      if (mode === 'cliff' && anchorIdx >= 0 && s.values[anchorIdx] != null) {
        svg.appendChild(elSvg('circle', {
          cx: xOf(anchorIdx).toFixed(1),
          cy: yOf(s.values[anchorIdx]).toFixed(1),
          r: s.highlight ? 3.6 : 2.6,
          fill: '#fbf9f4',
          stroke: s.color,
          'stroke-width': 1.6,
        }));
      }
    });

    // Right-edge direct FT end-labels with zero collision
    if (showEndLabels && endCandidates.length) {
      const endItems = endCandidates.map(c => ({
        idx: c.idx,
        color: c.color,
        lastX: xOf(c.lastIdx),
        rawY: yOf(c.lastVal),
        shortName: c.shortName,
        valText: c.valText,
      }));
      drawEndLabels(svg, endItems, { w, m, pw, ph, endFont });
    }

    // Hover crosshair & tooltip
    const cross = elSvg('line', {
      x1: m.left, x2: m.left,
      y1: m.top, y2: m.top + ph,
      stroke: '#8b2635',
      'stroke-width': 1,
      'stroke-dasharray': '3 2',
      visibility: 'hidden',
      'pointer-events': 'none',
    });
    svg.appendChild(cross);

    const overlay = elSvg('rect', {
      x: m.left, y: m.top, width: pw, height: ph,
      fill: 'transparent', style: 'cursor:crosshair',
    });
    overlay.addEventListener('mousemove', evt => {
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      const relX = ((evt.clientX - rect.left) / rect.width) * w;
      const frac = clamp((relX - m.left) / Math.max(1, pw), 0, 1);
      const qIdx = clamp(Math.round(frac * Math.max(0, quarters.length - 1)), 0, quarters.length - 1);
      const cx = xOf(qIdx);
      cross.setAttribute('x1', cx.toFixed(1));
      cross.setAttribute('x2', cx.toFixed(1));
      cross.setAttribute('visibility', 'visible');

      const qLbl = quarters[qIdx];
      const tag = (mode === 'cliff' && anchorIdx >= 0)
        ? (qIdx > anchorIdx ? (isEn ? ' · Forecast' : ' · 推演') : (isEn ? ' · Actual' : ' · 实测'))
        : '';
      let html = `<div class="tt-date">${esc(qLbl)}${esc(tag)}</div>`;
      const rows = validSeries
        .map(s => ({ s, v: s.values[qIdx] }))
        .filter(r => r.v != null && Number.isFinite(r.v))
        .sort((a, b) => b.v - a.v);
      rows.forEach(({ s, v }) => {
        html += `<div class="tt-row"><span style="color:${esc(s.color)}">${esc(s.label)}</span><span class="tt-val">${esc(fmtValUnit(v, endSigned, false))}</span></div>`;
      });
      showTooltip(evt, html);
    });
    overlay.addEventListener('mouseleave', () => {
      cross.setAttribute('visibility', 'hidden');
      hideTooltip();
    });
    svg.appendChild(overlay);

    el.appendChild(svg);
  }

  /**
   * FT-editorial Depreciation Cliff Multi-Line Chart (D4).
   * opts = { quarters: string[], anchorQuarter?: string, series: [{ id, label, color, dashed?, highlight?, values: (number|null)[] }], unit = '$B', isEn = false }
   */
  function renderDepreciationCliffChart(el, opts) {
    _renderQuarterlyMultiLine(el, Object.assign({ unit: '$B' }, opts || {}), 'cliff');
  }

  /**
   * FT-editorial Supply-Chain Bullwhip Momentum Chart (D3).
   * opts = { quarters: string[], series: [{ id, label, color, dashed?, values: (number|null)[] }], unit = '%', zeroLine = true, isEn = false }
   */
  function renderBullwhipChart(el, opts) {
    _renderQuarterlyMultiLine(el, Object.assign({ unit: '%', zeroLine: true }, opts || {}), 'bullwhip');
  }

  /**
   * FT-editorial 4-Quadrant Scatter Chart (A4 Inventory DIO Δ vs Gross Margin Δ).
   * opts = {
   *   points: [{ id, label, subLabel?, x, y, color, radius?, tooltipHtml }],
   *   xTitle, yTitle, meta?: { freq, kind },
   *   quadrants: { tl, tr, bl, br },
   *   xUnit = '天', yUnit = 'bp'
   * }
   */
  function renderQuadrantScatter(el, opts) {
    if (!el) return;
    el.innerHTML = '';
    const pts = ((opts && opts.points) || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));
    if (!pts.length) {
      el.innerHTML = '<div class="note-muted">暂无象限散点数据</div>';
      return;
    }

    const w = Math.max(320, el.clientWidth || 560);
    const boxH = Math.floor(el.clientHeight || 0);
    let h = opts.height;
    if (!h) {
      if (boxH > 0 && boxH < 210) {
        el.style.height = 'auto';
        h = 216;
      } else {
        h = boxH >= 210 ? Math.min(245, boxH) : 228;
      }
    }
    const m = { top: 24, right: 20, bottom: 42, left: 56 };
    const pw = w - m.left - m.right;
    const ph = h - m.top - m.bottom;

    const maxAbsX = Math.max(20, ...pts.map(p => Math.abs(p.x))) * 1.32;
    const maxAbsY = Math.max(140, ...pts.map(p => Math.abs(p.y))) * 1.42;
    const xMin = -maxAbsX, xMax = maxAbsX;
    const yMin = -maxAbsY, yMax = maxAbsY;
    const xOf = v => m.left + ((v - xMin) / (xMax - xMin)) * pw;
    const yOf = v => m.top + ph - ((v - yMin) / (yMax - yMin)) * ph;
    const x0 = xOf(0), y0 = yOf(0);

    const svg = elSvg('svg', { viewBox: `0 0 ${w} ${h}`, width: '100%', height: h, class: 'chart-svg' });

    // Subtle quadrant tints (TL = ideal tightening green, BR = glut danger terracotta)
    svg.appendChild(elSvg('rect', { x: m.left, y: m.top, width: Math.max(0, x0 - m.left), height: Math.max(0, y0 - m.top), fill: 'rgba(27,94,63,0.06)' }));
    svg.appendChild(elSvg('rect', { x: x0, y: y0, width: Math.max(0, m.left + pw - x0), height: Math.max(0, m.top + ph - y0), fill: 'rgba(158,60,40,0.08)' }));
    svg.appendChild(elSvg('rect', { x: m.left, y: m.top, width: pw, height: ph, fill: 'none', stroke: 'rgba(28,25,23,0.14)', 'stroke-width': 1 }));

    // Zero axes
    svg.appendChild(elSvg('line', { x1: x0, y1: m.top, x2: x0, y2: m.top + ph, stroke: 'rgba(28,25,23,0.36)', 'stroke-width': 1.1, 'stroke-dasharray': '4,3' }));
    svg.appendChild(elSvg('line', { x1: m.left, y1: y0, x2: m.left + pw, y2: y0, stroke: 'rgba(28,25,23,0.36)', 'stroke-width': 1.1, 'stroke-dasharray': '4,3' }));

    // Corner quadrant labels
    const q = opts.quadrants || {};
    const qStyle = { 'font-size': 10, 'font-weight': 600, 'font-family': 'var(--font-sans)' };
    if (q.tl) svg.appendChild(elSvg('text', Object.assign({ x: m.left + 6, y: m.top + 13, fill: '#1b5e3f' }, qStyle), q.tl));
    if (q.tr) svg.appendChild(elSvg('text', Object.assign({ x: m.left + pw - 6, y: m.top + 13, 'text-anchor': 'end', fill: '#57534e' }, qStyle), q.tr));
    if (q.bl) svg.appendChild(elSvg('text', Object.assign({ x: m.left + 6, y: m.top + ph - 6, fill: '#9a5b13' }, qStyle), q.bl));
    if (q.br) svg.appendChild(elSvg('text', Object.assign({ x: m.left + pw - 6, y: m.top + ph - 6, 'text-anchor': 'end', fill: '#9e3c28' }, qStyle), q.br));

    // Axis ticks
    const xTicks = [-Math.round(maxAbsX * 0.7), 0, Math.round(maxAbsX * 0.7)];
    xTicks.forEach(tv => {
      const tx = xOf(tv);
      const lbl = tv === 0 ? '0' : `${tv > 0 ? '+' : ''}${tv}${opts.xUnit || ''}`;
      svg.appendChild(elSvg('text', { x: tx, y: m.top + ph + 13, 'text-anchor': 'middle', fill: '#78716c', 'font-size': 10, 'font-family': 'var(--font-mono)' }, lbl));
    });
    const yTicks = [Math.round(maxAbsY * 0.7), 0, -Math.round(maxAbsY * 0.7)];
    yTicks.forEach(tv => {
      const ty = yOf(tv);
      const lbl = tv === 0 ? '0' : `${tv > 0 ? '+' : ''}${tv}`;
      svg.appendChild(elSvg('text', { x: m.left - 6, y: ty + 3.5, 'text-anchor': 'end', fill: '#78716c', 'font-size': 10, 'font-family': 'var(--font-mono)' }, lbl));
    });

    // Axis titles & meta badge
    if (opts.yTitle) {
      svg.appendChild(elSvg('text', { x: m.left, y: 14, fill: '#57534e', 'font-size': 10.5, 'font-weight': 600 }, opts.yTitle));
    }
    if (opts.meta) {
      const mTxt = [opts.meta.kind, opts.meta.freq].filter(Boolean).join(' · ');
      svg.appendChild(elSvg('text', { x: m.left + pw, y: 14, 'text-anchor': 'end', fill: '#78716c', 'font-size': 10, 'font-family': 'var(--font-mono)' }, mTxt));
    }
    if (opts.xTitle) {
      svg.appendChild(elSvg('text', { x: m.left + pw / 2, y: h - 7, 'text-anchor': 'middle', fill: '#57534e', 'font-size': 10.5 }, opts.xTitle));
    }

    // Plot points with clean non-overlapping label placement (avoiding corner labels & sibling dots)
    const placed = [];
    const sortedPts = pts.slice().sort((a, b) => a.x - b.x);
    sortedPts.forEach(p => {
      const cx = xOf(p.x);
      const cy = yOf(p.y);
      const r = p.radius || 6.5;
      const g = elSvg('g', { style: 'cursor:pointer' });
      g.appendChild(elSvg('circle', { cx, cy, r: r + 2.5, fill: p.color || '#16425b', 'fill-opacity': 0.16 }));
      g.appendChild(elSvg('circle', { cx, cy, r, fill: p.color || '#16425b', stroke: '#fbf9f4', 'stroke-width': 1.8 }));

      // Candidate positions: right, above, left, below — pick first with zero collision
      const cands = [
        { lx: cx + r + 7, ly: cy - 3, anchor: 'start' },
        { lx: cx, ly: cy - r - 18, anchor: 'middle' },
        { lx: cx - r - 7, ly: cy - 3, anchor: 'end' },
        { lx: cx, ly: cy + r + 14, anchor: 'middle' },
      ];
      // If near bottom edge (close to bottom quadrant text), prefer placing label ABOVE the dot
      if (cy > m.top + ph - 48) {
        cands.unshift({ lx: cx + r + 7, ly: cy - 16, anchor: 'start' });
      }
      // If near right edge, avoid right placement
      if (cx > m.left + pw - 95) {
        cands.unshift({ lx: cx - r - 7, ly: cy - 3, anchor: 'end' });
      }

      const boxOf = c => {
        const bw = 78, bh = 24;
        const x1 = c.anchor === 'end' ? c.lx - bw : (c.anchor === 'middle' ? c.lx - bw / 2 : c.lx);
        return { x1, x2: x1 + bw, y1: c.ly - 10, y2: c.ly + bh - 10 };
      };
      const overlaps = (a, b) => !(a.x2 < b.x1 - 4 || a.x1 > b.x2 + 4 || a.y2 < b.y1 - 3 || a.y1 > b.y2 + 3);
      const inBounds = b => b.x1 >= m.left + 2 && b.x2 <= m.left + pw - 2 && b.y1 >= m.top + 18 && b.y2 <= m.top + ph - 18;

      let chosen = cands[0];
      for (const c of cands) {
        const b = boxOf(c);
        const hitsDot = sortedPts.some(o => o !== p && Math.abs(xOf(o.x) - (b.x1 + b.x2) / 2) < 42 && Math.abs(yOf(o.y) - (b.y1 + b.y2) / 2) < 18);
        if (inBounds(b) && !hitsDot && !placed.some(pb => overlaps(b, pb))) {
          chosen = c;
          break;
        }
      }
      const finalBox = boxOf(chosen);
      placed.push(finalBox);

      g.appendChild(elSvg('text', { x: chosen.lx, y: chosen.ly, 'text-anchor': chosen.anchor, fill: '#1c1917', 'font-size': 11, 'font-weight': 700, 'font-family': 'var(--font-mono)' }, p.label));
      if (p.subLabel) {
        g.appendChild(elSvg('text', { x: chosen.lx, y: chosen.ly + 11.5, 'text-anchor': chosen.anchor, fill: '#57534e', 'font-size': 9.8, 'font-family': 'var(--font-mono)' }, p.subLabel));
      }
      if (p.tooltipHtml) {
        g.addEventListener('mouseenter', evt => showTooltip(evt, p.tooltipHtml));
        g.addEventListener('mousemove', evt => showTooltip(evt, p.tooltipHtml));
        g.addEventListener('mouseleave', hideTooltip);
      }
      svg.appendChild(g);
    });

    el.appendChild(svg);
  }

  const ChartsApi = {
    PALETTE,
    renderLineChart,
    renderStackedBarChart,
    renderGroupedBarChart,
    renderBarChart,
    renderRangeBandChart,
    renderLedgerBars,
    renderWaterfallChart,
    renderDepreciationCliffChart,
    renderBullwhipChart,
    renderQuadrantScatter,
  };
  global.MonitorCharts = ChartsApi;
  global.Charts = ChartsApi;
})(window);
