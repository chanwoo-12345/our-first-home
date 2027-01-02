const { test } = require("node:test"), A = require("node:assert"), C = require("../public/calc.js");
const M = 1e4;
test("만기일시: 이자만 비용, 원금은 비용이 아님", () => {
  const r = C.plan({ cash: 5000 * M, months: 24, deposit: 20000 * M, loan: 16000 * M, rate: 3, method: "bullet", mgmt: 15 * M, fee: 100 * M });
  A.equal(r.initial, 4100 * M); A.equal(r.interest, 960 * M); A.equal(r.principal, 0); A.equal(r.monthly, 55 * M);
  A.equal(r.spent, (960 + 360 + 100) * M); A.equal(r.cashBack, 4000 * M);
});
test("어떤 방식이든 낸 돈 − 돌려받는 돈 = 없어지는 돈", () => {
  for (const method of ["bullet", "annuity", "principal"]) for (const term of [0, 24, 120]) {
    const r = C.plan({ months: 24, deposit: 2e8, loan: 1.5e8, rate: 4.1, method, term, rent: 1e5, mgmt: 1.2e5, fee: 8e5 });
    A.ok(Math.abs(r.initial + r.rentTotal + r.mgmtTotal + r.interest + r.principal - r.cashBack - r.spent) <= 4, method + term);
  }
});
test("원리금균등 1억·연 6%·12개월 월 납입액 8,606,643원", () => A.equal(C.plan({ months: 12, deposit: 1e8, loan: 1e8, rate: 6, method: "annuity" }).monthly, 8606643));
test("원금균등 총이자 = L·r·(n+1)/2", () => A.equal(C.plan({ months: 12, deposit: 1e8, loan: 1e8, rate: 6, method: "principal" }).interest, 3250000));
test("금리 0%와 월세만 있는 집", () => { A.equal(C.plan({ months: 10, deposit: 1e7, loan: 1e7, rate: 0, method: "annuity" }).interest, 0); A.equal(C.plan({ months: 12, deposit: 1e7, rent: 5e5 }).spent, 6e6); });
test("대출이 보증금보다 크면 오류, 자금 부족액", () => { A.ok(C.plan({ months: 1, deposit: 1, loan: 2 }).error); A.equal(C.plan({ months: 1, deposit: 1e7, cash: 4e6 }).short, 6e6); });
test("금액 표기", () => { A.equal(C.won(372300), "37만 2,300원"); A.equal(C.won(386720000), "3억 8,672만원"); A.equal(C.won(null), "미확인"); A.equal(C.won(0), "0원"); });
const t = s => new Date(s + "+09:00"), n = { start: "2027-01-11T10:00", end: "2027-01-13T16:10", officialStatus: "공고중" };
test("접수 상태는 한국 시각 기준, 시각까지", () => {
  A.equal(C.status(n, t("2027-01-11T09:59")).key, "soon"); A.equal(C.status(n, t("2027-01-11T10:00")).text, "마감 임박");
  A.equal(C.status(n, t("2027-01-13T16:11")).key, "closed"); A.equal(C.status({ end: "2027-01-13" }, t("2027-01-13T23:00")).text, "접수 시작일 미확인");
  A.equal(C.status({}, t("2027-01-01T00:00")).text, "일정 미확인"); A.equal(C.live(C.status({ ...n, doubt: "x" }, t("2027-01-12T00:00")).key), false); A.equal(C.status({ ...n, superseded: "x" }, t("2027-01-12T00:00")).key, "old");
});
test("오래된 공고는 새 공고가 아님", () => {
  A.equal(C.fresh({ posted: "2026-12-30", baseline: true }, t("2027-01-01T20:00")), "새 공고"); A.equal(C.fresh({ posted: "2026-12-01", baseline: true, firstSeen: "2027-01-01T09:00+09:00" }, t("2027-01-01T20:00")), "");
  A.equal(C.fresh({ posted: "2026-12-01", firstSeen: "2027-01-01T09:00+09:00" }, t("2027-01-01T20:00")), "새로 확인");
});

test("대출 기간이 살 기간보다 짧으면 다 갚은 뒤에는 이자가 없음", () => {
  const o = { deposit: 2e8, loan: 24e6, rate: 12, method: "principal", term: 24 };
  const a = C.plan({ ...o, months: 24 }), b = C.plan({ ...o, months: 36 });
  assert.equal(a.interest, 3000000);
  assert.equal(b.interest, a.interest);
  assert.equal(b.loanLeft, 0);
});
