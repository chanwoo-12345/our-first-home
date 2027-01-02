"""화면 검수: python tests/ui_check.py  (playwright와 크롬 필요). 폭·글자 확대·저장·버튼·실패 안내를 실제로 눌러 봅니다."""
import functools, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public")


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{srv.server_port}/"
N = json.load(open(ROOT + "/data/notices.json", encoding="utf-8"))["notices"]
ROUTES = ["", "price", "line", "vac", "call", "soon", "types", "list", "fav", "cost", "plan", "sites", "alarm"] + ["n/" + n["id"] for n in N[:60]]
bad, ran = [], 0
OVER = """() => { const W = document.documentElement.clientWidth, o = [];
 if (document.documentElement.scrollWidth > W) o.push('page ' + document.documentElement.scrollWidth);
 document.querySelectorAll('main *, .tabs *, .top *, dialog[open] *').forEach(e => { if (e.closest('details:not([open]) > .in') || e.closest('.sl:not(:first-child)') || e.closest('.vh') || e.closest('svg')) return; const r = e.getBoundingClientRect(), p = e.closest('.card, .ctl, .note, .rows, button, .btn');
  if (r.width && (r.right > W + 1 || r.left < -1)) o.push('out ' + e.tagName + '.' + e.className + ' ' + (e.textContent || '').slice(0, 20));
  else if (p && p !== e && r.width && r.right > p.getBoundingClientRect().right + 1) o.push('leak ' + e.tagName + '.' + e.className + ' ' + (e.textContent || '').slice(0, 20));
  if (/^(BUTTON|A|TD|DD|B)$/.test(e.tagName) && e.scrollWidth > e.clientWidth + 2 && e.clientWidth && getComputedStyle(e).display !== 'inline') o.push('clip ' + e.tagName + '.' + e.className + ' ' + (e.textContent || '').slice(0, 20)); });
 return [...new Set(o)].slice(0, 6); }"""


def check(name, ok, info=""):
    global ran
    ran += 1
    if not ok:
        bad.append(f"{name}: {info}")


with sync_playwright() as p:
    exe = os.environ.get("CHROME")
    b = p.chromium.launch(**({"executable_path": exe} if exe else {}))
    NOW = "2027-01-01T20:10:00+09:00"

    def page(w, h=800, scale=None, seen=True, **kw):
        c = b.new_context(viewport={"width": w, "height": h}, locale="ko-KR", **kw)
        q = c.new_page()
        q.clock.install(time=NOW)
        q.on("pageerror", lambda e: bad.append("JS 오류 " + str(e)))
        if seen:
            q.add_init_script("localStorage['ourfirsthome.v1'] ??= JSON.stringify({asked:true})")
        if scale:
            q.add_init_script(f"addEventListener('DOMContentLoaded',()=>document.documentElement.style.fontSize='{scale}%')")
        q.goto(U)
        q.wait_for_selector(".rail, .note")
        return q

    for w, z in [(320, None), (360, None), (390, None), (412, None), (768, None), (1280, None), (360, 130), (390, 160), (320, 200)]:
        q = page(w, scale=z)
        q.evaluate("localStorage['ourfirsthome.v1']=JSON.stringify({asked:true,goals:['wed'],fav:{'LH-2015122300021245':{id:'LH-2015122300021245',title:'x'},'LH-2015122300021238':{id:'LH-2015122300021238',title:'y'}},cost:{cash:'5000',months:24,a:{name:'아주 긴 이름의 전세 아파트 단지',deposit:'23500',rent:'',loan:'18800',rate:'3.1',method:'annuity',term:'120',mgmt:'15',fee:'130'},b:{name:'월세',deposit:'3000',rent:'95',loan:'',rate:'',method:'bullet',term:'',mgmt:'15',fee:'60'}}})")
        q.reload()
        for r in (ROUTES if w in (320, 360) and not z else ROUTES[:16]):
            q.evaluate("h=>{location.hash='#/'+h}", r)
            q.wait_for_timeout(25)
            check(f"{w}px {z or 100}% /{r}", not (o := q.evaluate(OVER)), o)
            q.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
            check(f"{w}px {z or 100}% /{r} 펼침", not (o := q.evaluate(OVER)), o)
            for t in range(1, q.locator(".tabbar button").count()):   # 탭마다, 펼친 상태까지
                q.evaluate("i=>{document.querySelectorAll('.tabbar button')[i].click();document.querySelectorAll('details').forEach(d=>d.open=true)}", t)
                check(f"{w}px {z or 100}% /{r} 탭{t + 1}", not (o := q.evaluate(OVER)), o)
            q.evaluate("scrollTo(0,1e6)")
            check(f"{w}px /{r} 하단 메뉴 가림", q.evaluate("()=>{const m=document.querySelector('main').lastElementChild.getBoundingClientRect().bottom,t=document.querySelector('.tabs').getBoundingClientRect().top;return m<=t}"))
        q.evaluate("location.hash='#/'")
        q.click("#topday")
        check(f"{w}px {z or 100}% 내 조건 창", not (o := q.evaluate(OVER)), o)
        q.context.close()

    q = page(390, seen=False)
    check("첫 방문 안내", q.is_visible("#dlg"))
    q.click("[data-act=skip]")
    check("개인 날짜가 기본값으로 들어 있지 않음", "D-" not in q.inner_text("#topday"), q.inner_text("#topday"))
    q.reload(); q.wait_for_selector(".rail")
    check("건너뛰면 다시 안 뜸", not q.is_visible("#dlg"))
    q.click("#topday"); q.click("[data-goal=wed]"); q.fill("[data-d=move]", "2027-05-01"); q.click("[data-act=save]")
    q.reload(); q.wait_for_selector(".rail")
    check("입주 목표일 저장", "D-120" in q.inner_text("#topday"), q.inner_text("#topday"))
    check("홈이 한 화면 반 안", q.evaluate("()=>document.querySelector('main').getBoundingClientRect().height") < 1000, q.evaluate("()=>document.querySelector('main').getBoundingClientRect().height"))
    check("홈 메뉴 8개", q.locator(".menu button").count() == 8)
    n = q.locator(".sl").count(); q.click(".cnt"); q.wait_for_timeout(900); q.clock.run_for(900); check("배너 넘기기", n < 2 or q.inner_text("#cnt") == "2", q.inner_text("#cnt"))
    q.goto(U + "#/soon"); q.wait_for_timeout(100); t = q.inner_text("main"); q.click("[data-v=start]"); t += q.inner_text("main")
    check("시작과 마감을 말로 구분", "지금 신청할 수 있어요" in t and "아직 신청할 수 없어요" in t and "남음" in t and "뒤" in t and "D-" not in t, t[:600])
    q.goto(U + "#/types"); q.wait_for_timeout(100)
    check("추천 표시", "먼저 볼 유형" in q.inner_text("main"))
    q.goto(U + "#/list"); q.wait_for_selector("#res .n")
    q.locator("main .heart").first.click(); fid = q.locator("main .heart").first.get_attribute("data-id")
    q.reload(); q.goto(U + "#/fav"); q.wait_for_timeout(100)
    check("관심 저장 유지", q.locator(f'.heart[data-id="{fid}"]').count() == 1)
    q.goto(U + "#/plan"); q.wait_for_timeout(100)
    check("관심 일정 자동 등록", "접수" in q.inner_text("main .rows"))
    q.click(".tabbar [data-v=todo]"); q.locator(".check input").first.check(); check("진행률", "1/15" in q.inner_text("main"))
    q.click(".tabbar [data-v=cal]"); q.locator("summary", has_text="일정 직접").click(); q.fill("#evd", "2027-01-09"); q.fill("#evt", "집 보러 가기"); q.click("[data-act=addev]")
    check("일정 추가", "집 보러 가기" in q.inner_text("main .rows")); q.click("[data-act=delev]")
    check("일정 삭제", "집 보러 가기" not in q.inner_text("main"))
    q.goto(U + "#/cost"); q.wait_for_timeout(100)
    for k, v in {"cash": "5000", "a.deposit": "20000", "a.loan": "16000", "a.rate": "3", "a.mgmt": "15", "a.fee": "100", "b.deposit": "3000", "b.rent": "90", "b.mgmt": "15", "b.fee": "60"}.items():
        q.fill(f'[data-c="{k}"]', v)
    t = q.inner_text("#costres")
    check("비용 비교", "1,160만원 덜" in t and "1,420만원" in t and "2,580만원" in t, t[:300])
    q.click("[data-act=costreset]"); q.wait_for_timeout(60); q.click("[data-act=docost]"); q.wait_for_timeout(60); check("비교하기: 빠진 칸 안내", q.evaluate("document.activeElement.dataset.c") == "a.deposit" and "첫 번째 집" in q.inner_text("body"))
    for k, x in {"a.deposit": "2억", "a.loan": "1억 6,000", "a.rate": "3.5", "a.mgmt": "10", "a.fee": "50", "b.deposit": "3000", "b.rent": "70", "b.mgmt": "10"}.items(): q.fill(f"[data-c='{k}']", x)
    q.evaluate("scrollTo(0,0)"); q.click("[data-act=docost]"); q.wait_for_timeout(80); t = q.inner_text("#costres"); y = q.evaluate("document.querySelector('#costres').getBoundingClientRect().top")
    check("비교하기: 결과로 이동", 0 < y < 200 and "510만원 덜" in t and "1,410만원" in t and "1,920만원" in t, (y, t[:300]))
    check("쓸 돈을 안 적으면 모자란다고 하지 않음", "모자라요" not in t and not q.evaluate("document.querySelector('#toast').classList.contains('on')"))
    q.fill("[data-c='cash']", "1000"); q.click("[data-act=docost]"); q.wait_for_timeout(60); t = q.inner_text("#costres"); check("쓸 돈을 적으면 모자란 금액 표시", "3,050만원이 모자라요" in t and "2,000만원이 모자라요" in t, t[:200])
    q.fill("[data-c='months']", ""); q.click("[data-act=docost]"); q.wait_for_timeout(60); check("살 기간을 비우면 안내", "살 기간을 넣어" in q.inner_text("#costres")); q.screenshot(path="/tmp/cost390.png", full_page=True); q.click("[data-act=costreset]"); q.wait_for_timeout(60)
    q.goto(U + "#/list"); q.wait_for_timeout(100); q.fill("[data-f=q]", "병점")
    check("주소 검색", q.locator("#res .n").count() == 2, q.locator("#res .n").count())
    q.click("[data-act=more]"); q.select_option("[data-f=kind]", "any"); q.fill("[data-f=q]", ""); check("남은 집 거르기", q.locator("#res .n").count() >= 1 and q.locator("#res .b.wait").count() == 0)
    q.select_option("[data-f=status]", "closed"); q.select_option("[data-f=tier]", "dongtan"); check("마감 기록 분리", "금강펜테리움" in q.inner_text("#res"))
    for tile, want in [("wait", "예비입주자"), ("newly", "신혼부부 주택"), ("happy", "행복주택"), ("youth", "청년"), ("sale", "분양 주택")]:
        q.goto(U + "#/"); q.wait_for_selector(".menu"); b1 = q.locator(f".menu [data-v={tile}]"); num = b1.locator("i").inner_text().split()[0].replace("건", "") if b1.locator("i").count() else "0"; b1.click(); q.wait_for_timeout(80)
        check(f"홈 숫자와 목록이 같음: {tile}", int(q.inner_text("#res .head b").replace("건", "")) == int(num) and want in q.inner_text("h1"), (num, q.locator("#res .n").count(), q.inner_text("h1")))
    q.goto(U + "#/"); q.wait_for_selector(".menu"); num = q.locator(".pic i.hot").inner_text().split("건")[0].strip(); q.click(".menu [data-v=vac]"); q.wait_for_timeout(80)
    check("공가 숫자와 목록이 같음", q.locator("main .rows .row").count() == int(num), num)
    q.click("[data-act=vacmap]"); q.wait_for_selector("#map .pin"); q.screenshot(path="/tmp/vacmap390.png"); check("공가 지도", q.locator("#map .pin:not(.hot)").count() == 0)
    q.goto(U + "#/list"); q.wait_for_selector("#res .n"); tot = int(q.inner_text("#res .head b").replace("건", "")); got = set()
    for k in range(1, (tot - 1) // 5 + 2):
        if tot > 5: q.click(f".pager [data-v='{k}'][aria-label='{k}페이지']")
        got |= set(q.locator("#res .n h3 a").evaluate_all("a=>a.map(x=>x.href)"))
        check(f"목록 {k}페이지는 5건 이하", 1 <= q.locator("#res .n").count() <= 5)
    check("페이지를 다 넘기면 빠짐없이 보임", len(got) == tot, (len(got), tot))
    q.locator("#res .n h3 a").first.click(); q.wait_for_timeout(80); q.go_back(); q.wait_for_timeout(80); check("뒤로 오면 보던 페이지", tot <= 5 or q.inner_text(".pager [aria-current]") == str((tot - 1) // 5 + 1))
    q.goto(U + "#/"); q.wait_for_selector(".menu"); q.click("[data-act=cmpgo]"); q.wait_for_selector(".cmp"); t = q.inner_text(".cmp")
    check("한눈에 비교", all(x in t for x in ("사는 방식", "언제 들어가요?", "신청 기간", "어떤 집이에요?")), t[:300]); q.screenshot(path="/tmp/cmp390.png", full_page=True)
    o = q.evaluate("()=>{const a=[...document.querySelectorAll('[data-cmp=\"0\"] option')].map(x=>x.textContent),h=a.filter(x=>x.startsWith('♥')),r=a.slice(h.length);return [a.slice(0,h.length).every(x=>x.startsWith('♥')),JSON.stringify(r)===JSON.stringify(r.slice().sort((x,y)=>x.localeCompare(y,'ko')))]}"); check("비교 목록은 하트 먼저, 가나다순", all(o), o)
    q.select_option("[data-cmp='1']", index=4); old = q.input_value("[data-cmp='1']"); q.reload(); q.wait_for_timeout(200); q.goto(U + "#/"); q.wait_for_selector(".menu"); q.click("[data-act=cmpgo]"); check("비교 선택 기억", q.input_value("[data-cmp='1']") == old)
    q.goto(U + "#/"); q.wait_for_selector(".menu"); q.click(".quick [data-v=price]"); q.wait_for_selector(".deal"); t = q.inner_text("main")
    check("실거래가 안내", "지금 나온 집은 아니에요" in t and "전세" in t and q.locator(".deal").count() <= 5, t[:300]); q.screenshot(path="/tmp/price390.png", full_page=True)
    q.select_option("[data-p=t]", "w"); q.wait_for_timeout(50); check("월세 시세", "월 " in q.inner_text("#pres")); q.fill("[data-p=q]", "반송동"); check("시세 검색", "반송동" in q.inner_text("#pres .deal >> nth=0"))
    q.goto(U + "#/vac"); q.wait_for_timeout(80); q.click("[data-act=page][data-v=line]"); q.wait_for_selector(".deal"); t = q.inner_text("main")
    check("단지 대기 현황 안내", "지금 비어 있는 집 목록은 아니에요" in t and "대기자" in t and "명" in t and "영구임대" not in q.inner_text("#lres .deal >> nth=0") and q.locator(".deal").count() <= 5, t[:300]); q.screenshot(path="/tmp/line390.png", full_page=True)
    q.fill("[data-l=q]", "능동마을"); check("단지 검색", "능동마을" in q.inner_text("#lres .deal >> nth=0")); q.fill("[data-l=q]", "")
    for z in ("dongtan", "byeongjeom", "osan", "hwaseong"):
        q.select_option("[data-l=r]", z); q.select_option("[data-l=m]", "0"); q.wait_for_timeout(40)
        for w in (320, 360, 412, 1280):
            q.set_viewport_size({"width": w, "height": 800}); q.wait_for_timeout(80); pages = q.locator(".pager [data-act=pg]").evaluate_all("a=>Math.max(1,...a.map(x=>+x.dataset.v))") if q.locator(".pager").count() else 1
            for k in range(1, pages + 1):
                if k > 1: q.click(f".pager [aria-label='{k}페이지']"); q.wait_for_timeout(20)
                check(f"단지 현황 {z} {w}px {k}쪽", not (o := q.evaluate(OVER)), o)
            if pages > 1: q.click(".pager [aria-label='1페이지']"); q.wait_for_timeout(20)
    q.set_viewport_size({"width": 390, "height": 800})
    # 홈 숫자 = 눌러서 나온 목록 숫자, 지역 숫자의 합 = 전체
    import re as _re
    num = lambda t: int((_re.search(r"(\d+)\s*건", t.replace("\n", " ")) or [0, 0])[1])
    q.goto(U + "#/"); q.wait_for_selector(".rail"); rail = [(b.get_attribute("data-v"), int(b.locator("b").inner_text())) for b in q.locator(".rail button").all()]; menu = [b.inner_text() for b in q.locator(".menu button").all()]
    for v, n in rail:
        q.goto(U + "#/"); q.wait_for_selector(".rail"); q.click(f".rail [data-v={v}]"); q.wait_for_selector("#res"); check(f"홈 숫자와 목록 {v}", num(q.inner_text("#res .head b")) == n)
    for k, t in enumerate(menu):
        q.goto(U + "#/"); q.wait_for_selector(".menu"); q.locator(".menu button").nth(k).click(); q.wait_for_timeout(120); h = q.evaluate("location.hash")
        if "list" in h: check(f"홈 숫자와 목록 {t!r}", num(q.inner_text("#res .head b")) == num(t), q.inner_text("#res .head"))
        if "vac" in h: check("홈 공가 숫자", f"모집 중 {num(t)}" in q.inner_text("main"))
    q.goto(U + "#/"); q.wait_for_selector(".menu"); q.click(".menu [data-act=find]"); q.wait_for_selector("#res"); q.click("#res [data-act=kind]"); q.wait_for_selector("#res"); t = q.inner_text("#res .acts"); q.click("[data-act=clear]"); q.wait_for_timeout(80)
    check("전체 보기 숫자", num(t) == num(q.inner_text("#res .head b")) == sum(n for _, n in rail), (t, q.inner_text("#res .head")))
    full = num(q.inner_text("#res .head b"))
    for o in ("near", "end", "new"): q.evaluate("s=>{const e=document.querySelector('[data-f=sort]');e.value=s;e.dispatchEvent(new Event('input',{bubbles:true}))}", o); q.wait_for_timeout(50); check(f"정렬({o})은 공고를 빼지 않음", num(q.inner_text("#res .head b")) == full)
    q.goto(U + "#/"); q.wait_for_selector(".menu"); q.click(".menu [data-act=find]"); q.wait_for_selector("#res"); q.click("#res [data-act=kind]"); q.wait_for_timeout(80); q.evaluate("location.hash='#/fav'"); q.wait_for_timeout(80)
    if q.locator("[data-act=find]").count(): q.click("[data-act=find]"); q.wait_for_timeout(80); check("공고 찾기는 늘 전체", num(q.inner_text("#res .head b")) == full, q.inner_text("#res .head"))
    q.goto(U + "#/"); q.wait_for_selector(".menu"); t = q.inner_text(".menu [data-act=find]"); q.click(".menu [data-act=find]"); q.wait_for_selector("#res"); check("홈에서 공고를 누르면 전체가 나옴", num(t) == full == num(q.inner_text("#res .head b")) and q.inner_text("h1") == "전체 공고" and q.input_value("[data-f=tier]") == "" and q.input_value("[data-f=kind]") == "", t)
    w = num(q.inner_text("#res [data-act=kind]")); q.click("#res [data-act=kind]"); q.wait_for_timeout(80); check("새 공고만 보기", num(q.inner_text("#res .head b")) == w and q.inner_text("h1") == "새 공고")
    q.click("[data-act=clear]"); q.wait_for_timeout(80)
    check("전체일 때는 전체 보기 단추 없음", q.locator("[data-act=clear]").count() == 0)
    # 넓은 화면: 두 줄이 꽉 차고, 카드 줄이 맞고, 쪽을 넘겨도 옆·위아래로 움직이지 않는다
    w2 = page(1060, 900); w2.goto(U + "#/list"); w2.wait_for_selector("#res .n"); all_n = int(w2.inner_text("#res .head b").replace("건", "")); xs, ys = set(), set()
    for k in range(1, (all_n + 7) // 8 + 1):
        if k > 1: w2.click(f".pager [aria-label='{k}페이지']"); w2.wait_for_timeout(60)
        g = w2.evaluate("()=>[...document.querySelectorAll('#res .n')].map(c=>{const r=c.getBoundingClientRect(),b=c.querySelector('.badges').getBoundingClientRect(),h=c.querySelector('h3').getBoundingClientRect();return [Math.round(r.top),Math.round(b.top-r.top),Math.round(h.top-b.bottom)]})")
        check(f"넓은 화면 {k}쪽 개수", len(g) == min(8, all_n - (k - 1) * 8), len(g)); check(f"넓은 화면 {k}쪽 카드 줄맞춤", len({(a[1], a[2]) for a in g}) == 1, g)
        xs.add(round(w2.evaluate("document.querySelector('#res').getBoundingClientRect().left")))
        if k > 1: ys.add(round(w2.evaluate("document.querySelector('#res').getBoundingClientRect().top")))
    check("쪽을 넘겨도 제자리", len(xs) == 1 and len(ys) <= 1, (xs, ys)); w2.screenshot(path="/tmp/wide.png"); w2.context.close()
    # 지도: 확대해 둔 곳 밖에만 공고가 있으면 그곳으로 옮겨 보여 주고, 새 공고 확인 때는 지도를 새로 만들지 않는다
    q.goto(U + "#/map"); q.wait_for_selector(".pin", timeout=30000); IN = "()=>{const b=document.querySelector('#map').getBoundingClientRect();return [...document.querySelectorAll('.pin')].filter(p=>{const r=p.getBoundingClientRect();return r.width&&r.right>b.left&&r.left<b.right&&r.bottom>b.top+60&&r.top<b.bottom}).length}"
    check("지도 첫 화면에 공고", q.evaluate(IN) > 0)
    for v in ("any", "newly", "happy", "sale", "fresh"):
        q.mouse.move(40, 600)
        for _ in range(3): q.mouse.wheel(0, -400); q.wait_for_timeout(350)
        q.evaluate("v=>document.querySelector(`.chips [data-v=${v}]`).click()", v); q.wait_for_timeout(600)
        cnt = int(__import__("re").search(r"(\d+)건", q.inner_text(".mbar")).group(1))
        check(f"확대한 채 {v} 버튼을 눌러도 공고가 보임", q.evaluate(IN) > 0 or not cnt, (cnt, q.evaluate(IN)))
        q.evaluate("v=>document.querySelector(`.chips [data-v=${v}]`).click()", v); q.wait_for_timeout(300)
    q.evaluate("document.querySelector('#map').dataset.same='1'"); before = q.locator(".pin").count(); q.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); q.wait_for_timeout(400)
    check("새 공고 확인 때 지도 유지", q.evaluate("document.querySelector('#map').dataset.same") == "1" and q.locator(".pin").count() == before)
    q.set_viewport_size({"width": 390, "height": 640}); q.wait_for_timeout(400); check("화면 크기가 바뀌어도 공고", q.locator(".pin").count() > 0); q.set_viewport_size({"width": 390, "height": 800})
    q.goto(U + "#/vac"); q.wait_for_timeout(80); q.click("[data-v=pri]"); check("일반 전월세도 한곳에", "네이버 부동산" in q.inner_text("main"))
    q.goto(U + "#/call"); q.wait_for_timeout(100); q.click("[data-act=pastgo]"); q.wait_for_timeout(80); t = q.inner_text("main")
    check("최근 단지와 전화", "지금은 마감" in t and "금강펜테리움" in t and q.locator(".past a[href^='tel:']").count() >= 3)
    q.goto(U + "#/"); q.wait_for_selector(".menu"); q.screenshot(path="/tmp/home390.png"); q.goto(U + "#/list"); q.wait_for_timeout(100); q.screenshot(path="/tmp/list390.png"); q.goto(U + "#/vac"); q.wait_for_timeout(100); q.screenshot(path="/tmp/vac390.png", full_page=True)
    with q.expect_download() as dl:
        q.goto(U + "#/plan"); q.wait_for_timeout(100); q.click("[data-act=ics]")
    cal = open(dl.value.path(), encoding="utf-8", newline="").read()
    check("캘린더 파일", cal.startswith("BEGIN:VCALENDAR\r\n") and cal.count("BEGIN:VEVENT") == cal.count("END:VEVENT") >= 1 and "접수" in cal and all(len(l.encode()) <= 75 for l in cal.split("\r\n")), cal[:500])
    q.goto(U + "#/sites"); q.wait_for_timeout(100); q.click("[data-act=wipe]"); check("삭제 전 한 번 더 확인", fid in q.evaluate("localStorage['ourfirsthome.v1']")); q.click("[data-act=wipe]"); check("내 정보 삭제", fid not in q.evaluate("localStorage['ourfirsthome.v1']"))
    q.context.close()

    for w, z in [(320, None), (390, None), (1280, None), (360, 160)]:
        q = page(w, scale=z); q.route("https://tile.openstreetmap.org/**", lambda r: r.abort())
        q.click("[data-act=tomap]"); q.wait_for_selector("#map .pin"); q.wait_for_timeout(300)
        # 이름표끼리 겹치지 않고, 아래 단추·위 조건과 화면 안에 들어오는지
        lap = "()=>{const r=[...document.querySelectorAll('#map .pin')].map(e=>e.getBoundingClientRect());let n=0;r.forEach((a,i)=>r.slice(i+1).forEach(b=>{if(a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom)n++}));return n}"
        check(f"{w}px 이름표 겹침", q.evaluate(lap) == 0, q.evaluate(lap))
        check(f"{w}px 지도 넘침", not q.evaluate("()=>document.documentElement.scrollWidth>innerWidth"))
        check(f"{w}px 지도 단추가 하단 메뉴 위", q.evaluate("()=>document.querySelector('.mnote').getBoundingClientRect().bottom<=document.querySelector('.tabs').getBoundingClientRect().top+1"))
        live = q.evaluate("()=>document.querySelectorAll('#map .pin').length"); check(f"{w}px 이름표", live >= 3, live)
        pin = q.locator("#map .pin.hot").first; num = pin.locator("b").inner_text(); pin.click(); q.wait_for_selector("#sheet:not([hidden])")
        check(f"{w}px 누르면 그 수만큼 공고", q.locator("#sheet .slist a").count() == int(num), num)
        check(f"{w}px 공고 창이 화면 안", q.evaluate("()=>{const r=document.querySelector('#sheet').getBoundingClientRect();return r.top>=100&&r.left>=0&&r.right<=innerWidth}"))
        if w == 390:
            q.screenshot(path="/tmp/map390.png")
        q.locator("#sheet .slist a").first.click(); q.wait_for_timeout(80); q.go_back(); q.wait_for_selector("#sheet:not([hidden])")
        check(f"{w}px 뒤로 가도 고른 곳 유지", q.locator("#sheet .slist a").count() == int(num))
        q.click("[data-act=shut]"); q.click(".chips [data-v=any]"); q.wait_for_selector("#map .pin"); check(f"{w}px 공가만", q.locator("#map .pin:not(.hot)").count() == 0)
        q.click("[data-act=pick]"); q.mouse.click(w / 2, 330); q.wait_for_selector(".mine"); check(f"{w}px 내 장소는 기기에만", "place" in q.evaluate("localStorage['ourfirsthome.v1']"))
        check(f"{w}px 찍은 뒤 단추 문구", q.inner_text("[data-act=pick]") == "내 장소 바꾸기")
        if w == 390: q.screenshot(path="/tmp/mine390.png")
        q.click(".mine button"); q.wait_for_timeout(60); check(f"{w}px 내 장소 지우기", q.locator(".mine").count() == 0 and q.evaluate("JSON.parse(localStorage['ourfirsthome.v1']).place") is None and q.inner_text("[data-act=pick]") == "내 장소 찍기" and not q.evaluate("document.body.classList.contains('picking')"))
        q.click("[data-act=pick]"); q.mouse.click(w / 2, 330); q.wait_for_selector(".mine")
        q.click(".mbar a"); q.wait_for_selector("#res .n"); check(f"{w}px 목록에 거리", "직선 약" in q.inner_text("#res") and not q.evaluate("()=>document.body.classList.contains('onmap')"))
        q.goto(U + "#/map/LH-2015122300021245"); q.wait_for_selector("#map .pin"); q.wait_for_timeout(200); t = q.inner_text("#map")
        check(f"{w}px 공고 하나의 집 수 지도", sum(int(x) for x in q.locator("#map .pin b").all_inner_texts()) == 142, t[:200])
        if w == 390:
            q.screenshot(path="/tmp/mapone390.png")
        q.context.close()

    S0 = json.load(open(ROOT + "/data/status.json", encoding="utf-8"))
    src = lambda *st: [{**s, "state": x, "at": NOW, "count": 3 if x == "ok" else None} for s, x in zip((S0["sources"] * 2)[:7], st)]
    for name, status, want, nots in [
        ("전부 성공", {"at": NOW, "lastSuccess": NOW, "state": "ok", "sources": src(*["ok"] * 7), "history": []}, ["7곳 모두 조회했어요", "조회한 범위에서 확인되지 않았습니다"], ["실패"]),
        ("일부 성공", {"at": NOW, "lastSuccess": NOW, "state": "partial", "sources": src("ok", "fail", "ok", "nokey", "ok", "ok", "ok"), "history": []}, ["7곳 중 5곳만", "GH 주택청약센터, 청약홈"], ["모두 조회"]),
        ("한 곳이 일부만", {"at": NOW, "lastSuccess": NOW, "state": "ok", "sources": src("ok", "ok", "ok", "partial", "ok", "ok", "ok"), "history": []}, ["7곳 중 1곳은 일부만 조회했어요"], ["모두 조회"]),
        ("전부 실패", {"at": NOW, "lastSuccess": "2027-01-01T09:00+09:00", "state": "fail", "sources": src(*["fail"] * 7), "history": []}, ["최근 조회에 실패", "공고가 없다는 뜻이 아니에요", "알 수 없습니다"], ["확인되지 않았습니다"])]:
        for empty in ((True,) if "실패" == name[-2:] else (True, False)):
            c = b.new_context(viewport={"width": 390, "height": 800}); q = c.new_page(); q.clock.install(time=NOW)
            q.add_init_script("localStorage['ourfirsthome.v1']=JSON.stringify({asked:true})")
            q.route("**/data/status.json*", (lambda s: lambda r: r.fulfill(json=s))(status))
            if empty:
                q.route("**/data/notices.json*", lambda r: r.fulfill(json={"at": NOW, "notices": []}))
            q.goto(U); q.wait_for_selector(".stat"); t = q.inner_text("main")
            check(f"{name} 안내", all(x in t for x in want[:None if empty else 1]) and not any(x in t for x in nots), t[:400])
            c.close()
    c = b.new_context(); q = c.new_page(); q.add_init_script("localStorage['ourfirsthome.v1']=JSON.stringify({asked:true})"); q.route("**/data/*", lambda r: r.abort()); q.goto(U); q.wait_for_selector(".stat")
    check("파일을 못 불러옴", "불러오지 못했어요" in q.inner_text("main")); c.close()
    b.close()
print(f"{ran}개 중 {ran - len(bad)}개 통과")
print("\n".join(map(str, bad[:40])))
sys.exit(bool(bad))
