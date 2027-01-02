import base64, io, json, os, sys, unittest, zipfile
from datetime import datetime
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collector import alarm, attach, build, complexes, verify, common, geo, rules, run, trades, sources as S
from collector.units import table_units



def setUpModule():
    """테스트는 인터넷을 쓰지 않습니다. 기관 서버가 느린 날에도 새 공고 반영이 늦어지지 않게 하기 위해서입니다."""
    def offline(*a, **k):
        raise OSError("테스트에서는 접속하지 않음")
    for p in (mock.patch.object(common, "_jar", mock.Mock(open=offline)), mock.patch.object(common.time, "sleep", lambda s: None)):
        p.start()
        unittest.addModuleCleanup(p.stop)


FX = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures/lh_api_20270101.json"), encoding="utf-8"))


def lh(pid, title, **kw):
    c = FX[pid]
    n = S.notice("LH 청약플러스", "LH", "LH-" + pid, title, S.lh_url({**c["codes"], "PAN_ID": pid}), areaRaw="경기도", posted="2026-12-30", **kw)
    if c["supply"]:
        S.lh_apply_supply(n, c["supply"])
    S.lh_apply_detail(n, c["schedule"])
    return n


def done(*ns):
    out = [x for x in map(build.finish, build.merge(list(ns))) if x]
    build.corrections(out)
    return out


class Money(unittest.TestCase):
    def test_units(self):
        self.assertEqual(common.won("48,371", 1000), 48_371_000)
        self.assertEqual(common.won("4,837.1", 10000), 48_371_000)
        self.assertEqual(common.won("5천", 1000), None)
        self.assertIsNone(common.won("48,371", None), "단위를 모르면 추측하지 않는다")
        self.assertIsNone(common.won("공고문 참조", 1))

    def test_table_unit_from_caption(self):
        rows = [["소재지", "전용면적(㎡)", "임대보증금", "월임대료"], ["화성시 동탄대로 1", "59.9", "52,000", "210"]]
        self.assertEqual(table_units(rows, "(단위 : 천원)")[0]["deposit"], 52_000_000)
        self.assertNotIn("deposit", table_units(rows)[0])

    def test_conversion_columns_ignored(self):
        u = table_units([["주택형", "임대보증금(원)", "최대전환 보증금(원)"], ["26A", "10000000", "99000000"]])[0]
        self.assertEqual(u["deposit"], 10_000_000)

    def test_two_line_header_and_merged_address(self):
        rows = [["주소", "면적", "임대조건(천원)", None], [None, "전용(㎡)", "임대보증금(천원)", "월임대료(천원)"], ["경기 화성시 반송동 10", "46", "30,000", "150"], [None, "51", "33,000", "170"]]
        u = table_units(rows)
        self.assertEqual([x["deposit"] for x in u], [30_000_000, 33_000_000])
        self.assertEqual(u[1]["address"], "경기 화성시 반송동 10")


class Region(unittest.TestCase):
    def test_tiers(self):
        for t, want in {"경기도 화성시 동탄구 반송동 99": "dongtan", "경기도 화성시 오산동 967": "dongtan", "경기도 오산시 오산동 5": "near", "화성병점": "near", "경기도 화성시 봉담읍": "near",
                        "경기도 수원시 권선구": "extend", "[경기남부] 신혼 매입임대": "gyeonggi", "전남광주통합특별시 북구 오산정길 12": None, "경상북도 구미시": None, "천안역 파크드림": None}.items():
            self.assertEqual(rules.place_tier(t), want, t)

    def test_south_gyeonggi_is_not_dongtan(self):
        n = done(S.notice("x", "LH", "1", "[경기남부] 청년 매입임대 예비입주자 모집공고", "https://apply.lh.or.kr/x", areaRaw="경기도"))[0]
        self.assertEqual((n["tier"], n["basis"]), ("gyeonggi", "title"))

    def test_address_beats_title(self):
        n = S.notice("x", "GH", "1", "경기행복주택 입주자 모집공고", "https://apply.lh.or.kr/x", units=[{"address": "경기도 화성시 동탄대로 12", "supply": 4}, {"address": "경기도 수원시 장안구", "supply": 9}])
        n = done(n)[0]
        self.assertEqual((n["tier"], n["basis"], n["unitCount"]), ("dongtan", "address", 4))


class Vacancy(unittest.TestCase):
    def k(self, *a):
        return rules.vacancy(*a)["kind"]

    def test_kinds(self):
        self.assertEqual(self.k("신혼 매입임대 예비입주자 모집공고"), "wait")
        self.assertEqual(self.k("동탄 행복주택 예비입주자 추가모집"), "wait")
        self.assertEqual(self.k("동탄 행복주택 입주자 추가모집"), "extra")
        self.assertEqual(self.k("화성동탄2 잔여세대 선착순 동호지정"), "left")
        self.assertEqual(self.k("아파트 1단지", "APT잔여세대"), "left")
        self.assertIsNone(self.k("행복주택 최초 입주자 모집공고"))

    def test_spacing_and_brackets(self):
        for t, want in [("창업특화주택 입주자 추가(2차) 모집 공고", "extra"), ("매입임대 수시 모집", "extra"), ("행복주택 입주자 상시모집", "extra"),
                        ("청년매입임대 입주자 동·호 지정 모집", "left"), ("국민임대 잔여 세대 입주자 모집", "left"), ("행복주택 예비입주자 추가모집", "wait"), ("행복주택 입주자 모집", None)]:
            self.assertEqual(rules.vacancy(t)["kind"], want, t)

    def test_immediate_only_with_words(self):
        self.assertFalse(rules.vacancy("공가 입주자 모집")["immediate"])
        self.assertTrue(rules.vacancy("공가 입주자 모집", "", "계약 후 즉시 입주 가능한 주택")["immediate"])


class RealLH(unittest.TestCase):
    """2027-01-01 LH 공식 API 실제 응답."""
    def test_dongtan_found_by_supply_data(self):
        n = done(lh("0000061218", "C-27블록 오피스텔 분양광고"))[0]  # 제목에 동탄이 없어도
        self.assertEqual((n["tier"], n["price"], n["unitCount"]), ("dongtan", [386_720_000] * 2, 90))

    def test_schedule_with_time(self):
        n = lh("2015122300021245", "x")
        self.assertEqual((n["start"], n["end"], n["announce"], n["contractEnd"]), ("2027-01-11T10:00", "2027-01-13T16:10", "2027-03-31", "2027-05-31"))

    def test_text_money_stays_unknown(self):
        self.assertIsNone(done(lh("2015122300021238", "수원당수 행복주택 예비입주자 모집공고"))[0]["deposit"])

    def test_wrong_unit_from_agency_is_hidden(self):
        n = done(S.notice("LH 청약플러스", "LH", "1", "수원당수 B-3블록 공공분양주택", "https://apply.lh.or.kr/x", units=[{"address": "경기도 수원시", "price": 502_000}]))[0]
        self.assertIsNone(n["price"])
        self.assertTrue(n["warn"])


LIST = '''<table><tbody><tr><td>1</td><td>매입임대</td><td><a href="javascript:" class="wrtancInfoBtn" data-id1="2015" data-id2="03" data-id3="13" data-id4="26"><span>[경기남부] 신혼 예비입주자 모집공고 <em>2일전</em></span></a></td><td>경기도</td><td></td><td>2026.12.30</td><td>2027.01.13</td><td>공고중</td><td>10</td></tr></tbody></table>'''
DETAIL = '''<li><strong>접수기간 :</strong> 2027.01.11 10:00 ~ 2027.01.13 16:10</li><li>모집지역 : 경기 군포, 화성</li><li>모집세대</li>
<table><caption>공급정보 : 지자체명, 주택정보, 공급호수, 모집인원, 신청건수</caption><tbody><tr><td>경기도 화성시</td><td><em>주택정보</em><span>화성병점</span></td><td><em>공급호수</em>16</td><td><em>모집인원</em>50</td><td><em>신청건수</em>0</td></tr></tbody></table>
<a href="javascript:fileDownLoad('7');">주택목록.xlsx</a>'''


class Pages(unittest.TestCase):
    def test_lh_pages(self):
        codes, r = next(S.lh_parse_list(LIST))
        self.assertEqual((codes["PAN_ID"], r["title"], r["end"]), ("2015", "[경기남부] 신혼 예비입주자 모집공고", "2027-01-13"))
        n = S.notice("LH 청약플러스", "LH", "LH-2015", r["title"], "https://apply.lh.or.kr/x")
        S.lh_parse_detail(n, DETAIL)
        o = done(n)[0]
        self.assertEqual((o["tier"], o["unitCount"], o["recruit"], o["start"]), ("near", 16, 50, "2027-01-11T10:00"))
        self.assertIsNone(n["attachments"][0]["url"], "robots가 막은 파일은 받지 않는다")

    def test_document_period_is_not_application_period(self):
        n = S.notice("LH 청약플러스", "LH", "LH-1", "x", "https://apply.lh.or.kr/x", end="2027-01-13")
        S.lh_parse_detail(n, "<li><strong>접수기간 :</strong> </li><li><strong>서류접수기간 :</strong> 2027.01.18 ~ 2027.01.20</li>")
        self.assertEqual((n["start"], n["end"], n["docStart"]), (None, "2027-01-13", "2027-01-18"))

    def test_area_rows_need_matching_total(self):
        row = lambda p, c, a, b: f"<tr><td>{p}</td><td>{c}</td><td>지도</td><td>홍보물</td><td>{a}</td><td>{b}</td><td>0</td><td>청약신청전</td></tr>"
        empty = "<table><tr><td>경기도 화성시</td><td>화성병점</td><td></td><td>50</td></tr><tr><td>경기도 수원시</td><td>수원세류</td><td></td><td>180</td></tr></table>"
        page = lambda tot: empty + f"<table><tr><th>합계</th><td>{tot}</td><td>230</td><td>0</td></tr></table><table><tr><th>지자체명</th><th>주택정보</th><th>공급호수</th><th>모집인원</th></tr>{row('경기도 화성시', '화성병점', 16, 50)}{row('경기도 수원시', '수원세류', 72, 180)}</table>"
        for tot, want in ((88, 16), (99, None)):
            n = S.notice("LH 청약플러스", "LH", "LH-1", "[경기남부] 신혼 예비입주자 모집", "https://apply.lh.or.kr/x")
            S.lh_parse_detail(n, page(tot))
            self.assertEqual(done(n)[0]["unitCount"], want)

    def test_gh_list_with_unclosed_cells(self):
        h = '<tbody><tr><td>1<td>매입임대<td><a href="#a" data-previewYn="N" data-pbancNo="863" data-pbancKndCd="01" data-bizTyNm="x">신혼 매입임대 모집공고</a><td>경기도<td><td>2026-12-31<td>2027-01-15<td>공고중<td>확인</tr></tbody>'
        a, r = next(S.gh_parse_list(h))
        self.assertEqual((a["pbancNo"], r["title"], r["posted"], r["end"], r["status"]), ("863", "신혼 매입임대 모집공고", "2026-12-31", "2027-01-15", "공고중"))

    def test_portal(self):
        h = '''<tr><td>LH</td><td>행복주택</td><td>동탄 행복주택 모집공고</td><td>화성시 동탄구</td><td>2026-12-30</td><td>공고중</td><td><a href="javascript:fnLink('https://www.myhome.go.kr/x?pblancId=99&amp;houseSn=1')">바로가기</a></td></tr>'''
        n = next(S.ggportal_parse(h))
        self.assertEqual((n["id"], done(n)[0]["tier"]), ("MH-99", "dongtan"))

    def test_robots_block(self):
        common._robots.pop("https://apply.lh.or.kr", None)
        with mock.patch.object(common, "_raw", return_value=b"User-agent: *\nDisallow: /lhapply/lhFile.do\n"):
            self.assertFalse(common.allowed("https://apply.lh.or.kr/lhapply/lhFile.do?fileid=1"))
            self.assertTrue(common.allowed("https://apply.lh.or.kr/lhapply/apply/wt/wrtanc/selectWrtancList.do?mi=1026"))
            with self.assertRaises(common.Blocked):
                common.get("https://apply.lh.or.kr/lhapply/lhFile.do?fileid=1")


class Files(unittest.TestCase):
    ROWS = [["연번", "주소", "전용면적(㎡)", "임대보증금(천원)", "월임대료(원)"], [1, "경기도 화성시 동탄대로 10 101호", 59.8, 52000, 210000]]

    def check(self, units):
        self.assertEqual((units[0]["deposit"], units[0]["rent"], units[0]["area"]), (52_000_000, 210_000, 59.8))
        self.assertEqual(rules.place_tier(units[0]["address"]), "dongtan")

    def test_xlsx(self):
        import openpyxl
        wb = openpyxl.Workbook()
        wb.active.append(["공급 주택목록"])
        for r in self.ROWS:
            wb.active.append(r)
        b = io.BytesIO()
        wb.save(b)
        self.check(attach.read("목록.xlsx", b.getvalue())[0])

    def test_hwpx(self):
        cell = lambda i, v: f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{v}</hp:t></hp:run></hp:p></hp:subList><hp:cellAddr colAddr="{i}" rowAddr="0"/></hp:tc>'
        t = "".join("<hp:tr>" + "".join(cell(i, v) for i, v in enumerate(r)) + "</hp:tr>" for r in self.ROWS)
        x = f'<hs:sec xmlns:hs="s" xmlns:hp="p"><hp:p><hp:run><hp:t>예비신혼부부는 입주일 전일까지 혼인신고를 마쳐야 합니다.</hp:t></hp:run></hp:p><hp:p><hp:run><hp:tbl>{t}</hp:tbl></hp:run></hp:p></hs:sec>'
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("Contents/section0.xml", x)
        units, text = attach.read("공고문.hwpx", b.getvalue())
        self.check(units)
        self.assertIn("혼인신고", attach.sentences(text)[0])

    def test_pdf(self):
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.cidfonts import UnicodeCIDFont
            from reportlab.platypus import SimpleDocTemplate, Table
        except ImportError:
            self.skipTest("reportlab 없음")
        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        b = io.BytesIO()
        SimpleDocTemplate(b).build([Table(self.ROWS, style=[("GRID", (0, 0), (-1, -1), 1, "black"), ("FONT", (0, 0), (-1, -1), "HYSMyeongJo-Medium")])])
        self.check(attach.read("공고문.pdf", b.getvalue())[0])


class Geo(unittest.TestCase):
    def n(self, *us, **kw):
        return {"title": "", "places": [], "units": [{"address": a} for a in us], **kw}

    def test_office_is_not_a_home(self):
        n = S.notice("GH", "GH", "GH-1", "초지역 장기전세주택", "https://apply.gh.or.kr", places=["경기 안산시"])
        S.gh_parse_detail(n, """상세정보<table><tr><th>지구명</th><td>초지역</td><th>소재지</th><td>경기도 안산시 단원구 원곡동 1002</td></tr></table>
          <table><tr><th>접수처</th><td>세교</td><th>소재지</th><td>경기도 오산시 내삼미동 861-16</td></tr><tr><th>전화번호</th><td>031-1</td></tr></table>""")
        self.assertEqual(n["places"], ["경기 안산시", "경기도 안산시 단원구 원곡동 1002"])
        self.assertEqual(rules.region(n)[0], "gyeonggi")

    def test_levels(self):
        s = geo.spots(self.n("경기도 안산시 단원구 원곡동 1002", "경기도 안산시"), {}, lambda q: [37.33, 126.79])
        self.assertEqual([(x["label"], x["level"]) for x in s], [("안산시 단원구 원곡동", "dong")])
        s = geo.spots(self.n("경기도 안산시 단원구 원곡동 1002"), {}, lambda q: [35.1, 129.0])   # 같은 이름의 먼 곳
        self.assertEqual(s[0]["level"], "city")

    def test_failure_is_not_remembered_and_unknown_is_empty(self):
        def boom(q): raise OSError()
        c = {}
        self.assertEqual(geo.spots(self.n("경기도 안산시 단원구 원곡동 1"), c, boom)[0]["level"], "city")
        self.assertEqual(c, {})
        self.assertEqual(geo.spots(self.n("경기도"), {}, boom), [])
        self.assertEqual(geo.parse("경기도 남양주시 다산동 6076")[1], "남양주")
        self.assertEqual(geo.parse("경기도 화성시 동탄구 동탄대로 1")[2], "동탄")


class Keep(unittest.TestCase):
    def test_failed_detail_does_not_erase(self):
        mk = lambda **k: done(S.notice("LH 청약플러스", "LH", "LH-1", "동탄 행복주택 입주자 모집공고", "https://apply.lh.or.kr/1", areaRaw="경기도", end="2027-01-13", **k))
        full = mk(start="2027-01-11T10:00", docStart="2027-01-18", contractStart="2027-04-01", units=[{"address": "경기도 화성시 동탄대로 1", "supply": 3}, {"address": "경기도 화성시 동탄대로 2", "supply": 4}])
        a = build.combine([], full, {"LH 청약플러스"}, "2027-01-01T10:00+09:00")
        b = build.combine(a, mk(start="2027-01-11", warn=["세부 정보 일부를 읽지 못함"]), {"LH 청약플러스"}, "2027-01-01T11:00+09:00")[0]
        self.assertEqual((b["start"], b["docStart"], b["contractStart"], b["unitCount"], len(b["units"]), b["changes"]), ("2027-01-11T10:00", "2027-01-18", "2027-04-01", 7, 2, []))


    def test_failed_source_deletes_nothing(self):
        n = done(S.notice("GH 주택청약센터", "GH", "GH-1", "창업특화주택 추가 모집", "https://apply.gh.or.kr/1", areaRaw="경기도", posted="2020-01-01"))
        a = build.combine([], n, {"GH 주택청약센터"}, "2027-01-01T10:00+09:00")
        self.assertEqual(len(build.combine(a, [], set(), "2027-01-01T11:00+09:00")), 1)

    def test_screens_are_read_hourly(self):
        hits = []
        def boom():
            hits.append(1); raise OSError("끊김")
        with mock.patch.dict(common.MEMO, {}, clear=True), mock.patch("builtins.print"):
            for _ in range(3):
                self.assertEqual(run.ask(("gh", "GH", "u", boom))[1]["state"], "fail")
            self.assertEqual(len(hits), 1)
            common.MEMO.clear()
            ok = lambda: (hits.append(2), [S.notice("GH", "GH", "GH-1", "행복주택", "https://apply.gh.or.kr/1")])[1]
            got = [run.ask(("gh", "GH", "u", ok)) for _ in range(3)]
            self.assertEqual((hits.count(2), [len(g[0]) for g in got]), (1, [1, 1, 1]))


class Names(unittest.TestCase):
    def test_lh_office_name(self):
        f = lambda a, **k: S.lh_office_name({"address": a, **k})
        self.assertEqual(f("경기도 화성시 만세구 화성병점", complex="화성병점", supply=16), {"address": "경기도 화성시 병점", "supply": 16})
        self.assertEqual(f("경기도 화성시 동탄구 동탄대로 1")["address"], "경기도 화성시 동탄구 동탄대로 1")
        self.assertEqual(rules.place_tier("경기도 화성시 병점"), "near")

    def test_same_block_from_two_agencies(self):
        mk = lambda src, org, i, t, u: S.notice(src, org, i, t, u, areaRaw="경기도", posted="2026-12-30")
        a = mk("청약홈", "LH", "AH-1", "고양창릉지구 S-2블록 지분적립형 분양주택", "https://www.applyhome.co.kr/1")
        b = mk("마이홈포털", "LH", "MH-1", "고양창릉 S-2블록 지분적립형 분양주택 입주자모집공고", "https://apply.lh.or.kr/2")
        c = mk("LH 청약플러스", "LH", "LH-9", "고양창릉 S-2블록 공공분양주택 입주자모집공고", "https://apply.lh.or.kr/3")
        self.assertEqual(len(done(a, b, c)), 2)


class Cross(unittest.TestCase):
    def test_two_official_sources(self):
        n = {"end": "2027-01-13T16:10", "start": "2027-01-11"}
        S.compare(n, {"end": "2027-01-13", "start": None, "announce": "2027-03-31"}, "LH 공고 화면")
        self.assertEqual((n["checks"], n.get("conflict"), n["announce"]), (["LH 공고 화면"], None, "2027-03-31"))
        S.compare(n, {"end": "2027-01-14"}, "마이홈포털")
        self.assertEqual(n["conflict"], ["접수 마감: 2027-01-13 / 마이홈포털 2027-01-14"])


class Trades(unittest.TestCase):
    X = "<response><header><resultCode>000</resultCode></header><body><items>%s</items><totalCount>%d</totalCount></body></response>"
    I = "<item><aptNm>시범한빛</aptNm><umdNm>반송동</umdNm><excluUseAr>84.95</excluUseAr><deposit>%s</deposit><monthlyRent>%s</monthlyRent><dealYear>2026</dealYear><dealMonth>12</dealMonth><dealDay>%d</dealDay><floor>%d</floor><contractType>%s</contractType></item>"

    def test_group(self):
        items = [self.I % a for a in (("40,000", "0", 3, 5, "신규"), ("42,000", "0", 9, 6, ""), ("30,000", "0", 9, 7, "갱신"), ("5,000", "120", 2, 1, "신규"))]
        rows, total = trades.parse(self.X % ("".join(items), 4))
        g = trades.group([("apt", c, r, r["aptNm"]) for r in rows for c in ("41590", "41597")])   # 옛·새 코드에서 두 번 와도 한 번만
        self.assertEqual((total, len(g), g[0]["r"], g[0]["a"]), (4, 1, "dongtan", 85))
        self.assertEqual((g[0]["j"]["c"], g[0]["j"]["dep"], g[0]["j"]["last"]), (2, [400000000, 410000000, 420000000], "2026-12-09"))
        self.assertEqual((g[0]["w"]["c"], g[0]["w"]["rent"][1]), (1, 1200000))

    def test_error_is_reported_without_key(self):
        with mock.patch.object(trades, "fetch", side_effect=RuntimeError("bad SECRETKEY")), mock.patch.dict(common.MEMO, {}, clear=True):
            r, note = trades.update("SECRETKEY", None)
            self.assertIsNone(r); self.assertNotIn("SECRETKEY", note)
        with self.assertRaises(RuntimeError):
            trades.parse("<OpenAPI_ServiceResponse><cmmMsgHeader><returnReasonCode>30</returnReasonCode><returnAuthMsg>SERVICE KEY IS NOT REGISTERED</returnAuthMsg></cmmMsgHeader></OpenAPI_ServiceResponse>")


class Hug(unittest.TestCase):
    def rows(self, n, total, dt="20261230"):
        tr = "".join(f'<tr><td>{i}</td><td>{dt}</td><td>2026.12.30. 10:00 ~ 2027.01.08. 17:00</td><td>경기도</td><td>경기 화성시 병점구</td><td class="l"><a href="s070103.jsp?dt={dt}&amp;no={i}">경기도 화성시 병점구 병점동 {i}-2외 1필지 행복빌 101동 제2층 제20{i}호</a></td><td>다세대주택</td><td>경매등매입형</td><td>45.03</td><td>86,400,000</td><td>2</td></tr>' for i in n)
        return f'<a href="https://www.khug.or.kr/hug/homepage_file_upload/jeonse_notice_261230.pdf">공고문</a><p>총 <strong>{total}</strong>건</p><table>{tr}</table>'

    def ask(self, pages):
        common.MEMO.clear()
        with mock.patch.object(S, "get", lambda u, **k: pages[u.rsplit("=", 1)[-1]] if "cur_page" in u else b"x"), \
                mock.patch.object(S.attach, "read", lambda n, b: ([], "HUG 든든전세주택 13차 입주자 모집 공고 서류제출대상자 1.11(월) 17:00 당첨자 발표 3.24(수) 14:00 (예정)")):
            return S.hug()

    def test_homes(self):
        got, _, _ = self.ask({"1": self.rows([1, 2], 3), "2": self.rows([3], 3)})
        n = build.finish(build.merge(got)[0])
        self.assertEqual((n["title"], n["announce"], n["start"], n["end"]), ("HUG 든든전세주택 제13차 입주자 모집", "2027-03-24", "2026-12-30T10:00", "2027-01-08T17:00"))
        self.assertEqual((n["vacancy"]["kind"], n["type"], n["tier"], n["unitCount"], n["deposit"]), ("pick", "dundun", "near", 3, [86400000, 86400000]))
        u = n["units"][0]
        self.assertEqual((u["address"], u["complex"], u["unitNo"], u["applied"]), ("경기도 화성시 병점구 병점동 1-2", "행복빌", "101동 2층 201호", 2))

    def test_partial_or_changed_screen_is_failure(self):
        for p in ({"1": self.rows([1, 2], 3), "2": self.rows([2], 3)}, {"1": "<html>점검 중</html>"}, {"1": self.rows([], 3)}):
            with self.assertRaises(RuntimeError):
                self.ask(p)
        self.assertEqual(self.ask({"1": self.rows([], 0)})[0], [])


class Verify(unittest.TestCase):
    def mk(self, **k):
        return {"id": "MH-1", "title": "안양시 청년임대주택 예비입주자 모집공고", "url": "https://auchome.auc.or.kr", "posted": "2026-11-30", "start": "2026-11-30", "end": "2027-03-31", "announce": "2027-03-31",
                "checks": [], "conflict": [], "attachments": [], "cancelled": False, "superseded": None, **k}

    def test_year_rollover(self):
        t = "신청 1.4.(월) 10:00 ~ 1.6.(수) 17:00, 서류 12월 30일(수), 당첨 ’27.3.24(수)"
        self.assertEqual(verify.dates(t, "2026-12-23"), {"2027-01-04", "2027-01-06", "2026-12-30", "2027-03-24"})
        self.assertEqual(verify.ranges(t, "2026-12-23"), {("2027-01-04", "2027-01-06")})
        self.assertEqual(verify.ranges("’26.12.30(수) 10:00 ~ ’27.1.8(금) 17:00", "2026-12-30"), {("2026-12-30", "2027-01-08")})
        self.assertEqual(verify.ranges("2027년 01월 04일 ~ 2027년 01월 06일 당첨자 발표일 2027년 04월 02일", "2026-12-23"), {("2027-01-04", "2027-01-06")})

    def test_whole_process_is_not_receipt_period(self):
        """마이홈이 공고일~발표일을 접수 기간처럼 준 실제 사례. 접수는 2026-12-18에 끝났습니다."""
        n = self.mk()
        doc = verify.read("공고일 2026.11.30.(월) 청약 접수 2026.12.14.(월) 10:00 ~ 12.18.(금) 17:00 최종 발표 2027.3.31.(수)", n["posted"])
        self.assertFalse(verify.matches(n, doc))   # 두 날짜가 다 적혀 있어도 접수 기간으로 인정하지 않습니다.
        verify.mark([n])
        self.assertIn("발표일", n["doubt"])
        ok = self.mk(start="2027-01-04", end="2027-01-06", announce="2027-04-02", posted="2026-12-23")
        verify.mark([ok])
        self.assertNotIn("doubt", ok)
        verify.mark([got := self.mk(title="2027년 전세임대 수시모집", start="2027-01-10", posted="2027-01-10", end="2027-12-31", announce=None)])
        self.assertNotIn("doubt", got)

    def test_dongtan_relaxed_recruiting_is_caught(self):
        """2026년 10월에 실제로 나왔던 동탄 공고 제목. 다시 나오면 동탄·공가로 잡혀야 합니다."""
        n = done(S.notice("LH 청약플러스", "LH", "LH-9", "화성시 동탄지역 행복주택 입주자 모집 공고[입주자격완화/선계약후검증](‘26.10.27.)", "https://apply.lh.or.kr/?panId=9", areaRaw="경기도", posted="2027-01-02"))
        n = n[0] if isinstance(n, list) else n
        self.assertEqual((n["tier"], n["vacancy"]["kind"], n["type"]), ("dongtan", "extra", "happy"))


class Alarm(unittest.TestCase):
    def n(self, i, tier, kind=None, **k):
        return {"id": i, "title": "화성시 동탄지역 행복주택 모집", "tier": tier, "vacancy": {"kind": kind}, "start": "2027-01-10", "end": "2027-01-12", "cancelled": False, "superseded": None, **k}

    def setUp(self):
        d = {"e": "https://fcm.googleapis.com/fcm/send/abc", "p": "P", "a": "A", "k": "K"}
        self.code = lambda **k: "HOME1." + base64.urlsafe_b64encode(json.dumps({**d, **k}).encode()).decode().rstrip("=")
        self.old = [self.n("OLD", "dongtan")]

    def ring(self, notices, prev, at="2027-01-02T10:00:00+09:00", code=201, env=None):
        got = []
        fake = code if callable(code) else lambda *a: code
        with mock.patch.dict(os.environ, {"PUSH_CODE": self.code() if env is None else env}), mock.patch.object(alarm, "send", lambda *a: got.append(a[1:]) or fake(*a)), mock.patch.object(alarm, "now", lambda: datetime.fromisoformat(at)):
            return alarm.run(notices, prev), got

    def test_only_dongtan_and_near_vacancy_once(self):
        st, got = self.ring(self.old, {})
        self.assertEqual([x[0] for x in got], ["알림이 연결됐어요"])
        self.assertEqual(len(st["on"]), 1)
        ns = self.old + [self.n("A", "dongtan"), self.n("B", "near", "left"), self.n("C", "near", "wait"), self.n("D", "gyeonggi", "left"), self.n("E", "dongtan", end="2026-12-30"), self.n("F", "dongtan", doubt="x"),
                         self.n("G", "near", "left", officialStatus="접수마감"), self.n("H", "dongtan", listed=False), self.n("I", "near", "left", start=None, end=None, posted="2026-11-01")]
        st, got = self.ring(ns, st)
        self.assertEqual([(x[0], x[2]) for x in got], [("동탄 새 공고", "#/n/A"), ("병점·화성·오산 공가·남은 집", "#/n/B")])
        self.assertEqual(self.ring(ns, st)[1], [])
        self.assertEqual([x[0] for x in self.ring(ns, st, at="2027-01-10T09:00:00+09:00")[1]], ["오늘 접수를 시작해요"] * 3)
        self.assertEqual([x[0] for x in self.ring(ns, st, at="2027-01-11T09:00:00+09:00")[1]], ["내일 접수를 마감해요"] * 3)

    def test_night_and_failure_are_sent_later(self):
        st, _ = self.ring(self.old, {})
        ns = self.old + [self.n("A", "dongtan")]
        st, got = self.ring(ns, st, at="2027-01-02T23:30:00+09:00")
        self.assertEqual(got, [])
        st, got = self.ring(ns, st, code=503)
        self.assertEqual(len(st["on"]), 1)
        st, got = self.ring(ns, st)
        self.assertEqual([x[0] for x in got], ["동탄 새 공고"])

    def test_dead_phone_stops_and_bad_codes_are_ignored(self):
        st, _ = self.ring(self.old, {})
        ns = self.old + [self.n("A", "dongtan")]
        st, _ = self.ring(ns, st, code=410)
        self.assertEqual((len(st["on"]), len(st["off"])), (0, 1))
        self.assertEqual(self.ring(ns, st)[1], [])
        for bad in ("", "아무 글", "HOME1.zzz", self.code(e="https://evil.example/x"), self.code(e="http://fcm.googleapis.com/x"), self.code(e="https://fcm.googleapis.com.evil.kr/x"), self.code(k="")):
            self.assertEqual(self.ring(ns, {}, env=bad), ({"on": [], "off": [], "sent": []}, []))

    def test_public_state_hides_address(self):
        st, _ = self.ring(self.old, {})
        self.assertNotRegex(json.dumps(st), "fcm|http|HOME1")

    def test_real_encryption_round_trip(self):
        import http_ece
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
        ua, vapid, auth = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
        phone = {"e": "https://fcm.googleapis.com/fcm/send/abc", "p": b64(ua.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)), "a": b64(auth), "k": b64(vapid.private_numbers().private_value.to_bytes(32, "big"))}
        sent = {}
        def post(url, data=None, headers=None, **k):
            sent.update(url=url, data=data, headers={a.lower(): b for a, b in headers.items()})
            return mock.Mock(status_code=201, text="")
        with mock.patch("requests.post", post):
            self.assertEqual(alarm.send(phone, "제목", "내용", "#/n/A", "t"), 201)
        self.assertEqual(json.loads(http_ece.decrypt(sent["data"], private_key=ua, auth_secret=auth, version="aes128gcm")), {"t": "제목", "b": "내용", "u": "#/n/A", "g": "t"})
        self.assertNotIn("제목".encode(), sent["data"])
        self.assertTrue(sent["headers"]["authorization"].startswith("vapid t="))

    def test_save_only_real_changes(self):
        from collector.worth_saving import changed
        a = {"notices": [{"id": "A", "end": "2027-01-12", "checked": "1", "units": [{"applied": 1}]}]}
        b = {"notices": [{"id": "A", "end": "2027-01-12", "checked": "2", "units": [{"applied": 5}]}]}
        c = {"notices": [{"id": "A", "end": "2027-01-13", "checked": "2", "units": [{"applied": 5}]}]}
        t = "2027-01-02T02:00+09:00"
        self.assertFalse(changed(a, b, t, "2027-01-02T02:15+09:00"))
        self.assertTrue(changed(a, b, t, "2027-01-02T03:00+09:00"))
        self.assertTrue(changed(a, c, t, "2027-01-02T02:15+09:00"))


class LhBoard(unittest.TestCase):
    TR = lambda self, i, kind, title, dept, day: f'<tr><td>{i}</td><td>LH</td><td>{kind}</td><td><a href="javascript:" data-id1="{i}" data-id2="02" class="slpaInfoBtn"><span>{title}</span></a></td><td>{dept}</td><td></td><td>{day}</td><td>3,272</td></tr>'
    OSAN = "경기남부권(오산) 공가 일반매각 선착순계약 잔여세대 및 분양유치금 안내(12.18.)"
    BODY = ("<ul><li>유형 : 분양주택</li><li>조회수 3,272</li></ul> 내용 ■ 잔여세대 안내 2025.4.29. 게시된 [경기남부권(수원·안양·오산) 공가세대 일반매각 공고] * 잔여세대(군포 당동 잔여세대 소진) - 오산세교 서희스타힐스 : 2호 ※ 개별 문의 ■ 문의 : LH 경기남부지역본부 분양전환상담센터(☎031-738-4534, 4535) "
            '다운로드 <a href="/lhapply/lhFile.do?fileid=70028301">(첨부1)대상세대.pdf</a> 목록 관련사이트 대표번호 1600-1004')

    def board(self, *rows, body=None):
        common.MEMO.clear()
        with mock.patch.object(S, "get", lambda url, **k: "<table>" + "".join(rows) + "</table>" if "list.do" in url else body or self.BODY):
            got = S.lh_board()[0]
        common.MEMO.clear()
        return got

    def test_first_come_vacancy_is_found(self):
        got = self.board(
            self.TR(192, "행복주택", "양산사송 A-8BL 행복주택 추가모집 접수결과 게시", "경남지역본부", "2026.12.31"),
            self.TR(189, "분양ㆍ임대상가(입찰)", "수원당수 A5블록 단지내상가 선착순 수의계약 공고", "경기남부지역본부", "2026.12.31"),
            self.TR(150, "행복주택", "[당첨발표확인 및 계약안내]수원시지역 행복주택 입주자격완화 모집공고", "경기남부지역본부", "2026.12.22"),
            self.TR(145, "분양주택", self.OSAN, "경기남부지역본부", "2026.12.18"))
        self.assertEqual([n["id"] for n in got], ["LHB-145"])
        n = build.finish({**got[0], "sources": [{"name": "LH 공지사항", "url": got[0]["url"]}]})
        self.assertEqual((n["tier"], n["vacancy"]["kind"], n["type"], n["unitCount"], n["end"], n["contact"]), ("near", "left", "public_sale", 2, None, "LH 경기남부지역본부 031-738-4534"))
        self.assertEqual(n["units"][0]["complex"], "오산세교 서희스타힐스")
        self.assertTrue(alarm.first_come(n) and alarm.worth(n, "2027-01-02"))
        self.assertFalse(alarm.worth(n, "2027-01-20"))

    def test_official_api_is_used_first_and_falls_back(self):
        row = {"BBS_SN": 145, "CCR_CNNT_SYS_DS_CD": "02", "AIS_TP_CD_NM": "분양주택", "BBS_TL": self.OSAN, "DEP_NM": "경기남부지역본부", "BBS_WOU_DTTM": "2026.12.18"}
        with mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "k"}):
            with mock.patch.object(S, "get_json", lambda u, p, **k: [{"dsSch": []}, {"dsList": [row]}]):
                self.assertEqual([(n["id"], n["unitCount"] if "unitCount" in n else n["units"][0]["supply"]) for n in self.board()], [("LHB-145", 2)])
            def denied(u, p, **k):
                raise OSError("403")
            with mock.patch.object(S, "get_json", denied):
                self.assertEqual([n["id"] for n in self.board(self.TR(145, "분양주택", self.OSAN, "경기남부지역본부", "2026.12.18"))], ["LHB-145"])

    def test_ended_or_replaced_posts_are_closed(self):
        new = self.OSAN.replace("12.18", "1.15")
        got = self.board(self.TR(200, "분양주택", new, "경기남부지역본부", "2027.01.15"), self.TR(145, "분양주택", self.OSAN, "경기남부지역본부", "2026.12.18"))
        self.assertEqual([(n["id"], n["officialStatus"]) for n in got], [("LHB-200", ""), ("LHB-145", "접수마감")])
        got = self.board(self.TR(201, "분양주택", "경기남부권(오산) 공가 일반매각 공고 종료 안내", "경기남부지역본부", "2027.01.15"), self.TR(145, "분양주택", self.OSAN, "경기남부지역본부", "2026.12.18"))
        self.assertEqual([(n["id"], n["officialStatus"]) for n in got], [("LHB-145", "접수마감")])
        other = self.OSAN.replace("오산", "성남")
        got = self.board(self.TR(202, "분양주택", other, "경기남부지역본부", "2027.01.15"), self.TR(145, "분양주택", self.OSAN, "경기남부지역본부", "2026.12.18"))
        self.assertEqual([n["officialStatus"] for n in got], ["", ""])

    def test_winner_guides_and_closed_posts_are_not_vacancies(self):
        """2026년 12월에 실제로 올라온 글. 이미 뽑힌 사람의 계약 안내와 '마감' 안내를 공가로 올리면 안 됩니다."""
        contract = "조회수 1,644 내용 고양지축 B-1블록 공공분양주택 잔여세대 계약체결 관련사항을 안내드리오니 □ 계약체결기간 : (전자계약) ‘26.12.22.(화) □ 관련문의 : 031-573-2228 다운로드 03_당첨자세대사전방문.pdf"
        self.assertEqual(self.board(self.TR(1, "분양주택", "[안내] 고양지축 B-1블록 공공분양주택 잔여세대 계약체결 안내", "경기북부지역본부", "2026.12.09"), body=contract), [])
        self.assertEqual(self.board(self.TR(2, "분양주택", "[선착순 동호지정 마감게시]양주회천 A24블록 공공분양주택 선착순 동호지정 마감", "경기북부지역본부", "2026.12.03")), [])
        self.assertEqual(self.board(self.TR(3, "분양주택", "양주회천 A24블록 선착순 동호지정 안내", "경기북부지역본부", "2026.12.03"), body="조회수 1 내용 선착순 동호지정 계약을 2026.12.04. 16:00 마감함을 알려드리며 다운로드"), [])

    def test_period_only_when_labeled(self):
        got = self.board(self.TR(7, "행복주택", "화성동탄2 행복주택 추가모집 안내", "경기남부지역본부", "2026.12.30"), body="조회수 : 1 내용 : 서류접수기간 : 2027.02.01.(월) ~ 2027.02.03.(수) 청약 접수기간 : 2027.01.11.(월) 10:00 ~ 01.13.(수) 17:00 문의 관련사이트")
        self.assertEqual((got[0]["start"], got[0]["end"]), ("2027-01-11", "2027-01-13"))

    def test_housing_filter_keeps_vacant_home_sale(self):
        for t in ("경기남부권(오산) 공가세대 일반매각 공고", "경기주택도시공사 화성동탄 행복주택 잔여세대 모집", "한국토지주택공사 화성시 국민임대 예비입주자 모집"):
            self.assertTrue(rules.is_housing(t), t)
        for t in ("화성동탄2 상업용지 매각 공고", "동탄 단지내상가 선착순 공급", "화성시 보도블록 공사 입찰"):
            self.assertFalse(rules.is_housing(t), t)


class Refill(unittest.TestCase):
    def test_thin_screen_does_not_erase_homes(self):
        mk = lambda units, **k: build.finish({**S.notice("LH 청약플러스", "LH", "LH-1", "[경기남부] 신혼 매입임대 예비입주자 모집", "https://apply.lh.or.kr/?panId=1", areaRaw="경기도", posted="2026-12-30", end="2027-01-13", units=units, **k), "sources": [{"name": "LH 청약플러스", "url": "https://apply.lh.or.kr"}]})
        at = "2027-01-02T00:00+09:00"
        full = build.combine([], [mk([{"address": "경기도 화성시 병점", "supply": 16, "recruit": 50}])], {"LH 청약플러스"}, at)
        thin = lambda: mk([{"address": "경기도 화성시 화성병점", "complex": "화성병점"}], thin=True)
        got = build.combine(full, [thin()], {"LH 청약플러스"}, at)[0]
        self.assertEqual((got["units"][0]["supply"], got["unitCount"], "thin" in got), (16, 16, False))
        new = build.combine(full, [mk([{"address": "경기도 화성시 병점", "supply": 9}])], {"LH 청약플러스"}, at)[0]   # API가 값을 바꾸면 새 값을 씁니다.
        self.assertEqual(new["unitCount"], 9)

    def test_checks_survive_outage_but_not_date_change(self):
        mk = lambda end, checks: {**build.finish({**S.notice("LH 청약플러스", "LH", "LH-1", "[경기남부] 신혼 매입임대 예비입주자 모집", "https://apply.lh.or.kr/?panId=1", areaRaw="경기도", posted="2026-12-30", start="2027-01-11", end=end), "sources": [{"name": "LH 청약플러스", "url": "https://apply.lh.or.kr"}]}), "checks": checks}
        at = "2027-01-02T00:00+09:00"
        old = build.combine([], [mk("2027-01-13", ["마이홈포털"])], {"LH 청약플러스"}, at)
        self.assertEqual(build.combine(old, [mk("2027-01-13T16:10", [])], {"LH 청약플러스"}, at)[0]["checks"], ["마이홈포털"])
        old = build.combine([], [mk("2027-01-13", ["마이홈포털"])], {"LH 청약플러스"}, at)
        self.assertEqual(build.combine(old, [mk("2027-01-20", [])], {"LH 청약플러스"}, at)[0]["checks"], [])


class Chaos(unittest.TestCase):
    """실제 공고로 기관 서버의 온갖 고장을 흉내 냅니다. 접수 중인 공고는 사라지거나 내용이 비면 안 됩니다."""

    def setUp(self):
        import copy
        self.AT = common.iso_now()
        d = json.load(open(os.path.join(os.path.dirname(__file__), "../public/data/notices.json"), encoding="utf-8"))["notices"]
        self.copy, self.old = copy.deepcopy, [n for n in d if n.get("listed", True)]
        self.live = {n["id"]: n for n in self.old if not n["superseded"] and not n["cancelled"] and (n["end"] or "9") >= self.AT[:10]}
        self.names = {"LH 청약플러스", "GH 주택청약센터", "마이홈포털", "청약홈"}

    def check(self, fresh, label):
        old = self.copy(self.old)
        for n in old:
            n.pop("miss", None), n.pop("missAt", None)
        new = build.combine(self.copy(old), fresh, self.names, self.AT)
        build.guard(old, new, self.AT)
        got = {n["id"]: n for n in new}
        for i, n in self.live.items():
            i = i if i in got else next((x["id"] for x in new if build.links(x) & build.links(n)), i)   # 장애 때 둘로 잡혔던 같은 공고는 하나만 남습니다.
            self.assertTrue(i in got, f"{label}: {n['title']}")
            self.assertTrue(got[i]["listed"], f"{label}: {n['title']}")
            for k in ("start", "end", "announce", "deposit", "rent", "price", "unitCount", "units"):
                if n.get(k):
                    self.assertTrue(got[i].get(k), f"{label}: {n['title']}의 {k}")

    def test_empty_lists(self):
        self.check([], "모든 기관이 빈 목록")
        for name in self.names:
            self.check([n for n in self.copy(self.old) if all(s["name"] != name for s in n["sources"])], f"{name} 빈 목록")

    def test_half_lists(self):
        self.check(self.copy(self.old)[::2], "절반만 옴")

    def test_blank_fields(self):
        for warn in ([], ["세부 정보 일부를 읽지 못함"]):
            f = self.copy(self.old)
            for n in f:
                n.update({k: None for k in ("start", "end", "announce", "docStart", "deposit", "rent", "price", "unitCount", "moveIn")}, units=[], warn=list(warn))
            self.check(f, "내용이 빈칸으로 옴")

    def test_guard_catches_lost_notice(self):
        back = build.guard(self.copy(self.old), [], self.AT)
        self.assertTrue({i for i, n in self.live.items() if n["end"]} <= set(back))

    def test_prices_survive_failure(self):
        old = [{"k": "offi", "n": "가"}, {"k": "apt", "n": "나"}]
        def partial(k, errors, kinds):
            errors["apt"] = errors["villa"] = "연결 끊김"
            return [("offi", "41597", {"umdNm": "반송동", "excluUseAr": "30", "deposit": "500", "monthlyRent": "50", "dealYear": "2026", "dealMonth": "12", "dealDay": "1"}, "새오피스텔")]
        with mock.patch.object(trades, "fetch", partial), mock.patch.dict(common.MEMO, {}, clear=True):
            r, note = trades.update("K", old)
            self.assertEqual(sorted(o["n"] for o in r["rows"]), ["나", "새오피스텔"])
            self.assertEqual([x for x in trades.KINDS if "시세2:" + x in common.MEMO], ["offi"])


class Guard(unittest.TestCase):
    def test_only_official_sources(self):
        mk = lambda u: done(S.notice("x", "LH", "1", "동탄 행복주택 입주자 모집공고", u, areaRaw="경기도"))
        for u in ("", "https://cafe.naver.com/1", "https://lh.or.kr.fake.com/1", "https://notlh.or.kr/1"):
            self.assertEqual(mk(u), [], u)
        self.assertEqual(len(mk("https://apply.lh.or.kr/1")), 1)

    def test_detail_reuse_and_count(self):
        hits = []
        def fake(url, **k):
            hits.append(url); return '{"v": %d}' % len(hits)
        with mock.patch.object(common, "get", fake), mock.patch.dict(common.MEMO, {}, clear=True), mock.patch.dict(common.CALLS, {}, clear=True):
            ask = lambda sig: common.get_json("https://apis.data.go.kr/B1/a/b", {"serviceKey": "SECRET", "id": 1}, sig=sig)["v"]
            self.assertEqual([ask("마감1"), ask("마감1"), ask("마감2")], [1, 1, 2])   # 안 바뀌면 재사용, 바뀌면 즉시 다시
            self.assertEqual(common.CALLS, {"B1/a": 2})
            self.assertNotIn("SECRET", json.dumps(common.MEMO))


class Flow(unittest.TestCase):
    def base(self, **kw):
        n = done(lh("0000061241", "병점복합타운 주복1블록 오피스텔 분양광고"))[0]
        return {**n, **kw}

    def test_same_notice_merges(self):
        a = lh("0000061241", "병점복합타운 주복1블록 오피스텔 분양광고")
        b = S.notice("마이홈포털", "LH", "MH-1", "다른 표기", a["url"], units=[{"address": "경기도 화성시"}])
        self.assertEqual([s["name"] for s in done(a, b)[0]["sources"]], ["LH 청약플러스", "마이홈포털"])

    def test_change_and_first_seen(self):
        old = build.combine([], [self.base()], {"LH 청약플러스"}, "2027-01-01T10:00+09:00")
        new = build.combine(old, [self.base(end="2027-01-20")], {"LH 청약플러스"}, "2027-01-02T10:00+09:00")
        self.assertEqual(new[0]["firstSeen"], "2027-01-01T10:00+09:00")
        self.assertEqual(new[0]["changes"][0]["label"], "접수 마감")

    def test_blank_start_keeps_confirmed_value(self):
        old = build.combine([], [self.base()], set(), "2027-01-01T10:00+09:00")
        n = build.combine(old, [self.base(start=None, end="2027-01-15")], set(), "2027-01-01T11:00+09:00")[0]
        self.assertEqual((n["start"], n["end"], n["changes"]), ("2027-01-14T10:00", "2027-01-15T17:00", []))
        n = build.combine(old, [self.base(start=None, end="2027-01-22")], set(), "2027-01-01T11:00+09:00")[0]
        self.assertIsNone(n["start"], "마감일이 바뀌면 옛 시작일을 쓰지 않는다")

    def test_renumbered_notice_is_not_duplicated(self):
        old = build.combine([], [self.base(id="MH-9", seed=True)], set(), "2027-01-01T10:00+09:00")
        self.assertEqual(len(build.combine(old, [self.base()], set(), "2027-01-01T11:00+09:00")), 1)

    def test_portal_does_not_erase_details(self):
        old = build.combine([], [self.base()], set(), "2027-01-01T10:00+09:00")
        thin = self.base(start=None, end=None, units=[], unitCount=None, price=None, sources=[{"name": "경기주거복지포털", "url": "p"}])
        n = build.combine(old, [thin], set(), "2027-01-01T11:00+09:00")[0]
        self.assertEqual((n["start"], n["unitCount"], len(n["sources"])), ("2027-01-14T10:00", 54, 2))

    def test_failed_source_keeps_notices(self):
        at = common.iso_now()
        old = build.combine([], [self.base(end="2099-01-01")], {"LH 청약플러스"}, at)
        self.assertTrue(build.combine(old, [], set(), at)[0]["listed"])
        x, seen = old, []
        for t in ("00:06", "00:20", "00:35", "00:50", "01:10"):   # 자정에 한 번 빈 목록이 와도 지우지 않고, 한 시간 넘게 없을 때만 내립니다
            x = build.combine(x, [], {"LH 청약플러스"}, f"2027-01-02T{t}+09:00")
            seen.append(x[0]["listed"])
        self.assertEqual(seen, [True, True, True, True, False])

    def test_midnight_empty_list_is_failure(self):
        empty = lambda url, p, **k: {"data": [], "matchCount": 0}
        with mock.patch.object(S, "get_json", empty), mock.patch.object(S, "key", lambda: "k"):
            out, note, part = S.applyhome()
        self.assertTrue(part); self.assertIn("실패", note)

    def test_short_list_drop_is_not_gone(self):
        at = common.iso_now()
        n = self.base(end="2099-01-01", sources=[{"name": "경기주거복지포털", "url": ""}])
        self.assertTrue(build.combine(build.combine([], [n], set(), at), [], {"경기주거복지포털"}, at)[0]["listed"])

    def test_correction_replaces_old(self):
        a = S.notice("LH 청약플러스", "LH", "LH-1", "시흥거모 A-10블록 공공분양주택 입주자모집공고", "https://apply.lh.or.kr/x", areaRaw="경기도", posted="2026-12-11", officialStatus="정정공고중")
        b = S.notice("LH 청약플러스", "LH", "LH-2", "[정정공고] 시흥거모 A-10블록 공공분양주택 입주자모집공고", "https://apply.lh.or.kr/x", areaRaw="경기도", posted="2026-12-14", officialStatus="접수중")
        o = {n["id"]: n for n in done(a, b)}
        self.assertEqual((o["LH-1"]["superseded"], o["LH-2"]["superseded"]), ("LH-2", None))

    def test_cancel_words(self):
        self.assertTrue(rules.is_cancelled("[취소공고] 행복주택 모집"))
        self.assertFalse(rules.is_cancelled("서희스타힐스(조합원 취소분)"))

    def test_report_states_and_key_hidden(self):
        os.environ["DATA_GO_KR_KEY"] = "SECRET123"
        try:
            def boom():
                raise RuntimeError("bad https://x/?k=SECRET123 SECRET123")
            def nokey():
                raise S.NoKey("없음")
            _, r = run.collect([("a", "A", "", lambda: []), ("b", "B", "", boom), ("c", "C", "", nokey)])
        finally:
            del os.environ["DATA_GO_KR_KEY"]
        self.assertEqual([x["state"] for x in r], ["ok", "fail", "nokey"])
        self.assertEqual((r[0]["count"], r[1]["count"]), (0, None), "실패는 0건이 아니다")
        self.assertNotIn("SECRET", json.dumps(r))

    def test_full_run_twice(self):
        """가짜 기관 서버로 실행 전체를 두 번: 새 공고 등장, 기관 장애, 전부 실패."""
        import tempfile
        pages, LH2 = {"selectWrtancList.do?mi=1026": LIST, "selectWrtancInfo": DETAIL}, LIST.replace("2015", "2016").replace("[경기남부] 신혼", "화성동탄2 공가 행복주택").replace("예비입주자", "입주자")
        def fake(url, *a, **k):
            for key, v in pages.items():
                if key in url:
                    return v
            if "mi=1027" in url and pages:
                return "<table></table>"
            raise OSError("연결 실패")
        rd = lambda d, f: json.load(open(os.path.join(d, f), encoding="utf-8"))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(run, "OUT", d), mock.patch.object(S, "get", fake), mock.patch.dict(os.environ, {"DATA_GO_KR_KEY": "", "MEMO": "/proc/nope/api.json"}), mock.patch("builtins.print"):
            self.assertEqual(run.main(), 0)
            st = rd(d, "status.json")
            self.assertEqual((st["state"], st["sources"][0]["state"], st["sources"][1]["state"], st["sources"][3]["state"]), ("partial", "ok", "fail", "nokey"))
            self.assertTrue(rd(d, "notices.json")["notices"][0]["baseline"], "첫 수집분은 새로 확인으로 표시하지 않는다")
            pages["selectWrtancList.do?mi=1026"] = LIST + LH2
            run.main()
            ns = {n["id"]: n for n in rd(d, "notices.json")["notices"]}
            self.assertFalse(ns["LH-2016"]["baseline"])
            self.assertEqual((ns["LH-2016"]["vacancy"]["kind"], rd(d, "status.json")["history"][-1]["new"]), ("left", 1))
            pages.clear()
            self.assertEqual(run.main(), 1)
            self.assertEqual(rd(d, "status.json")["state"], "fail")
            self.assertEqual(len(rd(d, "notices.json")["notices"]), 2, "전부 실패해도 지난 공고를 지우지 않는다")


class Complexes(unittest.TestCase):
    """공공임대 단지 대기 현황: 적힌 값만 옮기고, 모르는 것은 0으로 만들지 않습니다."""
    W = {"rtsInsttNm": "LH경기남부", "rnAdres": "경기도 화성시 동탄구 동탄지성로 150-12", "hsmpSn": 30699875, "hsmpNm": "능동마을 휴먼시아 7-2단지", "suplyTyNm": "국민임대", "styleNm": "59", "drwtUnit": "59", "waitCo": 0, "trmnatCo": 10}
    I = {"hsmpSn": 30699875, "insttNm": "LH경기남부", "hsmpNm": "능동마을 휴먼시아 7-2단지", "rnAdres": "경기도 화성시 동탄구 동탄지성로 150-12", "competDe": "20080101", "hshldCo": 963, "suplyTyNm": "국민임대", "styleNm": "59", "suplyPrvuseAr": 59.88, "bassRentGtn": 48525000, "bassMtRntchrg": 338240}

    def setUp(self):
        p = mock.patch.dict(common.MEMO, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def reply(self, rows, total=None):
        return {"response": {"header": {"resultCode": "00"}, "body": {"totalCount": str(len(rows) if total is None else total), "item": rows}}}

    def test_zero_and_unknown_are_different(self):
        u = complexes.pack("wait", [self.W, {**self.W, "styleNm": "26A", "waitCo": None}])["30699875|국민임대"]["u"]
        self.assertEqual([x["w"] for x in u], [0, None])
        u = complexes.pack("info", [self.I, {**self.I, "styleNm": "51", "bassRentGtn": 0}])["30699875|국민임대"]
        self.assertEqual((u["h"], u["y"], [x["d"] for x in u["u"]]), (963, "2008", [48525000, None]))

    def test_single_homes_are_left_out(self):
        self.assertEqual(complexes.pack("info", [{**self.I, "hsmpNm": "경기도 화성시", "suplyTyNm": "매입임대", "hshldCo": 1}, {**self.I, "hsmpNm": "경기도 화성시 동탄구"}]), {})

    def test_cut_off_answer_is_a_failure(self):
        with mock.patch.object(complexes, "get_json", side_effect=[self.reply([self.W], 5), self.reply([], 5)]), self.assertRaises(RuntimeError):
            complexes.fetch("k", "wait", "597")

    def test_daily_and_keeps_old_on_failure(self):
        with mock.patch.object(complexes, "get_json", side_effect=lambda u, p: self.reply([self.W if "HWSPR03" in u else self.I])) as g:
            new, _ = complexes.update("k", {})
            self.assertEqual((len(new["parts"]), g.call_count), (10, 10))
            self.assertEqual(complexes.update("k", new), (None, "건너뜀"))
        common.MEMO.clear()
        with mock.patch.object(complexes, "get_json", side_effect=RuntimeError("비밀키 정부 API 서버가 응답하지 않음")) as g:
            got, note = complexes.update("비밀키", new)
        self.assertIsNone(got)
        self.assertEqual(g.call_count, 2, "서버가 느리면 더 붙잡지 않는다")
        self.assertNotIn("비밀키", note)


class LhPostApi(unittest.TestCase):
    def test_body_from_api_then_page(self):
        n = S.notice("LH 공지사항", "LH", "LHB-1", "오산 공가 선착순", "https://apply.lh.or.kr/x", posted="2026-12-18", contact="LH 경기남부 1600-1004")
        api = [{"dsList": [{"BBS_DTL_CTS": "- 오산세교 서희스타힐스 : 2호&lt;br&gt; 문의 031-738-4534"}]}]
        with mock.patch.dict(os.environ, DATA_GO_KR_KEY="k"), mock.patch.object(S, "get_json", return_value=api), mock.patch.object(S, "get", side_effect=AssertionError):
            S.lh_post_detail(n, S.lh_post_page({"id": "1", "sys": "02"}, "u"))
        self.assertEqual((n["units"][0]["supply"], n["contact"][-12:]), (2, "031-738-4534"))
        with mock.patch.dict(os.environ, DATA_GO_KR_KEY="k"), mock.patch.object(S, "get_json", side_effect=RuntimeError), mock.patch.object(S, "get", return_value="화면"):
            self.assertEqual(S.lh_post_page({"id": "1", "sys": "02"}, "u"), "화면")


class OutageTwin(unittest.TestCase):
    def test_same_notice_is_not_shown_twice_after_outage(self):
        """LH가 멈췄던 회차에 다른 번호로 잡힌 공고는, 회복된 뒤 하나로 정리된다."""
        lhu, ahu = "https://apply.lh.or.kr/x?panId=0000061242&mi=1027", "https://www.applyhome.co.kr/x?houseManageNo=2026000655"
        mk = lambda i, t, u, *src: dict(json.loads(json.dumps(done(S.notice("청약홈", "LH", i, t, u, posted="2026-12-30", start="2027-01-25", end="2027-01-27", areaRaw="경기", typeRaw="분양주택"))[0])), sources=[{"name": a, "url": b} for a, b in src])
        ah = mk("AH-1", "고양창릉지구 S-2블록 지분적립형 분양주택", ahu, ("청약홈", ahu), ("마이홈포털", lhu))
        twin = mk("LH-0000061242", "고양창릉 S-2블록 지분적립형 분양주택 입주자모집공고", lhu, ("LH 청약플러스", lhu), ("청약홈", ahu))
        other = mk("LH-0000061299", "고양창릉 A-9블록 공공분양주택 입주자모집공고", lhu.replace("61242", "61299"), ("LH 청약플러스", lhu.replace("61242", "61299")))
        at, ok = common.iso_now(), {"LH 청약플러스", "청약홈", "마이홈포털"}
        old = json.loads(json.dumps([ah, twin, other]))
        for n in old:
            n.update(firstSeen=at, checked=at, listed=True)
        new = build.combine(old, [json.loads(json.dumps(ah))], ok, at)
        build.guard(json.loads(json.dumps([ah, twin, other])), new, "2027-01-02T04:00+09:00")
        self.assertEqual(sorted(n["id"] for n in new), ["AH-1", "LH-0000061299"])


class SmallThings(unittest.TestCase):
    """작은 오류로 실제 공고·시세가 틀어졌던 사례들."""
    def test_renamed_dong_is_dongtan(self):
        self.assertEqual(rules.place_tier("경기도 화성시 여울동 974"), "dongtan", "2026년에 바뀐 동탄역 쪽 동 이름")
        self.assertEqual(trades.region("41597", "앞으로생길동"), "dongtan", "동탄구 코드면 모르는 동이어도 동탄")
        self.assertEqual([trades.region("41590", "여울동"), trades.region("41595", "병점동"), trades.region("41370", "오산동")], ["dongtan", "hwaseong", "osan"])

    def test_public_rent_is_marked_in_prices(self):
        homes = complexes.rents({"parts": {"info597": {"rows": complexes.pack("info", [{**Complexes.I, "pnu": "4159710100110650002"}])}}})
        self.assertEqual(homes, [{"c": "화성", "j": "1065-2", "m": 59.88, "d": 48525000, "r": 338240}])
        row = lambda name, jibun, area, dep, rent: ("apt", "41597", {"umdNm": "능동", "jibun": jibun, "excluUseAr": area, "deposit": dep, "monthlyRent": rent, "dealYear": "2026", "dealMonth": "12", "dealDay": "1"}, name)
        got = trades.group([row("능동마을", "1065-2", "59.88", "9,500", "20"), row("능동마을", "1065-2", "59.88", "10,000", "150"), row("휴먼시아7단지", "5", "59.52", "4,723", "33"), row("동탄2LH행복주택", "7", "36", "5,000", "20"),
                            row("푸르지오", "9", "59.88", "3,000", "150"), row("느치미주공", "8", "59.88", "2,000", "85"), row("신명", "3", "59.88", "5,000", "35")], homes)
        self.assertEqual(sorted((o["n"], o.get("p", 0)) for o in got), sorted([("능동마을", 1), ("능동마을", 0), ("휴먼시아7단지", 1), ("동탄2LH행복주택", 1), ("푸르지오", 0), ("느치미주공", 0), ("신명", 0)]))

    def test_corrected_notice_is_one_with_applyhome(self):
        mk = lambda src, i, t, u: S.notice(src, "LH", i, t, u, posted="2026-12-10", start="2026-12-16", end="2026-12-18", areaRaw="경기", typeRaw="공공분양")
        lhf = mk("LH 청약플러스", "LH-2", "[정정공고]의정부법조타운 S3블록 공공분양주택 입주자모집공고", "https://apply.lh.or.kr/x?panId=2")
        ah = mk("청약홈", "AH-1", "의정부법조타운지구 S3블록 공공분양주택", "https://www.applyhome.co.kr/x?houseManageNo=1")
        other = mk("청약홈", "AH-9", "의정부법조타운지구 S1블록 공공분양주택", "https://www.applyhome.co.kr/x?houseManageNo=9")
        self.assertEqual(sorted(n["id"] for n in done(lhf, ah, other)), ["AH-9", "LH-2"])
        old = mk("LH 청약플러스", "LH-1", "의정부법조타운 S3블록 공공분양주택 입주자모집공고", "https://apply.lh.or.kr/x?panId=1")
        for order in ((old, lhf, ah), (lhf, old, ah)):
            g = {n["id"]: n for n in done(*[dict(n, units=[], places=[]) for n in order])}
            self.assertEqual(sorted(g), ["LH-1", "LH-2"])
            self.assertIn("청약홈", [s["name"] for s in g["LH-2"]["sources"]])

    def test_old_board_post_is_not_called_gone(self):
        from datetime import timedelta
        d = lambda n: (common.now() - timedelta(days=n)).date().isoformat()
        mk = lambda i, days: dict(done(S.notice("LH 공지사항", "LH", i, "오산 공가 선착순 안내", "https://apply.lh.or.kr/x" + i, posted=d(days), areaRaw="경기", typeRaw="분양주택"))[0], firstSeen="2026-12-01", checked="2026-12-01", listed=True)
        got = build.combine([mk("LHB-1", 46), mk("LHB-2", 10)], [], {"LH 공지사항"}, common.iso_now())
        self.assertEqual([(n["id"], n["listed"]) for n in got], [("LHB-2", True)])

    def test_silent_server_does_not_hold_up_notices(self):
        """정부 서버가 멈추면 세 번 만에 포기하고, 시세는 첫 종류만 물어보고 넘어간다."""
        with mock.patch.dict(common.DOWN, clear=True), mock.patch.object(common, "get", side_effect=TimeoutError("timed out")) as g:
            for _ in range(8):
                with self.assertRaises(RuntimeError):
                    common.get_json("https://apis.data.go.kr/x/y", {"serviceKey": "k"})
            self.assertEqual(g.call_count, 3)
        e = {}
        with mock.patch.object(trades, "call", side_effect=TimeoutError("timed out")) as g:
            self.assertEqual(trades.fetch("k", e), [])
        self.assertEqual((g.call_count, list(e)), (1, ["apt"]))

    def test_price_time_is_kept_per_kind(self):
        got = [("villa", "41597", {"umdNm": "능동", "excluUseAr": "40", "deposit": "9,000", "monthlyRent": "0", "dealYear": "2026", "dealMonth": "12", "dealDay": "1"}, "가빌라")]
        with mock.patch.dict(common.MEMO, clear=True), mock.patch.object(trades, "fetch", side_effect=lambda k, e, need: e.update(apt="끊김", offi="끊김") or got):
            t, _ = trades.update("k", [], None, {"apt": "옛날", "offi": "옛날", "villa": "옛날"})
        self.assertEqual((t["ats"]["apt"], t["ats"]["offi"], t["ats"]["villa"]), ("옛날", "옛날", t["at"]))

    def test_unfamiliar_words_still_show(self):
        """처음 보는 말로 쓴 공고도 빠지지 않는다. 모르는 부분은 '기타'와 미확인으로 남는다."""
        def put(t):
            n = S.notice("LH 청약플러스", "LH", "1", t, "https://apply.lh.or.kr/x?panId=1", posted="2027-01-02")
            return rules.is_housing(t) and done(n)[0]
        n = put("동탄2 A99블록 새싹둥지형 보금자리 입주신청 안내")
        self.assertEqual((n["tier"], n["type"], n["vacancy"]["kind"], n["deposit"], n["end"]), ("dongtan", "other", None, None, None))
        self.assertEqual(put("동탄2 C10블록 토지임대부 분양주택 입주자모집공고")["type"], "public_sale")
        self.assertEqual([put(t)["vacancy"]["kind"] for t in ("동탄 공실 세대 희망자 접수", "동탄 유휴세대 입주자 찾기", "동탄 미입주 세대 계약 안내")], ["left"] * 3)
        self.assertFalse(put("동탄2 상업용지 공급 공고"))

    def test_near_board_post_with_new_words_is_read(self):
        row = lambda i, t: {"id": i, "sys": "02", "type": "행복주택", "title": t, "dept": "경기남부지역본부", "posted": common.now().date().isoformat()}
        rows = [row("1", "화성동탄2 A82블록 입주민 함께 찾기 임대 안내"), row("2", "화성동탄2 A82블록 계약체결 안내"), row("3", "화성동탄2 행복주택 당첨자 발표")]
        body = {"1": "신청기간 : 2027.01.10 ~ 2027.01.12 문의 031-000-0000", "2": "당첨자는 계약기간에 방문"}
        with mock.patch.dict(common.MEMO, clear=True), mock.patch.object(S, "lh_notice_api", return_value=rows), mock.patch.object(S, "lh_post_page", side_effect=lambda r, u: S.FROM_API + body[r["id"]]):
            self.assertEqual([n["id"] for n in S.lh_board()[0]], ["LHB-1"])

    def test_tags_in_title_are_removed(self):
        t = lambda x: S.notice("LH 청약플러스", "LH", "1", x, "https://apply.lh.or.kr")["title"]
        self.assertEqual(t("<b>강조</b> 동탄2 &quot;행복주택&quot;<br/>모집"), '강조 동탄2 "행복주택" 모집')
        self.assertEqual(t("<동탄2> 행복주택 모집"), "<동탄2> 행복주택 모집", "한글 꺾쇠는 제목의 일부")

    def test_lookup_keeps_the_map_service_rule(self):
        import inspect
        self.assertIn("time.sleep(15)", inspect.getsource(geo.lookup))
        asked = []
        many = [{"id": str(i), "title": "x", "units": [{"address": f"경기도 안산시 단원구 가{'나다라마바사아자차'[i]}동 1"}], "places": []} for i in range(9)]
        geo.apply(many, {}, lambda q: asked.append(q) or [37.33, 126.79])
        self.assertLessEqual(len(asked), 4)

    def test_new_leftover_is_not_hidden_by_old_notice(self):
        """같은 블록의 옛 본모집과 합쳐져 새로 나온 잔여세대가 '마감'으로 숨지 않는다."""
        u = lambda src, i: f"https://www.applyhome.co.kr/x?houseManageNo={i}" if src == "청약홈" else f"https://apply.lh.or.kr/x?panId={i}"
        mk = lambda src, i, t, p, s, e: S.notice(src, "LH", i, t, u(src, i), posted=p, start=s, end=e, areaRaw="경기")
        main = ("화성동탄2지구 A-106블록 공공분양주택", "2026-11-05", "2026-11-16", "2026-11-18")
        for left, other in (("LH 청약플러스", "청약홈"), ("청약홈", "LH 청약플러스")):
            got = done(mk(other, "1", *main), mk(left, "2", "화성동탄2 A106블록 잔여세대 추가 입주자모집", "2026-12-30", None, None))
            self.assertEqual(sorted((n["vacancy"]["kind"] or "-", n["end"]) for n in got if n["vacancy"]["kind"]), [("left", None)])
            self.assertEqual(len(got), 2)
        self.assertEqual(len(done(mk("청약홈", "1", *main), mk("LH 청약플러스", "3", "화성동탄2 A106블록 공공분양주택 입주자모집공고", "2026-12-30", "2027-01-25", "2027-01-27"))), 2, "때가 다르면 다른 모집")
        self.assertEqual(len(done(mk("청약홈", "1", *main), mk("LH 청약플러스", "3", "화성동탄2 A106블록 공공분양주택 입주자모집공고", *main[1:]))), 1, "같은 모집은 하나로")
        self.assertEqual(len(done(mk("LH 청약플러스", "7", "화성동탄2 A106블록 국민임대 예비입주자 모집", *main[1:]), mk("청약홈", "8", "화성동탄2 A106블록 행복주택 입주자 모집", *main[1:]))), 2, "유형이 다르면 다른 모집")

    def test_screen_number_changes_only_with_the_screen(self):
        import shutil, tempfile
        from collector import stamp
        with tempfile.TemporaryDirectory() as d:
            for f in ("index.html",) + stamp.FILES:
                shutil.copy(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public", f), d)
            a = stamp.stamp(d)
            self.assertEqual(a, stamp.stamp(d), "내용이 같으면 번호도 같다")
            html = open(os.path.join(d, "index.html"), encoding="utf-8").read()
            self.assertEqual(html.count("?v=" + a), 4)
            with open(os.path.join(d, "app.js"), "a") as f:
                f.write("\n")
            self.assertNotEqual(a, stamp.stamp(d))


if __name__ == "__main__":
    unittest.main()
