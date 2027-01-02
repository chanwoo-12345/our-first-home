/* 순수 계산 함수: 화면과 테스트가 함께 씁니다. 금액은 모두 원 단위. */
(function (root) {
  "use strict";
  const int = n => Math.round(n);

  /* 한 가지 집의 비용. 원금 상환과 돌려받는 보증금은 '쓴 돈'에 넣지 않습니다. */
  function plan(o) {
    const v = k => Math.max(0, Number(o[k]) || 0);
    const months = Math.max(1, Math.floor(v("months"))), loan = v("loan"), r = v("rate") / 1200;
    const term = Math.floor(v("term")) || months;   // 대출을 살 기간보다 먼저 다 갚으면 그 뒤로는 이자가 없습니다.
    let left = loan, interest = 0, principal = 0, first = 0;
    for (let m = 1; m <= months; m++) {
      const i = left * r;
      let p = 0;
      if (o.method === "annuity") p = (r ? loan * r / (1 - Math.pow(1 + r, -term)) : loan / term) - i;
      else if (o.method === "principal") p = loan / term;
      p = Math.min(p, left);
      if (m === 1) first = i + p;
      left -= p; interest += i; principal += p;
    }
    const deposit = v("deposit"), fee = v("fee"), rentTotal = v("rent") * months, mgmtTotal = v("mgmt") * months;
    const initial = deposit - loan + fee;
    const spent = rentTotal + mgmtTotal + interest + fee;
    return {
      months, initial: int(initial), short: int(Math.max(0, initial - v("cash"))), monthly: int(v("rent") + v("mgmt") + first),
      interest: int(interest), principal: int(principal), rentTotal: int(rentTotal), mgmtTotal: int(mgmtTotal), fee: int(fee),
      spent: int(spent), perMonth: int(spent / months), depositBack: int(deposit), loanLeft: int(left), cashBack: int(deposit - left),
      error: loan > deposit ? "대출금이 보증금보다 커요. 금액을 확인해 주세요." : ""
    };
  }

  /* 372300 → 37만 2,300원 */
  function won(n) {
    if (n == null || !isFinite(n)) return "미확인";
    const s = n < 0 ? "-" : "";
    n = Math.round(Math.abs(n));
    const e = Math.floor(n / 1e8), m = Math.floor(n % 1e8 / 1e4), w = n % 1e4, f = x => x.toLocaleString("ko-KR");
    return s + ([e && f(e) + "억", m && f(m) + "만", w && f(w)].filter(Boolean).join(" ") || "0") + "원";
  }

  const at = (d, end) => d ? new Date(d.length > 10 ? d + ":00+09:00" : d + (end ? "T23:59:59+09:00" : "T00:00:00+09:00")) : null;
  const kday = t => new Date(t.getTime() + 9 * 36e5).toISOString().slice(0, 10);
  const dday = (d, now) => Math.round((Date.parse(d.slice(0, 10)) - Date.parse(kday(now))) / 864e5);

  /* 접수 상태. 날짜가 없으면 추정하지 않고 '일정 미확인'. */
  function status(n, now) {
    if (n.cancelled) return { key: "cancel", text: "취소된 공고" };
    if (n.superseded) return { key: "old", text: "정정 전 공고" };
    if (n.doubt && n.listed !== false) return { key: "check", text: "접수 기간 확인 필요" };
    const s = at(n.start), e = at(n.end, true);
    if (e && now > e || /접수마감/.test(n.officialStatus || "")) return { key: "closed", text: "접수 마감" };
    if (n.listed === false) return { key: "gone", text: "목록에서 내려감" };
    if (s && now < s) return { key: "soon", text: "접수 예정", d: dday(n.start, now) };
    if (s && e) { const d = dday(n.end, now); return { key: "open", text: d <= 3 ? "마감 임박" : "접수 중", urgent: d <= 3, d }; }
    if (e) return { key: "unknown", text: "접수 시작일 미확인", d: dday(n.end, now) };
    return { key: "unknown", text: first(n) ? "선착순" : "일정 미확인" };
  }
  /* 마감일 없이 먼저 계약하는 사람이 임자인 공고. 공고 제목에 적힌 말로만 판단합니다. */
  const first = n => !n.end && /선착순|수의계약|수시모집|상시모집/.test(((n.vacancy || {}).words || []).join(" "));
  const live = k => k === "open" || k === "soon" || k === "unknown";

  /* 새 공고 = 게시 3일 이내. 오래된 공고를 늦게 찾은 경우는 '새로 확인'으로 구분. */
  function fresh(n, now) {
    if (n.posted) { const d = -dday(n.posted, now); if (d >= 0 && d <= 3) return "새 공고"; }
    if (!n.baseline && n.firstSeen && kday(new Date(n.firstSeen)) === kday(now)) return "새로 확인";
    return "";
  }

  root.Calc = { plan, won, status, live, first, fresh, dday, kday, at };
  if (typeof module !== "undefined") module.exports = root.Calc;
})(typeof window !== "undefined" ? window : globalThis);
