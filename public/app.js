(function () {
  "use strict";
  const C = window.Content, K = window.Calc, $ = s => document.querySelector(s);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safe = u => /^https?:\/\//.test(u || "") ? esc(u) : "#";
  const TIERS = Object.keys(C.tiers);

  /* ---------- 이 기기에만 저장 ---------- */
  const KEY = "ourfirsthome.v1", DEF = { move: "", wed: "", cash: "", limit: "", goals: [], fav: {}, done: {}, events: [], cost: null, asked: false };
  let me = Object.assign({}, DEF);
  try { me = Object.assign({}, DEF, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) { /* 저장이 막힌 브라우저 */ }
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(me)); } catch (e) { toast("이 브라우저에서는 저장할 수 없어요."); } };

  let data = { notices: [], at: null }, st = null, loadFail = false;
  const view = { tier: null, seg: null, map: false, at: null, pin: null, list: { q: "", tier: "", type: "", kind: "", status: "live", sort: "near" } };
  const now = () => new Date();

  /* ---------- 불러오기 ---------- */
  async function load(manual) {
    const before = st && st.at;
    try {
      if (window.__DATA__) { data = window.__DATA__.notices; st = window.__DATA__.status; }
      else {
        const g = f => fetch(`data/${f}.json?t=${Date.now()}`, { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
        const [a, b] = await Promise.all([g("notices"), g("status")]);
        data = a; st = b;
      }
      loadFail = false;
    } catch (e) { loadFail = true; }
    if (manual || (st && st.at) !== before || loadFail) render(true);
    if (manual) toast(loadFail ? "불러오지 못했어요. 인터넷 연결을 확인해 주세요." : st.at !== before ? "새 조회 결과를 불러왔어요." : st.state === "seed" ? "아직 자동 수집을 시작하지 않은 상태예요." : "지금 보는 내용이 가장 최근 조회 결과예요.");
  }

  /* ---------- 표시 도구 ---------- */
  const WD = "일월화수목금토";
  const date = (d, t) => { if (!d) return ""; const x = d.slice(0, 10), w = WD[new Date(x + "T00:00:00Z").getUTCDay()]; return `${+x.slice(5, 7)}월 ${+x.slice(8, 10)}일(${w})${t && d.length > 10 ? " " + d.slice(11, 16) : ""}`; };
  const full = d => d ? (d.slice(0, 4) === K.kday(now()).slice(0, 4) ? "" : d.slice(0, 4) + "년 ") + date(d, true) : "";
  const ym = s => s ? `${s.slice(0, 4)}년 ${+s.slice(5, 7)}월` : "";
  const stamp = s => s ? date(K.kday(new Date(s))) + " " + new Date(new Date(s).getTime() + 324e5).toISOString().slice(11, 16) : "기록 없음";
  const D = n => n === 0 ? "D-day" : n > 0 ? "D-" + n : "D+" + -n;
  const span2 = (a, b) => !a ? "" : !b || a === b ? full(a) : `<span class="nw">${full(a)}</span> ~ <span class="nw">${full(b)}</span>`;
  const range = r => !r ? null : r[0] === r[1] ? K.won(r[0]) : `${K.won(r[0])} ~ ${K.won(r[1])}`;
  const dd = (v, c) => v ? `<dd class="${c || ""}">${v}</dd>` : `<dd class="no">미확인</dd>`;
  const isSale = n => /sale|officetel/.test(n.type) || n.type === "hope" && !!n.price;
  const S = n => K.status(n, now());
  const tname = t => (C.types[t] || C.types.other).n;
  const CITY = /가평|고양|과천|광명|구리|군포|김포|남양주|동두천|부천|성남|수원|시흥|안산|안성|안양|양주|양평|여주|연천|오산|용인|의왕|의정부|이천|파주|평택|포천|하남|화성/;
  const CITY_NAME = c => c + (/가평|양평|연천/.test(c) ? "군" : "시");
  const place = n => {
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
    if (n.correction && !n.superseded) o.push('<span class="b">정정 공고</span>');
    return `<div class="badges">${o.join("")}</div>`;
  }
  /* 'D-4'만으로는 시작인지 마감인지 알 수 없어, 항상 말로 씁니다. */
  const later = d => d <= 0 ? "오늘" : d === 1 ? "내일" : `${d}일 뒤`, remain = d => d <= 0 ? "오늘까지" : d === 1 ? "내일까지" : `${d}일 남음`;
  function when(n) {
    const s = S(n);
    if (s.key === "soon") return ["접수 시작", `${date(n.start, true)} <span class="nw go">${later(s.d)}</span>`];
    if (n.end) return ["접수 마감", `${date(n.end, true)}${K.live(s.key) ? ` <em class="nw">${remain(s.d)}</em>` : ""}`];
    return ["접수", ""];
  }
  function card(n) {
    const u = n.units.length && n.units.some(x => x.tier === n.tier && (x.supply || x.recruit));
    const cnt = n.unitCount && u ? `<br><span class="nw">공급 ${n.unitCount.toLocaleString()}호</span>${n.recruit ? ` · <span class="nw">예비 ${n.recruit.toLocaleString()}명 모집</span>` : ""}` : "";
    const rep = n.repPrice ? " (대표)" : "", money = isSale(n) ? `<div class="wide"><dt>분양가</dt>${dd(range(n.price))}</div>` : !n.deposit && !n.rent ? `<div class="wide"><dt>보증금·월 임대료</dt>${dd("")}</div>` : `<div><dt>보증금${rep}</dt>${dd(range(n.deposit))}</div><div><dt>월 임대료${rep}</dt>${dd(range(n.rent))}</div>`;
    return `<article class="card n">${badges(n)}${heart(n)}<h3 class="clamp"><a href="#/n/${encodeURIComponent(n.id)}">${esc(n.title)}</a></h3>
      <p class="meta">${esc(place(n))} · ${esc(tname(n.type))}${cnt}</p>
      <dl class="nums">${money}<div class="wide"><dt>${when(n)[0]}</dt>${dd(when(n)[1])}</div></dl></article>`;
  }
  const row = n => { const s = S(n), go = s.key === "soon"; return `<a class="row ${go ? "start" : "end"}" href="#/n/${encodeURIComponent(n.id)}"><div class="left"><small>${go ? "시작" : "마감"}</small><strong>${go ? later(s.d) : remain(s.d)}</strong></div><div><p class="clamp">${esc(n.title)}</p><small>${esc(place(n))} · ${date(go ? n.start : n.end, true)}</small></div></a>`; };

  /* ---------- 조회 상태: '없음'과 '실패'를 섞지 않기 ---------- */
  function health() {
    if (loadFail || !st) return { k: "fail", t: "공고를 불러오지 못했어요", d: "공고가 없다는 뜻이 아니에요. 잠시 후 다시 시도해 주세요." };
    const src = st.sources || [], good = src.filter(s => s.state === "ok" || s.state === "partial"), bad = src.filter(s => s.state === "fail" || s.state === "nokey");
    if (st.state === "seed") return { k: "seed", t: "자동 수집 시작 전", d: `${stamp(st.at)}에 확인한 공식 자료예요. 서버를 배포하면 매시간 갱신돼요.` };
    const age = (now() - new Date(st.at)) / 36e5, late = age > 3 ? ` 마지막 조회가 ${Math.floor(age)}시간 전이에요.` : "";
    if (st.state === "fail") return { k: "fail", t: "최근 조회에 실패했어요", d: `공고가 없다는 뜻이 아니에요. ${stamp(st.lastSuccess)}에 확인한 공고를 보여드려요.` };
    if (bad.length) return { k: "partial", t: `${src.length}곳 중 ${good.length}곳만 조회했어요`, d: `${stamp(st.at)} · 확인 못 한 곳: ${bad.map(s => s.name).join(", ")}${late}` };
    return { k: age > 3 ? "partial" : "ok", t: `${src.length}곳 모두 조회했어요`, d: stamp(st.at) + late };
  }
  function none(what, extra) {
    const h = health();
    const msg = { ok: "조회한 범위에서 확인되지 않았습니다.", partial: "조회에 성공한 기관에서는 확인되지 않았습니다. 나머지 기관은 아직 알 수 없어요.", fail: "조회에 실패해 공고가 있는지 알 수 없습니다.", seed: "확인한 공식 자료 범위에서는 없었습니다." }[h.k];
    return `<div class="note"><b>${esc(what)}</b>${msg}${extra || ""}</div>`;
  }

  /* ---------- 홈 ---------- */
  const SEG = { left: ["공가·남은 집", n => V(n) === "left" || V(n) === "extra"], fresh: ["새 공고", n => !!K.fresh(n, now())], wait: ["예비 모집", n => V(n) === "wait"] };
  function home() {
    const L = lives(), cnt = t => L.filter(n => n.tier === t).length;
    const tier = view.tier || TIERS.find(t => cnt(t)) || "dongtan", inT = L.filter(n => n.tier === tier);
    const c = k => inT.filter(SEG[k][1]), seg = view.seg || Object.keys(SEG).find(k => c(k).length) || "left";
    const items = c(seg).sort(byEnd), h = health();
    const other = TIERS.filter(t => t !== tier && L.some(n => n.tier === t && SEG[seg][1](n)));
    const order = (a, b) => S(a).d - S(b).d || TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier);
    const closing = L.filter(n => S(n).key === "open" && S(n).d <= 7).sort(order), opening = L.filter(n => S(n).key === "soon" && S(n).d <= 7).sort(order);
    const soonBox = (t, d, a, st) => `<div class="head" style="margin-bottom:8px"><div><h2>${t}</h2><p class="sub">${d}</p></div>${a.length > 3 ? `<a class="more" href="#/list" data-act="seeall" data-status="${st}">모두 보기</a>` : ""}</div>${a.length ? `<div class="rows">${a.slice(0, 3).map(row).join("")}</div>` : none(st === "open" ? "7일 안에 마감하는 공고" : "7일 안에 시작하는 공고")}`;
    const go = other.length ? `<div><button class="btn soft" data-act="tier" data-v="${other[0]}">${C.tiers[other[0]]}에서 보기</button></div>` : "";
    const pg = progress();
    return `<section><h1>오늘 볼 집</h1>
      ${vac(L, h)}
      <a class="btn ghost full mapgo" href="#/list" data-act="tomap">전체 공고를 지도에서 보기</a>
      <div class="rail" role="group" aria-label="지역 선택">${TIERS.map(t => `<button data-act="tier" data-v="${t}" aria-pressed="${t === tier}"><b>${cnt(t)}</b><span>${C.tiers[t]}</span></button>`).join("")}</div>
      ${cnt("dongtan") ? "" : `<p class="sub" style="margin-bottom:12px">${h.k === "fail" ? "동탄 공고가 있는지 아직 알 수 없어요." : "동탄 주소가 확인된 모집 공고는 조회한 범위에서 확인되지 않았습니다."}</p>`}
      <div class="seg" role="group" aria-label="공고 종류">${Object.keys(SEG).map(k => `<button data-act="seg" data-v="${k}" aria-pressed="${k === seg}">${SEG[k][0]} <b>${c(k).length}</b></button>`).join("")}</div>
      ${seg === "wait" && items.length ? '<p class="sub" style="margin-bottom:12px">지금 빈 집이 아니라, 순번을 받아 두고 집이 나면 계약하는 공고예요.</p>' : ""}
      <div class="stack cols">${items.slice(0, 3).map(card).join("") || none(`${C.tiers[tier]}의 ${SEG[seg][0]}`, go)}</div>
      <a class="more" href="#/list" data-act="seeall" data-tier="${tier}">${C.tiers[tier]} 공고 ${inT.length}건 모두 보기</a></section>
    <section>${soonBox("곧 마감해요", "지금 신청할 수 있어요", closing, "open")}</section>
    <section>${soonBox("곧 접수를 시작해요", "아직 신청할 수 없어요. 미리 준비하세요", opening, "soon")}</section>
    <section><div class="card state ${h.k}"><div><h2><span class="dot"></span>${esc(h.t)}</h2><p class="sub">${esc(h.d)}</p></div><button class="btn ghost" data-act="refresh">새로고침</button><a class="more" href="#/sites">기관별 조회 결과</a></div></section>
    <section><div class="head"><h2>유형으로 찾기</h2></div>
      <div class="types">${kindCard("left", "hot")}${kindCard("extra", "ex")}${kindCard("wait", "wt")}${["newlywed_buy", "newlywed_jeonse", "happy"].map(typeCard).join("")}</div>
      <details class="plain"><summary>모든 유형 보기</summary><div class="in">${C.groups.map(([g, ts]) => `<p class="gname">${g}</p><div class="types">${ts.map(typeCard).join("")}</div>`).join("")}</div></details></section>
    <section>${recommend()}</section>
    <section><div class="two"><a class="card" style="text-decoration:none;color:inherit" href="#/cost"><h3>전세·월세 비교</h3><p class="sub mt8">내 돈으로 얼마나 드는지 계산해요</p></a>
      <a class="card" style="text-decoration:none;color:inherit" href="#/plan"><h3>입주 준비 ${pg.n}/${pg.all}</h3><div class="bar"><i style="width:${pg.p}%"></i></div><p class="sub">서류와 일정</p></a></div></section>
    <p class="foot">공공기관이 운영하는 사이트가 아니라 공개된 공고를 모은 개인 웹앱이에요. 빈집 여부, 자격, 금액, 입주일은 신청 전에 공식 공고문에서 꼭 확인하세요.</p>`;
  }
  /* 빈집·남은 집은 지역 선택과 상관없이 항상 맨 위에 */
  function vac(L, h) {
    const v = L.filter(SEG.left[1]).sort((a, b) => !a.end - !b.end || TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier)), d = v.filter(n => n.tier === "dongtan").length;
    const t = h.k === "fail" && !v.length ? "아직 알 수 없어요" : d ? `동탄에 ${d}건 있어요` : v.length ? `가장 가까운 곳은 ${C.tiers[v[0].tier]}이에요` : "조회한 범위에서 확인되지 않았습니다";
    const top = v.slice(0, 3), q = h.k === "fail" && !v.length;
    return `<div class="vacbox"><button class="vac" data-act="kind" data-v="any"><strong>${q ? "?" : v.length}</strong><span><b>공가·남은 집 공고</b><small>${t}</small></span><i aria-hidden="true"></i></button>
      ${top.length ? `<div class="rows">${top.map(vrow).join("")}</div>` : ""}
      <div class="btns"><button class="btn ghost" data-act="kind" data-v="any">모두 보기</button><button class="btn ghost" data-act="vacmap">공가 지도</button></div>
      ${pastBox()}
      <details class="plain"><summary>공가를 직접 확인하는 방법</summary><div class="in"><p>단지마다 지금 몇 집이 비었는지 실시간으로 알려주는 공개 자료는 찾지 못했어요. 그래서 기관이 남은 집을 내놓는 공고를 모아 보여드려요.</p>
        <p class="mt8">선착순 공고는 남은 수가 계속 바뀌어요. 가기 전에 전화로 남은 집이 있는지 먼저 물어보세요.</p>
        <div class="lk mt"><a href="tel:16001004">LH 콜센터<small>1600-1004</small></a><a href="tel:15880466">GH 콜센터<small>1588-0466</small></a>${C.vacLinks.map(lk).join("")}</div>
        <p class="mt"><b>물어볼 말</b></p><p class="mt8">“동탄이나 화성 쪽에 지금 바로 계약할 수 있는 공가나 잔여세대가 있나요? 예비신혼부부도 신청할 수 있나요?”</p></div></details></div>`;
  }
  /* 한 번 남은 집이 나온 단지는 다시 나올 수 있어, 마감된 뒤에도 문의처와 함께 남깁니다. */
  function past() {
    const since = K.kday(new Date(+now() - 180 * 864e5)), g = new Map(), name = n => n.title.replace(/\[[^\]]*\]/g, "").replace(/\s*\([^)]*(차|취소분|BL|블록)[^)]*\)/g, "").replace(/\s*불법행위\s*재공급/, "").trim();
    all().filter(n => V(n) === "left" && !K.live(S(n).key) && !n.cancelled && /^(dongtan|near)$/.test(n.tier) && (n.end || "") >= since).sort((a, b) => b.end.localeCompare(a.end)).forEach(n => { const k = name(n); g.has(k) ? g.get(k).ns.push(n) : g.set(k, { k, n, ns: [n] }); });
    return [...g.values()].sort((a, b) => TIERS.indexOf(a.n.tier) - TIERS.indexOf(b.n.tier) || b.n.end.localeCompare(a.n.end));
  }
  const prow = ({ k, n, ns }) => { const r = (n.title.match(/\((\d+)(?:회)?차\)/) || [])[1], tel = (String(n.contact).match(/\d{2,4}-?\d{3,4}-?\d{4}|\d{4}-?\d{4}/) || [""])[0]; return `<div class="past"><div><a href="#/n/${encodeURIComponent(n.id)}">${esc(k)}</a><small>${esc(place(n))} · ${isSale(n) ? "분양(사는 집)" : "임대"} · ${date(n.end)} 마감${r ? ` · ${r}차 모집이었어요` : ns.length > 1 ? ` · 최근 ${ns.length}번 나왔어요` : ""}</small></div>${tel ? `<a class="btn ghost" href="tel:${tel.replace(/-/g, "")}" aria-label="${esc(k)}에 전화하기">전화</a>` : ""}</div>`; };
  function pastBox() {
    const p = past(); if (!p.length) return "";
    return `<div class="card"><h3>최근 남은 집이 나왔던 단지</h3><p class="sub">동탄·병점·화성·오산에서 최근 6개월 안에 모집했고 지금은 마감됐어요. 계약이 안 된 집이 또 나오기도 하니 전화로 물어보세요.</p>${p.slice(0, 3).map(prow).join("")}${p.length > 3 ? `<details class="plain"><summary>나머지 ${p.length - 3}곳 보기</summary><div class="in">${p.slice(3).map(prow).join("")}</div></details>` : ""}</div>`;
  }
  const why = n => (n.vacancy.words || []).slice(0, 3).join(", ");
  const vrow = n => { const s = S(n), go = s.key === "soon"; return `<a class="row ${go ? "start" : "end"}" href="#/n/${encodeURIComponent(n.id)}"><div class="left"><small>${go ? "시작" : n.end ? "마감" : "접수"}</small><strong>${go ? later(s.d) : n.end ? remain(s.d) : "미확인"}</strong></div><div><p class="clamp">${esc(n.title)}</p><small>${esc(place(n))} · ${isSale(n) ? "분양(사는 집)" : "임대"}${why(n) ? ` · 공고에 적힌 말: ${esc(why(n))}` : ""}</small></div></a>`; };
  const kindCard = (k, c) => { const n = lives().filter(x => V(x) === k).length, i = C.kinds[k]; return `<button class="${c}" data-act="kind" data-v="${k}"><b>${i.name}</b><small>${i.desc}</small><i>${n}건</i></button>`; };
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
      if (f.tier && n.tier !== f.tier || f.type && n.type !== f.type) return false;
      if (f.kind === "any" ? !(V(n) === "left" || V(n) === "extra") : f.kind && V(n) !== f.kind) return false;
      const hay = (n.title + " " + n.org + " " + tname(n.type) + " " + (n.places || []).join(" ") + " " + n.units.map(u => [u.address, u.complex].join(" ")).join(" ") + " " + n.vacancy.words.join(" ")).toLowerCase();
      return q.every(w => hay.includes(w));
    }).sort((a, b) => f.sort === "new" ? (b.posted || "").localeCompare(a.posted || "") : f.sort === "end" ? byEnd(a, b) : TIERS.indexOf(a.tier) - TIERS.indexOf(b.tier) || byEnd(a, b));
  }
  function list() {
    const f = view.list, t = C.types[f.type], all3 = C.groups.flatMap(g => g[1]).filter(x => !C.types[x].ext).concat("other");
    return `<h1>${f.kind ? (f.kind === "any" ? "공가·남은 집" : C.kinds[f.kind].name) : t ? t.n : "공고 찾기"}</h1>
      ${t ? `<details class="mt"><summary>${t.s}</summary><div class="in"><p>${t.d || ""}</p><p class="sub mt8">${t.c || ""}</p></div></details>` : ""}
      <div class="filters"><label class="ctl wide"><input data-f="q" type="search" value="${esc(f.q)}" placeholder="단지명·지역·키워드 검색" aria-label="검색어" enterkeyhint="search"></label>
      ${sel("tier", "지역", opt("", "모든 지역", f.tier) + TIERS.map(x => opt(x, C.tiers[x], f.tier)).join(""))}
      ${sel("kind", "남은 집 구분", opt("", "모집 방식 전체", f.kind) + opt("any", "공가·남은 집+추가 모집", f.kind) + Object.keys(C.kinds).map(x => opt(x, C.kinds[x].name, f.kind)).join(""))}
      ${sel("type", "주택 유형", opt("", "모든 유형", f.type) + all3.map(x => opt(x, C.types[x].n, f.type)).join(""))}
      ${sel("status", "접수 상태", [["live", "모집 중·예정"], ["open", "접수 중"], ["soon", "접수 예정"], ["closed", "마감"], ["all", "전체 기록"]].map(x => opt(x[0], x[1], f.status)).join(""))}
      ${sel("sort", "정렬", [["near", "동탄 가까운 순"], ["end", "마감 빠른 순"], ["new", "최근 게시 순"]].map(x => opt(x[0], x[1], f.sort)).join(""), "wide")}</div><div id="res">${results()}</div>`;
  }
  const modes = () => `<div class="seg two" role="group" aria-label="보기 방식"><button data-act="mode" data-v="" aria-pressed="${!view.map}">목록</button><button data-act="mode" data-v="map" aria-pressed="${view.map}">지도</button></div>`;
  function results() {
    const r = filtered();
    if (view.map) {
      const off = r.filter(n => !(n.spots || []).length);
      return `${modes()}<div class="head"><p class="sub"><b>${r.length - off.length}건</b>을 지도에 표시했어요</p><button class="more" data-act="clear">조건 지우기</button></div>
        <div id="map" role="region" aria-label="공고 지도"><p class="loading">지도를 불러오고 있어요.</p></div>
        <p class="legend"><span class="k hot"></span>남은 집·추가 모집 있음 <span class="k"></span>그 밖의 공고</p>
        <p class="sub">숫자는 공고 수예요. 건물 위치가 아니라 <b>동네나 시의 중심</b>에 표시했어요.</p>
        <div id="pin" class="mt" aria-live="polite">${pinBox()}</div>
        ${off.length ? `<details class="mt"><summary>지도에 표시하지 못한 공고 ${off.length}건</summary><div class="in"><p class="sub">공고에서 시나 동네를 확인하지 못했거나 경기도 전체에서 모집하는 공고예요.</p><div class="stack mt">${off.map(card).join("")}</div></div></details>` : ""}`;
    }
    return `${modes()}<div class="head"><p class="sub"><b>${r.length}건</b> · ${esc(health().t)}</p><button class="more" data-act="clear">조건 지우기</button></div><div class="stack cols">${r.map(card).join("") || none("조건에 맞는 공고")}</div>`;
  }

  /* ---------- 지도 (OpenStreetMap) ---------- */
  let lf, map;
  const needMap = () => lf || (lf = new Promise((ok, no) => {
    const c = document.createElement("link"); c.rel = "stylesheet"; c.href = "vendor/leaflet.css"; document.head.append(c);
    const s = document.createElement("script"); s.src = "vendor/leaflet.js"; s.onload = ok; s.onerror = () => { lf = null; no(); }; document.head.append(s);
  }));
  function groups() {
    const g = new Map();
    filtered().forEach(n => (n.spots || []).forEach(s => { const k = s.lat + "," + s.lng; if (!g.has(k)) g.set(k, { k, lat: s.lat, lng: s.lng, label: s.label, level: s.level, ns: [] }); if (!g.get(k).ns.includes(n)) g.get(k).ns.push(n); }));
    return [...g.values()];
  }
  function pinBox() {
    const g = groups().find(x => x.k === view.pin);
    if (!g) return '<div class="note">지도에서 숫자를 누르면 그 동네 공고가 여기에 나와요.</div>';
    return `<h2>${esc(g.label)} ${g.ns.length}건</h2><p class="sub">${g.level === "dong" ? "동네 중심에 표시했어요." : "자세한 동네를 확인하지 못해 대략적인 중심에 표시했어요."}</p><div class="stack cols mt">${g.ns.map(card).join("")}</div>`;
  }
  async function mountMap() {
    if (map) { map.remove(); map = null; }
    const box = $("#map"); if (!box) return;
    try { await needMap(); } catch (e) { box.innerHTML = '<div class="note"><b>지도를 불러오지 못했어요</b>목록에서는 공고를 그대로 볼 수 있어요.</div>'; return; }
    if (!box.isConnected || box !== $("#map") || map) return;
    const L = window.L, gs = groups(); box.innerHTML = "";
    map = L.map(box, { zoomControl: false, maxBounds: [[36.3, 125.9], [38.5, 128.3]], minZoom: 8 });
    L.control.zoom({ zoomInTitle: "확대", zoomOutTitle: "축소", position: "topright" }).addTo(map);
    map.attributionControl.setPrefix(false);
    let miss = 0, tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 17, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>', referrerPolicy: "strict-origin-when-cross-origin" }).addTo(map);
    tiles.on("tileerror", () => { if (++miss === 4) toast("지도 배경을 불러오지 못했어요. 숫자는 눌러서 볼 수 있어요."); });
    gs.forEach(g => {
      const hot = g.ns.some(n => V(n) === "left" || V(n) === "extra");
      const m = L.marker([g.lat, g.lng], { title: `${g.label} 공고 ${g.ns.length}건`, alt: `${g.label} 공고 ${g.ns.length}건`, zIndexOffset: hot ? 500 : 0, icon: L.divIcon({ className: `pin${hot ? " hot" : ""}${g.k === view.pin ? " on" : ""}`, html: `<b>${g.ns.length}</b><span>${esc(g.label.split(" ").pop())}</span>`, iconSize: [48, 48], iconAnchor: [24, 24] }) }).addTo(map);
      m.on("click", () => { view.pin = g.k; box.querySelectorAll(".pin.on").forEach(x => x.classList.remove("on")); m.getElement().classList.add("on"); $("#pin").innerHTML = pinBox(); $("#pin").scrollIntoView({ block: "nearest", behavior: "smooth" }); });
    });
    const near = gs.filter(g => g.ns.some(n => n.tier !== "gyeonggi")), fit = near.length ? near : gs;
    view.at ? map.setView(view.at.c, view.at.z) : fit.length ? map.fitBounds(fit.map(g => [g.lat, g.lng]).concat([[37.2005, 127.097]]), { padding: [44, 44], maxZoom: 11 }) : map.setView([37.2005, 127.097], 10);
    map.on("moveend", () => { view.at = { c: map.getCenter(), z: map.getZoom() }; });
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
  const uname = u => [u.address, u.complex && (u.address || "").includes(u.complex) ? "" : u.complex].filter(Boolean).join(" ") || "주소 미확인";
  const unitRows = us => { const g = new Map(); us.forEach(u => { const k = uname(u); g.has(k) ? g.get(k).push(u) : g.set(k, [u]); }); return [...g].map(([k, a]) => `<div class="unit"><p>${esc(k)}</p>${a.map(unitRow).join("")}</div>`).join(""); };
  const utype = t => t.replace(/^(\d+\.\d*?[1-9])0*([A-Z])$/, "$1$2");
  function unitRow(u) {
    const bits = [u.unitNo && esc(u.unitNo), u.type && !/^\d+(\.\d+)?$/.test(u.type) && esc(utype(u.type)), u.area && `전용 <b>${u.area}㎡</b>`, u.floor && esc(u.floor), u.supply && `공급 <b>${u.supply}호</b>`, u.recruit && `예비 <b>${u.recruit}명</b>`, u.deposit && `보증금 <b>${K.won(u.deposit)}</b>`, u.rent && `월 <b>${K.won(u.rent)}</b>`, u.price && `분양가 <b>${K.won(u.price)}</b>`].filter(Boolean);
    return `<ul>${bits.map(b => `<li>${b}</li>`).join("")}${u.from ? `<li>출처 ${esc(u.from)}</li>` : ""}</ul>`;
  }
  const KN = {
    left: ["남은 집을 공급하는 공고예요", "지금 비어 있는지, 바로 들어갈 수 있는지는 공고문에서 확인해야 해요."],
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
    ${n.cancelled ? '<div class="alert due"><b>취소된 공고예요</b>원문에서 취소 내용을 확인하세요.</div>' : ""}
    ${n.listed === false ? `<div class="alert due"><b>기관 목록에서 사라진 공고예요</b>${stamp(n.goneAt)} 조회부터 보이지 않았어요.</div>` : ""}
    ${k ? `<div class="alert ${k}"><b>${KN[k][0]}</b>${KN[k][1]}${why(n) ? ` 공고에 적힌 말: ${esc(why(n))}.` : ""}${n.vacancy.immediate ? " 공고문에 ‘즉시입주 가능’ 문구가 있어요." : ""}</div>` : ""}
    <div class="card"><dl class="big">${sale ? `<div><dt>분양가</dt>${dd(range(n.price))}</div>` : `<div><dt>보증금</dt>${dd(range(n.deposit))}</div><div><dt>월 임대료</dt>${dd(range(n.rent))}</div>`}<div><dt>${when(n)[0]}</dt>${dd(when(n)[1])}</div></dl>
      ${!sale && !n.deposit && !n.rent ? `<p class="sub mt">기관이 공개한 표에 금액이 없어요.${n.listFile ? " 첨부된 주택목록에 집마다 적혀 있을 수 있어요." : " 공고문에서 확인하세요."}</p>` : ""}
      ${n.repPrice ? '<p class="sub mt">마이홈포털에 올라온 대표 금액이에요. 주택형이나 계층에 따라 다를 수 있어요.</p>' : ""}
      ${n.warn.map(w => `<p class="sub mt8">확인 필요: ${esc(w)}</p>`).join("")}
      <div class="btns mt"><a class="btn" href="${safe(n.url)}" target="_blank" rel="noopener">공식 공고 열기</a>${sale ? "" : `<button class="btn ghost" data-act="tocost" data-id="${esc(n.id)}">비용 비교에 넣기</button>`}</div></div>
    <div class="card"><h2>일정</h2><dl class="kv mt">${kv("게시일", full(n.posted))}${kv("접수 시작", full(n.start))}${kv("접수 마감", full(n.end))}${kv("서류 제출", span2(n.docStart, n.docEnd))}${kv("당첨 발표", full(n.announce))}${kv("계약", span2(n.contractStart, n.contractEnd))}${kv("입주 예정", ym(n.moveIn))}</dl>${moveHint(n)}</div>
    <div class="card"><h2>공급하는 집</h2><p class="sub">${basis}${n.unitRows > n.units.length ? ` · 전체 ${n.unitRows}줄 중 가까운 지역만 표시` : ""}</p>
      <div class="mt">${unitRows(near.slice(0, 6)) || '<p class="sub">주소와 면적 미확인</p>'}</div>
      ${near.length > 6 || far.length ? `<details class="mt"><summary>나머지 ${near.length - Math.min(6, near.length) + far.length}개 더 보기</summary><div class="in">${unitRows(near.slice(6).concat(far))}</div></details>` : ""}
      ${n.listFile && n.tier !== "dongtan" ? '<p class="sub mt">집별 주소는 첨부된 주택목록에 있어요. 동탄에 있는 집이 섞여 있는지는 원문에서 확인하세요.</p>' : ""}</div>
    <div class="card"><h2>신청 자격</h2>${kvs([["소득 기준", esc(n.conditions.income)], ["자산 기준", esc(n.conditions.asset)], ["예비신혼부부", quoteP.length ? "공고에 관련 내용 있음" : ""], ["혼인 증빙", quoteM.length ? "공고에 관련 내용 있음" : ""], ["관리비", ""]])}
      ${n.quotes.map(q => `<p class="q">${esc(q)}</p>`).join("")}
      <p class="sub mt">혼인신고 시점과 서류 기한은 공고마다 달라요. 공고문에서 신청 자격과 제출 서류 부분을 확인하세요.</p></div>
    <details><summary>준비 서류</summary><div class="in"><p class="sub">공고별 필수 서류는 공고문에 있어요. 아래는 자주 요구되는 서류예요.</p><ul class="mt8">${C.steps[1][1].map(x => `<li>· ${x.split("|")[1]}</li>`).join("")}</ul><a class="more" href="#/plan">체크리스트로 가기</a></div></details>
    ${!n.attachments.length ? "" : `<details><summary>첨부파일 ${n.attachments.length}개</summary><div class="in">${n.attachments.map(a => `<p class="mt8">${a.url ? `<a href="${safe(a.url)}" target="_blank" rel="noopener">${esc(a.name)}</a>` : esc(a.name)}${a.read ? `<br><span class="sub">${esc(a.read)}</span>` : ""}</p>`).join("") || '<p class="sub">확인된 첨부파일이 없어요.</p>'}<p class="sub mt">파일은 공식 공고 화면에서 내려받을 수 있어요.</p></div></details>`}
    <details><summary>변경 이력과 출처</summary><div class="in">${n.changes.slice().reverse().map(c => `<p class="mt8"><b>${esc(c.label)}</b> ${chg(c.field, c.from)} → ${chg(c.field, c.to)}<br><span class="sub">${stamp(c.at)} 감지</span></p>`).join("") || '<p class="sub">기록된 변경이 없어요.</p>'}
      <p class="mt">${n.sources.map(x => `<a href="${safe(x.url)}" target="_blank" rel="noopener">${esc(x.name)}</a>`).join(" · ")}</p><p class="sub">마지막 확인 ${stamp(n.checked)}${n.contact ? ` · 문의 ${esc(n.contact)}` : ""}</p></div></details></div>`;
  }
  const chg = (f, v) => v == null ? "없음" : Array.isArray(v) ? range(v) : /start|end|announce/.test(f) ? full(v) : v === true ? "취소" : v === false ? "정상" : esc(v);
  function moveHint(n) {
    const c = n.contractStart || n.announce;
    if (n.moveIn && me.move && n.moveIn > me.move.slice(0, 7)) return `<p class="alert due mt">입주 예정이 목표(${ym(me.move)})보다 늦어요.</p>`;
    if (c && me.move && c > me.move) return `<p class="alert due mt">${n.contractStart ? "계약" : "발표"}이 입주 목표일(${date(me.move)})보다 늦어요.</p>`;
    return "";
  }

  /* ---------- 관심 ---------- */
  function fav() {
    const ids = Object.keys(me.fav), L = ids.map(i => all().find(n => n.id === i) || Object.assign({ gone: 1 }, me.fav[i])), ok = L.filter(n => !n.gone);
    const rent = ok.filter(n => !isSale(n));
    return `<h1>관심 공고</h1><p class="sub">이 기기에만 저장돼요.</p><div class="stack cols mt">${ok.sort((a, b) => K.live(S(b).key) - K.live(S(a).key) || byEnd(a, b)).map(card).join("") || '<div class="note"><b>저장한 공고가 없어요</b>공고 카드의 하트를 누르면 여기에 모여요.<div><a class="btn" href="#/list">공고 찾기</a></div></div>'}
      ${L.filter(n => n.gone).map(n => `<div class="note"><b>${esc(n.title)}</b>보관 기간이 지나 목록에서 빠졌어요.<div><button class="btn ghost" data-act="fav" data-id="${esc(n.id)}">목록에서 지우기</button></div></div>`).join("")}</div>
      ${rent.length > 1 ? `<section class="card"><h2>두 집 비용 비교</h2><div class="stack mt">${[0, 1].map(i => `<label class="f"><span>${i ? "두 번째 집" : "첫 번째 집"}</span><span class="ctl"><select id="cmp${i}">${rent.map((n, j) => `<option value="${esc(n.id)}"${j === i ? " selected" : ""}>${esc(n.title)}</option>`).join("")}</select></span></label>`).join("")}<button class="btn" data-act="cmp">비교하기</button></div></section>` : ""}`;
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
      <div class="stack cols mt">${side("a")}${side("b")}</div><section id="costres">${costRes()}</section>
      <section><h2>전세대출 알아보기</h2><p class="sub">대출 가능 여부와 금리는 심사 뒤에 정해져요.</p><div class="lk mt">${C.links[1][1].map(lk).join("")}</div></section>
      <button class="btn ghost full mt" data-act="costreset">입력 지우기</button>`;
  }
  const f = v => { const n = parseFloat(String(v).replace(/,/g, "")); return isFinite(n) ? n : 0; };
  function costRes() {
    const c = me.cost, mk = o => K.plan({ cash: f(c.cash) * 1e4, months: f(c.months), deposit: f(o.deposit) * 1e4, rent: f(o.rent) * 1e4, loan: f(o.loan) * 1e4, rate: f(o.rate), method: o.method, term: f(o.term), mgmt: f(o.mgmt) * 1e4, fee: f(o.fee) * 1e4 });
    if (!f(c.a.deposit) && !f(c.a.rent) || !f(c.b.deposit) && !f(c.b.rent)) return '<div class="note"><b>두 집의 금액을 넣어 주세요</b>보증금이나 월세를 입력하면 바로 계산해요.</div>';
    const A = mk(c.a), B = mk(c.b), err = A.error || B.error;
    if (err) return `<div class="alert due"><b>${err}</b></div>`;
    const diff = Math.abs(A.spent - B.spent), win = A.spent < B.spent ? c.a : c.b;
    const r = (l, k, cls) => `<tr class="${cls || ""}"><th scope="row">${l}</th><td>${K.won(A[k])}</td><td>${K.won(B[k])}</td></tr>`;
    return `<div class="card"><p class="verdict">${diff ? `${esc(win.name || "한쪽")} 쪽이 ${A.months}개월 동안 ${K.won(diff)} 덜 들어요` : "두 집의 비용이 같아요"}</p>
      ${[[A, c.a], [B, c.b]].filter(x => x[0].short).map(x => `<p class="alert due mt">${esc(x[1].name)}: 계약할 때 ${K.won(x[0].short)}이 모자라요.</p>`).join("")}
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
      <section><h2>다가오는 일정</h2><p class="sub">관심 공고의 일정이 자동으로 들어와요.</p>${a.length ? `<div class="rows mt">${a.map((x, i) => `${i === 6 ? '</div><details class="mt8"><summary>이후 일정 ' + (a.length - 6) + '개</summary><div class="in">' : ""}<div class="row calm"><strong>${later(K.dday(x.d, now()))}</strong><div><p>${esc(x.t)} <span class="nw sub">${date(x.d, true)}</span></p>${x.id ? `<a class="clamp evl" href="#/n/${encodeURIComponent(x.id)}">${esc(x.sub)}</a>` : ""}${x.id ? "" : `<button class="more" data-act="delev" data-i="${x.i}">지우기</button>`}</div></div>`).join("")}</div>${a.length > 6 ? "</details>" : ""}` : '<div class="note mt"><b>예정된 일정이 없어요</b>공고를 관심에 저장하거나 아래에서 직접 추가하세요.</div>'}
      ${a.length ? `<button class="btn soft full mt" data-act="ics">휴대폰 캘린더에 넣기</button><p class="sub mt8">일정 ${a.length}개를 하루 전 알림과 함께 저장해요. 공고가 바뀌어도 캘린더는 저절로 고쳐지지 않아요.</p>` : ""}
      <details class="mt"><summary>일정 직접 추가</summary><div class="in stack"><label class="f"><span>날짜</span><span class="ctl"><input type="date" id="evd"></span></label><label class="f"><span>내용</span><span class="ctl"><input id="evt" maxlength="60" placeholder="예: 집 보러 가기"></span></label><button class="btn" data-act="addev">추가하기</button></div></details></section>
      <section><h2>준비 체크리스트 ${p.n}/${p.all}</h2><div class="bar" role="progressbar" aria-valuenow="${p.p}" aria-valuemin="0" aria-valuemax="100" aria-label="준비 진행률"><i style="width:${p.p}%"></i></div><div class="stack mt">${C.steps.map(([g, it]) => `<div class="card"><h3>${g}</h3><div class="mt8">${it.map(x => { const [k, t] = x.split("|"); return `<label class="check"><input type="checkbox" data-done="${k}"${me.done[k] ? " checked" : ""}><span>${t}</span></label>`; }).join("")}</div></div>`).join("")}</div></section>
      <section class="card"><h2>혼인신고, 언제 해야 하나요?</h2><p class="mt8">미리 정답을 정해 드릴 수 없어요. 공고마다 혼인 사실을 증명해야 하는 날짜가 다르고, 혼인신고를 하면 소득·자산을 부부 합산으로 보는 등 유불리가 달라질 수 있어요.</p><p class="mt8">관심 공고의 공고문에서 이 세 가지를 확인하세요.</p><ul class="mt8"><li>· 예비신혼부부로 신청할 수 있는지</li><li>· 혼인관계증명서를 언제까지 내야 하는지</li><li>· 기한을 넘기면 계약이 취소되는지</li></ul></section>`;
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
      <details><summary>새로고침은 무엇을 하나요?</summary><div class="in"><p>서버가 매시간 기관을 조회해 저장한 결과 중 가장 최근 것을 불러와요. 누를 때마다 기관에 직접 접속하지는 않아요.</p></div></details>
      <details><summary>자료 출처와 이용 기준</summary><div class="in"><p>LH, GH, 마이홈, 청약홈, 경기도, 화성시가 공개한 공고를 출처와 함께 보여줘요. 기관이 자동 접근을 막은 페이지와 파일은 가져오지 않아요.</p><p class="mt8">지도 배경과 동네 위치는 OpenStreetMap 자료예요. 지도를 열면 그쪽 서버에 접속 기록(IP 주소와 보고 있는 지역)이 남을 수 있어요. 내 조건과 관심 공고는 보내지 않아요.</p><p class="mt8">이 앱은 공공기관이나 부동산 중개업소와 관계가 없고, 신청이나 계약을 대신하지 않아요.</p></div></details></section>
      <section><h2>내 정보</h2><p class="sub">예산, 날짜, 관심 공고, 체크리스트는 서버로 보내지 않고 이 브라우저에만 저장해요. 브라우저 기록을 지우면 함께 사라져요.</p><details class="mt"><summary>홈 화면에 추가하기</summary><div class="in"><p>아이폰: Safari 공유 버튼 → 홈 화면에 추가</p><p class="mt8">갤럭시: Chrome 또는 삼성 인터넷 메뉴 → 홈 화면에 추가</p></div></details>${window.top === window ? '<button class="btn ghost full mt" data-act="share">링크 공유하기</button>' : ""}<button class="btn ghost full mt8" data-act="wipe">저장한 내 정보 모두 지우기</button></section>`;
  }

  /* ---------- 내 조건 ---------- */
  let draft;
  function settings(first) {
    draft = { goals: me.goals.slice(), move: me.move, wed: me.wed, cash: me.cash, limit: me.limit };
    const d = $("#dlg");
    const paint = () => { d.innerHTML = `<div class="in"><h2>${first ? "어떤 집을 찾고 있나요?" : "내 조건"}</h2><p class="sub">여러 개 골라도 돼요. 이 기기에만 저장돼요.</p>
      <div class="pick">${Object.entries(C.goals).map(([k, g]) => `<button data-goal="${k}" aria-pressed="${draft.goals.includes(k)}">${g.t}</button>`).join("")}</div>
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
    if (stay && last === h && /^(cost|list)$/.test(r) && document.activeElement && /INPUT|SELECT/.test(document.activeElement.tagName)) return;
    $("#topday").innerHTML = me.move ? `입주 <b>${D(K.dday(me.move, now()))}</b>` : "내 조건";
    $("#main").innerHTML = ({ list, fav, cost, plan, sites, n: () => detail(id) }[r] || home)();
    $("#tabs").innerHTML = TAB.map(([p, t, i]) => `<a href="#/${p}"${(p === r || p === "" && (r === "list" || r === "n")) ? ' aria-current="page"' : ""}><svg viewBox="0 0 24 24" aria-hidden="true">${I[i]}</svg>${t}</a>`).join("");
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
  const reset = o => { view.map = false; view.pin = view.at = null; view.list = Object.assign({ q: "", tier: "", type: "", kind: "", status: "live", sort: "near" }, o); };

  const act = {
    settings: () => settings(false), refresh: b => { b.disabled = true; load(true); },
    tier: b => { view.tier = b.dataset.v; view.seg = null; const y = scrollY; render(); scrollTo(0, y); }, seg: b => { view.seg = b.dataset.v; view.tier = view.tier || $(".rail [aria-pressed=true]").dataset.v; const y = scrollY; render(); scrollTo(0, y); },
    seeall: b => reset({ tier: b.dataset.tier || "", status: b.dataset.status || "live", sort: b.dataset.tier ? "near" : "end" }), kind: b => { reset({ kind: b.dataset.v }); go("#/list"); },
    type: b => { if (C.types[b.dataset.v].ext) return go("#/sites"); reset({ type: b.dataset.v }); go("#/list"); },
    clear: () => { const m = view.map; reset(); view.map = m; render(); },
    mode: b => { view.map = !!b.dataset.v; const y = scrollY; render(); scrollTo(0, y); }, vacmap: () => { reset({ kind: "any" }); view.map = true; go("#/list"); }, tomap: () => { reset(); view.map = true; },
    ics: () => { const u = URL.createObjectURL(new Blob([ics(agenda())], { type: "text/calendar;charset=utf-8" })), a = document.createElement("a"); a.href = u; a.download = "our-first-home.ics"; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 6e4); toast("받은 파일을 열면 캘린더에 추가돼요."); }, back: () => history.length > 1 ? history.back() : go("#/"),
    fav: b => { const id = b.dataset.id, n = all().find(x => x.id === id); if (me.fav[id]) delete me.fav[id]; else me.fav[id] = { id, title: n.title, at: Date.now() }; keep(); document.querySelectorAll(`.heart[data-id="${CSS.escape(id)}"]`).forEach(x => x.setAttribute("aria-pressed", !!me.fav[id])); toast(me.fav[id] ? "관심에 저장했어요. 일정에도 들어가요." : "관심에서 뺐어요."); if (last === "fav") render(); },
    tocost: b => { const n = all().find(x => x.id === b.dataset.id), c = me.cost || (me.cost = BLANK()), s = f(c.a.deposit) || f(c.a.rent) ? "b" : "a"; putCost(s, n); go("#/cost"); toast(n.deposit || n.rent ? "가장 낮은 금액을 넣었어요. 집에 맞게 고쳐 주세요." : "금액이 미확인이라 직접 입력해 주세요."); },
    cmp: () => { const g = i => all().find(n => n.id === $("#cmp" + i).value); if (g(0) === g(1)) return toast("서로 다른 집을 골라 주세요."); putCost("a", g(0)); putCost("b", g(1)); go("#/cost"); },
    costreset: () => { me.cost = BLANK(); keep(); render(); }, skip: () => { me.asked = true; keep(); $("#dlg").close(); },
    save: () => { Object.assign(me, draft, { asked: true }); if (me.cost && !me.cost.cash) me.cost.cash = me.cash; keep(); $("#dlg").close(); render(); toast("저장했어요."); },
    addev: () => { const d = $("#evd").value, t = $("#evt").value.trim(); if (!d || !t) return toast("날짜와 내용을 모두 넣어 주세요."); me.events.push({ d, t }); keep(); render(); toast("일정을 추가했어요."); },
    delev: b => { me.events.splice(+b.dataset.i, 1); keep(); render(); },
    wipe: b => { if (!b.dataset.sure) { b.dataset.sure = 1; b.textContent = "정말 지우려면 한 번 더 누르세요"; return; } me = Object.assign({}, DEF, { goals: [], fav: {}, done: {}, events: [], asked: true }); keep(); render(); toast("모두 지웠어요."); },
    share: async () => { const u = location.href.split("#")[0]; try { if (navigator.share) await navigator.share({ title: "우리의 첫 집", url: u }); else { await navigator.clipboard.writeText(u); toast("링크를 복사했어요."); } } catch (e) { if (e.name !== "AbortError") toast("주소창의 링크를 복사해 주세요."); } }
  };
  document.addEventListener("click", e => { const b = e.target.closest("[data-act]"); if (b && act[b.dataset.act]) act[b.dataset.act](b); });
  document.addEventListener("input", e => {
    const t = e.target;
    if (t.dataset.c) { const p = t.dataset.c.split("."), c = me.cost; p[1] ? c[p[0]][p[1]] = t.value : c[p[0]] = t.value; keep(); if (p[1] === "method") { const y = scrollY; render(); scrollTo(0, y); } else $("#costres").innerHTML = costRes(); }
    if (t.dataset.f) { view.list[t.dataset.f] = t.value; view.pin = null; view.at = null; if (t.dataset.f === "q") { $("#res").innerHTML = results(); mountMap(); } else { const y = scrollY; render(); scrollTo(0, y); } }
    if (t.dataset.done) { me.done[t.dataset.done] = t.checked; keep(); const y = scrollY; render(); scrollTo(0, y); }
  });
  setInterval(() => document.visibilityState === "visible" && load(), 3e5);
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
  load().then(() => { if (last === null) render(); if (!me.asked && !location.hash.replace(/^#\/?/, "")) settings(true); });
})();
