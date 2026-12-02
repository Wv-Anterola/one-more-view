"use strict";

const DASH = ["", "18 9", "7 7", "1 6", "20 7 3 7", "34 8"];
const TONE = ["#f4efe4", "#e6dccb", "#d6c8b0", "#c8b493", "#b8a07a", "#a88c64"];
const $ = (id) => document.getElementById(id);

let D;
const S = { case: null, phase: "start", inspect: null, lines: true };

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
      b.addEventListener("click", () => { S.inspect = S.inspect === id ? null : id; draw(); $("plate").scrollIntoView({ block: "nearest", behavior: "smooth" }); });
      m.appendChild(b);
    });
  });
}

function buildMethod() {
  const r = D.results, s = r.summary, c0 = r.cases[0];
  const ranked = Object.entries(c0.selection.scores_mm2).sort((a, b) => b[1] - a[1]);
  const lo = D.candidates[0].setting_height, hi = D.candidates[D.candidates.length - 1].setting_height;
  const sens = D.sensitivity;
  const sensLine = Object.entries(sens).map(([k, v]) => {
    const f = k.split("_")[1];
    const ch = [...new Set(Object.values(v.chosen))].join(", ");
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
    <p><strong>Limits.</strong> Everything here is synthetic: known camera pose, orthographic projection, fixed scale, clean silhouettes, and a candidate library that contains only the height parameter. The top view is perfectly ambiguous only because the projection is orthographic; a real phone photo carries perspective and shading cues, and real photos carry pose error. With one unknown that moves the stone straight up, a level side view is the expected winner, so this run tests the selector more than it tests the side photo.</p>`;
}

function advance() {
  if (S.phase === "start") S.phase = "chosen";
  else if (S.phase === "chosen") S.phase = "revealed";
  S.inspect = null;
  draw();
}

function reset() {
  S.phase = "start"; S.inspect = null;
  draw();
}

function draw() {
  const c = caseData();
  const sel = c.selection.chosen;
  const vId = S.inspect || (S.phase === "start" ? D.overhead_view : sel);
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
  const showDiff = S.phase !== "start" && vId !== D.overhead_view;
  diff.hidden = !showDiff;
  if (showDiff) {
    const url = `url(data/disagreement/${c.plausible_key}/${vId}.png)`;
    diff.style.webkitMaskImage = url; diff.style.maskImage = url;
    diff.style.opacity = observed ? 0.3 : 1;
  }

  const lines = $("lines");
  lines.classList.toggle("hidden", !S.lines);
  lines.innerHTML = D.candidates.map((cd, i) => {
    const d = pathD(D.outlines[vId][cd.id]);
    const cls = !lit ? "" : lit.includes(cd.id) ? " win" : " dim";
    return `<path class="halo${cls}" d="${d}" stroke-dasharray="${DASH[i]}"/><path class="${cls.trim()}" d="${d}" stroke="${TONE[i]}" stroke-dasharray="${DASH[i]}"/>`;
  }).join("");

  const score = c.selection.scores_mm2[vId];
  $("plate-kind").textContent = observed
    ? (vId === D.overhead_view ? "Customer's top-down photo (synthetic render)" : "Withheld photo (synthetic render)")
    : "Prediction from the six candidates";
  $("plate-view").textContent = viewCode(vId);
  $("plate-note").textContent = vId === D.overhead_view
    ? (S.lines ? "All six candidate outlines coincide" : "")
    : S.phase === "revealed" && !S.inspect
      ? `Bright outline: closest candidate, ${fmt(c.methods.selected.best_height)} mm`
      : post
        ? (post.remaining === 1
          ? `This photo would also settle it: ${fmt(cand(post.best).setting_height)} mm (bright outline)`
          : `This photo would leave ${post.tied.map((id) => fmt(cand(id).setting_height)).join(" and ")} mm tied (bright)`)
        : `${S.inspect ? "Inspecting. " : ""}Blue: candidates disagree here, ${fmt(score, 1)} mm² mean per pair`;
  $("plate-caption").textContent = `${$("plate-kind").textContent}, ${viewWords(vId)}.`;

  const go = $("go");
  go.hidden = S.phase === "revealed";
  go.textContent = S.phase === "start" ? "Choose the next view" : "Reveal the withheld photo";
  $("reset").hidden = S.phase === "start";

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
      <p class="fine">${sel === D.baseline_view ? "The selector picked the side photo itself, so the last two rows used the same photo and agree." : ""} The faded outlines are the candidates that lost. Select any angle in the grid below to see how that photo would have decided.</p>`;
  }

  document.querySelectorAll("#matrix button").forEach((b) => {
    const id = b.dataset.view, sc = c.selection.scores_mm2[id];
    const max = Math.max(...Object.values(c.selection.scores_mm2));
    const w = Math.round(12 + 80 * sc / max);
    b.style.setProperty("--w", `${w}%`);
    b.classList.toggle("hot", w > 55);
    b.classList.toggle("chosen", S.phase !== "start" && id === sel);
    b.classList.toggle("base", id === D.baseline_view);
    const post = c.posthoc_second_view[id];
    const left = S.phase === "revealed" && post.remaining > 1;
    b.classList.toggle("left2", left);
    b.setAttribute("aria-pressed", S.inspect === id);
    b.textContent = fmt(sc, 1);
    b.setAttribute("aria-label", `${viewWords(id)}: ${fmt(sc, 1)} mm²${S.phase === "revealed" ? `, would leave ${post.remaining} candidate${post.remaining > 1 ? "s" : ""}` : ""}`);
  });
  $("matrix-key").textContent = S.phase === "revealed"
    ? "Outlined: the selector's choice. \"side\": the fixed side photo. Hatched: a second photo from that angle would have left more than one candidate tied for this ring."
    : "Outlined after the choice: the selector's pick. \"side\": the fixed side photo.";
}
