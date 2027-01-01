"""기관별 수집기. 각 함수는 공고 목록을 돌려주고, 실패하면 예외를 냅니다(실패를 0건으로 숨기지 않기 위해)."""
import html, os, re, urllib.parse
from datetime import date, timedelta
from . import attach
from .common import BOARD_DAYS, MEMO, each, clean, day, get, get_json, now, number, page as saved, period, tables, won
from .rules import is_housing, place_tier
from .units import rows_to_units, table_units
from .verify import ranges


class NoKey(Exception):
    """공공데이터포털 인증키가 아직 없는 상태."""


def key():
    k = (os.environ.get("DATA_GO_KR_KEY") or "").strip()
    if not k:
        raise NoKey("공공데이터포털 인증키가 등록되지 않음")
    return urllib.parse.unquote(k)


def notice(src, org, nid, title, url, **kw):
    n = dict(id=nid, org=org, title=re.sub(r"\s+", " ", re.sub(r"</?[A-Za-z][^<>]*>", " ", html.unescape(title))).strip(), url=url, src=src, typeRaw="", areaRaw="",
             posted=None, start=None, end=None, officialStatus="", units=[], places=[], moveIn=None, announce=None,
             contractStart=None, contractEnd=None, docStart=None, docEnd=None, attachments=[], body="", contact="", prevId=None, warn=[])
    n.update(kw)
    return n


# ================================================================ LH
LH = "https://apply.lh.or.kr/lhapply/apply/wt/wrtanc/"
LH_API = "https://apis.data.go.kr/B552555/"


def lh_url(c, mi=1026):
    return (f"{LH}selectWrtancInfo.do?panId={c['PAN_ID']}&ccrCnntSysDsCd={c['CCR_CNNT_SYS_DS_CD']}"
            f"&uppAisTpCd={c['UPP_AIS_TP_CD']}&aisTpCd={c['AIS_TP_CD']}&mi={mi}")


def blocks(res):
    """LH 응답(블록 배열)을 {블록이름: 행 목록}으로 폅니다."""
    out = {}
    for part in res if isinstance(res, list) else [res]:
        for k, v in (part or {}).items():
            if isinstance(v, list):
                out.setdefault(k, []).extend(v)
    return out


def lh_labeled(b, prefix):
    """dsXxx + dsXxxNm(한글 머리글) 쌍을 (머리글, 행)으로. 금액 단위가 머리글에 들어 있습니다."""
    for k, rows in b.items():
        if k.startswith(prefix) and not k.endswith("Nm") and rows:
            names = (b.get(k + "Nm") or [{}])[0]
            keys = list(dict.fromkeys(list(names) + [x for r in rows for x in r]))
            yield [names.get(x, x) for x in keys], [[r.get(x) for x in keys] for r in rows]


def lh_apply_supply(n, res):
    for labels, rows in lh_labeled(blocks(res), "dsList"):
        n["units"] += [lh_office_name(u) for u in rows_to_units(labels, rows)]


def lh_office_name(u):
    """매입임대 표의 '화성시 만세구 화성병점'은 LH 내부 지역명이고 구 이름이 실제와 다릅니다(병점은 병점구). 구를 빼고 '화성시 병점'까지만 씁니다."""
    m = re.fullmatch(r"(?:경기도\s*)?([가-힣]{2,3})시(?:\s+[가-힣]+구)?\s+\1([가-힣]{2,4})", (u.get("address") or "").strip())
    if m:
        u["address"] = f"경기도 {m[1]}시 {m[2]}"
        u.pop("complex", None)
    return u


def lh_apply_detail(n, res):
    b = blocks(res)
    sc = b.get("dsSplScdl") or []
    spans = []
    for s in sc:
        st, en = period(s.get("ACP_DTTM"))
        st, en = st or day(s.get("SBSC_ACP_ST_DT")), en or day(s.get("SBSC_ACP_CLSG_DT"))
        if st or en:
            spans.append((st, en))
        n["announce"] = n["announce"] or day(s.get("PZWR_ANC_DT"))
        n["contractStart"] = n["contractStart"] or day(s.get("CTRT_ST_DT"))
        n["contractEnd"] = n["contractEnd"] or day(s.get("CTRT_ED_DT"))
        n["docStart"] = n["docStart"] or day(s.get("PPR_ACP_ST_DT") or s.get("PZWR_PPR_SBM_ST_DT"))
        n["docEnd"] = n["docEnd"] or day(s.get("PPR_ACP_CLSG_DT") or s.get("PZWR_PPR_SBM_ED_DT"))
    if spans:
        n["start"] = min((a for a, _ in spans if a), default=None) or n["start"]
        n["end"] = max((z for _, z in spans if z), default=None) or n["end"]
    for labels, rows in lh_labeled(b, "dsSbd"):
        for r in rows:
            for l, v in zip(labels, r):
                if v and re.search(r"소재지|주소", str(l)):
                    n["places"].append(str(v))
                if v and "입주" in str(l) and not n["moveIn"]:
                    n["moveIn"] = month(v)
    for labels, rows in lh_labeled(b, "dsAhfl"):
        for r in rows:
            name = next((str(v) for v in r if v and re.search(r"\.(pdf|hwpx?|xlsx?|zip)$", str(v), re.I)), None)
            link = next((str(v) for v in r if v and str(v).startswith("http")), None)
            if name:
                n["attachments"].append({"name": name, "url": link})
    for k, rows in b.items():
        if k.startswith("dsEtc") and not k.endswith("Nm"):
            n["body"] += " " + clean(" ".join(str(v) for r in rows for v in r.values() if v))


def month(v):
    m = re.search(r"(20\d\d)\D{0,2}(\d{1,2})", str(v or ""))
    return f"{m[1]}-{int(m[2]):02d}" if m and 1 <= int(m[2]) <= 12 else None


DATES = {"start": "접수 시작", "end": "접수 마감", "docStart": "서류 제출", "announce": "당첨 발표", "contractStart": "계약"}


def compare(n, other, name):
    """다른 공식 자료와 날짜를 맞춰 봅니다. checks: 대조한 자료, conflict: 서로 다른 항목."""
    same = 0
    for k, label in DATES.items():
        a, b = n.get(k), other.get(k)
        if a and b and a[:10] != b[:10]:
            n.setdefault("conflict", []).append(f"{label}: {a[:10]} / {name} {b[:10]}")
        elif a and b:
            same += 1
        elif b:
            n[k] = b
    if same:
        n.setdefault("checks", []).append(name)


def lh_api():
    k, y = key(), now().year

    def pages(q):
        upp, st = q
        out, page = [], 1
        while page <= 20:
            b = blocks(get_json(LH_API + "lhLeaseNoticeInfo1/lhLeaseNoticeInfo1", {
                "ServiceKey": k, "PG_SZ": 100, "PAGE": page, "UPP_AIS_TP_CD": upp, "PAN_SS": st,
                "PAN_NT_ST_DT": f"{y - 1}.01.01", "CLSG_DT": f"{y + 1}.12.31"}))
            rows = b.get("dsList") or []
            out += rows
            if not rows or page * 100 >= int(rows[0].get("ALL_CNT") or 0):
                return out
            page += 1
        return out

    def one(r):
        if not re.search("경기|전국|외", r.get("CNP_CD_NM") or "") or not is_housing(r["PAN_NM"]):
            return None
        url = (r.get("DTL_URL") or lh_url(r)).replace("http://", "https://")
        n = notice("LH 청약플러스", "LH", "LH-" + r["PAN_ID"], r["PAN_NM"], url, typeRaw=r.get("AIS_TP_CD_NM") or "", areaRaw=r.get("CNP_CD_NM") or "",
                   posted=day(r.get("PAN_NT_ST_DT")), end=day(r.get("CLSG_DT")), officialStatus=r.get("PAN_SS") or "", contact="LH 콜센터 1600-1004")
        p = {"serviceKey": k, **{c: r.get(c) for c in ("PAN_ID", "SPL_INF_TP_CD", "CCR_CNNT_SYS_DS_CD", "UPP_AIS_TP_CD", "AIS_TP_CD") if r.get(c)}}
        sig = "|".join(str(r.get(c)) for c in ("PAN_NM", "PAN_SS", "CLSG_DT", "PAN_NT_ST_DT"))
        for path, fn in (("lhLeaseNoticeSplInfo1/getLeaseNoticeSplInfo1", lh_apply_supply), ("lhLeaseNoticeDtlInfo1/getLeaseNoticeDtlInfo1", lh_apply_detail)):
            try:
                fn(n, get_json(LH_API + path, p, sig=sig, hours=3))
            except Exception:
                n["warn"].append("세부 정보 일부를 읽지 못함")
        # 공식 API와 LH 공고 화면, 두 자료를 대조합니다. 비어 있는 값은 채우고, 날짜가 다르면 숨기지 않고 알립니다.
        try:
            w = notice("LH 청약플러스", "LH", n["id"], n["title"], url, typeRaw=n["typeRaw"], areaRaw=n["areaRaw"], posted=n["posted"], end=n["end"], officialStatus=n["officialStatus"], contact=n["contact"])
            lh_parse_detail(w, saved("LH화면:" + n["id"], sig, 3, lambda: get(url)))
            if n["warn"] and w["start"]:
                return w
            compare(n, w, "LH 공고 화면")
            for x in ("body", "attachments", "moveIn", "docEnd", "contractEnd"):
                n[x] = n.get(x) or w[x]
        except Exception:
            pass
        return n

    got = {r["PAN_ID"]: r for rows in each(pages, [(u, st) for u in ("06", "05", "39", "13") for st in ("공고중", "접수중", "정정공고중")]) for r in rows}
    return [n for n in each(one, got.values()) if n]


def lh_parse_list(page):
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        m = re.search(r'data-id1="(\d+)"\s+data-id2="(\d*)"\s+data-id3="(\d*)"\s+data-id4="(\d*)"', tr)
        c = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)(?=<td\b|</td>|</tr>|$)", tr, re.S | re.I)]
        if m and len(c) >= 8:
            codes = dict(zip(("PAN_ID", "CCR_CNNT_SYS_DS_CD", "UPP_AIS_TP_CD", "AIS_TP_CD"), m.groups()))
            yield codes, dict(type=c[1], title=re.sub(r"\s*(\d+일전|NEW)\s*$", "", c[2]), area=c[3], posted=day(c[5]), end=day(c[6]), status=c[7])


LBL = r"(지자체명?|주택정보|공급호수|모집인원|신청건수|인터넷청약|주택형|전용면적\S*|금회공급\s*세대수|세대수|임대보증금\S*|월임대료\S*|평균분양가격\S*)"


def lh_area_rows(tbs):
    """지자체별 공급호수·모집인원. 기관이 적은 합계와 맞을 때만 숫자를 씁니다."""
    spare = []
    for tb in tbs:
        rows = [[re.sub("^" + LBL + r"\s+(?=\S)", "", c) for c in r] for r in tb["rows"]]
        places = [r for r in rows if r and re.match(r"(경기도|서울|인천)\S*\s+\S+[시군구]$", r[0]) and len(r) > 2]
        if not places:
            continue
        nums = lambda r: [number(c) for c in r[1:] if number(c) is not None]
        total = next((nums(r) for t in tbs for r in t["rows"] if r and r[0] == "합계" and len(nums(r)) >= 2), None) or next(
            (nums([re.sub("^" + LBL + r"\s+", "", c) for c in r]) for t in tbs for r in t["rows"] if r and r[0] == "합계"), None)
        got = [nums(r) for r in places]
        sure = bool(total) and len(total) >= 2 and all(len(g) >= 2 for g in got) and [sum(g[i] for g in got) for i in (0, 1)] == total[:2]
        out = []
        for r, g in zip(places, got):
            u = {"address": r[0], "complex": r[1]}
            # 칸 안에 '공급호수 16'처럼 이름이 함께 적혀 있으면 합계 없이도 확실합니다.
            raw = " | ".join(next(x for x in tb["rows"] if x and x[0] == r[0] and r[1] in " ".join(x)))
            a, b = (re.search(k + r"\s*([\d,]+)", raw) for k in ("공급호수", "모집인원"))
            if a and b:
                u.update(supply=number(a[1]), recruit=number(b[1]))
            elif sure:
                u.update(supply=g[0], recruit=g[1])
            out.append(u)
        if any("supply" in u for u in out):
            return out
        spare = spare or out  # 같은 내용의 표가 여러 번 나옵니다. 숫자가 있는 표를 찾을 때까지 봅니다.
    return spare


def lh_parse_detail(n, page):
    """LH 공고 상세 화면. robots가 막은 첨부파일은 내려받지 않고 이름만 보여 줍니다."""
    t = clean(page)
    # '서류접수기간'을 접수기간으로 읽으면 신청을 놓치게 됩니다. 단독 항목만 인정합니다.
    m = re.search(r"(?<![가-힣])접수기간\s*:\s*(20\d\d\.\d\d\.\d\d(?:\s*\d\d:\d\d)?\s*~\s*20\d\d\.\d\d\.\d\d(?:\s*\d\d:\d\d)?)", t)
    if m:
        n["start"], n["end"] = period(m[1])
    for k, pat in (("announce", r"당첨자\s*발표일?\s*:\s*([\d.]+)"),):
        m = re.search(pat, t)
        n[k] = day(m[1]) if m else n[k]
    for a, b, pat in (("contractStart", "contractEnd", r"계약(?:체결)?기간\s*:\s*([\d.]+\s*~\s*[\d.]+)"), ("docStart", "docEnd", r"서류접수기간\s*:\s*([\d.]+\s*~\s*[\d.]+)")):
        m = re.search(pat, t)
        if m:
            n[a], n[b] = period(m[1])
    m = re.search(r"모집지역\s*:\s*(.{2,120}?)\s*모집세대", t)
    if m:
        n["places"] += [("경기 " if "경기" in m[1] else "") + x.strip().replace("경기 ", "") for x in m[1].split(",")]
    n["places"] += [x.strip() for x in re.findall(r"소재지\s*:?\s*((?:경기|서울|인천)\S*\s+.{4,60}?)(?=\s*(?:전용면적|총\s*세대|난방|입주|지도|$))", t)]
    m = re.search(r"입주예정월?\s*:?\s*(20\d\d\s*[년.]\s*\d{1,2})", t)
    n["moveIn"] = month(m[1]) if m else n["moveIn"]
    area = lh_area_rows(tables(page))
    n["units"] += area
    for tb in tables(page):
        cap = tb["caption"]
        if any("지자체명" in c for c in [cap] + sum(tb["rows"][:2], [])) and area:
            continue
        if "지자체명" in cap and "공급호수" in cap:
            for r in tb["rows"]:
                v = {}
                for i, c in enumerate(r):
                    mm = re.match(LBL + r"\s*(.*)", c)
                    v[mm[1] if mm else ("지자체명" if i == 0 else str(i))] = mm[2] if mm else c
                if v.get("지자체명", "") != "합계" and v.get("공급호수"):
                    n["units"] += rows_to_units(list(v), [list(v.values())])
        elif "주택형" in cap or any("주택형" in c for r in tb["rows"][:1] for c in r):
            rows = [[re.sub("^" + LBL + r"\s+(?=\S)", "", c) for c in r] for r in tb["rows"][1:]]
            n["units"] += table_units([tb["rows"][0]] + rows, cap) if tb["rows"] else []
    for name in re.findall(r"fileDownLoad\('\d+'\)[^>]*>(.*?)</a>", page, re.S):
        n["attachments"].append({"name": clean(name), "url": None})
    i = t.find("신청자격")
    n["body"] = t[i:i + 9000] if i > 0 else ""


def lh_web():
    out, seen = [], 0
    for mi in (1026, 1027):
        ref = f"{LH}selectWrtancList.do?mi={mi}"
        for codes, r in lh_parse_list(get(ref)):
            seen += 1
            if not re.search("경기|전국|외", r["area"]) or not is_housing(r["title"]):
                continue
            n = notice("LH 청약플러스", "LH", "LH-" + codes["PAN_ID"], r["title"], lh_url(codes, mi), typeRaw=r["type"], areaRaw=r["area"],
                       posted=r["posted"], end=r["end"], officialStatus=r["status"], contact="LH 콜센터 1600-1004")
            try:
                lh_parse_detail(n, get(n["url"], referer=ref))
            except Exception:
                n["warn"].append("상세 화면을 읽지 못함")
            out.append(n)
    if not seen:
        raise RuntimeError("목록 화면 구조가 달라져 공고를 읽지 못함")
    return out


def lh():
    """공식 API 우선, 키가 없거나 오류면 공개 목록 화면."""
    try:
        return lh_api(), "공식 API"
    except Exception as e:
        return [{**n, "thin": True} for n in lh_web()], "공개 목록 화면" + ("" if isinstance(e, NoKey) else " (API 오류로 대체)")


# ================================================================ LH 공지사항 (공가 선착순·잔여세대 안내가 모집 공고 목록이 아니라 여기에만 올라오기도 합니다)
LHN = "https://apply.lh.or.kr/lhapply/apply/noti/an/"
LEFT_POST = r"공가|공실|빈\s*집|빈\s*세대|미입주|유휴\s*(세대|주택)|(해약|해지)\s*(세대|주택|분)|취소분|미분양|재공급|무순위|임의공급|수의계약|잔여\s*(세대|물량|주택|호)|선착순|일반매각|동\s*[·ㆍ,]?\s*호\s*지정|미계약|미임대|추가\s*(입주자\s*|예비자\s*)?모집|자격\s*완화"
NOT_POST = r"결과|발표|당첨|현황|상가|점포|업무시설|용지|토지|어린이집|개찰|입찰|서류|대지권|마감\s*여부|예비\s*(입주)?자\s*동호|입점|홍보물|관리동|주차장|희망상가|운영자|일정\s*(변경|안내)"
ENDED = r"중단|종료|소진|완료|취소|마감"
OPEN_POST = r"선착순|수의계약|일반매각|동\s*[·ㆍ,]?\s*호\s*지정|추가\s*(입주자\s*|예비자\s*)?모집|자격\s*완화"   # 지금 신청을 받는다는 말


def series(title):
    """(뼈대, 지역 묶음). 같은 안내가 날짜만 바뀌어 다시 올라오는지, 끝났다는 글인지 견주기 위한 이름입니다."""
    spots = set(re.findall(r"[가-힣]{2,}", " ".join(re.findall(r"\(([^)]*)\)", title))))
    stem = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", title)
    return re.sub(r"분양유치금|선착순|계약|잔여\s*세대|공고|안내|재?게시|및|중단|종료|소진|완료|취소|마감|게시|공급|[^0-9A-Za-z가-힣]", "", stem), spots


def same_series(a, b):
    (x, p), (y, q) = series(a), series(b)
    return bool(x) and (x == y or len(min(x, y, key=len)) >= 8 and (x in y or y in x)) and (not p or not q or bool(p & q))


def lh_posts(page):
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        c = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)(?=<td\b|</td>|</tr>|$)", tr, re.S | re.I)]
        m = re.search(r'data-id1="(\d+)"\s+data-id2="(\w+)"', tr)
        if len(c) >= 8 and m and day(c[6]):
            yield {"id": m[1], "sys": m[2], "type": c[2], "title": c[3], "dept": c[4], "posted": day(c[6])}


FROM_API = "공식 API 본문\n"


def lh_post_page(row, url):
    """글 하나의 내용. 공식 API(15058449)에 먼저 묻고, 답이 없을 때만 공개 화면을 봅니다."""
    try:
        b = blocks(get_json(LH_API + "lhNoticeDtlInfo1/getNoticeDtlInfo1", {"serviceKey": key(), "CCR_CNNT_SYS_DS_CD": row["sys"], "BBS_SN": row["id"]}))
        text = next((x["BBS_DTL_CTS"] for v in b.values() if isinstance(v, list) for x in v if isinstance(x, dict) and (x.get("BBS_DTL_CTS") or "").strip()), "")
        if text:
            return FROM_API + text
    except Exception:
        pass
    return get(url)


def lh_post_detail(n, page):
    """글 본문에서 남은 집 수, 접수 기간, 전화번호를 적힌 그대로만 옮깁니다."""
    if page.startswith(FROM_API):
        body = clean(html.unescape(page[len(FROM_API):])).strip()
    else:
        m = re.search(r"조회수\s*:?\s*[\d,]+.{0,40}?내용\s*:?\s*(.*?)(?:다운로드|관련사이트|$)", clean(page))
        if not m:
            raise RuntimeError("글 본문을 찾지 못함")
        body = m[1].strip()
    n["body"] = body
    for name, num in re.findall(r"[-·•○ㅇ*]\s*([가-힣][가-힣A-Za-z0-9\- ]{2,28}?)\s*[:：]\s*(\d{1,3})\s*(?:호|세대)(?![가-힣])", body):
        n["units"].append({"complex": name.strip(), "supply": int(num)})
    m = re.search(r"(?<!서류)(?<!서류 )(?:접수|신청|청약)\s*(?:기간|일정|일시)\s*[:：]?\s*(.{8,70})", body)
    span = sorted(ranges(m[1], n["posted"])) if m else []
    if span:
        n["start"], n["end"] = span[0]
    m = re.search(r"(?<!\d)(0\d{1,2})[-)]\s*(\d{3,4})-(\d{4})(?!\d)", body)
    if m:
        n["contact"] = f"{n['contact'].split(' 1600')[0]} {m[1]}-{m[2]}-{m[3]}"
    n["attachments"] = [{"name": clean(x), "url": urllib.parse.urljoin(LHN, html.unescape(h))} for h, x in re.findall(r'<a\b[^>]*href="([^"]*lhFile\.do[^"]*)"[^>]*>(.*?)</a>', page, re.S | re.I)]


def lh_notice_api():
    """LH 공지사항 공식 API(공공데이터포털 15058222). 활용신청이 되어 있으면 화면 대신 이것을 씁니다."""
    t, rows, page = now().date(), [], 1
    while page <= 5:
        b = blocks(get_json(LH_API + "lhNoticeInfo1/getNoticeInfo1", {"ServiceKey": key(), "PG_SZ": 100, "PAGE": page, "SCH_ST_DT": (t - timedelta(days=BOARD_DAYS)).strftime("%Y-%m-%d"), "SCH_ED_DT": t.strftime("%Y-%m-%d")})).get("dsList") or []
        rows += [{"id": str(x["BBS_SN"]), "sys": str(x["CCR_CNNT_SYS_DS_CD"]), "type": x.get("AIS_TP_CD_NM") or "", "title": clean(x["BBS_TL"]), "dept": x.get("DEP_NM") or "", "posted": day(x.get("BBS_WOU_DTTM"))} for x in b if x.get("BBS_SN") and x.get("BBS_TL")]
        if len(b) < 100:
            break
        page += 1
    return sorted((x for x in rows if x["posted"]), key=lambda x: (x["posted"], x["id"]), reverse=True)


def lh_board():
    """LH 공지사항 최근 한 달. 모집 공고 목록에는 없는 공가 선착순·잔여세대 안내를 찾습니다."""
    how = "공식 API"
    try:
        rows = lh_notice_api()
    except Exception:
        rows = []
    if not rows:   # API 장애: 공개 화면은 서버에 부담을 주지 않도록 한 시간에 한 번만 봅니다.
        m = MEMO.get("LH공지목록")
        if not m or m["at"] < (now() - timedelta(minutes=55)).isoformat():
            m = MEMO["LH공지목록"] = {"sig": "화면", "at": now().isoformat(), "data": list(lh_posts(get(f"{LHN}list.do?mi=1079&listCo=300&currPage=1")))}
        m["used"] = now().isoformat()
        how, rows = "공개 목록 화면", m["data"]
    if not rows:
        raise RuntimeError("게시판 구조가 달라져 글을 읽지 못함")
    near = lambda r: place_tier(r["title"]) in ("dongtan", "near") and re.search(r"모집|공급|계약|입주|임대", r["title"])   # 가까운 지역 글은 처음 보는 표현이어도 본문까지 읽어 봅니다.
    good = lambda r: (re.search(LEFT_POST, r["title"]) or near(r)) and not re.search(NOT_POST, re.sub(r"토지\s*임대부", "", f"{r['title']} {r['type']}")) and ("경기" in r["dept"] or place_tier(r["title"]))
    out, kept = [], []
    for r in rows:   # 최신 글부터
        if not good(r):
            continue
        newer = next((k for k in kept if same_series(k["title"], r["title"])), None)
        kept.append(r)
        if re.search(ENDED, r["title"]):
            continue
        url = f"{LHN}view.do?mi=1079&bbsSn={r['id']}&ccrCnntSysDsCd={r['sys']}"
        n = notice("LH 공지사항", "LH", "LHB-" + r["id"], r["title"], url, typeRaw=r["type"], areaRaw="경기" if "경기" in r["dept"] else "", posted=r["posted"], contact=f"LH {r['dept']} 1600-1004")
        if newer:   # 더 새로운 글이 있으면 이 글은 옛 안내입니다.
            n["officialStatus"] = "접수마감"
        try:
            lh_post_detail(n, saved("LH공지:" + r["id"], r["title"], 3, lambda: lh_post_page(r, url)))
        except Exception as e:
            print("LH 공지 본문을 읽지 못함:", r["id"], type(e).__name__, flush=True)
            n["warn"].append("글 본문을 읽지 못함")
        # '잔여세대 계약체결 안내'는 이미 뽑힌 사람에게 하는 안내입니다. 지금 신청을 받는 글만 올립니다.
        if not re.search(OPEN_POST, r["title"]) and (not re.search(r"선착순|(접수|신청)\s*(기간|방법|일시)", n["body"]) or "당첨자" in n["body"]):
            continue
        if re.search(r"(마감|종료|중단)(함|됨|되었|하였|했|합니다|됩니다)", n["body"]):
            continue
        out.append(n)
    return out, f"{how} · 최근 {BOARD_DAYS}일 글 {len(rows)}건 확인"


# ================================================================ GH
GHA = "https://apply.gh.or.kr"


def gh_parse_list(page):
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        a = {k: (re.search(rf'data-{k}="([^"]*)"', tr, re.I) or [None, ""])[1] for k in ("previewYn", "pbancNo", "pbancKndCd", "bizTyNm")}
        c = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)(?=<td\b|</td>|</tr>|$)", tr, re.S | re.I)]
        if a["pbancNo"] and len(c) >= 8:
            ds = [x for x in c[4:] if re.fullmatch(r"20\d\d-\d\d-\d\d", x)]
            st = next((x for x in c[4:] if x in ("공고중", "접수중", "접수마감")), "")
            yield a, dict(type=c[1], title=c[2], area=c[3], posted=(ds + [None])[0], end=(ds + [None, None])[1], status=st)


def gh_parse_detail(n, page):
    t = clean(page[max(page.find("상세정보"), 0):])
    m = re.search(r"(?:온라인|인터넷|현장)?\s*(?:접수|신청)\s*기간\s*:?\s*(20\d\d[.\-]\d\d[.\-]\d\d[^~]{0,12}~\s*20\d\d[.\-]\d\d[.\-]\d\d(?:\s*\d\d:\d\d)?)", t)
    if m:
        n["start"], n["end"] = period(m[1])
    m = re.search(r"당첨자\s*발표일?\s*:?\s*(20\d\d[.\-]\d\d[.\-]\d\d)", t)
    n["announce"] = day(m[1]) if m else None
    name = ""
    for tb in tables(page):
        flat = [c for r in tb["rows"] for c in r]
        homes = flat.count("지구명")
        if not homes and re.search(r"전화번호|접수처|접수\s*장소", " ".join(map(str, flat))):
            continue  # 접수처 안내 표: 여기 소재지는 집이 아니라 사무실 주소입니다.
        for i, c in enumerate(flat[:-1]):
            if c == "소재지" and flat[i + 1]:
                if homes == 0 and "지구명" in flat:
                    continue
                n["places"].append(flat[i + 1])
                homes -= homes > 0
            if c == "지구명":
                name = flat[i + 1]
            if c.startswith("입주예정"):
                n["moveIn"] = n["moveIn"] or month(flat[i + 1])
        got = table_units(tb["rows"], tb["caption"])
        for u in got:
            u.setdefault("complex", name)
            if n["places"]:
                u.setdefault("address", n["places"][-1])
        n["units"] += [u for u in got if u.get("type") or u.get("address")]
    n["attachments"] = [{"name": x.strip(), "url": None} for x in dict.fromkeys(re.findall(r"([^\s>][^<>\n]{2,120}?\.(?:hwpx?|pdf|xlsx?))\s*\(", page))]


def gh():
    out, seen, since = [], 0, (now() - timedelta(days=75)).date().isoformat()
    for no in ("sr7150", "sr7155"):
        path = f"{GHA}/sb/sr/{no}/selectPbancRentHouseList.do"
        for pg in (1, 2, 3):
            rows = list(gh_parse_list(get(path, {"pageIndex": pg} if pg > 1 else None)))
            seen += len(rows)
            for a, r in rows:
                if (r["posted"] or "9") < since or not is_housing(r["title"]):
                    continue
                n = notice("GH 주택청약센터", "GH", "GH-" + a["pbancNo"], r["title"], path, typeRaw=r["type"], areaRaw=f"경기 {r['area']}", posted=r["posted"],
                           end=r["end"], officialStatus=r["status"], contact="GH 1588-0466", places=[] if r["area"] in ("경기도", "") else [f"경기 {r['area']}"])
                try:
                    listed = n["end"]
                    gh_parse_detail(n, saved(n["id"], f"{r['title']}|{r['end']}|{r['status']}", 3, lambda: get(f"{GHA}/sb/sr/{no}/selectPbancDetailView.do", {**a, "previewYn": a["previewYn"] or "N", "pageIndex": 1}, referer=path)))
                    if listed and n["end"] and listed[:10] != n["end"][:10]:
                        n["conflict"] = [f"접수 마감: 목록 {listed[:10]} / 상세 화면 {n['end'][:10]}"]
                    elif listed and n["start"]:
                        n["checks"] = ["GH 목록과 상세 화면"]
                except Exception:
                    n["warn"].append("상세 화면을 읽지 못함")
                out.append(n)
            if not rows or all((r["posted"] or "9") < since for _, r in rows):
                break
    if not seen:
        raise RuntimeError("목록 화면 구조가 달라져 공고를 읽지 못함")
    return out


# ================================================================ 마이홈 (국토교통부 API)
def myhome_items(items, kind):
    g = {}
    for it in items:
        g.setdefault(str(it.get("pblancId")), []).append(it)
    for pid, rows in g.items():
        a = rows[0]
        if not is_housing(a.get("pblancNm") or ""):
            continue
        n = notice("마이홈포털", a.get("suplyInsttNm") or "공급기관 미확인", f"MH-{pid}", a["pblancNm"], (a.get("url") or a.get("pcUrl") or "").replace("http://", "https://"),
                   typeRaw=a.get("suplyTyNm") or a.get("houseTyNm") or "", areaRaw=a.get("brtcNm") or "", posted=day(a.get("rcritPblancDe")), start=day(a.get("beginDe")),
                   end=day(a.get("endDe")), officialStatus=a.get("sttusNm") or "", announce=day(a.get("przwnerPresnatnDe")), contact=clean(a.get("refrnc") or ""), prevId=a.get("beforePblancId") or None)
        n["altUrl"] = a.get("pcUrl")
        for r in rows:
            u = {"address": r.get("fullAdres") or f"{r.get('brtcNm') or ''} {r.get('signguNm') or ''}".strip(), "complex": r.get("hsmpNm") or None,
                 "supply": number(r.get("sumSuplyCo")) or None, "deposit": won(r.get("rentGtn"), 1), "rent": won(r.get("mtRntchrg"), 1)}
            if kind == "ltRsdtRcritNtcList":
                u.pop("deposit"), u.pop("rent")
            n["units"].append({k: v for k, v in u.items() if v})
        yield n


def myhome():
    k, out = key(), []
    for op in ("rsdtRcritNtcList", "ltRsdtRcritNtcList"):
        items, page = [], 1
        while page <= 20:
            r = get_json("https://apis.data.go.kr/1613000/HWSPR02/" + op, {"serviceKey": k, "brtcCode": "41", "numOfRows": 100, "pageNo": page})["response"]
            if r["header"]["resultCode"] != "00":
                raise RuntimeError(r["header"].get("resultMsg") or "응답 오류")
            b = r["body"].get("item") or []
            b = [b] if isinstance(b, dict) else b
            items += b
            if not b or len(items) >= int(r["body"].get("totalCount") or 0):
                break
            page += 1
        out += myhome_items(items, op)
    return out


# ================================================================ 청약홈 (한국부동산원 API)
AH = "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/"
AH_OPS = {"getAPTLttotPblancDetail": ("getAPTLttotPblancMdl", ""), "getRemndrLttotPblancDetail": ("getRemndrLttotPblancMdl", "무순위·잔여세대"),
          "getUrbtyOfctlLttotPblancDetail": ("getUrbtyOfctlLttotPblancMdl", ""), "getPblPvtRentLttotPblancDetail": ("getPblPvtRentLttotPblancMdl", "공공지원 민간임대"),
          "getOPTLttotPblancDetail": ("getOPTLttotPblancMdl", "임의공급(선착순)")}


def applyhome_notice(r, label):
    f = lambda *ks: next((day(r.get(k)) for k in ks if day(r.get(k))), None)
    # 주택구분은 무순위(04)와 계약취소(06)를 나눠 그대로 보여 줍니다.
    raw = " ".join(x for x in (r.get("HOUSE_SECD_NM"), r.get("HOUSE_DTL_SECD_NM"), label) if x)
    n = notice("청약홈", r.get("BSNS_MBY_NM") or "사업주체 미확인", f"AH-{r.get('HOUSE_MANAGE_NO')}-{r.get('PBLANC_NO')}", r.get("HOUSE_NM") or "", r.get("PBLANC_URL") or "https://www.applyhome.co.kr",
               typeRaw=raw, areaRaw=r.get("SUBSCRPT_AREA_CODE_NM") or "", posted=f("RCRIT_PBLANC_DE"), start=f("SPSPLY_RCEPT_BGNDE", "RCEPT_BGNDE", "SUBSCRPT_RCEPT_BGNDE", "GNRL_RCEPT_BGNDE"),
               end=f("RCEPT_ENDDE", "SUBSCRPT_RCEPT_ENDDE", "GNRL_RCEPT_ENDDE", "GNRL_RNK2_ETC_AREA_ENDDE"), announce=f("PRZWNER_PRESNATN_DE"), contractStart=f("CNTRCT_CNCLS_BGNDE"),
               contractEnd=f("CNTRCT_CNCLS_ENDDE"), moveIn=month(r.get("MVN_PREARNGE_YM")), places=[r["HSSPLY_ADRES"]] if r.get("HSSPLY_ADRES") else [], contact=r.get("MDHS_TELNO") or "")
    return n


def applyhome_models(n, rows):
    addr = n["places"][0] if n["places"] else None
    for m in rows:
        # 공급금액은 청약홈 명세상 만원 단위입니다. 임대 공고의 금액 항목은 뜻이 달라 쓰지 않습니다.
        sale = "임대" not in n["typeRaw"]
        u = {"address": addr, "type": m.get("HOUSE_TY") or m.get("TP"), "area": number(re.sub(r"[A-Za-z].*$", "", str(m.get("EXCLUSE_AR") or m.get("HOUSE_TY") or "")) or None),
             "supply": (number(m.get("SUPLY_HSHLDCO")) or 0) + (number(m.get("SPSPLY_HSHLDCO")) or 0) or None,
             "price": won(m.get("LTTOT_TOP_AMOUNT") or m.get("SUPLY_AMOUNT"), 10000) if sale else None}
        if u["area"] and not 9 <= u["area"] <= 300:
            u["area"] = None
        n["units"].append({k: v for k, v in u.items() if v})


ALWAYS = {"getAPTLttotPblancDetail", "getRemndrLttotPblancDetail"}


def applyhome():
    k, fails = key(), []
    recent, old = (now() - timedelta(days=60)).date().isoformat(), (now() - timedelta(days=90)).date().isoformat()

    def listing(op):
        # 민간임대는 공고가 끝나도 입주 전까지 남은 집을 선착순으로 계약하는 곳이 있어, 2년 전 공고까지 봅니다.
        since, page, rows = (now() - timedelta(days=730)).date().isoformat() if "PblPvtRent" in op else recent, 1, []
        try:
            while page <= 20:
                d = get_json(AH + op, {"serviceKey": k, "page": page, "perPage": 100, "cond[RCRIT_PBLANC_DE::GTE]": since})
                rows += d.get("data") or []
                if not d.get("data") or len(rows) >= int(d.get("matchCount") or 0):
                    break
                page += 1
            if not rows and op in ALWAYS:   # 전국 60일치가 0건일 수는 없습니다. 자정 점검 등으로 빈 목록이 온 것이라 실패로 봅니다.
                fails.append(op)
            return [(op, r) for r in rows]
        except Exception:
            fails.append(op)
            return []

    def one(x):
        op, r = x
        n = applyhome_notice(r, AH_OPS[op][1])
        where = place_tier(" ".join(n["places"]))
        if not where or (n["posted"] or "9") < recent and (n["end"] or "9") < now().date().isoformat() and where not in ("dongtan", "near"):
            return None
        if (n["end"] or n["posted"] or "9") < old:
            return n  # 오래전에 마감한 공고는 기록만 남기고 금액은 다시 묻지 않습니다.
        closed = (n["end"] or "9") < now().date().isoformat()
        try:
            applyhome_models(n, get_json(AH + AH_OPS[op][0], {"serviceKey": k, "page": 1, "perPage": 100, "cond[HOUSE_MANAGE_NO::EQ]": r["HOUSE_MANAGE_NO"], "cond[PBLANC_NO::EQ]": r["PBLANC_NO"]},
                                         sig=f"{n['title']}|{n['end']}", hours=72 if closed else 6).get("data") or [])
        except Exception:
            n["warn"].append("주택형별 금액을 읽지 못함")
        return n

    out = [n for n in each(one, [x for rows in each(listing, AH_OPS) for x in rows]) if n]
    if len(fails) == len(AH_OPS):
        raise RuntimeError("청약홈 API 전체 응답 실패")
    return out, "공식 API" + (f" · {len(fails)}개 항목 실패" if fails else ""), bool(fails)

# ================================================================ 경기주거복지포털 (경기도)
GGP = "https://housing.gg.go.kr/board/20080700000001/list"


def ggportal_parse(page):
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        c = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)(?=<td\b|</td>|</tr>|$)", tr, re.S | re.I)]
        if len(c) < 6 or not day(c[4]):
            continue
        m = re.search(r"fnLink\('([^']+)'\)", html.unescape(tr))
        url = m[1] if m else GGP
        pid = re.search(r"pblancId=(\d+)", url)
        yield notice("경기주거복지포털", c[0], f"MH-{pid[1]}" if pid else "GG-" + re.sub(r"\W", "", c[4] + c[2])[:60], c[2], url, typeRaw=c[1], areaRaw="경기 " + c[3],
                     posted=day(c[4]), officialStatus=c[5], places=[] if "전체" in c[3] else ["경기 " + c[3]])


def ggportal():
    got = list(ggportal_parse(get(GGP)))
    if not got:
        raise RuntimeError("목록 화면 구조가 달라져 공고를 읽지 못함")
    return [n for n in got if is_housing(n["title"])], "최신 10건 목록"


# ================================================================ 화성시
HS = "https://www.hscity.go.kr/www/user/bbs/"


def hscity_parse(page):
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        m = re.search(r"(?:q_bbscttSn=|['\"])(20\d{15,18})", tr)
        t = re.search(r"<a\b[^>]*>(.*?)</a>", tr, re.S | re.I)
        d = re.search(r"20\d\d-\d\d-\d\d", clean(tr))
        if m and t and d:
            yield m[1], clean(t[1]), d[0]


def hscity():
    rows, out = [], []
    for pg in (1, 2, 3):
        rows += list(hscity_parse(get(f"{HS}BD_selectBbsList.do?q_bbsCode=1019&q_currPage={pg}")))
    if not rows:
        raise RuntimeError("게시판 구조가 달라져 글을 읽지 못함")
    for sn, title, d in dict((r[0], r) for r in rows).values():
        if re.search(r"(주택|임대|청약|입주자|전세|월세).*(모집|공급|지원)", title) and is_housing(title):
            out.append(notice("화성시 시정알림", "화성시", "HS-" + sn, title, f"{HS}BD_selectBbs.do?q_bbsCode=1019&q_bbscttSn={sn}", areaRaw="경기 화성시", posted=d))
    return out, "최근 3쪽에서 주택 관련 글만"


# ================================================================ HUG 든든전세 (집을 한 채씩 공개)
HUG = "https://www.khug.or.kr/jeonse/web/s07/"
HUG_LIST = HUG + "s070102.jsp?BJAMT=ALL&sbGugun=ALL&view_Count=Y&BJAREA=ALL&BJORDER=ALL&CMB_SIDO=07&cur_page="   # 07 = 경기도


def hug_parse(page):
    """(전체 채수, 공고문 주소, 집 목록). 안내 문구도 표도 없으면 화면이 바뀐 것이라 실패로 봅니다."""
    m = re.search(r"총\s*([\d,]+)\s*건", clean(page))
    if not m:
        t = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
        raise RuntimeError(f"집 목록이 아닌 화면을 받음({len(page)}자, {clean(t[1])[:30] if t else '제목 없음'})")
    pdf = re.search(r"https://www\.khug\.or\.kr/[^\"'\s]+jeonse_notice_\d+\.pdf", page)
    rows = []
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        c = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
        a = re.search(r"s070103\.jsp\?dt=(\d{8})(?:&amp;|&)no=(\d+)", tr)
        if len(c) < 11 or not a:
            continue
        rows.append({"dt": a[1], "no": a[2], "period": c[2], "addr": c[5], "kind": c[6], "area": number(c[8]), "deposit": won(c[9], 1), "applied": int(c[10].replace(",", "")) if re.fullmatch(r"[\d,]+", c[10]) else None})
    return int(m[1].replace(",", "")), pdf and pdf[0], rows


def hug_unit(r):
    """'경기도 화성시 병점동 1-2외 1필지 ○○빌 제2층 제201호' → 번지까지의 주소, 건물 이름, 동·층·호."""
    m = re.match(r"(.*?(?:동|리|가|로|길)\s+(?:산\s*)?\d+(?:-\d+)?)(?:\s*외\s*\d+\s*필지)?(?:\s+(.*))?$", r["addr"])
    addr, rest = (m[1], m[2] or "") if m else (r["addr"], "")
    h = re.search(r"(?:\S+동\s+)?(?:제?\S+층\s+)?제?\S+호$", rest)
    u = {"address": addr, "complex": (rest[:h.start()] if h else rest).strip(), "unitNo": h[0].replace("제", "") if h else r["no"], "type": r["kind"], "area": r["area"], "deposit": r["deposit"], "applied": r["applied"],
         "url": f"{HUG}s070103.jsp?dt={r['dt']}&no={r['no']}"}
    return {k: v for k, v in u.items() if v not in (None, "")}


def hug_doc(text, posted):
    """공고문에서 회차·당첨 발표일·본문. 날짜는 요일까지 맞을 때만 씁니다. 문구를 찾지 못하면 비워 둡니다."""
    t = re.sub(r"\s+", " ", text or "")
    no = re.search(r"(\d{1,2})\s*차\s*입주자\s*모집", t)
    d = {"no": no and no[1], "announce": None, "body": (text or "")[:15000]}
    for m in re.finditer(r"(\d{1,2})\.\s*(\d{1,2})\.?\s*\(([월화수목금토일])\)(?:(?!\d\.\s*\d+\.?\s*\().){0,90}?14:00", t):   # 발표 시각이 14:00인 줄
        for y in (int(posted[:4]), int(posted[:4]) + 1):
            x = day(f"{y}-{m[1]}-{m[2]}")
            if x and x > posted and "월화수목금토일"[date.fromisoformat(x).weekday()] == m[3]:
                d["announce"] = x
                return d
    return d


def hug():
    total, pdf, rows = hug_parse(get(HUG_LIST + "1"))
    if not total:
        return [], "지금 모집 중인 경기도 집 없음", False
    if not rows:
        raise RuntimeError(f"{total}채라고 나오지만 집 목록을 읽지 못함")

    def rest():
        out = []
        for p in range(2, -(-total // len(rows)) + 1):
            out += hug_parse(get(HUG_LIST + str(p)))[2]
        return out

    rows += saved("HUG 목록", f"{rows[0]['dt']}|{total}", 3, rest) if total > len(rows) else []
    homes = list({r["no"]: r for r in rows}.values())
    if len(homes) < total:   # 일부만 읽었으면 전체인 것처럼 보이지 않게 실패로 처리하고 지난 자료를 유지합니다.
        raise RuntimeError(f"{total}채 중 {len(homes)}채만 읽음")
    out = []
    for dt in sorted({r["dt"] for r in homes}):
        mine = [r for r in homes if r["dt"] == dt]
        start, end = period(mine[0]["period"])
        doc = {}
        if pdf and dt[2:] in pdf:
            try:
                doc = saved("HUG 공고문2|" + pdf, dt, 24 * 30, lambda: hug_doc(attach.read(pdf.rsplit("/", 1)[-1], get(pdf, binary=True))[1], day(dt)))
            except Exception as e:
                print("HUG 공고문:", type(e).__name__, str(e)[:80])
        out.append(notice("HUG 안심전세포털", "주택도시보증공사(HUG)", f"HUG-{dt}", "HUG 든든전세주택 " + (f"제{doc['no']}차 " if doc.get("no") else "") + "입주자 모집", HUG + "s070102.jsp", typeRaw="든든전세주택", areaRaw="경기도",
                          posted=day(dt), announce=doc.get("announce"), body=doc.get("body", ""), start=start, end=end, units=[hug_unit(r) for r in mine], contact="1566-9009",
                          attachments=[{"name": "입주자 모집공고문.pdf", "url": pdf}] if pdf else []))
    return out, f"경기도 {total}채", False


SOURCES = [
    ("lh", "LH 청약플러스", "https://apply.lh.or.kr", lh), ("gh", "GH 주택청약센터", GHA, gh), 
    ("myhome", "마이홈포털", "https://www.myhome.go.kr", myhome), ("applyhome", "청약홈", "https://www.applyhome.co.kr", applyhome),
    ("ggportal", "경기주거복지포털", GGP, ggportal), ("hscity", "화성시 시정알림", HS + "BD_selectBbsList.do?q_bbsCode=1019", hscity),
    ("lhboard", "LH 공지사항", LHN + "list.do?mi=1079", lh_board),
    ("hug", "HUG 안심전세포털", HUG + "s070102.jsp", hug),
]
