"use strict";

const DASH = ["", "18 9", "7 7", "1 6", "20 7 3 7", "34 8"];
const TONE = ["#f4efe4", "#e6dccb", "#d6c8b0", "#c8b493", "#b8a07a", "#a88c64"];
const $ = (id) => document.getElementById(id);

let D;
const S = { case: null, phase: "start", inspect: null, lines: true, scan: null, best: null, hl: null, reveal: false, seen: new Set() };
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const glide = () => ({ block: "nearest", behavior: still() ? "auto" : "smooth" });
let run = 0;

fetch("data/results.json")
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then((d) => { D = d; init(); })
  .catch(() => {
    $("plate-kind").textContent = "Could not load data/results.json. Reload the page to try again.";
  });

const fmt = (x, n = 2) => Number(x).toFixed(n);
const cand = (id) => D.candidates.find((c) => c.id === id);
const caseData = () => D.results.cases.find((c) => c.id === S.case);
const view = (id) => D.views.find((v) => v.id === id);

function viewWords(id) {
  const v = view(id);
  if (v.elevation >= 90) return "straight down";
  const el = v.elevation === 0 ? "level" : `${v.elevation}° above level`;
  const az = v.azimuth === 0 ? "perpendicular to the finger"
    : v.azimuth === 90 ? "along the finger" : `turned ${v.azimuth}° from the side`;
  return `${el}, ${az}`;
}
const viewCode = (id) => { const v = view(id); return v.elevation >= 90 ? "elev 90°" : `elev ${v.elevation}°  azim ${v.azimuth}°`; };

function pathD(lines, scale = 1000, off = [0, 0]) {
  return lines.map((pts) => "M" + pts.map(([x, y]) => `${((x - off[0]) * scale).toFixed(1)} ${((y - off[1]) * scale).toFixed(1)}`).join("L")).join("");
}

function init() {
  const ids = D.results.cases.map((c) => c.id);
  S.case = ids[1] || ids[0];
  const pick = $("case-pick");
  ids.forEach((id, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.setAttribute("role", "radio"); b.dataset.case = id;
    b.textContent = `Ring ${String.fromCharCode(65 + i)}`;
    b.addEventListener("click", () => { S.case = id; reset(); });
    b.addEventListener("keydown", (e) => {
      const k = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!k) return;
      e.preventDefault();
      const next = ids[(ids.indexOf(S.case) + k + ids.length) % ids.length];
      S.case = next; reset();
      pick.querySelector(`[data-case="${next}"]`).focus();
    });
    pick.appendChild(b);
  });
  buildStrip();
  buildMatrix();
  buildMethod();
  $("chart").addEventListener("click", (e) => {
    const h = e.target.closest(".hit");
    if (!h) return;
    S.inspect = S.inspect === h.dataset.view ? null : h.dataset.view; draw();
    $("plate").scrollIntoView(glide());
  });
  orbit();
  graduate();
  const rs = $("step-result");
  rs.addEventListener("pointerover", (e) => {
    const id = e.target.closest("[data-cand]")?.dataset.cand || null;
    if (id !== S.hl) { S.hl = id; draw(); }
  });
  rs.addEventListener("pointerleave", () => { if (S.hl) { S.hl = null; draw(); } });
  Object.keys(D.plausible_sets).forEach((k) => D.views.forEach((v) => { if (v.elevation < 90) new Image().src = `data/disagreement/${k}/${v.id}.png`; }));
  $("toggle-lines").addEventListener("change", (e) => { S.lines = e.target.checked; draw(); });
  $("go").addEventListener("click", advance);
  $("reset").addEventListener("click", () => { reset(); $("go").focus(); });
  draw();
}

function buildStrip() {
  const v = D.baseline_view, w = D.windows[v];
  const strip = $("cand-strip");
  const size = Math.max(w[1] - w[0], w[3] - w[2]);
  D.candidates.forEach((c, i) => {
    const fig = document.createElement("figure");
    const svg = `<svg viewBox="0 0 1000 1000" role="img" aria-label="Side outline, ${fmt(c.setting_height)} mm clearance"><path d="${pathD(D.outlines[v][c.id], 1000 / size, [w[2], w[0]])}" stroke="${TONE[i]}" fill="${TONE[i]}" stroke-dasharray="${DASH[i].split(" ").map((n) => n * 2.6).join(" ")}"/></svg>`;
    fig.innerHTML = `${svg}<figcaption>${fmt(c.setting_height)} mm</figcaption>`;
    fig.tabIndex = 0; fig.dataset.cand = c.id;
    const on = () => { S.hl = c.id; draw(); }, off = () => { if (S.hl === c.id) { S.hl = null; draw(); } };
    fig.addEventListener("pointerenter", on); fig.addEventListener("focus", on);
    fig.addEventListener("pointerleave", off); fig.addEventListener("blur", off);
    strip.appendChild(fig);
  });
}

function buildMatrix() {
  const m = $("matrix");
  const az = [...new Set(D.views.filter((v) => v.elevation < 90).map((v) => v.azimuth))];
  const el = [...new Set(D.views.filter((v) => v.elevation < 90).map((v) => v.elevation))].reverse();
  m.innerHTML = `<span class="h">elev \\ azim</span>` + az.map((a) => `<span class="h col">${a}°</span>`).join("");
  el.forEach((e) => {
    m.insertAdjacentHTML("beforeend", `<span class="h">${e}°</span>`);
    az.forEach((a) => {
      const id = D.views.find((v) => v.elevation === e && v.azimuth === a).id;
      const b = document.createElement("button");
      b.type = "button"; b.dataset.view = id;
      b.addEventListener("click", () => { S.inspect = S.inspect === id ? null : id; draw(); $("plate").scrollIntoView(glide()); });
      m.appendChild(b);
    });
  });
}

// Two dials: camera height seen from the side, and camera side seen from above (band horizontal).
function glyph(v) {
  const rad = (d) => d * Math.PI / 180;
  const el = Math.min(v.elevation, 90), ex = 3 + 17 * Math.cos(rad(el)), ey = 21 - 17 * Math.sin(rad(el));
  let g = `<path class="g-arc" d="M20 21 A17 17 0 0 0 3 4"/><line class="g-base" x1="1" y1="21" x2="22" y2="21"/>`;
  g += `<line class="g-ray" x1="3" y1="21" x2="${ex.toFixed(1)}" y2="${ey.toFixed(1)}"/><circle class="g-cam" cx="${ex.toFixed(1)}" cy="${ey.toFixed(1)}" r="2.4"/>`;
  g += `<circle class="g-arc" cx="40" cy="12" r="9"/><line class="g-base" x1="29" y1="12" x2="51" y2="12"/>`;
  if (v.elevation < 90) {
    const ax = 40 + 9 * Math.cos(rad(v.azimuth)), ay = 12 - 9 * Math.sin(rad(v.azimuth));
    g += `<circle class="g-cam" cx="${ax.toFixed(1)}" cy="${ay.toFixed(1)}" r="2.4"/>`;
  } else g += `<circle class="g-cam" cx="40" cy="12" r="2.4"/>`;
  return g;
}

function drawChart(c) {
  const W = 680, H = 300, L = 60, R = 12, T = 18, B = 44, pad = 34;
  const pts = D.views.filter((v) => v.elevation < 90);
  const els = [...new Set(pts.map((v) => v.elevation))];
  const azs = [...new Set(pts.map((v) => v.azimuth))];
  const dodge = (v) => (azs.indexOf(v.azimuth) - (azs.length - 1) / 2) * 9;
  const ymax = 16;
  const x = (e) => L + pad + (e - els[0]) / (els[els.length - 1] - els[0]) * (W - L - R - 2 * pad);
  const y = (v) => H - B - v / ymax * (H - T - B);
  const sc = c.selection.scores_mm2, sel = c.selection.chosen;
  const revealed = S.phase === "revealed";
  let g = "";
  for (let t = 0; t <= 15; t += 5) {
    g += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text class="tick" x="${L - 8}" y="${y(t) + 4}" text-anchor="end">${t}</text>`;
  }
  els.forEach((e) => {
    const vs = pts.filter((v) => v.elevation === e).map((v) => sc[v.id]);
    g += `<rect class="span" x="${x(e) - 24}" width="48" y="${y(Math.max(...vs)) - 9}" height="${y(Math.min(...vs)) - y(Math.max(...vs)) + 18}" rx="9"/>`;
    g += `<text class="tick" x="${x(e)}" y="${H - B + 20}" text-anchor="middle">${e}°</text>`;
  });
  g += `<text class="axis" x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle">camera height above level</text>`;
  g += `<text class="axis" x="14" y="${y(ymax / 2)}" transform="rotate(-90 14 ${y(ymax / 2)})" text-anchor="middle">mm² per pair</text>`;
  pts.forEach((v) => {
    const tie = revealed && c.posthoc_second_view[v.id].remaining > 1;
    const cls = (v.id === sel && S.phase !== "start") || v.id === S.best ? "pt chosen" : tie ? "pt tie" : "pt";
    const tip = `${viewCode(v.id)}: ${fmt(sc[v.id], 1)} mm²${revealed ? (tie ? ", would leave a tie" : ", would settle this ring") : ""}`;
    const cx = x(v.elevation) + dodge(v), cy = y(sc[v.id]);
    g += `<g class="hit" data-view="${v.id}"><title>${tip}</title><circle class="${cls}${v.id === S.inspect || v.id === S.scan ? " on" : ""}${S.scan && !S.seen.has(v.id) ? " wait" : ""}" cx="${cx}" cy="${cy}" r="4.5"/><circle cx="${cx}" cy="${cy}" r="10" fill="transparent"/></g>`;
  });
  if (S.phase !== "start") {
    const v = view(sel);
    const cx = x(v.elevation) + dodge(v);
    g += `<line class="lead" x1="${cx + 8}" y1="${y(sc[sel])}" x2="${x(v.elevation) + 40}" y2="${y(sc[sel])}"/><text class="note" x="${x(v.elevation) + 46}" y="${y(sc[sel]) + 4}">chosen: ${viewCode(sel)}, ${fmt(sc[sel], 1)} mm², the side photo</text>`;
  }
  $("chart-key").innerHTML = `<span><svg viewBox="0 0 12 12"><circle class="pt" cx="6" cy="6" r="4.5"/></svg>one camera position; azimuth 0° to 90° runs left to right within each height</span>${revealed ? `<span><svg viewBox="0 0 12 12"><circle class="pt tie" cx="6" cy="6" r="4.5"/></svg>would leave a tie for this ring</span>` : ""}`;
  $("chart").innerHTML = g;
  const lo = Math.min(...Object.values(sc)), hi = Math.max(...Object.values(sc));
  $("chart-cap").textContent = `Scores run from ${fmt(lo, 1)} mm² (steep angles) to ${fmt(hi, 1)} mm² (level). The photo straight down scores 0 because all six outlines coincide.${revealed ? " Hollow marks: a second photo from there would have left two neighbouring candidates tied for this ring." : ""}`;
}

function buildMethod() {
  const r = D.results, s = r.summary, c0 = r.cases[0];
  const ranked = Object.entries(c0.selection.scores_mm2).sort((a, b) => b[1] - a[1]);
  const lo = D.candidates[0].setting_height, hi = D.candidates[D.candidates.length - 1].setting_height;
  const sens = D.sensitivity;
  const sensLine = Object.entries(sens).map(([k, v]) => {
    const f = k.split("_")[1];
    const ch = [...new Set(Object.values(v.chosen))].map(viewCode).join(", ");
    return `at ${fmt(v.px_mm)} mm per pixel (${f}× coarser) the selector still chose ${ch}; the two-photo methods left an average of ${fmt(v.summary.selected.mean_remaining, 2)} candidates and a mean worst-case error of ${fmt(v.summary.selected.mean_worst_tied_error)} mm`;
  }).join("; ");
  const resolvingEls = (() => {
    const ok = D.views.filter((v) => v.elevation < 90 && r.cases.every((c) => c.posthoc_second_view[v.id].remaining === 1));
    return Math.max(...ok.map((v) => v.elevation));
  })();
  $("method-body").innerHTML = `
    <p><strong>Finding.</strong> The selector chose ${viewWords(c0.selection.chosen)}, which is the plain side photo. Across the three held-out rings it gave the same answer as asking for a side photo: one candidate left, mean height error ${fmt(s.selected.mean_height_error)} mm against ${fmt(s.fixed_side.mean_height_error)} mm for the side photo. The top view alone left all ${D.candidates.length} candidates (${fmt(lo)} to ${fmt(hi)} mm). In this test the selector confirms the obvious instruction rather than improving on it. Checked afterwards, any second photo taken ${resolvingEls}° or less above level, from any side, would also have settled all three rings.</p>
    <ol>
      <li><strong>Interpret the top view.</strong> Each candidate's predicted silhouette is compared with the observed one inside a window around the setting (1 − intersection over union). Candidates within ${D.tolerances.interpret_tolerance} of the best stay plausible. From above, every candidate scores 0, so all ${D.candidates.length} remain.</li>
      <li><strong>Choose the next view.</strong> For each of the 30 unused camera positions, the selector counts the pixels where each pair of plausible candidates disagrees and averages over pairs. Every view uses the same orthographic scale (${fmt(D.frame_mm / D.mask_px, 3)} mm per pixel), so scores are areas in mm² and a tighter crop cannot inflate them. The top three were ${ranked.slice(0, 3).map(([v, x]) => `${viewCode(v)} (${fmt(x, 1)} mm²)`).join(", ")}. The selector receives candidate IDs and predicted masks only; it has no way to read the held-out rings.</li>
      <li><strong>Reveal and combine.</strong> Only after the choice is logged does the evaluator release the held-out ring's silhouette from that angle. Mismatch is summed over both photos; candidates within ${D.tolerances.combine_tolerance} of the best are reported as tied. The fixed side photo goes through the same rule with the same two-photo budget.</li>
    </ol>
    <p><strong>Sensitivity.</strong> With coarser masks, ${sensLine}.</p>
    <p><strong>Registration check</strong> (added after the main result). ${regLine()}</p>
    <p><strong>Between candidates</strong> (added after the main result). ${subLine()}</p>
    <p><strong>Reproducibility.</strong> The results on this page are read from <code>results.json</code>. Each push reruns <code>python -m omv.evaluate</code> from the committed masks, fails if the recomputed file differs by a byte, runs the test suite, and only then deploys. Rendering is separate and needs no Blender.</p>
    <p><strong>Limits.</strong> Everything here is synthetic: known camera pose, orthographic projection, fixed scale, clean silhouettes, and a candidate library that contains only the height parameter. The top view is perfectly ambiguous only because the projection is orthographic; a real phone photo carries perspective and shading cues. In-plane registration error is tested above; error in the camera's angle is not. With one unknown that moves the stone straight up, a level side view is the expected winner, so this run tests the selector more than it tests the side photo.</p>`;
}

function subLine() {
  const m = D.results.summary.selected, t = D.results.registration_check.trials;
  const mean = t.reduce((a, x) => a + x.subgrid_error, 0) / t.length;
  const grid = t.reduce((a, x) => a + x.worst_tied_error, 0) / t.length;
  return `The candidates sit ${fmt(D.candidates[1].setting_height - D.candidates[0].setting_height)} mm apart, so picking one can never be closer than the grid allows. Matching cost grows roughly linearly with height error, which is the setting for equiangular (V-shaped) interpolation, a standard sub-pixel step in stereo matching. Fitting s(h) = a|h − d| + c through the three lowest combined mismatches and reading off the vertex d uses the scores only, never the truth. It cuts the mean error from ${fmt(m.mean_height_error, 3)} to ${fmt(m.mean_subgrid_error, 3)} mm on the three rings, and from ${fmt(grid, 3)} to ${fmt(mean, 3)} mm across the ${t.length} registration trials (worst ${fmt(Math.max(...t.map((x) => x.subgrid_error)), 3)} mm, growing with the shift). Three rings is a small test, and the rule was chosen after seeing the main result.`;
}

function regLine() {
  const t = D.results.registration_check.trials;
  const sh = t.filter((x) => x.kind === "shift"), ro = t.filter((x) => x.kind === "rotation");
  const mags = (k) => [...new Set(t.filter((x) => x.kind === k).map((x) => x.magnitude))];
  const px = D.frame_mm / D.mask_px, sm = mags("shift"), rm = mags("rotation");
  const all = t.every((x) => x.plausible_after_top === D.candidates.length && x.chosen === D.baseline_view
    && x.fixed_side_tied.join() === x.selected_tied.join() && x.selected_tied.length === 1);
  const flips = sh.filter((x) => !x.same_answer);
  const vertical = flips.every((x) => x.param[0] === 0);
  const worst = Math.max(...t.map((x) => x.worst_tied_error));
  return `Every observed silhouette of a ring was shifted by ${sm[0]} to ${sm[sm.length - 1]} px (${fmt(sm[0] * px)} to ${fmt(sm[sm.length - 1] * px)} mm) in four directions, or rotated by up to ±${rm[rm.length - 1]}°, and the unchanged pipeline ran again (${t.length} trials). ${all ? "In every trial the top view still left all six candidates, the selector still chose the side view, and both two-photo methods agreed on a single candidate. " : ""}Rotations ${ro.every((x) => x.same_answer) ? "never changed the answer" : "changed some answers"}. Shifts changed it in ${flips.length} of ${sh.length} trials${vertical ? ", all of them vertical" : ""}: the answer moved to the other candidate bracketing the true height, and the worst error rose to ${fmt(worst)} mm. The held-out rings sit near the middle of a ${fmt(D.candidates[1].setting_height - D.candidates[0].setting_height)} mm grid step, so a ${fmt(px)} mm shift is enough to change which neighbour wins, and the method still reports a single answer when it does. Both methods always moved together, so this tests the two-photo answer, not the selector against the side photo.`;
}

async function advance() {
  S.inspect = null;
  if (S.phase === "start") {
    if (!still() && !(await scan())) return;
    S.phase = "chosen";
  } else if (S.phase === "chosen") {
    S.phase = "revealed"; S.reveal = !still(); S.grow = !still();
  }
  draw();
  $("go").hidden ? $("reset").focus() : $("go").focus();
}

// Replays the selector's pass over the 30 candidate photos: each prediction in turn, best so far kept.
function scan() {
  const token = ++run, sc = caseData().selection.scores_mm2;
  // Steep to level, so the running best climbs; >= keeps the view-order tie-break of the real selector.
  const order = D.views.filter((v) => v.elevation < 90).map((v) => v.id).reverse();
  $("go").disabled = true; S.seen.clear();
  return new Promise((done) => {
    let i = 0;
    const step = () => {
      if (token !== run) return done(false);
      if (i === order.length) { S.scan = S.best = null; $("go").disabled = false; return done(true); }
      S.scan = order[i++]; S.seen.add(S.scan);
      if (!S.best || sc[S.scan] >= sc[S.best]) S.best = S.scan;
      draw();
      setTimeout(step, 70);
    };
    step();
  });
}

// Combined mismatch per candidate after both photos: how far the answer is ahead, against the tie tolerance.
function margin(c) {
  const sc = c.methods.selected.scores, tol = D.tolerances.combine_tolerance;
  const ids = D.candidates.map((x) => x.id), best = Math.min(...ids.map((id) => sc[id]));
  const max = Math.max(...ids.map((id) => sc[id]));
  const pct = (x) => `${(100 * x / max).toFixed(2)}%`;
  const runner = Math.min(...ids.filter((id) => sc[id] > best + tol).map((id) => sc[id]));
  const rows = ids.map((id) => {
    const won = sc[id] <= best + tol;
    return `<div class="mm-row${won ? " won" : ""}${S.hl === id ? " hl" : ""}" data-cand="${id}"><span class="num">${fmt(cand(id).setting_height)}</span><span class="mm-track"><i style="width:${pct(sc[id])}"></i></span><span class="num">${fmt(sc[id], 3)}</span></div>`;
  }).join("");
  const grow = S.grow ? " grow" : "";
  S.grow = false;
  return `<div class="mm${grow}" aria-label="Combined mismatch for each candidate">
    <span class="k">Combined mismatch after both photos, by candidate clearance in mm (lower fits better)</span>
    <div class="mm-rows" style="--band-l:${pct(best)};--band-w:${pct(tol)}">${rows}</div>
    <p class="fine">The answer leads the next candidate by ${fmt(runner - best, 3)}; anything within ${tol} of the best would have counted as a tie (shaded). ${flip(c)}</p>
    <p class="fine">Between candidates (added after the main result): fitting a V through the three lowest mismatches puts the clearance at <span class="num">${fmt(c.methods.selected.subgrid_height, 3)}&nbsp;mm</span>, ${fmt(c.methods.selected.subgrid_error, 3)} mm from the truth.</p>
  </div>`;
}

function flip(c) {
  const t = D.results.registration_check.trials.filter((x) => x.case === c.id && x.kind === "shift" && !x.same_answer);
  if (!t.length) return "No shift in the registration check below changed this ring's answer.";
  const n = Math.min(...t.map((x) => x.magnitude));
  return `In the registration check below, shifting the photos ${n} px (${fmt(n * D.frame_mm / D.mask_px)} mm) vertically was enough to change this ring's answer.`;
}

// Comparator furniture: millimetre graduations on the crosshair (inside the scaled stage, so they
// match the image scale) and a protractor ring that turns to read the camera azimuth at the index.
function graduate() {
  const u = 1000 / D.frame_mm;
  let g = "";
  for (let k = 1; k <= D.frame_mm; k++) {
    const d = k * u / 2, len = k % 10 === 0 ? 16 : k % 2 === 0 ? 10 : 5;
    [500 + d, 500 - d].forEach((x) => {
      g += `<line x1="${x}" y1="${500 - len}" x2="${x}" y2="${500 + len}"/><line x1="${500 - len}" y1="${x}" x2="${500 + len}" y2="${x}"/>`;
    });
  }
  $("graduations").innerHTML = g;
  const cx = 500, cy = 512, R = 478;
  let r = `<circle cx="${cx}" cy="${cy}" r="${R}"/>`;
  for (let a = 0; a < 360; a += 2.5) {
    const len = a % 30 === 0 ? 22 : a % 10 === 0 ? 13 : a % 5 === 0 ? 8 : 4;
    const t = a * Math.PI / 180, s = Math.sin(t), c = -Math.cos(t);
    r += `<line x1="${(cx + R * s).toFixed(1)}" y1="${(cy + R * c).toFixed(1)}" x2="${(cx + (R - len) * s).toFixed(1)}" y2="${(cy + (R - len) * c).toFixed(1)}"${a % 30 ? "" : ' class="major"'}/>`;
    if (a % 30 === 0) r += `<text x="${(cx + (R - 40) * s).toFixed(1)}" y="${(cy + (R - 40) * c + 5).toFixed(1)}" transform="rotate(${a} ${(cx + (R - 40) * s).toFixed(1)} ${(cy + (R - 40) * c).toFixed(1)})">${a}</text>`;
  }
  $("dial-ring").innerHTML = r;
}

function reset() {
  run++;
  S.phase = "start"; S.inspect = S.scan = S.best = null; S.reveal = false; S.seen.clear();
  $("go").disabled = false;
  draw();
}

// Drag the plate (or use arrow keys on it) to move the camera between the 31 positions.
function orbit() {
  const plate = $("plate");
  const azs = [...new Set(D.views.filter((v) => v.elevation < 90).map((v) => v.azimuth))];
  const els = [...new Set(D.views.map((v) => v.elevation))].sort((a, b) => a - b);
  let az = azs[0], drag = null;
  const current = () => view(S.inspect || (S.phase === "start" ? D.overhead_view : caseData().selection.chosen));
  const move = (dEl, dAz) => {
    if (S.scan) return;
    const v = current();
    if (v.elevation < 90) az = v.azimuth;
    else if (dAz) { dEl = -1; dAz = 0; } // from straight down, a sideways step drops to the first tilted row
    const e = els[Math.max(0, Math.min(els.length - 1, els.indexOf(v.elevation) + dEl))];
    az = azs[Math.max(0, Math.min(azs.length - 1, azs.indexOf(az) + dAz))];
    const next = D.views.find((x) => x.elevation === e && (e >= 90 || x.azimuth === az));
    if (next.id !== v.id) { S.inspect = next.id; draw(); }
  };
  const keys = (e) => {
    const k = { ArrowUp: [1, 0], ArrowDown: [-1, 0], ArrowRight: [0, 1], ArrowLeft: [0, -1] }[e.key];
    if (e.key === "Escape" && S.inspect) { S.inspect = null; draw(); return; }
    if (!k) return;
    e.preventDefault(); move(...k);
  };
  plate.addEventListener("keydown", keys);
  $("chart").addEventListener("keydown", keys);
  plate.addEventListener("pointerdown", (e) => {
    drag = { x: e.clientX, y: e.clientY, id: e.pointerId };
    plate.classList.add("dragging");
  });
  plate.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const step = 34, dx = e.clientX - drag.x, dy = drag.y - e.clientY;
    if (Math.abs(dx) >= step) { plate.setPointerCapture(e.pointerId); move(0, Math.sign(dx)); drag.x += Math.sign(dx) * step; }
    if (e.pointerType === "mouse" && Math.abs(dy) >= step) { plate.setPointerCapture(e.pointerId); move(Math.sign(dy), 0); drag.y -= Math.sign(dy) * step; }
  });
  const end = () => { drag = null; plate.classList.remove("dragging"); };
  plate.addEventListener("pointerup", end); plate.addEventListener("pointercancel", end);
}

function draw() {
  const c = caseData();
  const sel = c.selection.chosen;
  const vId = S.scan || S.inspect || (S.phase === "start" ? D.overhead_view : sel);
  const observed = vId === D.overhead_view || S.phase === "revealed";
  const post = S.inspect && S.phase === "revealed" ? c.posthoc_second_view[S.inspect] : null;
  const lit = S.phase !== "revealed" ? null : post ? post.tied : [c.methods.selected.best];

  document.querySelectorAll("#case-pick button").forEach((b) => {
    const on = b.dataset.case === S.case;
    b.setAttribute("aria-checked", on); b.tabIndex = on ? 0 : -1;
  });

  const img = $("render");
  if (observed) {
    const src = `renders/${S.case}/${vId}.webp`;
    img.alt = `Synthetic render of the held-out ring, ${viewWords(vId)}`;
    if (!img.src.endsWith(src)) {
      img.classList.add("off");
      img.onload = () => { if (img.src.endsWith(src)) img.classList.remove("off"); };
      img.src = src;
    } else if (img.complete) img.classList.remove("off");
  } else {
    img.classList.add("off"); img.alt = "";
  }

  const diff = $("diff");
  const showDiff = (S.scan || S.phase !== "start") && vId !== D.overhead_view;
  diff.hidden = !showDiff;
  if (showDiff) {
    const url = `url(data/disagreement/${c.plausible_key}/${vId}.png)`;
    diff.style.webkitMaskImage = url; diff.style.maskImage = url;
    diff.style.opacity = observed ? 0.3 : 1;
  }

  const lines = $("lines");
  lines.classList.toggle("hidden", !S.lines);
  const keep = S.hl ? [S.hl] : lit;
  const stagger = S.reveal && !S.hl;
  lines.innerHTML = D.candidates.map((cd, i) => {
    const d = pathD(D.outlines[vId][cd.id]);
    const cls = !keep || stagger ? "" : keep.includes(cd.id) ? " win" : " dim";
    return `<path class="halo${cls}" d="${d}" stroke-dasharray="${DASH[i]}" data-cand="${cd.id}"/><path class="${cls.trim()}" d="${d}" stroke="${TONE[i]}" stroke-dasharray="${DASH[i]}" data-cand="${cd.id}"/>`;
  }).join("");
  if (stagger) {
    // The reveal drops candidates in order of their combined mismatch, worst first, then marks the answer.
    S.reveal = false;
    const order = Object.entries(c.methods.selected.scores).sort((a, b) => b[1] - a[1]).map(([id]) => id);
    requestAnimationFrame(() => requestAnimationFrame(() => order.forEach((id, k) => {
      lines.querySelectorAll(`[data-cand="${id}"]`).forEach((el) => {
        el.style.transitionDelay = `${300 + k * 170}ms`;
        el.classList.add(keep.includes(id) ? "win" : "dim");
      });
    })));
  }
  document.querySelectorAll("#cand-strip figure").forEach((f) => f.classList.toggle("hl", f.dataset.cand === S.hl));

  const score = c.selection.scores_mm2[vId];
  $("plate-kind").textContent = S.scan ? "Selector scoring each possible second photo" : observed
    ? (vId === D.overhead_view ? "Customer's top-down photo (synthetic render)" : "Withheld photo (synthetic render)")
    : "Prediction from the six candidates";
  $("plate-view").textContent = viewCode(vId);
  $("glyph").innerHTML = glyph(view(vId));
  $("dial-ring").style.transform = `rotate(${view(vId).elevation < 90 ? -view(vId).azimuth : 0}deg)`;
  $("plate-note").textContent = S.scan
    ? `${fmt(score, 1)} mm² here; best so far ${viewCode(S.best)}, ${fmt(c.selection.scores_mm2[S.best], 1)} mm²`
    : S.hl ? `Candidate ${fmt(cand(S.hl).setting_height)} mm`
    : vId === D.overhead_view
    ? (S.lines ? "All six candidate outlines coincide" : "")
    : S.phase === "revealed" && !S.inspect
      ? `Bright outline: closest candidate, ${fmt(c.methods.selected.best_height)} mm`
      : post
        ? (post.remaining === 1
          ? `This photo would also settle it: ${fmt(cand(post.best).setting_height)} mm (bright outline)`
          : `This photo would leave ${post.tied.map((id) => fmt(cand(id).setting_height)).join(" and ")} mm tied (bright)`)
        : `${S.inspect ? "Inspecting. " : ""}Blue: candidates disagree here, ${fmt(score, 1)} mm² mean per pair`;
  $("plate-caption").textContent = `${$("plate-kind").textContent}, ${viewWords(vId)}.`;

  const go = $("go");
  go.hidden = S.phase === "revealed";
  const stage = S.scan ? 1 : { start: 1, chosen: 2, revealed: 4 }[S.phase];
  document.querySelectorAll("#pipe li").forEach((li, i) => {
    li.className = i < stage ? "done" : i === stage ? "now" : "";
    li.toggleAttribute("aria-current", i === stage);
  });
  go.textContent = S.scan ? "Scoring 30 positions" : S.phase === "start" ? "Choose the next view" : "Reveal the withheld photo";
  $("reset").hidden = S.phase === "start" && !S.scan;

  const ch = $("step-choice");
  ch.hidden = S.phase === "start";
  if (!ch.hidden) {
    const ranked = Object.entries(c.selection.scores_mm2).sort((a, b) => b[1] - a[1]);
    const second = ranked[1];
    const tie = c.selection.tied.length > 1 ? ` Tied within ${D.tolerances.view_tie_tolerance_mm2} mm²: ${c.selection.tied.map(viewCode).join(", ")}.` : "";
    ch.innerHTML = `<span class="k">Chosen next view</span>
      <p><strong>${viewWords(sel)}</strong> <span class="num">(${viewCode(sel)})</span>. <span class="swatch"></span>Predicted disagreement ${fmt(c.selection.scores_mm2[sel], 1)} mm² per pair, the highest of 30 positions; next best ${viewCode(second[0])} at ${fmt(second[1], 1)} mm².${tie}
      ${sel === D.baseline_view ? " This is the same angle as the fixed side photo." : ""}</p>`;
  }

  const rs = $("step-result");
  rs.hidden = S.phase !== "revealed";
  if (!rs.hidden) {
    const row = (label, m, cls = "") => {
      const o = c.methods[m];
      const n = o.remaining;
      const left = n === D.candidates.length ? `all ${n}` : `${n}`;
      const ans = n > 1 ? "undecided" : `${fmt(o.best_height)} mm`;
      const err = n > 1 ? `up to ${fmt(o.worst_tied_error)}` : fmt(o.height_error);
      const views = o.views.filter((v) => v !== D.overhead_view).map(viewCode).join("");
      return `<tr class="${cls}"><td>${label}${views ? `<span class="v num">${views}</span>` : ""}</td><td class="n">${left}</td><td class="n">${ans}</td><td class="n">${err}</td></tr>`;
    };
    rs.innerHTML = `<p><span class="k">True clearance, held out until now</span><span class="truth">${fmt(c.true_height)} mm</span></p>
      <table class="cmp"><thead><tr><th>Photos</th><th>Candidates left</th><th>Answer</th><th>Error, mm</th></tr></thead><tbody>
      ${row("Top only", "overhead_only")}${row("Top + side photo", "fixed_side")}${row("Top + chosen view", "selected", "sel")}</tbody></table>
      ${margin(c)}
      <p class="fine">${sel === D.baseline_view ? "The selector picked the side photo itself, so the last two rows used the same photo and agree." : ""} The faded outlines are the candidates that lost. Select any angle in the grid below to see how that photo would have decided.</p>`;
  }

  document.querySelectorAll("#matrix button").forEach((b) => {
    const id = b.dataset.view, sc = c.selection.scores_mm2[id];
    const max = Math.max(...Object.values(c.selection.scores_mm2));
    const w = Math.round(12 + 80 * sc / max);
    b.style.setProperty("--w", `${w}%`);
    b.classList.toggle("hot", w > 55);
    b.classList.toggle("chosen", S.phase !== "start" && id === sel);
    b.classList.toggle("scan", id === S.scan);
    b.classList.toggle("wait", !!S.scan && !S.seen.has(id));
    b.classList.toggle("base", id === D.baseline_view);
    const post = c.posthoc_second_view[id];
    const left = S.phase === "revealed" && post.remaining > 1;
    b.classList.toggle("left2", left);
    b.setAttribute("aria-pressed", S.inspect === id);
    b.textContent = fmt(sc, 1);
    b.setAttribute("aria-label", `${viewWords(id)}: ${fmt(sc, 1)} mm²${S.phase === "revealed" ? `, would leave ${post.remaining} candidate${post.remaining > 1 ? "s" : ""}` : ""}`);
  });
  drawChart(c);
  $("matrix-key").textContent = S.phase === "revealed"
    ? "Outlined: the selector's choice. \"side\": the fixed side photo. Corner notch: a second photo from that angle would have left more than one candidate tied for this ring."
    : "Outlined after the choice: the selector's pick. \"side\": the fixed side photo.";
}
