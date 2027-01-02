(function () {
  "use strict";
  const ME_SRC = (document.currentScript || {}).src || "";
  const C = window.Content, K = window.Calc, $ = s => document.querySelector(s);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safe = u => /^https?:\/\//.test(u || "") ? esc(u) : "#";
  const TIERS = Object.keys(C.tiers);

  /* ---------- 이 기기에만 저장 ---------- */
  const KEY = "ourfirsthome.v1", DEF = { move: "", wed: "", cash: "", limit: "", goals: [], fav: {}, done: {}, events: [], cost: null, place: null, cmp: [], asked: false };
  let me = Object.assign({}, DEF);
  try { me = Object.assign({}, DEF, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) { /* 저장이 막힌 브라우저 */ }
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(me)); } catch (e) { toast("이 브라우저에서는 저장할 수 없어요."); } };

  let data = { notices: [], at: null }, st = null, loadFail = false;
  const view = { line: { r: "dongtan", t: "", m: "36", s: "short", q: "" }, price: { r: "dongtan", t: "j", k: "", s: "many", q: "" }, page: 1, tab: {}, more: false, pick: false, at: null, pin: null, list: { q: "", tier: "", type: "", kind: "", status: "live", sort: "near" } };
  const now = () => new Date();

  /* ---------- 불러오기 ---------- */
  /* 카카오톡처럼 옛 화면을 붙들고 있는 앱에서도, 열 때마다 새 화면이 나왔는지 확인하고 있으면 한 번만 다시 엽니다. 저장한 내 정보는 그대로입니다. */
  const MY = new URLSearchParams((ME_SRC.split("?")[1] || "")).get("v");
  async function newest() {
    if (!MY || view.pick || document.querySelector("dialog[open]") || /^(INPUT|SELECT|TEXTAREA)$/.test((document.activeElement || {}).tagName)) return false;
    try {
      const r = await fetch(`version.json?t=${Date.now()}`, { cache: "no-store" }), v = r.ok && (await r.json()).v;
      if (!/^\w{6,20}$/.test(v || "") || v === MY || new URLSearchParams(location.search).get("v") === v) return false;
      location.replace(location.pathname + "?v=" + v + location.hash); return true;
    } catch (e) { return false; }
  }
  async function load(manual) {
    const before = st && st.at;
    try {
      if (window.__DATA__) { data = window.__DATA__.notices; st = window.__DATA__.status; }
      else {
        const g = f => fetch(`data/${f}.json?t=${Date.now()}`, { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
        const b = await g("status");
        if (!data.at || b.at !== data.seen) { const a = await g("notices"); data = a; data.seen = b.at; }
        data.notices.forEach(n => { if (n.doubt) n.start = n.end = null; });   /* 믿기 어려운 날짜는 화면 어디에도 쓰지 않습니다. */
        /* 마감한 지 6개월이 지난 공고는 빼되, 또 나올 만한 가까운 임대 단지만 기록으로 남깁니다. */
        data.notices = data.notices.filter(n => !n.end || n.end.slice(0, 10) >= ago(180) || again(n));
        st = b;
      }
      loadFail = false;
    } catch (e) { loadFail = true; }
    if (manual || (st && st.at) !== before || loadFail) render(true);
    if (manual) toast(loadFail ? "불러오지 못했어요. 인터넷 연결을 확인해 주세요." : st.at !== before ? "새 조회 결과를 불러왔어요." : st.state === "seed" ? "아직 자동 수집을 시작하지 않은 상태예요." : "지금 보는 내용이 가장 최근 조회 결과예요.");
  }

  /* ---------- 표시 도구 ---------- */
  const WD = "일월화수목금토";
  const YEAR = () => K.kday(now()).slice(0, 4);
  const date = (d, t) => { if (!d) return ""; const x = d.slice(0, 10), y = x.slice(0, 4) === YEAR() ? "" : x.slice(0, 4) + "년 ", w = WD[new Date(x + "T00:00:00Z").getUTCDay()]; return `${y}${+x.slice(5, 7)}월\u00a0${+x.slice(8, 10)}일\u2060(${w})${t && d.length > 10 ? " " + d.slice(11, 16) : ""}`; };
  const full = d => date(d, true);
  const ym = s => s ? `${s.slice(0, 4)}년 ${+s.slice(5, 7)}월` : "";
  const stamp = s => s ? date(K.kday(new Date(s))) + " " + new Date(new Date(s).getTime() + 324e5).toISOString().slice(11, 16) : "기록 없음";
  const D = n => n === 0 ? "D-day" : n > 0 ? "D-" + n : "D+" + -n;
  const span2 = (a, b) => !a ? "" : !b || a === b ? full(a) : `<span class="nw">${full(a)}</span> ~ <span class="nw">${full(b)}</span>`;
  const range = r => !r ? null : (r[0] === r[1] ? K.won(r[0]) : `${K.won(r[0]).replace(/ /g, "\u00a0")}\u00a0~ ${K.won(r[1]).replace(/ /g, "\u00a0")}`);
  const dd = (v, c) => v ? `<dd class="${c || ""}">${v}</dd>` : `<dd class="no">미확인</dd>`;
  const ago = d => K.kday(new Date(+now() - d * 864e5));
  /* 가까운 임대 가운데 다시 나올 만한 곳: LH는 1년 안에 모집했던 유형, 민간임대는 아직 입주 전인 단지. */
  const again = n => /^(dongtan|near)$/.test(n.tier) && (n.type === "private_rent" ? (n.moveIn || "") >= ago(0).slice(0, 7) : n.org === "LH" && !isSale(n) && !/영구임대|고령자|장애인/.test(n.title) && (n.end || "") >= ago(365));
  const isSale = n => /sale|officetel/.test(n.type) || n.type === "hope" && !!n.price;
  const S = n => K.status(n, now());
  const tname = t => (C.types[t] || C.types.other).n;
  const CITY = /가평|고양|과천|광명|구리|군포|김포|남양주|동두천|부천|성남|수원|시흥|안산|안성|안양|양주|양평|여주|연천|오산|용인|의왕|의정부|이천|파주|평택|포천|하남|화성/;
  const CITY_NAME = c => c + (/가평|양평|연천/.test(c) ? "군" : "시");
  const place = n => {
    if (n.vacancy.kind === "pick") { const c = ((n.units[0] || {}).address || "").match(/([가-힣]+)(시|군)(?![가-힣])/); return c ? `${c[1]}${c[2]}${n.unitRows > n.unitCount ? " 등 경기" : ""}` : C.tiers[n.tier]; }
    const u = n.units.find(x => x.tier === n.tier) || {};
    const s = [u.address, ...(n.places || []), u.complex, n.basis === "title" ? "" : n.basisText].filter(Boolean).sort((a, b) => /[가-힣]시/.test(b) - /[가-힣]시/.test(a))[0] || "";
    const city = (s + " " + n.title).match(CITY);
    if (!/[가-힣](시|군)/.test(s) && city) return CITY_NAME(city[0]);
    const m = s.match(/(?:경기도?\s*)?([가-힣]+시)?\s*(?:[가-힣]+구\s*)?([가-힣]+(?:읍|면|동|구))?/);
    const a = [m && m[1] && m[1].replace("특례시", "시"), m && m[2]].filter(Boolean).join(" ");
    return a || C.tiers[n.tier];
  };
  const all = () => data.notices, lives = () => all().filter(n => K.live(S(n).key));
  const V = n => n.vacancy.kind;
  const byEnd = (a, b) => (a.end || "9").localeCompare(b.end || "9");
  const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5 4.2 12.9a4.9 4.9 0 0 1 7-6.9l.8.8.8-.8a4.9 4.9 0 0 1 7 6.9z"/></svg>';
  const heart = n => `<button class="heart" data-act="fav" data-id="${esc(n.id)}" aria-pressed="${!!me.fav[n.id]}" aria-label="관심 저장: ${esc(n.title)}">${HEART}</button>`;

  function badges(n) {
    const s = S(n), k = V(n), f = K.fresh(n, now()), o = [];
    o.push(`<span class="b ${s.urgent ? "due" : s.key === "open" || s.key === "soon" ? "open" : ""}">${s.text}</span>`);
    if (k) o.push(`<span class="b ${k}">${C.kinds[k].tag}</span>`);
    if (f && K.live(s.key)) o.push(`<span class="b new">${f}</span>`);
    if (K.live(s.key) && !(n.checks || []).length) o.push('<span class="b warn">공고문 확인 필요</span>');
    if (n.correction && !n.superseded) o.push('<span class="b">정정 공고</span>');
    return `<div class="badges">${o.join("")}</div>`;
  }
  /* 'D-4'만으로는 시작인지 마감인지 알 수 없어, 항상 말로 씁니다. */
  const later = d => d <= 0 ? "오늘" : d === 1 ? "내일" : `${d}일 뒤`, remain = d => d <= 0 ? "오늘까지" : d === 1 ? "내일까지" : `${d}일 남음`;
  function when(n) {
    const s = S(n);
    if (s.key === "soon") return ["접수 시작", `${date(n.start, true)} <span class="nw go">${later(s.d)}</span>`];
    if (n.end) return ["접수 마감", `${date(n.end, true)}${K.live(s.key) ? ` <em class="nw">${remain(s.d)}</em>` : ""}`];
    return ["접수", K.first(n) ? `선착순 <span class="nw">${date(n.posted)} 안내</span>` : ""];
  }
  /* 이번 조회에서 다시 확인하지 못한 공고는 그 사실을 적습니다. */
  const old = n => { const h = st && st.at && n.checked ? (new Date(st.at) - new Date(n.checked)) / 36e5 : 0; return h >= 1 && K.live(S(n).key) ? `<br>마지막 확인 ${stamp(n.checked)}` : ""; };
  /* 제목에 대상이 적힌 공고. 숨기지 않고, 공가 숫자에서만 빼고 이유를 적습니다. */
  const WHO = [[/창업/, "창업하는 분"], [/장애인/, "장애인"], [/기숙사/, "대학생·청년"], [/고령자/, "고령자"], [/다자녀/, "다자녀 가구"], [/영구임대/, "수급자 등"], [/국가유공/, "국가유공자"], [/일자리연계/, "일자리 조건에 맞는 분"]];
  const who = n => (WHO.find(x => x[0].test(n.title)) || [])[1] || "";
  const stale = n => !n.end && K.live(S(n).key) && (n.posted || "") < K.kday(new Date(+now() - 30 * 864e5));
  const side = n => /창업|장애인|고령자|국가유공/.test(n.title) ? `${who(n)} 대상` : stale(n) ? "오래된 공고라 끝났을 수 있어요" : "";
  /* 같은 집도 LH는 평균가, 청약홈은 최고가로 적습니다. 무엇인지 밝혀 씁니다. */
  const plabel = n => !n.price ? "분양가" : n.id.startsWith("AH-") ? "최고 분양가" : n.id.startsWith("LH-") ? "평균 분양가" : "분양가";
  const cash = n => isSale(n) ? n.price && `${plabel(n)} ${range(n.price)}` : n.deposit || n.rent ? [n.deposit && `보증금 ${range(n.deposit)}`, n.rent && `월 ${range(n.rent)}`].filter(Boolean).join(", ") + (n.repPrice ? " (대표)" : "") : "";
  function card(n) {
    const s = S(n), w = when(n), u = n.unitCount && n.units.some(x => x.tier === n.tier && (x.supply || x.recruit));
    const meta = [esc(place(n)), esc(tname(n.type)), u && `<span class="nw">${n.unitCount.toLocaleString()}호</span>`, who(n) && `<span class="nw who">${esc(who(n))} 대상</span>`].filter(Boolean).join(" · ");
    return `<article class="card n">${badges(n)}${heart(n)}<h3 class="clamp"><a href="#/n/${encodeURIComponent(n.id)}">${esc(n.title)}</a></h3>
      <p class="meta">${meta}</p><p class="key">${w[1] ? `<b>${w[0].slice(3) || "접수"}</b> ${w[1]}` : "접수 기간 미확인"}</p>
      ${cash(n) ? `<p class="cash">${cash(n)}</p>` : ""}${far(n) || old(n) ? `<p class="meta">${far(n)}${old(n)}</p>` : ""}</article>`;
  }
  /* 긴 목록은 나눠서 넘깁니다. 휴대폰은 한 줄에 하나라 5건, 두 줄로 보이는 넓은 화면은 빈칸이 안 생기게 8건입니다. */
  const wide = matchMedia("(min-width:600px)");
  wide.addEventListener && wide.addEventListener("change", () => { if (last !== null && $(".pager")) { view.page = 1; render(); } });
  function paged(a, draw) {
    const PER = wide.matches ? 8 : 5, last = Math.max(1, Math.ceil(a.length / PER)), p = view.page = Math.min(Math.max(1, view.page || 1), last);
    const nav = last < 2 ? "" : `<nav class="pager" aria-label="페이지"><button data-act="pg" data-v="${p - 1}"${p === 1 ? " disabled" : ""} aria-label="이전 페이지">이전</button>${Array.from({ length: last }, (_, i) => i + 1).filter(i => last < 6 || i === 1 || i === last || Math.abs(i - p) < 2).map((i, k, l) => `${k && i - l[k - 1] > 1 ? "<span>…</span>" : ""}<button data-act="pg" data-v="${i}"${i === p ? ' aria-current="page"' : ""} aria-label="${i}페이지">${i}</button>`).join("")}<button data-act="pg" data-v="${p + 1}"${p === last ? " disabled" : ""} aria-label="다음 페이지">다음</button></nav>`;
    return `<div class="stack cols">${a.slice((p - 1) * PER, p * PER).map(draw).join("")}</div>${nav}`;
  }
  function tabs(id, list) {
    const t = list.filter(x => x[2]), cur = t.find(x => x[0] === view.tab[id]) || t[0];
    return `<div class="tabsec"><div class="tabbar" role="tablist">${t.map(x => `<button role="tab" data-act="tab" data-k="${id}" data-v="${x[0]}" aria-selected="${x === cur}">${x[1]}</button>`).join("")}</div><div role="tabpanel" class="stack mt8">${cur[2]}</div></div>`;
  }
  const row = n => { const s = S(n), go = s.key === "soon"; return `<a class="row ${go ? "start" : "end"}" href="#/n/${encodeURIComponent(n.id)}"><div class="left"><small>${go ? "시작" : "마감"}</small><strong>${go ? later(s.d) : remain(s.d)}</strong></div><div><p class="clamp">${esc(n.title)}</p><small>${esc(place(n))} · ${date(go ? n.start : n.end, true)}</small></div></a>`; };

  /* ---------- 조회 상태: '없음'과 '실패'를 섞지 않기 ---------- */
  function health() {
    if (loadFail || !st) return { k: "fail", t: "공고를 불러오지 못했어요", d: "공고가 없다는 뜻이 아니에요. 잠시 후 다시 시도해 주세요." };
    const src = st.sources || [], good = src.filter(s => s.state === "ok" || s.state === "partial"), bad = src.filter(s => s.state === "fail" || s.state === "nokey");
    if (st.state === "seed") return { k: "seed", t: "자동 수집 시작 전", d: `${stamp(st.at)}에 확인한 공식 자료예요. 서버를 배포하면 매시간 갱신돼요.` };
    const age = (now() - new Date(st.at)) / 36e5, late = age > 1.5 ? ` 마지막 조회가 ${Math.floor(age)}시간 전이라 최신이 아닐 수 있어요.` : "";
    if (st.state === "fail") return { k: "fail", t: "최근 조회에 실패했어요", d: `공고가 없다는 뜻이 아니에요. ${stamp(st.lastSuccess)}에 확인한 공고를 보여드려요.` };
    if (bad.length) return { k: "partial", t: `${src.length}곳 중 ${good.length}곳만 조회했어요`, d: `${stamp(st.at)} · 확인 못 한 곳: ${bad.map(s => s.name).join(", ")}${late}` };
    const half = src.filter(s => s.state === "partial");
    if (half.length) return { k: "partial", t: `${src.length}곳 중 ${half.length}곳은 일부만 조회했어요`, d: `${stamp(st.at)} · 일부만: ${half.map(s => s.name).join(", ")}. 전에 확인한 공고는 그대로 보여요.${late}` };
    return { k: age > 1.5 ? "partial" : "ok", t: `${src.length}곳 모두 조회했어요`, d: stamp(st.at) + late };
  }
  function none(what, extra) {
    const h = health();
    const msg = { ok: "조회한 범위에서 확인되지 않았습니다.", partial: "조회에 성공한 기관에서는 확인되지 않았습니다. 나머지 기관은 아직 알 수 없어요.", fail: "조회에 실패해 공고가 있는지 알 수 없습니다.", seed: "확인한 공식 자료 범위에서는 없었습니다." }[h.k];
    return `<div class="note"><b>${esc(what)}</b>${msg}${extra || ""}</div>`;
  }

  /* ---------- 홈: 아이콘 메뉴 + 넘기는 배너 + 바로가기. 긴 내용은 각 페이지로 ---------- */
  const leftAll = n => /^(left|extra|pick)$/.test(V(n)), isLeft = n => leftAll(n) && !side(n), isNew = n => !!K.fresh(n, now());
  const TG = { newly: ["신혼부부 주택", ["newlywed_buy", "newlywed_jeonse", "hope"]], sale: ["분양 주택", ["public_sale", "private_sale", "officetel"]] };
  const typeHit = (n, t) => TG[t] ? TG[t][1].includes(n.type) : n.type === t;
  const P = { // 32칸 그림: l 선, a 강조색, b 바탕색
    vac: '<path class="b" d="M5 15 16 5l11 10v12H5z"/><path class="a" d="M12 17h8v10h-8z"/><path class="l" d="M3 16 16 4l13 12M6 14v13h20V14M12 27V17h8v10M17.5 22h.1"/>',
    fresh: '<path class="b" d="M7 4h13l6 6v18H7z"/><path class="a" d="m16 11 1.8 3.7 4 .6-2.9 2.8.7 4L16 20.200l-3.6 1.900.7-4-2.900-2.8 4-.6z"/><path class="l" d="M20 4H7v24h19V10zM20 4v6h6"/>',
    wait: '<path class="b" d="M4 9h24v5a2.5 2.5 0 0 0 0 5v5H4v-5a2.5 2.5 0 0 0 0-5z"/><path class="a" d="M4 9h7v15H4v-5a2.5 2.5 0 0 0 0-5z"/><path class="l" d="M4 9h24v5a2.5 2.5 0 0 0 0 5v5H4v-5a2.5 2.5 0 0 0 0-5zM11 9v15M16 14h7M16 19h5"/>',
    map: '<path class="b" d="m4 9 8-3 8 3 8-3v17l-8 3-8-3-8 3z"/><path class="l" d="m4 9 8-3 8 3 8-3v17l-8 3-8-3-8 3zM12 6v17M20 20v6"/><path class="a l" d="M20 20s-5-4.600-5-8a5 5 0 0 1 10 0c0 3.400-5 8-5 8z"/>',
    newly: '<circle class="b" cx="11.5" cy="19" r="7.5"/><path class="a" d="m11.5 11.5-3-3.5 1.5-3h3l1.5 3z"/><path class="l" d="M19 12.300a7.5 7.5 0 1 1-2.4 12.100M11.5 11.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15zM11.5 11.5l-3-3.5 1.5-3h3l1.5 3z"/>',
    happy: '<path class="b" d="M5 12h9v16H5z"/><path class="a" d="M14 4h13v24H14z"/><path class="l" d="M14 28V4h13v24M14 12H5v16M3 28h26M18.5 9h.1M22.5 9h.1M18.5 14h.1M22.5 14h.1M18.5 19h.1M22.5 19h.1M9.5 17h.1M9.5 22h.1M20.5 28v-4"/>',
    youth: '<path class="b" d="M8 15v7c2 3 14 3 16 0v-7"/><path class="a" d="M16 6 2 12.5 16 19l14-6.5z"/><path class="l" d="M16 6 2 12.5 16 19l14-6.5zM8 15.5V22c2 3 14 3 16 0v-6.5M28.5 13.5V22"/>',
    sale: '<circle class="a" cx="11" cy="12" r="7"/><path class="l" d="M11 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 17l11 11M22 23l3-3M9.5 10.5h.1"/>',
    tel: '<path class="a" d="M10 4 6 6c-1 8 7 19 16 20l4-4-6-5-3 2c-3-1.5-5-4-6-7l3-3z"/><path class="l" d="M10 4 6 6c-1 8 9 20 17 21l4-4-6-5-3 2c-3-1.5-5-4-6-7l2.5-3z"/>',
    soon: '<circle class="a" cx="16" cy="17" r="11"/><path class="l" d="M16 6a11 11 0 1 0 0 22 11 11 0 0 0 0-22zM16 11v6l4 3M13 3h6"/>',
    won: '<circle class="a" cx="16" cy="16" r="11"/><path class="l" d="M16 5a11 11 0 1 0 0 22 11 11 0 0 0 0-22zM10.5 12l2.5 8.5L16 13l3 7.5 2.5-8.5M9.5 16h13"/>',
    cmp: '<path class="b" d="M4 9h10v18H4z"/><path class="a" d="M18 5h10v22H18z"/><path class="l" d="M4 9h10v18H4zM18 5h10v22H18zM7 14h4M7 19h4M21 10h4M21 15h4M21 20h4"/>',
    types: '<path class="b" d="M5 5h9v9H5zM18 18h9v9h-9z"/><path class="a" d="M18 5h9v9h-9zM5 18h9v9H5z"/><path class="l" d="M5 5h9v9H5zM18 5h9v9h-9zM5 18h9v9H5zM18 18h9v9h-9z"/>'
  };
  const ico = k => `<svg class="ico" viewBox="0 0 32 32" aria-hidden="true">${P[k]}</svg>`;
  const order = (a, b) => S(a).d - S(b).d || TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier);
  const vacs = () => lives().filter(isLeft).sort((a, b) => TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier) || byEnd(a, b));
  const closing = () => lives().filter(n => S(n).key === "open" && n.end && S(n).d <= 7).sort(order), opening = () => lives().filter(n => S(n).key === "soon" && S(n).d <= 7).sort(order);

  function slides() {
    const o = [], put = (k, tag, a, m) => a.slice(0, m).forEach(n => o.some(x => x.n.id === n.id) || o.push({ k, tag, n }));
    put("left", "공가·남은 집", vacs().filter(n => n.end || K.first(n)), 3); put("due", "곧 마감", closing(), 2); put("start", "곧 접수 시작", opening(), 2);
    if (!o.length) return `<div class="note">${none("지금 알려드릴 공고").replace(/^<div class="note">|<\/div>$/g, "")}</div>`;
    return `<div class="ban" role="group" aria-label="먼저 볼 공고"><div class="slides" tabindex="0">${o.map(({ k, tag, n }) => { const s = S(n), go = s.key === "soon"; return `<a class="sl ${k}" href="#/n/${encodeURIComponent(n.id)}"><span class="tag">${tag}</span><b class="clamp">${esc(n.title.replace(/^\s*\[[^\]]*\]\s*/, ""))}</b><span>${esc(place(n))} · ${isSale(n) ? "분양" : "임대"}</span><strong>${go ? `${date(n.start)} 접수 시작, ${later(s.d)}` : n.end ? `${date(n.end)} 마감, ${remain(s.d)}` : "선착순, 전화로 확인"}</strong></a>`; }).join("")}</div>${o.length > 1 ? `<button class="cnt" data-act="next" aria-label="다음 공고 보기"><span id="cnt">1</span> / ${o.length}<i aria-hidden="true"></i></button>` : ""}</div>`;
  }
  function home() {
    const L = lives(), h = health(), un = h.k === "fail" && !L.length, c = f => L.filter(f).length;
    const tile = (k, t, n, a) => `<button data-act="${a[0]}" data-v="${a[1] || ""}"><span class="pic">${ico(k)}${n || un ? `<i class="${k === "vac" ? "hot" : ""}">${un ? "?" : n}<span class="vh">건</span></i>` : ""}</span>${t}</button>`;
    return `<h1 class="vh">우리의 첫 집 홈</h1>
      <div class="menu">${tile("vac", "공가", c(isLeft), ["page", "vac"])}${tile("fresh", "전체 공고", lives().length, ["find"])}${tile("wait", "예비 모집", c(n => V(n) === "wait"), ["kind", "wait"])}${tile("map", "지도", 0, ["tomap"])}
        ${tile("newly", "신혼부부", c(n => typeHit(n, "newly")), ["type", "newly"])}${tile("happy", "행복주택", c(n => n.type === "happy"), ["type", "happy"])}${tile("youth", "청년 주택", c(n => n.type === "youth"), ["type", "youth"])}${tile("sale", "분양", c(n => typeHit(n, "sale")), ["type", "sale"])}</div>
      <h2 class="lab">동탄에서 가까운 순</h2>
      <div class="rail" role="group" aria-label="지역으로 찾기">${TIERS.map(t => `<button data-act="region" data-v="${t}"><b>${un ? "?" : c(n => n.tier === t)}</b><span>${C.tiers[t]}</span></button>`).join("")}</div>
      ${slides()}
      <div class="quick"><button data-act="page" data-v="price">${ico("won")}전월세 시세</button><button data-act="page" data-v="soon">${ico("soon")}마감·시작</button><button data-act="cmpgo">${ico("cmp")}한눈에 비교</button><button data-act="page" data-v="types">${ico("types")}모든 유형</button></div>
      <div class="stat ${h.k}"><a href="#/sites"><span class="dot"></span><b>${esc(h.t)}</b><small>${esc(h.d)}</small></a><button class="more" data-act="refresh">새로고침</button></div>
      <p class="foot">공공기관 사이트가 아닌 개인 웹앱이에요. 신청 전에 공식 공고문을 꼭 확인하세요.</p>`;
  }
  const BACK = '<button class="back" data-act="back">← 뒤로</button>';
  function vacPage() {
    const v = vacs(), d = v.filter(n => n.tier === "dongtan").length, o = lives().filter(n => leftAll(n) && side(n)), p = past();
    /* 곧 입주하는 가까운 민간임대. 남은 집이 있는지는 공개되지 않아, 모집 중 숫자에는 넣지 않고 전화번호와 함께 보여 줍니다. */
    const ask = p.filter(x => x.n.type === "private_rent" && x.n.moveIn <= K.kday(new Date(+now() + 180 * 864e5)).slice(0, 7));
    const near = ask.length ? `<h2 class="lab">곧 입주하는 가까운 임대 단지</h2><p class="sub">모집은 끝났지만 계약이 안 된 집이 있을 수 있어요. 남은 집이 있는지 전화로 확인하세요.</p><div class="card">${ask.map(prow).join("")}</div>` : "";
    const now1 = `${v.length ? `<div class="rows">${v.map(vrow).join("")}</div>` : none("모집 중인 공가·남은 집 공고")}${d ? "" : `<p class="sub">동탄에서 모집 중인 공고는 조회한 범위에서 확인되지 않았습니다.${p.length ? " ‘최근 단지’를 보고 전화로 물어보세요." : ""}</p>`}
      <button class="btn soft full" data-act="page" data-v="line">동탄 임대 단지 대기자 수 보기</button>
      ${near}<div class="btns"><button class="btn soft" data-act="vacmap">지도에서 보기</button><button class="btn ghost" data-act="page" data-v="call">전화로 물어보기</button></div>`;
    return `${BACK}<h1>공가·남은 집</h1><p class="sub">공고에 적힌 말로 찾아요. 실제로 비어 있는지는 꼭 확인하세요.</p>
      ${tabs("vac", [["now", `모집 중 ${v.length}`, now1], ["past", `최근 단지 ${p.length}`, pastBox()], ["etc", `확인 ${o.length}`, o.length ? `<p class="sub">대상이 따로 정해졌거나 끝났을 수 있어 숫자에서 뺐어요.</p><div class="rows">${o.map(vrow).join("")}</div>` : ""], ["pri", "전월세", `<p class="sub">집주인이나 부동산이 내놓은 집은 허용된 자동 연동 방법이 없어 직접 모으지 못해요. 아래에서 ‘동탄’을 검색하세요.</p><button class="btn soft full" data-act="page" data-v="price">먼저 전월세 시세 확인하기</button><div class="lk">${C.links[2][1].map(lk).join("")}</div><div class="card"><h3>계약 전에 꼭 보세요</h3><ul class="mt8"><li>· 등기부등본의 집주인과 계약하는 사람이 같은지</li><li>· 집에 걸린 대출(근저당)이 많지 않은지</li><li>· 전세보증금 반환보증에 가입할 수 있는지</li></ul></div>`]])}`;
  }
  function callPage() {
    return `${BACK}<h1>공가 문의</h1><p class="sub">지금 몇 집이 비었는지 실시간으로 보여주는 공개 자료는 찾지 못했어요. 남은 수는 계속 바뀌니 전화로 물어보는 게 가장 빨라요.</p>
      <div class="lk mt"><a href="tel:16001004">LH 콜센터<small>1600-1004</small></a><a href="tel:15880466">GH 콜센터<small>1588-0466</small></a>${C.vacLinks.map(lk).join("")}</div>
      <div class="card mt"><h2>이렇게 물어보세요</h2><p class="mt8">“동탄이나 화성 쪽에 지금 바로 계약할 수 있는 공가나 잔여세대가 있나요? 예비신혼부부도 신청할 수 있나요?”</p></div>
      ${past().length ? `<button class="btn soft full mt" data-act="pastgo">최근 남은 집이 나왔던 단지 ${past().length}곳</button>` : ""}`;
  }
  function soonPage() {
    const box = (t, d, a, w) => `<p class="sub">${t}. ${d}.</p><div>${a.length ? `<div class="rows">${a.map(row).join("")}</div>` : none(w)}</div>`;
    return `${BACK}<h1>마감·시작</h1>${tabs("soon", [["end", `곧 마감 ${closing().length}`, box("곧 마감해요", "지금 신청할 수 있어요", closing(), "7일 안에 마감하는 공고")], ["start", `곧 시작 ${opening().length}`, box("곧 접수를 시작해요", "아직 신청할 수 없어요. 미리 준비하세요", opening(), "7일 안에 시작하는 공고")]])}`;
  }
  function typesPage() {
    return `${BACK}<h1>모든 유형</h1>${tabs("types", C.groups.map(([g, ts], i) => ["g" + i, g, `<div class="types">${ts.map(typeCard).join("")}</div>${i ? "" : recommend()}`]))}`;
  }
  /* 한 번 남은 집이 나온 단지는 다시 나올 수 있어, 마감된 뒤에도 문의처와 함께 남깁니다. */
  function past() {
    const g = new Map(), name = n => n.org === "LH" && !isSale(n) ? `LH ${n.tier === "dongtan" ? "동탄" : "병점·화성·오산"} ${tname(n.type)}` : n.title.replace(/\[[^\]]*\]/g, "").replace(/\s*\([^)]*(차|취소분|BL|블록)[^)]*\)/g, "").replace(/\s*불법행위\s*재공급/, "").trim();
    all().filter(n => !K.live(S(n).key) && S(n).key !== "check" && !n.cancelled && !n.superseded && /^(dongtan|near)$/.test(n.tier) && (V(n) === "left" && (n.end || "") >= ago(180) || again(n))).sort((a, b) => (b.end || "").localeCompare(a.end || "")).forEach(n => { const k = name(n); g.has(k) ? g.get(k).ns.push(n) : g.set(k, { k, n, ns: [n] }); });
    return [...g.values()].sort((a, b) => TIERS.indexOf(a.n.tier) - TIERS.indexOf(b.n.tier) || isSale(a.n) - isSale(b.n) || b.n.end.localeCompare(a.n.end));
  }
  const tel = n => (String(n.contact).match(/\d{2,4}-?\d{3,4}-?\d{4}|\d{4}-?\d{4}/) || [""])[0];
  const prow = ({ k, n, ns }) => { const r = (n.title.match(/\((\d+)(?:회)?차\)/) || [])[1], t = tel(n); return `<div class="past"><div><a href="#/n/${encodeURIComponent(n.id)}">${esc(k)}</a><small>${esc(place(n))} · ${isSale(n) ? "분양(사는\u00a0집)" : "임대"} · ${date(n.end)}\u00a0마감${r ? ` · ${r}차 모집이었어요` : ns.length > 1 ? ` · ${[...new Set(ns.map(x => +x.end.slice(5, 7)))].reverse().join("월, ")}월에 나왔어요` : ""}${n.moveIn && n.moveIn >= ago(0).slice(0, 7) ? ` · ${ym(n.moveIn)} 입주` : ""}</small></div>${t ? `<a class="btn ghost" href="tel:${t.replace(/-/g, "")}" aria-label="${esc(k)}에 전화하기">전화</a>` : ""}</div>`; };
  function pastBox() {
    const p = past(); if (!p.length) return "";
    return `<p class="sub">동탄·병점·화성·오산에서 모집했고 <b>지금은 마감</b>된 곳이에요. 새 공고가 나오면 ‘모집 중’에 떠요.</p><p class="sub mt8">LH 동탄 임대는 2026년에 국민임대(3월), 행복주택(7월·10월), 10년 임대(9월)를 모집했어요. 계약이 안 된 집이 남아 있거나 또 나오기도 하니 임대부터 전화해 보세요.</p><div class="card">${p.map(prow).join("")}</div><button class="btn soft full" data-act="page" data-v="line">동탄 임대 단지 대기자 수 보기</button>`;
  }
  const why = n => (n.vacancy.words || []).slice(0, 3).join(", ");
  const vrow = n => { const s = S(n), go = s.key === "soon"; return `<a class="row ${go ? "start" : "end"}" href="#/n/${encodeURIComponent(n.id)}"><div class="left"><small>${go ? "시작" : n.end ? "마감" : "접수"}</small><strong>${go ? later(s.d) : n.end ? remain(s.d) : K.first(n) ? "선착순" : "미확인"}</strong></div><div><p class="clamp">${esc(n.title)}</p><small>${esc(place(n))} · ${isSale(n) ? "분양(사는\u00a0집)" : "임대"}${side(n) ? ` · <b class="who">${esc(side(n))}</b>` : V(n) === "pick" ? ` · 가까운 집 ${n.unitCount || ""}채` : why(n) ? ` · “${esc(why(n))}”` : ""}${!side(n) && who(n) ? `<br><b class="who">${esc(who(n))}만 신청</b>` : ""}</small></div></a>`; };
  const typeCard = t => { const i = C.types[t], n = lives().filter(x => x.type === t).length; return `<button data-act="type" data-v="${t}"><b>${i.n}</b><small>${i.s}</small>${i.ext ? "<i>사이트로 가기</i>" : `<i class="${n ? "" : "z"}">${n ? n + "건" : "지금은 없음"}</i>`}</button>`; };
  function recs() {
    const sc = {};
    me.goals.forEach(g => C.goals[g] && C.goals[g].y.forEach((t, i) => { sc[t] = sc[t] || { s: 0, r: [] }; sc[t].s += 5 - i; sc[t].r.push(C.goals[g].r); }));
    return Object.entries(sc).sort((a, b) => b[1].s - a[1].s).slice(0, 3);
  }
  function recommend() {
    if (!me.goals.length) return `<div class="card"><h2>어떤 집부터 볼지 모르겠다면</h2><p class="sub mt8">중요한 것만 고르면 먼저 볼 유형을 알려드려요.</p><button class="btn full mt" data-act="settings">내 조건 고르기</button></div>`;
    return `<div class="head"><h2>먼저 볼 유형</h2><button class="more" data-act="settings">조건 바꾸기</button></div><div class="stack">${recs().map(([t, v]) => { const i = C.types[t], n = lives().filter(x => x.type === t).length; return `<details><summary><span>${i.n}<br><span class="sub" style="font-weight:500">${v.r[0]}</span></span></summary><div class="in"><p>${i.d}</p><p class="sub mt8">${i.c}</p><button class="btn soft full mt" data-act="type" data-v="${t}">공고 ${n}건 보기</button></div></details>`; }).join("")}</div><p class="sub mt8">신청 자격이 된다는 뜻은 아니에요. 공고마다 소득·자산 기준을 확인하세요.</p>`;
  }

  /* ---------- 목록 ---------- */
  const opt = (v, t, cur) => `<option value="${v}"${v === cur ? " selected" : ""}>${t}</option>`;
  const sel = (k, label, opts, c) => `<label class="ctl ${c || ""}"><select data-f="${k}" aria-label="${label}">${opts}</select></label>`;
  function filtered() {
    const f = view.list, q = f.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return all().filter(n => {
      const k = S(n).key;
      if (f.status === "live" ? !K.live(k) : f.status !== "all" && f.status !== k) return false;
      if (f.tier && n.tier !== f.tier || f.type && !typeHit(n, f.type)) return false;
      if (f.kind === "any" ? !isLeft(n) : f.kind === "fresh" ? !isNew(n) : f.kind && V(n) !== f.kind) return false;
      const hay = (n.title + " " + n.org + " " + tname(n.type) + " " + (n.places || []).join(" ") + " " + n.units.map(u => [u.address, u.complex].join(" ")).join(" ") + " " + n.vacancy.words.join(" ")).toLowerCase();
      return q.every(w => hay.includes(w));
    }).sort((a, b) => f.sort === "new" ? (b.posted || "").localeCompare(a.posted || "") : f.status === "closed" ? TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier) || byEnd(b, a) : f.sort === "end" ? byEnd(a, b) : TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier) || byEnd(a, b));
  }
  function list() {
    const f = view.list, t = C.types[f.type], all3 = C.groups.flatMap(g => g[1]).filter(x => !C.types[x].ext).concat("other");
    const more = [f.kind, f.type, f.status !== "live", f.sort !== "near"].filter(Boolean).length;
    return `${BACK}<h1>${f.kind ? ({ any: "공가·남은 집", fresh: "새 공고" }[f.kind] || C.kinds[f.kind].name) : t ? t.n : TG[f.type] ? TG[f.type][0] : f.tier ? C.tiers[f.tier] : "전체 공고"}</h1>
      ${t ? `<details class="mt"><summary>${t.s}</summary><div class="in"><p>${t.d || ""}</p><p class="sub mt8">${t.c || ""}</p></div></details>` : ""}
      <div class="filters"><label class="ctl wide"><input data-f="q" type="search" value="${esc(f.q)}" placeholder="단지명·지역·키워드 검색" aria-label="검색어" enterkeyhint="search"></label>
      ${sel("tier", "지역", opt("", "모든 지역", f.tier) + TIERS.map(x => opt(x, C.tiers[x], f.tier)).join(""))}
      <button class="ctl fbtn" data-act="more" aria-expanded="${!!view.more}">상세 조건${more ? ` <b>${more}</b>` : ""}</button></div>
      <div class="filters adv"${view.more ? "" : " hidden"}>${sel("kind", "남은 집 구분", opt("", "모집 방식 전체", f.kind) + opt("any", "공가·남은 집+추가 모집", f.kind) + opt("fresh", "새 공고", f.kind) + Object.keys(C.kinds).map(x => opt(x, C.kinds[x].name, f.kind)).join(""))}
      ${sel("type", "주택 유형", opt("", "모든 유형", f.type) + Object.keys(TG).map(x => opt(x, TG[x][0] + " 전체", f.type)).join("") + all3.map(x => opt(x, C.types[x].n, f.type)).join(""))}
      ${sel("status", "접수 상태", [["live", "모집 중·예정"], ["open", "접수 중"], ["soon", "접수 예정"], ["check", "날짜 확인 필요"], ["closed", "마감"], ["all", "전체 기록"]].map(x => opt(x[0], x[1], f.status)).join(""))}
      ${sel("sort", "정렬", [["near", "순서: 동탄에서 가까운 곳부터"], ["end", "순서: 마감 빠른 것부터"], ["new", "순서: 최근 올라온 것부터"]].map(x => opt(x[0], x[1], f.sort)).join(""), "wide")}</div><div id="res">${results()}</div>`;
  }
  function results() {
    const r = filtered(), f = view.list, cut = f.q.trim() || f.tier || f.type || f.kind || f.status !== "live", sum = lives().length;   /* 골라 본 목록인지, 전체는 몇 건인지 함께 적어 쪽수가 달라져도 헷갈리지 않게 합니다. */
    return `<div class="head"><p class="sub"><b>${r.length}건</b> · ${!cut ? "모집 중·예정 전체" : f.kind === "fresh" && !f.q.trim() && !f.tier && !f.type ? "3일 안에 올라왔거나 오늘 새로 찾은 공고" : "조건에 맞는 공고만"}</p><span class="acts"><a class="more" href="#/map">지도</a>${cut ? `<button class="more" data-act="clear">전체 ${sum}건 보기</button>` : lives().some(isNew) ? `<button class="more" data-act="kind" data-v="fresh">새 공고 ${lives().filter(isNew).length}건만</button>` : ""}</span></div>${r.length ? paged(r, card) : none("조건에 맞는 공고", view.list.tier === "dongtan" && past().length ? `<div><button class="btn soft" data-act="pastgo">최근 남은 집이 나왔던 단지 보기</button></div>` : "")}${skipped()}`;
  }
  const skipped = () => { const a = all().filter(n => S(n).key === "check"); return a.length && view.list.status === "live" ? `<p class="sub mt">날짜를 믿기 어려워 뺀 공고가 ${a.length}건 있어요. <button class="more" data-act="doubts">보기</button></p>` : ""; };

  /* ---------- 지도 (카카오맵) ---------- */
  /* JavaScript 키는 등록한 주소에서만 작동하는 공개용 키입니다. 카카오맵을 못 불러오면 예비 지도(OpenStreetMap)로 보여 줍니다. */
  const KAKAO = "ace53b07d50c7bce616aef4157a52941";
  let map, kit;
  const script = (src, ms) => new Promise((ok, no) => { const e = document.createElement("script"); e.src = src; e.referrerPolicy = "strict-origin-when-cross-origin"; const t = setTimeout(no, ms, "시간 초과"); e.onload = () => { clearTimeout(t); ok(); }; e.onerror = () => { clearTimeout(t); no("불러오기 실패"); }; document.head.append(e); });
  /* 불러오는 중에 화면을 옮겨 다녀도 지도 프로그램은 한 번만 불러옵니다. 두 번 불러오면 서로 엉켜 공고가 안 보일 수 있습니다. */
  let coming = null;
  const needMap = () => coming || (coming = bringMap().catch(e => { coming = null; throw e; }));
  async function bringMap() {
    try {
      await script(`https://dapi.kakao.com/v2/maps/sdk.js?appkey=${KAKAO}&autoload=false&libraries=services`, 8000);
      await new Promise((ok, no) => { setTimeout(no, 8000, "시간 초과"); window.kakao.maps.load(ok); });
      return kit = kakaoKit();
    } catch (e) { /* 예비 지도로 */ }
    const c = document.createElement("link"); c.rel = "stylesheet"; c.href = "vendor/leaflet.css"; document.head.append(c);
    await script("vendor/leaflet.js", 8000);
    return kit = leafletKit();
  }
  const tagEl = (cls, html, say, hit) => { const b = document.createElement("button"); b.type = "button"; b.className = cls; b.innerHTML = html; b.title = say; b.setAttribute("aria-label", say); if (hit) b.addEventListener("click", e => { e.stopPropagation(); hit(); }); return b; };
  function kakaoKit() {
    const k = window.kakao.maps, LL = p => new k.LatLng(p.lat, p.lng), geo = new k.services.Geocoder();
    return {
      name: "kakao",
      make(box) {
        const m = new k.Map(box, { center: new k.LatLng(37.2005, 127.097), level: 9 }), tags = []; m.setMaxLevel(12);
        const last = { z: m.getLevel() };
        return {
          at: p => m.getProjection().containerPointFromCoords(LL(p)), px: p => m.getProjection().containerPointFromCoords(LL(p)),
          tag(p, el, z, y) { const o = new k.CustomOverlay({ position: LL(p), content: el, xAnchor: .5, yAnchor: y == null ? .5 : y, zIndex: z, clickable: true }); o.setMap(m); tags.push(o); },
          clear() { tags.splice(0).forEach(o => o.setMap(null)); },
          view: () => ({ c: { lat: m.getCenter().getLat(), lng: m.getCenter().getLng() }, z: m.getLevel() }),
          go(v) { m.setLevel(v.z); m.setCenter(LL(v.c)); last.z = m.getLevel(); },
          fit(ps, top, low) { const b = new k.LatLngBounds(); ps.forEach(p => b.extend(LL(p))); m.setBounds(b, top, 44, low, 44); if (m.getLevel() < 7) m.setLevel(7); last.z = m.getLevel(); },
          on(zoom, move, click, ready) { let first = true; k.event.addListener(m, "idle", () => { if (first) { first = false; ready(); } if (m.getLevel() !== last.z) { last.z = m.getLevel(); zoom(); } move(); }); k.event.addListener(m, "click", e => click({ lat: e.latLng.getLat(), lng: e.latLng.getLng() })); },
          resize: () => m.relayout(), remove() { this.clear(); box.innerHTML = ""; }
        };
      },
      find: q => new Promise(ok => { const t = setTimeout(ok, 5000, null); geo.addressSearch(q, (a, st) => { clearTimeout(t); const x = st === k.services.Status.OK && a[0]; ok(x ? { lat: +x.y, lng: +x.x, name: x.address_name, exact: /ADDR/.test(x.address_type) } : null); }); })
    };
  }
  function leafletKit() {
    const L = window.L;
    return {
      name: "osm", find: null,
      make(box) {
        const m = L.map(box, { zoomControl: false, maxBounds: [[36.3, 125.9], [38.5, 128.3]], minZoom: 8 }).setView([37.2005, 127.097], 10), g = L.layerGroup().addTo(m);
        m.attributionControl.setPrefix(false).setPosition("topright");
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 17, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>', referrerPolicy: "strict-origin-when-cross-origin" }).addTo(m);
        return {
          at: p => m.project([p.lat, p.lng], m.getZoom()), px: p => m.latLngToContainerPoint([p.lat, p.lng]),
          tag(p, el, z, y) { const w = el.classList.contains("mine") ? [92, 30] : [68, 54]; L.marker([p.lat, p.lng], { zIndexOffset: z, keyboard: false, icon: L.divIcon({ className: "", html: el, iconSize: w, iconAnchor: [w[0] / 2, w[1] * (y == null ? .5 : y)] }) }).addTo(g); },
          clear: () => g.clearLayers(), view: () => ({ c: { lat: m.getCenter().lat, lng: m.getCenter().lng }, z: m.getZoom() }), go: v => m.setView([v.c.lat, v.c.lng], v.z),
          fit: (ps, top, low) => m.fitBounds(ps.map(p => [p.lat, p.lng]), { paddingTopLeft: [44, top], paddingBottomRight: [44, low], maxZoom: 12 }),
          on(zoom, move, click, ready) { m.whenReady(ready); m.on("zoomend", zoom); m.on("moveend", move); m.on("click", e => click(e.latlng)); },
          resize: () => m.invalidateSize(), remove: () => m.remove()
        };
      }
    };
  }
  /* 번지·도로명이 있는 집은 카카오 주소검색으로 실제 위치를 찾습니다. 시 이름이 다르면 쓰지 않습니다. 이 화면을 여는 동안만 기억합니다. */
  const found = new Map(), better = new Map(); let asked = 0;
  const ask = q => { if (!found.has(q)) { if (asked++ >= 150) return Promise.resolve(null); found.set(q, kit.find(q)); } return found.get(q); };
  const tidy = a => a.replace(/\([^)]*\)/g, " ").replace(/,.*$/, "").replace(/번지.*$|\s일원.*$/, "").replace(/\s+/g, " ").trim();
  async function locate(n) {
    const out = [], homes = new Map(); n.units.forEach(u => { if (u.address && /\d/.test(tidy(u.address)) && !/블록|BL/i.test(tidy(u.address))) homes.set(tidy(u.address), (homes.get(tidy(u.address)) || 0) + (u.supply || (u.unitNo ? 1 : 0))); });
    for (const s of n.spots || []) {
      const city = (s.label.match(/^([가-힣]+?)[시군](\s|$)/) || [0, /동탄|병점/.test(s.label) ? "화성" : s.label])[1], key = s.level === "dong" ? s.label.split(" ").pop() : city, got = [];
      for (const [a, c] of [...homes].filter(x => x[0].includes(key) && x[0].includes(city)).slice(0, 8)) { const p = await ask(a); if (p && p.exact && p.name.includes(city)) got.push(Object.assign({}, s, { lat: p.lat, lng: p.lng, level: "addr", homes: c })); }
      if (got.length) { out.push(...got); continue; }
      const p = s.level === "dong" ? await ask("경기 " + s.label) : null;
      out.push(p && p.name.includes(city) ? Object.assign({}, s, { lat: p.lat, lng: p.lng }) : s);
    }
    better.set(n.id, out);
  }
  async function improve() {
    if (!kit.find) return;
    const o = only(), todo = (o ? [o] : filtered()).filter(n => (n.spots || []).length && !better.has(n.id)), mine = map; if (!todo.length) return;
    for (let i = 0; i < todo.length; i += 6) await Promise.all(todo.slice(i, i + 6).map(n => locate(n).catch(() => better.set(n.id, n.spots))));
    if (map === mine && map) { paintPins(); if ($("#sheet") && !$("#sheet").hidden && !view.pin) $("#sheet").hidden = true; }
  }
  const spotsOf = n => better.get(n.id) || n.spots || [];

  /* 한 공고만 볼 때(#/map/공고번호)는 공급 호수를, 전체를 볼 때는 공고 수를 셉니다. */
  const only = () => { const m = location.hash.match(/^#\/map\/(.+)/); return m && all().find(n => n.id === decodeURIComponent(m[1])); };
  function points() {
    const o = only(), g = new Map();
    (o ? [o] : filtered()).forEach(n => spotsOf(n).forEach(s => { const k = s.lat + "," + s.lng; if (!g.has(k)) g.set(k, { lat: s.lat, lng: s.lng, label: s.label.split(" ").pop(), full: s.label, rough: s.level === "city", exact: s.level === "addr", ns: new Set(), homes: 0 }); const x = g.get(k); x.ns.add(n); x.homes += s.homes || 0; }));
    return [...g.values()];
  }
  /* 이름표가 겹치면 읽을 수 없으므로, 지금 확대 정도에서 겹치는 곳은 하나로 묶습니다. 확대하면 다시 나뉩니다. */
  function packs() {
    const out = [], near = p => [...p.ns].some(isLeft) ? 0 : 1;
    points().sort((a, b) => near(a) - near(b) || b.ns.size - a.ns.size).forEach(p => {
      const q = map.at(p), hit = out.find(x => Math.abs(x.q.x - q.x) < 72 && Math.abs(x.q.y - q.y) < 58);
      hit ? (hit.ps.push(p), p.ns.forEach(n => hit.ns.add(n)), hit.homes += p.homes) : out.push({ q, lat: p.lat, lng: p.lng, label: p.label, ps: [p], ns: new Set(p.ns), homes: p.homes });
    });
    return out;
  }
  const kmTo = s => { const a = me.place; if (!a) return null; const x = (a.lng - s.lng) * Math.cos(a.lat * Math.PI / 180); return Math.hypot(a.lat - s.lat, x) * 111.2; };
  const far = n => { const d = spotsOf(n).map(kmTo).filter(x => x != null); return d.length ? `내 장소에서 직선 약 ${Math.max(1, Math.round(Math.min(...d)))}km` : ""; };
  const CHIP = [["kind", "any", "공가"], ["kind", "fresh", "새 공고"], ["type", "newly", "신혼부부"], ["type", "happy", "행복주택"], ["type", "youth", "청년"], ["type", "sale", "분양"]];
  function mapPage() {
    const o = only(), f = view.list, r = o ? [o] : filtered(), off = r.filter(n => !(n.spots || []).length).length;
    const homes = o ? points().reduce((a, p) => a + p.homes, 0) : 0;
    return `<h1 class="vh">지도</h1><div class="mapfull"><div id="map" role="region" aria-label="공고 지도"><p class="loading">지도를 불러오고 있어요.</p></div>
      <div class="mtop">${o ? `<a class="mname" href="#/n/${encodeURIComponent(o.id)}"><b class="clamp">${esc(o.title)}</b><small>${homes ? "숫자는 공급하는 집 수예요" : "위치만 표시했어요"}</small></a>` : `<div class="chips" role="group" aria-label="지도에 표시할 공고">${CHIP.map(([k, v, t]) => `<button data-act="chip" data-k="${k}" data-v="${v}" aria-pressed="${f[k] === v}">${t}</button>`).join("")}</div>`}</div>
      <div class="mbot"><div id="sheet" hidden></div><div class="mbar"><button class="btn ghost" data-act="pick">${me.place ? "내 장소 바꾸기" : "내 장소 찍기"}</button>${o ? `<a class="btn" href="#/map">전체 공고 지도</a>` : `<a class="btn" href="#/list">공고 보기 ${r.length}건</a>`}</div>
      <p class="mnote">번지가 확인된 집은 그 위치에, 나머지는 동네나 시의 중심에 표시했어요.${off ? ` ${off}건은 위치를 확인하지 못해 목록에만 있어요.` : ""}</p></div></div>`;
  }
  function openSheet(p) {
    const e = $("#sheet"), ns = [...p.ns]; view.pin = p.lat + "," + p.lng;
    const names = [...new Set(p.ps.map(x => x.full))];
    e.innerHTML = `<div class="shead"><div><h2>${esc(names[0])}${names.length > 1 ? ` 외 ${names.length - 1}곳` : ""}</h2><small>${only() && p.homes ? `공급 ${p.homes.toLocaleString()}호` : `공고 ${ns.length}건`}${names.length > 1 ? " · 확대하면 나뉘어요" : p.ps[0].exact ? " · 공고에 적힌 주소 위치" : p.ps[0].rough ? " · 자세한 동네는 미확인" : " · 동네 중심에 표시"}</small></div><button data-act="shut" aria-label="닫기">✕</button></div><div class="slist">${ns.map(n => `<a href="#/n/${encodeURIComponent(n.id)}"><span class="badges">${badges(n).replace(/^<div[^>]*>|<\/div>$/g, "")}</span><b class="clamp">${esc(n.title)}</b><small>${esc(tname(n.type))} · ${money1(n)}<br>${when(n)[1] ? `${when(n)[0]} ${when(n)[1]}` : "접수 기간 미확인"}${far(n) ? `<br>${far(n)}` : ""}</small></a>`).join("")}</div>`;
    e.hidden = false; e.scrollTop = 0;
  }
  const money1 = n => isSale(n) ? (n.price ? `${plabel(n)} ${range(n.price)}` : "분양가 미확인") : n.deposit || n.rent ? `보증금 ${range(n.deposit) || "미확인"}, ${V(n) === "pick" ? "월세 없음" : `월 ${range(n.rent) || "미확인"}`}` : "금액 미확인";
  function paintPins() {
    if (!map) return;
    const o = only(); map.clear();
    packs().forEach(p => {
      const hot = [...p.ns].some(isLeft), num = o ? p.homes || "·" : p.ns.size, more = p.ps.length > 1, say = `${p.label}${more ? ` 외 ${p.ps.length - 1}곳` : ""} ${o ? (p.homes ? `공급 ${p.homes}호` : "") : `공고 ${p.ns.size}건`}`, on = view.pin === p.lat + "," + p.lng;
      map.tag(p, tagEl(`pin${hot ? " hot" : ""}${on ? " on" : ""}`, `<span>${esc(p.label + (more ? " 외" : ""))}</span><b>${num.toLocaleString()}</b>`, say, () => { if (view.pick) return; openSheet(p); paintPins(); }), on ? 999 : hot ? 500 : 1);
    });
    if (me.place) {
      const e = document.createElement("div"); e.className = "mine"; e.textContent = "내 장소";
      e.append(tagEl("", "✕", "내 장소 지우기", () => { me.place = null; keep(); act.shut(); toast("내 장소를 지웠어요."); }));
      map.tag(me.place, e, 900, 1);
    }
    const b = $("[data-act=pick]"); if (b) b.textContent = me.place ? "내 장소 바꾸기" : "내 장소 찍기";
  }
  const fitMap = () => { const d = document.documentElement.style; d.setProperty("--head", $(".top").offsetHeight + "px"); d.setProperty("--tab", $(".tabs").offsetHeight + "px"); const e = $(".mnote"); if (e) d.setProperty("--note", e.offsetHeight + "px"); if (map) map.resize(); };
  window.addEventListener("resize", () => $("#map") && fitMap());
  /* 지금 보이는 곳에 공고가 하나라도 있는지. 없으면 공고가 있는 곳으로 지도를 옮깁니다. */
  const inView = () => { const b = $("#map"), W = b.clientWidth, H = b.clientHeight, ps = points(); return !ps.length || ps.some(p => { const q = map.px(p); return q.x > 30 && q.x < W - 30 && q.y > 84 && q.y < H - 80; }); };
  function lookAll() {
    const ps = points(), o = only(), near = ps.filter(p => [...p.ns].some(n => n.tier !== "gyeonggi")), fit = o || !near.length ? ps : near;
    if (fit.length) map.fit(o || fit === ps ? fit : fit.concat([{ lat: 37.2005, lng: 127.097 }]), 124, o ? 84 : 130);
  }
  /* 글꼴이 늦게 뜨거나 주소창이 접혀 지도 크기가 바뀌면 다시 맞춥니다. 그대로 두면 공고 위치가 어긋나거나 안 보입니다. */
  let eye;
  function watchBox(box) {
    if (eye) eye.disconnect(); if (!window.ResizeObserver) return;
    let w = box.clientWidth, h = box.clientHeight, wait;
    eye = new ResizeObserver(() => { if (box.clientWidth === w && box.clientHeight === h) return; w = box.clientWidth; h = box.clientHeight; clearTimeout(wait); wait = setTimeout(() => { if (map && box.isConnected) { map.resize(); paintPins(); } }, 120); });
    eye.observe(box);
  }
  /* 새 공고가 들어오면 지도를 새로 만들지 않고 공고 표시만 바꿉니다. */
  function freshMap() {
    const t = document.createElement("div"); t.innerHTML = mapPage();
    [".mnote", ".mbar"].forEach(s => { const a = $("#main " + s), b = t.querySelector(s); if (a && b && a.innerHTML !== b.innerHTML) a.innerHTML = b.innerHTML; });
    paintPins(); improve();
  }
  async function mountMap() {
    if (map) { map.remove(); map = null; }
    document.body.classList.toggle("onmap", !!$("#map"));
    const box = $("#map"); if (!box) return; fitMap();
    try { await needMap(); } catch (e) { box.innerHTML = '<div class="note mapbad"><b>지도를 불러오지 못했어요</b>목록에서는 공고를 그대로 볼 수 있어요.</div>'; return; }
    if (!box.isConnected || box !== $("#map") || map) return;
    box.innerHTML = ""; map = kit.make(box);
    const o = only();
    if (!o && view.at) { map.go(view.at); if (!inView()) lookAll(); } else lookAll();
    watchBox(box);
    map.on(() => { view.pin = null; if ($("#sheet")) $("#sheet").hidden = true; paintPins(); }, () => { if (!o && map) view.at = map.view(); }, p => {
      if (!view.pick) { if (!$("#sheet").hidden) act.shut(); return; }
      view.pick = false; document.body.classList.remove("picking"); me.place = { lat: +p.lat.toFixed(4), lng: +p.lng.toFixed(4) }; keep(); paintPins(); toast("내 장소를 이 기기에 저장했어요. 공고마다 직선거리가 나와요.");
    }, () => map && paintPins());
    paintPins();
    const again = view.pin && packs().find(p => p.lat + "," + p.lng === view.pin); if (again) openSheet(again);
    improve();
  }

  /* ---------- 휴대폰 캘린더로 보내기 (.ics) ---------- */
  function ics(items) {
    const e = s => String(s).replace(/\\/g, "\\\\").replace(/([,;])/g, "\\$1").replace(/\n/g, "\\n"), pad = d => d.toISOString().replace(/[-:]|\.\d+/g, ""), enc = new TextEncoder();
    const fold = l => { let o = "", n = 0; for (const c of l) { const b = enc.encode(c).length; if (n + b > 73) { o += "\r\n "; n = 1; } o += c; n += b; } return o; };
    const ev = items.flatMap((x, i) => {
      const day = x.d.slice(0, 10), t = x.d.length > 10, a = new Date(x.d.slice(0, 16) + ":00+09:00");
      const when = t ? [`DTSTART:${pad(a)}`, `DTEND:${pad(new Date(+a + 18e5))}`] : [`DTSTART;VALUE=DATE:${day.replace(/-/g, "")}`, `DTEND;VALUE=DATE:${new Date(+new Date(day + "T00:00:00Z") + 864e5).toISOString().slice(0, 10).replace(/-/g, "")}`];
      const n = x.id && all().find(y => y.id === x.id);
      return ["BEGIN:VEVENT", `UID:${(x.id || "my" + i) + "-" + (x.k || day)}@our-first-home`, `DTSTAMP:${pad(now())}`, ...when, `SUMMARY:${e(x.t + (x.sub ? " - " + x.sub : ""))}`, ...(n ? [`DESCRIPTION:${e("공식 공고: " + n.url + "\n일정은 바뀔 수 있으니 공고문을 확인하세요.")}`] : []), "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${e(x.t)}`, "TRIGGER:-P1D", "END:VALARM", "END:VEVENT"];
    });
    return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//our-first-home//KO", "CALSCALE:GREGORIAN", ...ev, "END:VCALENDAR"].map(fold).join("\r\n") + "\r\n";
  }

  /* ---------- 상세 ---------- */
  const uname = u => [u.address, u.complex && (u.address || "").includes(u.complex) ? "" : u.complex].filter(Boolean).join(" ").replace(/(\d)-(?=\d)/g, "$1-\u2060") || "주소 미확인";
  const unitRows = us => { const g = new Map(); us.forEach(u => { const k = uname(u); g.has(k) ? g.get(k).push(u) : g.set(k, [u]); }); return [...g].map(([k, a]) => `<div class="unit"><p>${esc(k)}</p>${a.map(unitRow).join("")}</div>`).join(""); };
  const utype = t => t.replace(/^(\d+\.\d*?[1-9])0*([A-Z])$/, "$1$2");
  function unitRow(u) {
    const bits = [u.unitNo && esc(u.unitNo), u.type && !/^\d+(\.\d+)?$/.test(u.type) && esc(utype(u.type)), u.area && `전용 <b>${Math.round(u.area * 100) / 100}㎡</b>`, u.floor && esc(u.floor), u.supply && `공급 <b>${u.supply}호</b>`, u.recruit && `예비 <b>${u.recruit}명</b>`, u.deposit && `보증금 <b>${K.won(u.deposit)}</b>`, u.rent && `월 <b>${K.won(u.rent)}</b>`, u.price && `분양가 <b>${K.won(u.price)}</b>`, u.applied != null && `지금까지 신청 <b>${u.applied}명</b>`].filter(Boolean);
    return `<ul>${bits.map(b => `<li>${b}</li>`).join("")}${u.from ? `<li>출처 ${esc(u.from)}</li>` : ""}${u.url ? `<li><a href="${safe(u.url)}" target="_blank" rel="noopener" aria-label="${esc(uname(u))} 공식 화면">이 집 자세히</a></li>` : ""}</ul>`;
  }
  const fname = s => esc(s).replace(/(\.[a-z]{3,4})$/i, '<wbr><span class="nw">$1</span>');
  const KN = {
    left: ["남은 집을 공급하는 공고예요", "지금 비어 있는지, 바로 들어갈 수 있는지는 공고문에서 확인해야 해요."],
    pick: ["주소가 정해진 집을 골라 신청해요", "나이·소득·자산을 따지지 않고 무주택 세대면 신청할 수 있어요. 한 세대에 한 채만 신청할 수 있고, 두 채 이상 넣으면 모두 무효예요. 당첨된 뒤에 집을 보고 계약하므로 바로 입주하는 집은 아니에요."],
    extra: ["추가·수시 모집 공고예요", "남은 물량일 수 있지만 빈집이라고 확인된 것은 아니에요."],
    wait: ["순번을 받는 예비입주자 모집이에요", "당첨돼도 바로 입주하는 것이 아니라, 집이 나오면 순번대로 계약해요."]
  };
  function detail(id) {
    const n = all().find(x => x.id === id);
    if (!n) return `<button class="back" data-act="back">← 뒤로</button>${none("이 공고")}`;
    const s = S(n), k = V(n), nu = all().find(x => x.id === n.superseded), sale = isSale(n);
    const quoteP = n.quotes.filter(q => /예비\s*신혼/.test(q)), quoteM = n.quotes.filter(q => /혼인신고|혼인관계|혼인\s*사실/.test(q));
    const near = n.units.filter(u => u.tier === n.tier), far = n.units.filter(u => u.tier !== n.tier);
    const kv = (a, b) => `<dt>${a}</dt>${dd(b)}`;
    const kvs = a => { const y = a.filter(x => x[1]), z = a.filter(x => !x[1]); return (y.length ? `<dl class="kv mt">${y.map(x => kv(x[0], x[1])).join("")}</dl>` : "") + (z.length ? `<p class="sub mt"><b>미확인</b> ${z.map(x => x[0]).join(", ")}</p>` : ""); };
    const basis = { address: "공급 주소·단지명에서 확인", title: "공고 제목 기준 (주소는 미확인)", area: "기관이 표시한 지역 기준 (주소는 미확인)" }[n.basis];
    return `<button class="back" data-act="back">← 뒤로</button>
    <div style="position:relative">${badges(n).replace('class="badges"', 'class="badges" style="padding-right:52px"')}${heart(n).replace('class="heart"', 'class="heart" style="right:-8px;top:-10px"')}<h1 class="mt8">${esc(n.title)}</h1><p class="meta">${esc(n.org)} · ${esc(tname(n.type))} · ${esc(place(n))}</p></div>
    <div class="stack mt">
    ${nu ? `<div class="alert due"><b>정정 전 공고예요</b>내용이 바뀐 새 공고를 확인하세요. <a href="#/n/${encodeURIComponent(nu.id)}">정정 공고 보기</a></div>` : ""}
    ${n.changes.filter(c => /^(start|end)$/.test(c.field) && c.from && String(c.from).slice(0, 10) !== String(c.to || "").slice(0, 10) && now() - new Date(c.at) < 7 * 864e5).map(c => `<div class="alert due"><b>${esc(c.label)} 날짜가 바뀌었어요</b>${chg(c.field, c.from)} → ${chg(c.field, c.to)}<br>공고문에서 다시 확인하세요.</div>`).join("")}
    ${n.doubt ? `<div class="alert due"><b>접수 기간을 확인하지 못했어요</b>${esc(n.doubt)}. 그래서 모집 중에서 뺐어요. 공식 공고에서 확인하세요.</div>` : ""}
    ${(n.conflict || []).length ? `<div class="alert due"><b>기관 자료끼리 날짜가 달라요</b>${n.conflict.map(esc).join("<br>")}<br>공고문에서 꼭 확인하세요.</div>` : ""}
    ${n.cancelled ? '<div class="alert due"><b>취소된 공고예요</b>원문에서 취소 내용을 확인하세요.</div>' : ""}
    ${n.listed === false ? `<div class="alert due"><b>기관 목록에서 사라진 공고예요</b>${stamp(n.goneAt)} 조회부터 보이지 않았어요.</div>` : ""}
    ${s.key === "closed" ? '<div class="alert due"><b>접수가 끝난 공고예요</b>지금은 신청할 수 없어요. 어떤 집이 나왔는지 참고만 하세요.</div>' : ""}
    ${K.first(n) && K.live(s.key) ? `<div class="alert due"><b>먼저 계약하는 사람이 임자예요</b>${full(n.posted)}에 올라온 안내라 이미 나갔을 수 있어요. 찾아가기 전에 전화로 남은 집이 있는지 물어보세요.${tel(n) ? ` <a href="tel:${tel(n).replace(/-/g, "")}"><span class="nw">${tel(n)}</span>에 전화하기</a>` : ""}</div>` : ""}
    ${k && s.key !== "closed" ? `<div class="alert ${k}"><b>${KN[k][0]}</b>${KN[k][1]}${why(n) ? ` 공고에 적힌 말: ${esc(why(n))}.` : ""}${n.vacancy.immediate ? " 공고문에 ‘즉시입주 가능’ 문구가 있어요." : ""}</div>` : ""}
    <div class="card"><dl class="big">${sale ? `<div><dt>${plabel(n)}</dt>${dd(range(n.price))}</div>` : !n.deposit && !n.rent ? "" : `<div><dt>보증금</dt>${dd(range(n.deposit))}</div><div><dt>월 임대료</dt>${dd(k === "pick" ? "없음 (전세)" : range(n.rent))}</div>`}<div><dt>${when(n)[0]}</dt>${dd(when(n)[1])}</div></dl>
      ${!sale && !n.deposit && !n.rent ? `<p class="sub mt">보증금과 월 임대료는 <b>미확인</b>이에요. 기관이 공개한 표에 금액이 없어요.${n.listFile ? " 첨부된 주택목록에 집마다 적혀 있을 수 있어요." : " 공고문에서 확인하세요."}</p>` : ""}
      ${n.repPrice ? '<p class="sub mt">마이홈포털에 올라온 대표 금액이에요. 주택형이나 계층에 따라 다를 수 있어요.</p>' : ""}
      ${n.warn.map(w => `<p class="sub mt8">확인 필요: ${esc(w)}</p>`).join("")}
      ${K.live(s.key) && !(n.conflict || []).length ? `<p class="trust ${(n.checks || []).length ? "ok" : ""}">${(n.checks || []).length ? `<b>접수 날짜를 대조했어요</b>${esc(n.checks.join(", "))}에서 같은 날짜를 확인했어요.` : `${n.end ? "<b>한 곳에서만 확인한 날짜예요</b>다른 공식 자료와 대조하지 못했어요." : "<b>접수 마감일이 적혀 있지 않아요</b>언제든 끝날 수 있어요."} 신청 전에 공고문을 꼭 보세요.`}</p>` : ""}
      <div class="btns mt"><a class="btn" href="${safe(n.url)}" target="_blank" rel="noopener">공식 공고 열기</a>${sale ? "" : `<button class="btn ghost" data-act="tocost" data-id="${esc(n.id)}">비용 비교에 넣기</button>`}</div></div>
    ${tabs("d", [["when", "일정", `<div class="card"><h2>일정</h2><dl class="kv mt">${kv("게시일", full(n.posted))}${kv("접수 시작", full(n.start))}${kv("접수 마감", full(n.end))}${kv("서류 제출", span2(n.docStart, n.docEnd))}${kv("당첨 발표", full(n.announce))}${kv("계약", span2(n.contractStart, n.contractEnd))}${kv("입주 예정", ym(n.moveIn))}</dl>${moveHint(n)}</div>`], ["home", "집", `<div class="card"><div class="head" style="margin:0"><h2>공급하는 집</h2>${(n.spots || []).length ? `<a class="more" href="#/map/${encodeURIComponent(n.id)}">지도</a>` : ""}</div><p class="sub">${basis}${n.unitRows > n.units.length ? ` · 전체 ${n.unitRows}${k === "pick" ? "채" : "줄"} 중 가까운 지역만 표시` : ""}</p>
      <div class="mt">${unitRows(near.slice(0, 6)) || '<p class="sub">주소와 면적 미확인</p>'}</div>
      ${near.length > 6 || far.length ? `<details class="mt"><summary>나머지 ${near.length - Math.min(6, near.length) + far.length}개 더 보기</summary><div class="in">${unitRows(near.slice(6).concat(far))}</div></details>` : ""}
      ${n.listFile && n.tier !== "dongtan" ? '<p class="sub mt">집별 주소는 첨부된 주택목록에 있어요. 동탄에 있는 집이 섞여 있는지는 원문에서 확인하세요.</p>' : ""}</div>`], ["can", "자격", `<div class="card"><h2>신청 자격</h2>${kvs([["소득 기준", esc(n.conditions.income)], ["자산 기준", esc(n.conditions.asset)], ["예비신혼부부", quoteP.length ? "공고에 관련 내용 있음" : ""], ["혼인 증빙", quoteM.length ? "공고에 관련 내용 있음" : ""], ["관리비", ""]])}
      ${n.quotes.map(q => `<p class="q">${esc(q)}</p>`).join("")}
      <p class="sub mt">혼인신고 시점과 서류 기한은 공고마다 달라요. 공고문에서 신청 자격과 제출 서류 부분을 확인하세요.</p></div>`], ["doc", "서류·기록", `<details><summary>준비 서류</summary><div class="in"><p class="sub">공고별 필수 서류는 공고문에 있어요. 아래는 자주 요구되는 서류예요.</p><ul class="mt8">${C.steps[1][1].map(x => `<li>· ${x.split("|")[1]}</li>`).join("")}</ul><a class="more" href="#/plan">체크리스트로 가기</a></div></details>
    ${!n.attachments.length ? "" : `<details><summary>첨부파일 ${n.attachments.length}개</summary><div class="in">${n.attachments.map(a => `<p class="mt8">${a.url ? `<a href="${safe(a.url)}" target="_blank" rel="noopener">${fname(a.name)}</a>` : fname(a.name)}${a.read ? `<br><span class="sub">${esc(a.read)}</span>` : ""}</p>`).join("") || '<p class="sub">확인된 첨부파일이 없어요.</p>'}<p class="sub mt">파일은 공식 공고 화면에서 내려받을 수 있어요.</p></div></details>`}
    <details><summary>변경 이력과 출처</summary><div class="in">${n.changes.slice().reverse().map(c => `<p class="mt8"><b>${esc(c.label)}</b> ${chg(c.field, c.from)} → ${chg(c.field, c.to)}<br><span class="sub">${stamp(c.at)} 감지</span></p>`).join("") || '<p class="sub">기록된 변경이 없어요.</p>'}
      <p class="mt">${n.sources.map(x => `<a href="${safe(x.url)}" target="_blank" rel="noopener">${esc(x.name)}</a>`).join(" · ")}</p><p class="sub">${(n.checks || []).length && !(n.conflict || []).length ? `${esc(n.checks.join(", "))}와 날짜를 대조해 일치했어요.<br>` : ""}마지막 확인 ${stamp(n.checked)}${n.contact ? ` · 문의 ${esc(n.contact)}` : ""}</p></div></details>`]])}</div>`;
  }
  const chg = (f, v) => v == null ? "없음" : Array.isArray(v) ? range(v) : /start|end|announce/.test(f) ? full(v) : v === true ? "취소" : v === false ? "정상" : esc(v);
  function moveHint(n) {
    const c = n.contractStart || n.announce;
    if (n.moveIn && me.move && n.moveIn > me.move.slice(0, 7)) return `<p class="alert due mt">입주 예정이 목표(${ym(me.move)})보다 늦어요.</p>`;
    if (c && me.move && c > me.move) return `<p class="alert due mt">${n.contractStart ? "계약" : "발표"}이 입주 목표일(${date(me.move)})보다 늦어요.</p>`;
    return "";
  }

  /* ---------- 관심 ---------- */
  const WORDS = [["보증금", "계약할 때 맡기고 나갈 때 돌려받는 돈이에요."], ["예비입주자", "지금 들어가는 게 아니라 순번을 받고, 집이 비면 차례대로 계약해요."], ["무순위", "앞선 모집에서 남았거나 취소된 집을 다시 모집하는 거예요."], ["매입임대", "LH·GH가 산 빌라·오피스텔 등을 싸게 빌려줘요."], ["전세임대", "내가 고른 전셋집을 LH가 대신 계약해서 빌려줘요."], ["분양", "빌리는 게 아니라 집을 사는 거예요."]];
  const wait1 = n => isLeft(n) ? "남은 집 모집이라 빠를 수 있어요" : V(n) === "wait" ? "순번을 기다려야 해요" : n.moveIn ? `${ym(n.moveIn)} 입주 예정` : "공고문에서 확인";
  function compare() {
    const a = all().filter(n => K.live(S(n).key) && !side(n)).sort((x, y) => !!me.fav[y.id] - !!me.fav[x.id] || TIERS.indexOf(x.tier) - TIERS.indexOf(y.tier));
    if (a.length < 2) return none("비교할 공고");
    const id = k => a.some(n => n.id === (me.cmp || [])[k]) ? me.cmp[k] : null, x = a.find(n => n.id === id(0)) || a[0], y = a.find(n => n.id === id(1) && n !== x) || a.find(n => n !== x);
    const name = n => (t => t.includes(place(n)) ? t : place(n) + " " + t)(n.title.replace(/^\s*\[[^\]]*\]\s*/, "")), abc = a.slice().sort((m, n) => !!me.fav[n.id] - !!me.fav[m.id] || name(m).localeCompare(name(n), "ko"));
    const pick = (k, cur) => `<label class="ctl"><select data-cmp="${k}" aria-label="${k ? "두" : "첫"} 번째 집">${abc.map(n => `<option value="${esc(n.id)}"${n === cur ? " selected" : ""}>${me.fav[n.id] ? "♥ " : ""}${esc(name(n))}</option>`).join("")}</select></label>`;
    const low = (k, f) => { const u = f(x), v = f(y); return u != null && v != null && u !== v && (k ? v < u : u < v); };
    const line = (t, f, num) => { const c = k => { const n = k ? y : x, v = f(n); return `<div${num && isSale(x) === isSale(y) && low(k, num) ? ' class="best"' : ""}>${v || '<span class="sub">미확인</span>'}${num && isSale(x) === isSale(y) && low(k, num) ? "<small>더 적어요</small>" : ""}</div>`; }; return `<h3>${t}</h3><div class="vs">${c(0)}${c(1)}</div>`; };
    const mn = (r0) => r0 ? r0[0] : null;
    return `<p class="sub">두 집을 골라 보세요. 하트를 누른 공고가 맨 위에, 나머지는 가나다순으로 나와요.</p><div class="vs">${pick(0, x)}${pick(1, y)}</div>
      <div class="card cmp">${line("사는 방식", n => isSale(n) ? "<b>사는 집</b>(분양)" : "<b>빌리는 집</b>(임대)")}${line("어디예요?", n => esc(place(n)) + (far(n) ? `<br>${far(n)}` : ""))}
      ${isSale(x) && isSale(y) ? "" : line("처음 맡길 돈", n => isSale(n) ? "해당 없음" : range(n.deposit), n => isSale(n) ? null : mn(n.deposit)) + line("매달 낼 돈", n => isSale(n) ? "해당 없음" : V(n) === "pick" ? "없음 (전세)" : range(n.rent), n => isSale(n) ? null : mn(n.rent))}
      ${isSale(x) || isSale(y) ? line("집값", n => isSale(n) ? n.price && `${range(n.price)}<br>${plabel(n).split(" ")[0]} 기준` : "해당 없음", n => isSale(n) && isSale(x) && isSale(y) && plabel(x) === plabel(y) ? mn(n.price) : null) : ""}
      ${line("언제 들어가요?", wait1)}${line("신청 기간", n => n.start || n.end ? `${n.start ? date(n.start) : "시작 미확인"}부터<br>${n.end ? date(n.end) : "마감 미확인"}까지` : "")}${line("집은 몇 채?", n => n.unitCount && `${n.unitCount.toLocaleString()}호`)}${line("어떤 집이에요?", n => `<b>${esc(tname(n.type))}</b><br>${(C.types[n.type] || C.types.other).s}`)}
      <div class="vs mt"><a class="btn soft" href="#/n/${encodeURIComponent(x.id)}">자세히</a><a class="btn soft" href="#/n/${encodeURIComponent(y.id)}">자세히</a></div></div>
      ${!isSale(x) && !isSale(y) ? `<button class="btn full" data-act="cmp" data-a="${esc(x.id)}" data-b="${esc(y.id)}">총비용 계산해 보기</button>` : ""}
      <details><summary>처음 보는 말 풀이</summary><div class="in">${WORDS.map(w => `<p class="mt8"><b>${w[0]}</b> ${w[1]}</p>`).join("")}</div></details>`;
  }
  function fav() {
    const ids = Object.keys(me.fav), L = ids.map(i => all().find(n => n.id === i) || Object.assign({ gone: 1 }, me.fav[i])), ok = L.filter(n => !n.gone);
    const mine = `${ok.length ? paged(ok.sort((a, b) => K.live(S(b).key) - K.live(S(a).key) || byEnd(a, b)), card) : '<div class="note"><b>저장한 공고가 없어요</b>공고의 하트를 누르면 여기에 모이고, 비교할 때 맨 위에 나와요.<div><button class="btn" data-act="find">공고 찾기</button></div></div>'}
      ${L.filter(n => n.gone).map(n => `<div class="note"><b>${esc(n.title)}</b>보관 기간이 지나 목록에서 빠졌어요.<div><button class="btn ghost" data-act="fav" data-id="${esc(n.id)}">목록에서 지우기</button></div></div>`).join("")}`;
    return `<h1>관심·비교</h1><p class="sub">이 기기에만 저장돼요.</p>${tabs("fav", [["mine", `관심 공고 ${ok.length}`, mine], ["cmp", "한눈에 비교", compare()]])}`;
  }

  /* ---------- 전월세 실거래가: 지금 나온 매물이 아니라 신고된 계약 ---------- */
  let deals = null, dealFail = false;
  const KIND = { apt: "아파트", offi: "오피스텔", villa: "빌라" }, AREA = { dongtan: "동탄", hwaseong: "병점·화성", osan: "오산" };
  async function loadDeals() {
    if (deals) return;
    try { const x = await fetch(`data/trades.json?t=${Date.now()}`, { cache: "no-store" }); if (!x.ok) throw 0; deals = await x.json(); dealFail = false; } catch (e) { dealFail = true; }
    if (last === "price") render();
  }
  function price() {
    const p = view.price, head = `${BACK}<h1>전월세 시세</h1><p class="sub">최근 4개월 동안 <b>실제로 계약해 신고한 가격</b>이에요. 지금 나온 집은 아니에요.</p>`;
    if (!deals) { if (!dealFail) loadDeals(); return head + (dealFail ? '<div class="note mt"><b>시세를 불러오지 못했어요</b>잠시 후 다시 열어 주세요.</div>' : '<p class="loading">시세를 불러오고 있어요.</p>'); }
    const q = p.q.trim().toLowerCase(), mid = o => p.t === "j" ? o.j.dep[1] : o.w.rent[1];
    const a = deals.rows.filter(o => !o.p && o[p.t] && o.r === p.r && (!p.k || o.k === p.k) && (!q || (o.n + " " + o.d).toLowerCase().includes(q))).sort((x, y) => p.s === "low" ? mid(x) - mid(y) : p.s === "many" ? y[p.t].c - x[p.t].c : y[p.t].last.localeCompare(x[p.t].last));
    const sl = (k, label, o) => `<label class="ctl"><select data-p="${k}" aria-label="${label}">${o.map(x => opt(x[0], x[1], p[k])).join("")}</select></label>`, miss = Object.keys(KIND).filter(k => !deals.rows.some(o => o.k === k));
    const rng = x => x[0] === x[2] ? "" : `${K.won(x[0])} ~ ${K.won(x[2])}`;
    const one = o => { const v = o[p.t], w = rng(p.t === "j" ? v.dep : v.rent); return `<article class="card deal"><h3>${esc(/^\(/.test(o.n) ? o.d + " " + o.n.replace(/[()]/g, "") + "번지" : o.n)}</h3><p class="meta">${esc(o.d)} · ${KIND[o.k]} · 전용 ${o.a}㎡(약 ${Math.round(o.a / 3.3058)}평)${o.y ? ` · ${o.y}년` : ""}</p>
      <p class="key">${p.t === "j" ? `전세 ${K.won(v.dep[1])}` : `보증금 ${K.won(v.dep[1])}, 월 ${K.won(v.rent[1])}`}</p><p class="meta">${v.c === 1 ? "계약 1건뿐이라 참고만 하세요" : `계약 ${v.c}건의 중간값${w ? `<br>${p.t === "j" ? "" : "월세 "}${w}` : ""}`} · 최근 ${date(v.last)}</p></article>`; };
    return `${head}<div class="filters"><label class="ctl wide"><input data-p="q" type="search" value="${esc(p.q)}" placeholder="단지 이름·동 검색" aria-label="단지 검색" enterkeyhint="search"></label>
      ${sl("r", "지역", Object.entries(AREA))}${sl("t", "전세 월세", [["j", "전세"], ["w", "월세"]])}${sl("k", "집 종류", [["", "모든 종류"], ...Object.entries(KIND)])}${sl("s", "정렬", [["low", "낮은 가격 순"], ["many", "계약 많은 순"], ["new", "최근 계약 순"]])}</div>
      <div id="pres"><p class="sub" style="margin-bottom:10px"><b>${a.length}곳</b> · ${stamp((p.k ? [(deals.ats || {})[p.k]] : Object.values(deals.ats || {})).filter(Boolean).sort()[0] || deals.at)} 조회${miss.length ? `<br>${miss.map(k => KIND[k]).join("·")} 자료는 아직 받지 못했어요. 없다는 뜻이 아니에요.` : ""}</p>${a.length ? paged(a, one) : '<div class="note"><b>조건에 맞는 계약이 없어요</b>다른 조건으로 찾아보세요.</div>'}</div>
      <details class="mt"><summary>시세 보는 법</summary><div class="in"><p>마음에 드는 집이 이 가격보다 많이 비싸면 깎을 수 있는지 물어보세요.</p><p class="mt8">반대로 훨씬 싸면 허위매물이나 문제가 있는 집일 수 있으니 이유를 꼭 확인하세요.</p><p class="mt8">재계약(갱신)과 공공임대 계약은 보통 더 낮아서 뺐어요. 공공임대는 ‘임대 단지 대기 현황’에서 볼 수 있어요. 층과 상태에 따라 가격이 달라요. 자료: 국토교통부 실거래가</p></div></details>`;
  }

  /* ---------- 이미 지어진 공공임대 단지: 대기자 수와 1년 퇴거 건수. 지금 비어 있는 집 목록이 아닙니다. ---------- */
  let homes = null, homeFail = false;
  const ZONES = { dongtan: ["동탄", ["597"]], byeongjeom: ["병점", ["595"]], osan: ["오산", ["370"]], hwaseong: ["봉담·향남·남양", ["593", "591"]] };
  async function loadHomes() {
    if (homes) return;
    try { const x = await fetch(`data/complexes.json?t=${Date.now()}`, { cache: "no-store" }); if (!x.ok) throw 0; homes = await x.json(); homeFail = false; } catch (e) { homeFail = true; }
    if (last === "line") render();
  }
  /* 같은 단지가 여러 번호로 나뉘어 오면 하나로 합치고, 크기별로 묶습니다. 자격마다 줄이 다르면 더하지 않고 범위로 적습니다. */
  function complexes(zone) {
    const g = new Map(), P = homes.parts;
    ZONES[zone][1].forEach(c => ["info", "wait"].forEach(op => Object.values((P[op + c] || { rows: {} }).rows).forEach(x => {
      const k = [x.n, x.a, x.t].join("|"), o = g.get(k) || { n: x.n, a: x.a, t: x.t, o: x.o, h: 0, y: "", z: new Map() };
      o.h = Math.max(o.h, x.h || 0); o.y = o.y || x.y || ""; g.set(k, o);
      x.u.forEach(u => {
        const m = parseInt(u.s, 10); if (!m) return;
        const z = o.z.get(m) || { m, d: [], r: [], w: [], x: [] }; o.z.set(m, z);
        if (op === "info") { if (u.d) z.d.push(u.d); if (u.r) z.r.push(u.r); } else if (u.w != null) { z.w.push(u.w); if (u.x != null) z.x.push(u.x); }
      });
    })));
    return [...g.values()].map(o => Object.assign(o, { z: [...o.z.values()].sort((a, b) => a.m - b.m) }));
  }
  const ends = a => a.length ? [Math.min(...a), Math.max(...a)] : null;
  function line() {
    const p = view.line, head = `${BACK}<h1>임대 단지 대기 현황</h1><p class="sub">이미 지어진 공공임대 단지의 <b>대기자 수</b>와 <b>1년 동안 나간 집 수</b>예요. 지금 비어 있는 집 목록은 아니에요.</p>`;
    if (!homes) { if (!homeFail) loadHomes(); return head + (homeFail ? '<div class="note mt"><b>자료를 불러오지 못했어요</b>잠시 후 다시 열어 주세요.</div>' : '<p class="loading">단지 자료를 불러오고 있어요.</p>'); }
    const q = p.q.trim().toLowerCase(), codes = ZONES[p.r][1], lost = ["wait", "info"].filter(op => codes.some(c => !homes.parts[op + c])), at = codes.flatMap(c => ["wait" + c, "info" + c]).map(k => (homes.parts[k] || {}).at).filter(Boolean).sort()[0];
    const best = o => o.z.filter(z => z.w.length).map(z => [ends(z.w)[1], -ends(z.x.concat(0))[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1])[0] || [1e6, 0], most = o => Math.max(-1, ...o.z.flatMap(z => z.x)), low = o => Math.min(1e12, ...o.z.flatMap(z => z.d));
    const a = complexes(p.r).filter(o => (p.t ? o.t === p.t : o.t !== "영구임대") && (!q || (o.n + " " + o.a).toLowerCase().includes(q))).map(o => Object.assign(o, { z: o.z.filter(z => z.m >= +p.m) })).filter(o => o.z.length)
      .sort((x, y) => p.s === "many" ? most(y) - most(x) : p.s === "low" ? low(x) - low(y) : best(x)[0] - best(y)[0] || best(x)[1] - best(y)[1]);
    const sl = (k, label, o) => `<label class="ctl"><select data-l="${k}" aria-label="${label}">${o.map(x => opt(x[0], x[1], p[k])).join("")}</select></label>`;
    const rg = (v, f) => v ? v[0] === v[1] ? f(v[0]) : `${f(v[0])}~<wbr>${f(v[1])}` : "", cnt = (v, u) => `${v[0] === v[1] ? "" : v[0].toLocaleString() + "~<wbr>"}<span class="nw">${v[1].toLocaleString()}${u}</span>`, no = '<span class="sub">미공개</span>', man = v => Math.round(v / 1e4).toLocaleString() + "만", mon = v => (Math.round(v / 1e3) / 10).toLocaleString() + "만";
    const one = o => `<article class="card deal"><h3>${esc(o.n)}</h3><p class="meta">${esc(o.t)}${o.h > 29 ? ` · ${o.h.toLocaleString()}세대` : ""}${o.y ? ` · ${esc(o.y)}년` : ""}<br>${esc(o.a.replace(/^경기도\s*/, ""))} · ${esc(o.o)}</p>
      <table class="tbl mt four"><thead><tr><th scope="col">크기</th><th scope="col">보증금<br>월세</th><th scope="col">대기<br>인원</th><th scope="col">1년<br>퇴거</th></tr></thead><tbody>${o.z.map(z => { const w = ends(z.w), x = ends(z.x); return `<tr><th scope="row">${z.m}㎡<br><span class="sub">${Math.round(z.m / 3.3058)}평</span></th><td>${rg(ends(z.d), man) || '<span class="sub">미확인</span>'}${z.r.length ? `<br>월\u00a0${rg(ends(z.r), mon)}` : ""}</td><td>${w ? `<b>${cnt(w, "명")}</b>` : no}</td><td>${w && x ? cnt(x, "건") : no}</td></tr>`; }).join("")}</tbody></table></article>`;
    return `${head}<div class="filters"><label class="ctl wide"><input data-l="q" type="search" value="${esc(p.q)}" placeholder="단지 이름·도로명 검색" aria-label="단지 검색" enterkeyhint="search"></label>
      ${sl("r", "지역", Object.entries(ZONES).map(([k, v]) => [k, v[0]]))}${sl("m", "크기", [["36", "36㎡ 이상"], ["46", "46㎡ 이상"], ["59", "59㎡ 이상"], ["0", "모든 크기"]])}${sl("t", "임대 종류", [["", "모든 종류"], ["국민임대", "국민임대"], ["행복주택", "행복주택"], ["10년임대", "10년 임대"], ["영구임대", "영구임대"]])}${sl("s", "정렬", [["short", "대기 적은 순"], ["many", "퇴거 많은 순"], ["low", "보증금 낮은 순"]])}</div>
      <div id="lres"><p class="sub" style="margin-bottom:10px"><b>${a.length}곳</b>${at ? ` · ${stamp(at)} 조회` : ""}${p.t ? "" : "<br>수급자 등이 대상인 영구임대는 뺐어요. 종류에서 따로 고를 수 있어요."}${lost.length ? `<br>${ZONES[p.r][0]} ${lost.map(x => x === "wait" ? "대기자" : "임대료").join("·")} 자료를 아직 다 받지 못했어요. 없다는 뜻이 아니에요.` : ""}</p>${a.length ? paged(a, one) : '<div class="note"><b>조건에 맞는 단지가 없어요</b>크기나 종류를 바꿔 보세요.</div>'}</div>
      <div class="lk mt"><a href="tel:16001004">LH에 전화하기<small>1600-1004</small></a><a href="tel:15880466">GH에 전화하기<small>1588-0466</small></a></div>
      <details class="mt"><summary>이 표 보는 법</summary><div class="in"><p>대기자가 적고 퇴거가 많은 곳일수록 차례가 빨리 올 수 있어요.</p><p class="mt8"><b>대기자가 0명이어도 바로 들어갈 수 있다는 뜻은 아니에요.</b> 새 모집 공고가 나와야 신청할 수 있어요. 남은 집이 있는지는 단지 이름을 말하고 전화로 물어보세요.</p><p class="mt8">‘0~42명’처럼 적힌 곳은 청년, 고령자 같은 자격마다 줄이 따로 있는 곳이에요.</p><p class="mt8">임대료는 기본 금액을 반올림한 거예요. 자격과 계약 시기에 따라 달라요. 자료: 국토교통부 마이홈포털</p></div></details>`;
  }

  /* ---------- 비용 비교 (입력은 만원) ---------- */
  const BLANK = () => ({ cash: me.cash || "", months: 24, a: { name: "전세", deposit: "", rent: "", loan: "", rate: "", method: "bullet", term: "", mgmt: "", fee: "" }, b: { name: "월세", deposit: "", rent: "", loan: "", rate: "", method: "bullet", term: "", mgmt: "", fee: "" } });
  const num = (id, label, v, unit, ph) => `<label class="f"><span>${label}</span><span class="ctl"><input inputmode="decimal" data-c="${id}" value="${esc(v)}" placeholder="${ph || "0"}" autocomplete="off"><i>${unit}</i></span></label>`;
  function cost() {
    const c = me.cost || (me.cost = BLANK());
    const side = k => { const o = c[k]; return `<div class="card cost"><label class="f"><span>이름</span><span class="ctl"><input data-c="${k}.name" value="${esc(o.name)}" maxlength="40"></span></label><div class="grid2 mt">${num(k + ".deposit", "보증금", o.deposit, "만원")}${num(k + ".rent", "월세", o.rent, "만원")}${num(k + ".loan", "대출금", o.loan, "만원")}${num(k + ".rate", "대출 금리(연)", o.rate, "%")}${num(k + ".mgmt", "관리비(월)", o.mgmt, "만원")}${num(k + ".fee", "중개·이사비", o.fee, "만원")}
      <label class="f wide"><span>대출 갚는 방식</span><span class="ctl"><select data-c="${k}.method">${opt("bullet", "이자만 내고 만기에 원금", o.method)}${opt("annuity", "매달 같은 금액", o.method)}${opt("principal", "매달 같은 원금", o.method)}</select></span></label>${o.method === "bullet" ? "" : num(k + ".term", "대출 기간", o.term, "개월", "거주 기간과 같게")}</div></div>`; };
    return `<h1>전세·월세 비교</h1><p class="sub">두 집에 드는 돈을 같은 기간으로 비교해요.</p>
      <div class="card mt cost"><div class="grid2">${num("cash", "지금 쓸 돈", c.cash, "만원")}${num("months", "살 기간", c.months, "개월")}</div></div>
      <div class="stack cols mt">${side("a")}${side("b")}</div><button class="btn full mt" data-act="docost">비교하기</button><section id="costres">${costRes()}</section>
      <section><h2>전세대출 알아보기</h2><p class="sub">대출 가능 여부와 금리는 심사 뒤에 정해져요.</p><div class="lk mt">${C.links[1][1].map(lk).join("")}</div></section>
      <button class="btn ghost full mt" data-act="costreset">입력 지우기</button>`;
  }
  /* 만원 단위. "1억 5,000"처럼 적어도 15000으로 읽습니다. */
  const f = v => { const s = String(v).replace(/[,\s]/g, ""), m = s.match(/^(\d+(?:\.\d+)?)억(\d+(?:\.\d+)?)?/), n = m ? m[1] * 1e4 + +(m[2] || 0) : parseFloat(s); return isFinite(n) && n > 0 ? n : 0; };
  /* 계산하려면 꼭 있어야 하는데 비어 있는 첫 칸 */
  const costMiss = () => { const c = me.cost; return f(c.months) < 1 ? "months" : ["a", "b"].filter(k => !f(c[k].deposit) && !f(c[k].rent)).map(k => k + ".deposit")[0]; };
  function costRes() {
    const c = me.cost, mk = o => K.plan({ cash: f(c.cash) * 1e4, months: f(c.months), deposit: f(o.deposit) * 1e4, rent: f(o.rent) * 1e4, loan: f(o.loan) * 1e4, rate: f(o.rate), method: o.method, term: f(o.term), mgmt: f(o.mgmt) * 1e4, fee: f(o.fee) * 1e4 });
    if (costMiss() === "months") return '<div class="note"><b>살 기간을 넣어 주세요</b>몇 개월 살지 알아야 계산할 수 있어요.</div>';
    if (costMiss()) return '<div class="note"><b>두 집의 금액을 넣어 주세요</b>보증금이나 월세를 입력하면 바로 계산해요.</div>';
    const A = mk(c.a), B = mk(c.b), err = A.error || B.error;
    if (err) return `<div class="alert due"><b>${err}</b></div>`;
    const diff = Math.abs(A.spent - B.spent), win = A.spent < B.spent ? c.a : c.b;
    const r = (l, k, cls) => `<tr class="${cls || ""}"><th scope="row">${l}</th><td>${K.won(A[k])}</td><td>${K.won(B[k])}</td></tr>`;
    return `<div class="card"><p class="verdict">${diff ? `${esc(win.name || "한쪽")} 쪽이 ${A.months}개월 동안 ${K.won(diff)} 덜 들어요` : "두 집의 비용이 같아요"}</p>
      ${[[A, c.a], [B, c.b]].filter(x => x[0].short && String(c.cash ?? "").trim()).map(x => `<p class="alert due mt">${esc(x[1].name)}: 계약할 때 ${K.won(x[0].short)}이 모자라요.</p>`).join("")}
      <table class="tbl mt"><thead><tr><th></th><th scope="col">${esc(c.a.name || "첫 번째")}</th><th scope="col">${esc(c.b.name || "두 번째")}</th></tr></thead><tbody>
      ${r("계약 때 내 돈", "initial")}${r("매달 내는 돈", "monthly")}${r("월세 합계", "rentTotal")}${r("관리비 합계", "mgmtTotal")}${r("대출 이자 합계", "interest")}${r("처음 드는 비용", "fee")}${r("없어지는 돈", "spent", "sum")}${r("갚은 원금", "principal", "keep")}${r("돌려받을 보증금", "depositBack", "keep")}${r("대출 갚고 남는 돈", "cashBack", "keep")}</tbody></table>
      <p class="sub mt">초록색은 쓴 돈이 아니라 내 몫으로 남는 돈이에요. 갚은 원금과 보증금은 ‘없어지는 돈’에 넣지 않았어요. 보증금을 은행에 두었을 때의 이자와 금리 변동은 반영하지 않아요.</p></div>`;
  }
  const mw = v => v ? String(Math.round(v / 1e4 * 100) / 100) : "";
  function putCost(side, n) { const c = me.cost || (me.cost = BLANK()); Object.assign(c[side], { name: n.title.replace(/\[[^\]]*\]/g, "").trim().slice(0, 22), deposit: n.deposit ? mw(n.deposit[0]) : "", rent: n.rent ? mw(n.rent[0]) : "" }); keep(); }

  /* ---------- 일정·준비 ---------- */
  const progress = () => { const a = C.steps.flatMap(s => s[1]).map(x => x.split("|")[0]), n = a.filter(k => me.done[k]).length; return { n, all: a.length, p: Math.round(n / a.length * 100) }; };
  function agenda() {
    const t = K.kday(now()), o = me.events.map((e, i) => ({ d: e.d, t: e.t, i }));
    Object.keys(me.fav).forEach(id => { const n = all().find(x => x.id === id); if (!n || n.superseded) return; [["start", "접수 시작"], ["end", "접수 마감"], ["docStart", "서류 제출 시작"], ["docEnd", "서류 제출 마감"], ["announce", "당첨 발표"], ["contractStart", "계약 시작"]].forEach(([k, l]) => n[k] && o.push({ d: n[k], t: l, k, sub: n.title, id })); });
    return o.filter(x => x.d.slice(0, 10) >= t).sort((a, b) => a.d.localeCompare(b.d));
  }
  function plan() {
    const p = progress(), a = agenda(), dd1 = (l, v) => `<div class="card dd"><span class="sub">${l}</span><strong>${v ? D(K.dday(v, now())) : "미정"}</strong><span class="sub">${v ? full(v) : "날짜를 정해 주세요"}</span></div>`;
    return `<h1>일정과 입주 준비</h1><div class="two mt">${dd1("입주 목표", me.move)}${dd1("결혼 예정", me.wed)}</div><button class="btn ghost full mt" data-act="settings">날짜 바꾸기</button>
      ${tabs("plan", [["cal", "다가오는 일정", `<section><p class="sub">관심 공고의 일정이 자동으로 들어와요.</p>${a.length ? `<div class="rows mt">${a.map((x, i) => `${i === 6 ? '</div><details class="mt8"><summary>이후 일정 ' + (a.length - 6) + '개</summary><div class="in">' : ""}<div class="row calm"><strong>${later(K.dday(x.d, now()))}</strong><div><p>${esc(x.t)} <span class="nw sub">${date(x.d, true)}</span></p>${x.id ? `<a class="clamp evl" href="#/n/${encodeURIComponent(x.id)}">${esc(x.sub)}</a>` : ""}${x.id ? "" : `<button class="more" data-act="delev" data-i="${x.i}">지우기</button>`}</div></div>`).join("")}</div>${a.length > 6 ? "</details>" : ""}` : '<div class="note mt"><b>예정된 일정이 없어요</b>공고를 관심에 저장하거나 아래에서 직접 추가하세요.</div>'}
      ${a.length ? `<button class="btn soft full mt" data-act="ics">휴대폰 캘린더에 넣기</button><p class="sub mt8">일정 ${a.length}개를 하루 전 알림과 함께 저장해요. 공고가 바뀌어도 캘린더는 저절로 고쳐지지 않아요.</p>` : ""}
      <details class="mt"><summary>일정 직접 추가</summary><div class="in stack"><label class="f"><span>날짜</span><span class="ctl"><input type="date" id="evd"></span></label><label class="f"><span>내용</span><span class="ctl"><input id="evt" maxlength="60" placeholder="예: 집 보러 가기"></span></label><button class="btn" data-act="addev">추가하기</button></div></details></section>`], ["todo", `준비 ${p.n}/${p.all}`, `<section><h2>준비 체크리스트 ${p.n}/${p.all}</h2><div class="bar" role="progressbar" aria-valuenow="${p.p}" aria-valuemin="0" aria-valuemax="100" aria-label="준비 진행률"><i style="width:${p.p}%"></i></div><div class="stack mt">${C.steps.map(([g, it]) => `<div class="card"><h3>${g}</h3><div class="mt8">${it.map(x => { const [k, t] = x.split("|"); return `<label class="check"><input type="checkbox" data-done="${k}"${me.done[k] ? " checked" : ""}><span>${t}</span></label>`; }).join("")}</div></div>`).join("")}</div></section>`], ["wed", "혼인신고", `<section class="card"><h2>혼인신고, 언제 해야 하나요?</h2><p class="mt8">미리 정답을 정해 드릴 수 없어요. 공고마다 혼인 사실을 증명해야 하는 날짜가 다르고, 혼인신고를 하면 소득·자산을 부부 합산으로 보는 등 유불리가 달라질 수 있어요.</p><p class="mt8">관심 공고의 공고문에서 이 세 가지를 확인하세요.</p><ul class="mt8"><li>· 예비신혼부부로 신청할 수 있는지</li><li>· 혼인관계증명서를 언제까지 내야 하는지</li><li>· 기한을 넘기면 계약이 취소되는지</li></ul></section>`]])}`;
  }

  /* ---------- 공식 사이트·조회 결과 ---------- */
  const lk = ([n, d, u]) => `<a href="${safe(u)}" target="_blank" rel="noopener">${n}<small>${d}</small></a>`;
  const SN = { ok: ["성공", "ok"], partial: ["일부 성공", "mid"], fail: ["실패", "bad"], nokey: ["인증키 필요", "bad"], seed: ["초기 확인", "mid"] };
  function sites() {
    const h = health(), src = (st && st.sources) || [], hist = ((st && st.history) || []).slice(-10).reverse();
    return `<h1>공식 사이트</h1>${C.links.map(([g, l], i) => `<section${i ? "" : ' style="margin-top:16px"'}><h2>${g}</h2>${i === 2 ? '<p class="sub">민간 매물은 허용된 연동 방법이 없어 자동으로 가져오지 않아요. 아래 사이트에서 직접 검색하세요.</p>' : ""}<div class="lk mt">${l.map(lk).join("")}</div></section>`).join("")}
      <section><div class="card state ${h.k}"><div><h2><span class="dot"></span>${esc(h.t)}</h2><p class="sub">${esc(h.d)}</p></div><button class="btn ghost" data-act="refresh">새로고침</button></div>
      <details class="mt8"><summary>기관별 조회 결과</summary><div class="in">${src.map(s => { const x = s.at ? SN[s.state] : ["조회 전", "mid"]; return `<div class="src"><b>${esc(s.name)}</b><b class="${x[1]}">${x[0]}${s.count != null && s.state !== "fail" ? ` ${s.count}건` : ""}</b><small>${s.at ? stamp(s.at) : "-"} · ${esc(s.note || "이상 없음")}</small></div>`; }).join("") || "기록이 없어요."}</div></details>
      <details><summary>최근 조회 기록</summary><div class="in">${hist.map(x => `<div class="src"><b>${stamp(x.at)}</b><b class="${SN[x.state][1]}">${x.ok}/${x.all}곳</b><small>처음 본 공고 ${x.new}건${x.failed.length ? " · 실패: " + esc(x.failed.join(", ")) : ""}</small></div>`).join("") || '<p class="sub">자동 수집이 시작되면 시간별 기록이 쌓여요.</p>'}</div></details>
      <details><summary>새로고침은 무엇을 하나요?</summary><div class="in"><p>서버가 기관을 조회해 저장한 결과 중 가장 최근 것을 불러와요. 화면을 열어 두면 2분마다 새 결과가 있는지 확인해요. GH·경기포털·화성시·HUG는 한 시간에 한 번, 임대 단지 대기자 수는 두 시간마다 조회해요. 누를 때마다 기관에 직접 접속하지는 않아요.</p></div></details>
      <details><summary>자료 출처와 이용 기준</summary><div class="in"><p>LH, GH, 마이홈, 청약홈, 경기도, 화성시, HUG가 공개한 공고를 출처와 함께 보여줘요. 시세와 임대 단지 자료는 국토교통부가 공공데이터포털에 공개한 것이에요. 기관이 자동 접근을 막은 페이지와 파일은 가져오지 않아요.</p><p class="mt8">지도는 카카오맵이에요(안 열릴 때만 OpenStreetMap). 일부 동네 위치는 <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap 기여자</a>의 자료예요. 지도를 열면 그쪽 서버에 접속 기록(IP 주소와 보고 있는 지역)이 남을 수 있어요. 공고에 적힌 집 주소로 위치를 찾지만, 내 조건·내 장소·관심 공고는 보내지 않아요.</p><p class="mt8">이 앱은 공공기관이나 부동산 중개업소와 관계가 없고, 신청이나 계약을 대신하지 않아요.</p></div></details></section>
      <section><h2>새 공고 알림</h2><p class="sub">동탄 새 공고와 가까운 공가가 뜨면 휴대폰으로 알려드려요. 앱 설치나 가입은 없어요.</p><button class="btn soft full mt" data-act="page" data-v="alarm">${bell ? "알림 확인하기" : "알림 받기"}</button></section>
      <section><h2>내 정보</h2><p class="sub">예산, 날짜, 관심 공고, 체크리스트는 서버로 보내지 않고 이 브라우저에만 저장해요. 브라우저 기록을 지우면 함께 사라져요.</p><details class="mt"><summary>홈 화면에 추가하기</summary><div class="in"><p>아이폰: Safari 공유 버튼 → 홈 화면에 추가</p><p class="mt8">갤럭시: Chrome 또는 삼성 인터넷 메뉴 → 홈 화면에 추가</p></div></details>${window.top === window ? '<button class="btn ghost full mt" data-act="share">링크 공유하기</button>' : ""}<button class="btn ghost full mt8" data-act="wipe">저장한 내 정보 모두 지우기</button></section>`;
  }

  /* ---------- 휴대폰 알림: 이름·전화번호 없이, 이 휴대폰이 만든 코드만으로 ---------- */
  const BELL = "ourfirsthome.alarm";
  let bell = null;
  try { bell = JSON.parse(localStorage.getItem(BELL) || "null"); } catch (e) { /* 저장이 막힌 브라우저 */ }
  const b64 = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const canBell = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && !!(window.crypto && crypto.subtle);
  const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent);
  function alarmPage() {
    const a = (st && st.alarm) || {}, on = bell && (a.on || []).includes(bell.id), cut = bell && (a.off || []).includes(bell.id), blocked = canBell() && Notification.permission === "denied";
    const start = '<button class="btn full mt" data-act="bellon">알림 켜기</button>', stop = '<button class="btn ghost full mt8" data-act="belloff">알림 끄기</button>';
    const body = !canBell() ? `<div class="note"><b>${IOS ? "홈 화면에 추가한 뒤 켤 수 있어요" : "이 브라우저에서는 알림을 켤 수 없어요"}</b>${IOS ? "Safari에서 이 앱을 열고 공유 버튼을 눌러 ‘홈 화면에 추가’를 하세요. 홈 화면에 생긴 아이콘으로 다시 들어오면 ‘알림 켜기’가 나와요." : "카카오톡 안에서 열었다면 Chrome이나 삼성 인터넷으로 다시 열어 주세요."}</div>`
      : blocked ? '<div class="note"><b>알림이 차단되어 있어요</b>휴대폰 브라우저 설정의 알림에서 이 사이트를 ‘허용’으로 바꾼 뒤 다시 들어와 주세요.</div>'
      : on ? `<div class="card"><h2>알림이 켜져 있어요</h2><p class="mt8">새 공고가 올라오면 이 휴대폰으로 알려드려요.</p>${stop}</div>`
      : cut ? `<div class="card"><h2>알림 연결이 끊겼어요</h2><p class="mt8">다시 켜고, 새로 만든 코드를 한 번 더 보내 주세요.</p>${start}</div>`
      : bell ? `<div class="card"><h2>코드를 보내면 끝나요</h2><p class="mt8">아래 코드를 이 앱을 만들어 준 사람에게 보내 주세요. 등록되면 ‘알림이 연결됐어요’라는 알림이 와요.</p><div class="btns mt"><button class="btn" data-act="bellsend">코드 보내기</button><button class="btn ghost" data-act="bellcopy">코드 복사</button></div><p class="sub mt">코드를 아는 사람은 이 휴대폰에 알림을 보낼 수 있으니 다른 곳에는 올리지 마세요.</p>${stop}</div>`
      : `<div class="card"><h2>이런 때 알려드려요</h2><ul class="mt8"><li>· 동탄에 새 공고가 올라왔을 때</li><li>· 병점·화성·오산에 공가나 추가 모집이 나왔을 때</li><li>· 그 공고의 접수 시작일과 마감 전날</li></ul><p class="sub mt">밤 10시부터 아침 7시까지는 울리지 않고 아침에 알려드려요.</p>${start}</div>`;
    return `${BACK}<h1>새 공고 알림</h1><div class="stack mt">${body}<details><summary>내 정보는 안전한가요?</summary><div class="in"><p>이름, 전화번호, 이메일을 받지 않아요. 알림에는 공개된 공고 내용만 담겨요.</p><p class="mt8">코드에는 구글이나 애플이 이 휴대폰에 붙인 알림 주소가 들어 있어요. 공개되지 않는 곳에만 보관하고, 알림을 끄면 더는 쓸 수 없어요.</p></div></details></div>`;
  }
  async function bellOff() {
    try { const r = await navigator.serviceWorker.getRegistration(), s = r && await r.pushManager.getSubscription(); if (s) await s.unsubscribe(); } catch (e) { /* 이미 꺼진 상태 */ }
    bell = null;
    try { localStorage.removeItem(BELL); } catch (e) { /* 저장이 막힌 브라우저 */ }
  }
  async function bellOn() {
    if (await Notification.requestPermission() !== "granted") return render();
    await navigator.serviceWorker.register("sw.js");
    const r = await navigator.serviceWorker.ready, old = await r.pushManager.getSubscription();
    if (old) await old.unsubscribe();
    const k = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
    const s = (await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: new Uint8Array(await crypto.subtle.exportKey("raw", k.publicKey)) })).toJSON();
    const d = (await crypto.subtle.exportKey("jwk", k.privateKey)).d, enc = x => new TextEncoder().encode(x);
    const id = [...new Uint8Array(await crypto.subtle.digest("SHA-256", enc(s.endpoint)))].map(x => x.toString(16).padStart(2, "0")).join("").slice(0, 12);
    bell = { id, code: "HOME1." + b64(enc(JSON.stringify({ e: s.endpoint, p: s.keys.p256dh, a: s.keys.auth, k: d }))) };
    localStorage.setItem(BELL, JSON.stringify(bell));
    render();
  }

  /* ---------- 내 조건 ---------- */
  let draft;
  function settings(first) {
    draft = { goals: me.goals.slice(), move: me.move, wed: me.wed, cash: me.cash, limit: me.limit };
    const d = $("#dlg");
    const paint = () => { d.innerHTML = `<div class="in"><h2>${first ? "어떤 집을 찾고 있나요?" : "내 조건"}</h2><p class="sub">여러 개 골라도 돼요. 이 기기에만 저장돼요.</p>
      <div class="goals">${Object.entries(C.goals).map(([k, g]) => `<button data-goal="${k}" aria-pressed="${draft.goals.includes(k)}">${g.t}</button>`).join("")}</div>
      <div class="grid2"><label class="f"><span>입주 목표일</span><span class="ctl"><input type="date" data-d="move" value="${esc(draft.move)}"></span></label><label class="f"><span>결혼 예정일</span><span class="ctl"><input type="date" data-d="wed" value="${esc(draft.wed)}"></span></label>
      <label class="f"><span>집에 쓸 수 있는 돈</span><span class="ctl"><input inputmode="numeric" data-d="cash" value="${esc(draft.cash)}" placeholder="선택"><i>만원</i></span></label><label class="f"><span>월 주거비 한도</span><span class="ctl"><input inputmode="numeric" data-d="limit" value="${esc(draft.limit)}" placeholder="선택"><i>만원</i></span></label></div>
      <div class="btns mt" style="margin-top:20px"><button class="btn ghost" data-act="skip">${first ? "건너뛰기" : "취소"}</button><button class="btn" data-act="save">저장</button></div></div>`; };
    paint();
    d.onclick = e => { const g = e.target.closest("[data-goal]"); if (g) { const k = g.dataset.goal, i = draft.goals.indexOf(k); i < 0 ? draft.goals.push(k) : draft.goals.splice(i, 1); g.setAttribute("aria-pressed", i < 0); } };
    d.oninput = e => { if (e.target.dataset.d) draft[e.target.dataset.d] = e.target.value; };
    d.onclose = () => { if (!me.asked) { me.asked = true; keep(); } };
    d.showModal ? d.showModal() : d.setAttribute("open", "");
  }

  /* ---------- 라우팅·이벤트 ---------- */
  const I = { home: '<path d="M4 11 12 4l8 7v9H4z"/>', fav: '<path d="M12 20 4.5 12.7a4.7 4.7 0 0 1 6.7-6.6l.8.8.8-.8a4.7 4.7 0 0 1 6.7 6.6z"/>', cost: '<path d="M5 4h14v16H5zM8 8h8M8 12h2M14 12h2M8 16h2M14 16h2"/>', plan: '<path d="M4 6h16v14H4zM4 10h16M8 3v4M16 3v4"/>', sites: '<path d="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>' };
  const TAB = [["", "홈", "home"], ["fav", "관심", "fav"], ["cost", "비용 비교", "cost"], ["plan", "일정", "plan"], ["sites", "공식 사이트", "sites"]];
  let last = null;
  function render(stay) {
    const h = location.hash.replace(/^#\/?/, ""), [r, id] = [h.split("/")[0], decodeURIComponent(h.split("/").slice(1).join("/"))];
    if (stay && last === h && (/^(map)$/.test(r) && $("#sheet") && !$("#sheet").hidden || view.pick)) return;
    if (stay && last === h && r === "map" && map && $("#map")) return freshMap();
    if (stay && last === h && /^(cost|list|price|line)$/.test(r) && document.activeElement && /INPUT|SELECT/.test(document.activeElement.tagName)) return;
    $("#topday").innerHTML = me.move ? `입주 <b>${D(K.dday(me.move, now()))}</b>` : "내 조건";
    if (last !== h && r === "n" && !back) view.tab.d = "when";
    $("#main").innerHTML = (({ list, fav, cost, plan, sites, vac: vacPage, call: callPage, soon: soonPage, map: mapPage, price, line, types: typesPage, alarm: alarmPage, n: () => detail(id) }[r] || home)()).replace(/ · /g, "\u00a0· ");
    $("#tabs").innerHTML = TAB.map(([p, t, i]) => `<a href="#/${p}"${(p === r || p === "sites" && r === "alarm" || p === "" && /^(list|n|vac|call|soon|types|map|price|line)$/.test(r)) ? ' aria-current="page"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true">${I[i]}</svg>${t}</a>`).join("");
    if (last !== h) { window.scrollTo(0, pos[h] && back ? pos[h] : 0); if (last !== null) $("#main").focus({ preventScroll: true }); }
    back = false; last = h;
    mountMap();
  }
  const pos = {}; let back = false, tt;
  window.addEventListener("scroll", () => { if (last !== null) pos[last] = window.scrollY; }, { passive: true });
  window.addEventListener("popstate", () => { back = true; });
  window.addEventListener("hashchange", () => render());
  function toast(t) { const e = $("#toast"); e.textContent = t; e.classList.add("on"); clearTimeout(tt); tt = setTimeout(() => e.classList.remove("on"), 2800); }
  const go = h => { if (location.hash === h) render(); else location.hash = h; };
  const reset = o => { view.pin = view.at = null; view.page = 1; view.list = Object.assign({ q: "", tier: "", type: "", kind: "", status: "live", sort: "near" }, o); };

  const act = {
    settings: () => settings(false), refresh: b => { b.disabled = true; load(true); },
    page: b => { view.page = 1; if (b.dataset.v === "vac") view.tab.vac = "now"; go("#/" + b.dataset.v); }, region: b => { reset({ tier: b.dataset.v }); go("#/list"); }, more: () => { view.more = !view.more; const y = scrollY; render(); scrollTo(0, y); },
    next: () => { const e = $(".slides"), w = e.clientWidth, i = Math.round(e.scrollLeft / w) + 1; e.scrollTo({ left: i < e.children.length ? i * w : 0, behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" }); },
    find: () => { reset(); go("#/list"); },   /* 앞서 고른 조건이 남아 일부만 보이지 않도록 늘 전체에서 시작합니다. */
    kind: b => { reset({ kind: b.dataset.v }); go("#/list"); },
    type: b => { if ((C.types[b.dataset.v] || {}).ext) return go("#/sites"); reset({ type: b.dataset.v }); go("#/list"); },
    clear: () => { reset(); render(); },
    doubts: () => { reset({ status: "check" }); render(); scrollTo(0, 0); }, vacmap: () => { reset({ kind: "any" }); go("#/map"); }, tomap: () => { reset(); go("#/map"); },
    pg: b => { view.page = +b.dataset.v; const box = () => $("#res") || $("#pres") || $("#lres") || $("main"), y = box().getBoundingClientRect().top + scrollY - $(".top").offsetHeight - 12; render();
      /* 마지막 쪽이 짧아도 목록이 늘 같은 높이에서 시작하게 합니다. */
      if (box().id) box().style.minHeight = innerHeight - $(".top").offsetHeight - $(".tabs").offsetHeight + "px";
      scrollTo(0, Math.max(0, y)); const c = $('.pager [aria-current]'); c && c.focus({ preventScroll: true }); },
    tab: b => { view.tab[b.dataset.k] = b.dataset.v; const y = scrollY; render(); scrollTo(0, y); const e = $(`.tabbar [data-v="${b.dataset.v}"]`); e && e.focus({ preventScroll: true }); },
    pastgo: () => { view.tab.vac = "past"; go("#/vac"); },
    chip: b => { const k = b.dataset.k, v = b.dataset.v; view.list[k] = view.list[k] === v ? "" : v; view.pin = null; view.at = map ? map.view() : null; render(); const e = $(`.chips [data-v="${v}"]`); e && e.scrollIntoView({ block: "nearest", inline: "center" }); },
    pick: () => { view.pick = !view.pick; document.body.classList.toggle("picking", view.pick); act.shut(); if (view.pick) toast("회사나 자주 가는 곳을 지도에서 눌러 주세요."); },
    shut: () => { view.pin = null; $("#sheet").hidden = true; paintPins(); },
    ics: () => { const u = URL.createObjectURL(new Blob([ics(agenda())], { type: "text/calendar;charset=utf-8" })), a = document.createElement("a"); a.href = u; a.download = "our-first-home.ics"; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 6e4); toast("받은 파일을 열면 캘린더에 추가돼요."); }, back: () => history.length > 1 ? history.back() : go("#/"),
    fav: b => { const id = b.dataset.id, n = all().find(x => x.id === id); if (me.fav[id]) delete me.fav[id]; else me.fav[id] = { id, title: n.title, at: Date.now() }; keep(); document.querySelectorAll(`.heart[data-id="${CSS.escape(id)}"]`).forEach(x => x.setAttribute("aria-pressed", !!me.fav[id])); toast(me.fav[id] ? "관심에 저장했어요. 일정에도 들어가요." : "관심에서 뺐어요."); if (last === "fav") render(); },
    docost: () => { const miss = costMiss(), e = miss && $(`[data-c="${miss}"]`);
      if (e) { toast(miss === "months" ? "살 기간을 넣어 주세요." : `${miss[0] === "a" ? "첫" : "두"} 번째 집의 보증금이나 월세를 넣어 주세요.`); e.focus(); return; }
      $("#toast").classList.remove("on"); if (document.activeElement) document.activeElement.blur(); const r = $("#costres"); r.innerHTML = costRes(); scrollTo(0, Math.max(0, r.getBoundingClientRect().top + scrollY - $(".top").offsetHeight - 8)); },
    tocost: b => { const n = all().find(x => x.id === b.dataset.id), c = me.cost || (me.cost = BLANK()), s = f(c.a.deposit) || f(c.a.rent) ? "b" : "a"; putCost(s, n); go("#/cost"); toast(n.deposit || n.rent ? "가장 낮은 금액을 넣었어요. 집에 맞게 고쳐 주세요." : "금액이 미확인이라 직접 입력해 주세요."); },
    cmp: b => { const g = i => all().find(n => n.id === i); putCost("a", g(b.dataset.a)); putCost("b", g(b.dataset.b)); go("#/cost"); }, cmpgo: () => { view.tab.fav = "cmp"; go("#/fav"); },
    costreset: () => { me.cost = BLANK(); keep(); render(); }, skip: () => { me.asked = true; keep(); $("#dlg").close(); },
    save: () => { Object.assign(me, draft, { asked: true }); if (me.cost && !me.cost.cash) me.cost.cash = me.cash; keep(); $("#dlg").close(); render(); toast("저장했어요."); },
    addev: () => { const d = $("#evd").value, t = $("#evt").value.trim(); if (!d || !t) return toast("날짜와 내용을 모두 넣어 주세요."); me.events.push({ d, t }); keep(); render(); toast("일정을 추가했어요."); },
    delev: b => { me.events.splice(+b.dataset.i, 1); keep(); render(); },
    bellon: b => { b.disabled = true; bellOn().catch(async () => { await bellOff(); render(); toast("알림을 켜지 못했어요. 인터넷 연결을 확인하고 다시 눌러 주세요."); }); },
    belloff: () => bellOff().then(() => { render(); toast("알림을 껐어요."); }),
    bellcopy: () => navigator.clipboard.writeText(bell.code).then(() => toast("코드를 복사했어요."), () => toast("복사하지 못했어요. ‘코드 보내기’를 눌러 주세요.")),
    bellsend: () => navigator.share ? navigator.share({ text: bell.code }).catch(() => {}) : act.bellcopy(),
    wipe: b => { if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = "정말 지우려면 한 번 더 누르세요"; return; } bellOff(); me = Object.assign({}, DEF, { goals: [], fav: {}, done: {}, events: [], asked: true }); keep(); render(); toast("모두 지웠어요."); },
    share: async () => { const u = location.href.split("#")[0]; try { if (navigator.share) await navigator.share({ title: "우리의 첫 집", url: u }); else { await navigator.clipboard.writeText(u); toast("링크를 복사했어요."); } } catch (e) { if (e.name !== "AbortError") toast("주소창의 링크를 복사해 주세요."); } }
  };
  document.addEventListener("scroll", e => { const t = e.target; if (t.classList && t.classList.contains("slides") && $("#cnt")) $("#cnt").textContent = Math.round(t.scrollLeft / t.clientWidth) + 1; }, true);
  document.addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (b && act[b.dataset.act]) act[b.dataset.act](b); });
  document.addEventListener("input", e => {
    const t = e.target;
    if (t.dataset.c) { const p = t.dataset.c.split("."), c = me.cost; p[1] ? c[p[0]][p[1]] = t.value : c[p[0]] = t.value; keep(); if (p[1] === "method") { const y = scrollY; render(); scrollTo(0, y); } else $("#costres").innerHTML = costRes(); }
    if (t.dataset.f) { view.list[t.dataset.f] = t.value; view.page = 1; view.pin = null; view.at = null; if (t.dataset.f === "q") $("#res").innerHTML = results(); else { const y = scrollY; render(); scrollTo(0, y); } }
    if (t.dataset.p) { view.price[t.dataset.p] = t.value; view.page = 1; if (t.dataset.p === "q") { const d = document.createElement("div"); d.innerHTML = price(); $("#pres").innerHTML = d.querySelector("#pres").innerHTML; } else { const y = scrollY; render(); scrollTo(0, y); } }
    if (t.dataset.l) { view.line[t.dataset.l] = t.value; view.page = 1; if (t.dataset.l === "q") { const d = document.createElement("div"); d.innerHTML = line(); $("#lres").innerHTML = d.querySelector("#lres").innerHTML; } else { const y = scrollY; render(); scrollTo(0, y); } }
    if (t.dataset.cmp) { const v = [...document.querySelectorAll("[data-cmp]")].map(e => e.value); if (v[0] === v[1]) { toast("서로 다른 집을 골라 주세요."); render(); return; } me.cmp = v; keep(); const y = scrollY; render(); scrollTo(0, y); }
    if (t.dataset.done) { me.done[t.dataset.done] = t.checked; keep(); const y = scrollY; render(); scrollTo(0, y); }
  });
  if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => { const u = (e.data || {}).go; if (/^#\/[\w%.\-/]*$/.test(u || "")) load().then(() => go(u)); });
  setInterval(() => document.visibilityState === "visible" && load(), 12e4);
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && (newest(), load()));
  newest();
  load().then(() => { if (last === null) render(); if (!me.asked && !location.hash.replace(/^#\/?/, "")) settings(true); });
})();
