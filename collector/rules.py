"""판단 규칙: 지역, 주택 유형, 빈집·남은 집, 정정·취소, 중복. 모두 문구 근거를 함께 남깁니다."""
import re

GG = "가평|고양|과천|광명|경기도?\\s*광주|구리|군포|김포|남양주|동두천|부천|성남|수원|시흥|안산|안성|안양|양주|양평|여주|연천|오산|용인|의왕|의정부|이천|파주|평택|포천|하남|화성"
OTHER = r"서울|인천|부산|대구|대전|울산|세종|강원|충청|충북|충남|전라|전북|전남|경상|경북|경남|제주|광주광역|천안|구미|포항|청주|창원|김천|전주|원주|춘천|강릉"
# 동탄신도시 법정동(화성시와 함께 쓰인 경우에만 인정: 오산동은 오산시와 다른 곳. 여울동은 2026년에 동탄역 쪽 오산동이 바뀐 이름)
DT_DONG = "반송동|석우동|능동|청계동|영천동|오산동|신동|여울동|목동|산척동|장지동|송동|방교동|금곡동|중동"
TIERS = ["dongtan", "near", "extend", "gyeonggi"]


def place_tier(text):
    """주소·단지명 한 줄이 어느 권역인지. 경기도 밖이거나 모르면 None."""
    t = re.sub(r"\s+", " ", text or "")
    if re.search(OTHER, t) and not re.search(r"경기", t):
        return None
    if re.search(r"동탄", t) or (re.search(r"화성", t) and re.search(rf"(?<![가-힣])({DT_DONG})", t)):
        return "dongtan"
    if re.search(r"화성(특례)?시|화성\s?(병점|봉담|향남|태안|남양|비봉|송산|우정|진안|능동|조암|만세구|효행구)|병점|봉담|향남|(경기도?\s*)화성(?![가-힣]*파크)|오산시|오산세교|오산오산|북오산|경기도?[^)]{0,30}오산(?![가-힣]*(길|로))", t):
        return "near"
    if re.search(r"수원|용인|평택", t):
        return "extend"
    if re.search(rf"경기|{GG}", t):
        return "gyeonggi"
    return None


def best(tiers):
    tiers = [t for t in tiers if t]
    return min(tiers, key=TIERS.index) if tiers else None


def region(n):
    """(권역, 근거 종류, 근거 문구). 공급주소·단지명에서 확인된 것을 제목보다 우선합니다."""
    proof = [(u.get("address") or u.get("complex") or "") for u in n["units"]] + n["places"]
    cand = [(place_tier(p), p) for p in proof if p]
    b = best([t for t, _ in cand])
    title = place_tier(n["title"])
    if b and (not title or TIERS.index(b) <= TIERS.index(title) or b != "gyeonggi"):
        return b, "address", next(p for t, p in cand if t == b)
    if title:
        return title, "title", n["title"]
    if "경기" in (n.get("areaRaw") or ""):
        return "gyeonggi", "area", n["areaRaw"]
    return b, "address", next((p for t, p in cand if t == b), None) if b else None


# ---------------------------------------------------------------- 유형
TYPES = [  # 위에서부터 먼저 맞는 것을 씁니다.
    ("dundun", r"든든전세|든든주택"),
    ("officetel", r"오피스텔|도시형생활|생활숙박"),
    ("hope", r"신혼희망"),
    ("newlywed_jeonse", r"(신혼|신생아).{0,12}전세임대"),
    ("newlywed_buy", r"(신혼|신생아).{0,16}(매입임대|전세형)|신혼.{0,4}신생아"),
    ("happy", r"행복주택"),
    ("youth", r"(청년|기숙사).{0,14}(매입|전세임대|주택)|청년형"),
    ("jeonse_lease", r"전세임대"),
    ("longjeonse", r"장기전세"),
    ("integrated", r"통합공공"),
    ("kookmin", r"국민임대"),
    ("permanent", r"영구임대"),
    ("buy", r"매입임대|다가구|집주인|특화형|창업특화"),
    ("private_rent", r"민간임대"),
    ("public_rent", r"공공임대|50년|분납임대|공임"),
    ("private_sale", r"민영|민간분양"),
    ("public_sale", r"공공분양|지분적립|이익공유|토지임대부|국민주택|분양주택|신혼희망|분양"),
]


def house_type(title, raw):
    for src in (title, raw or ""):
        for key, pat in TYPES:
            if key in ("public_sale",) and src is title:
                continue
            if re.search(pat, src):
                return key
    return "public_sale" if "분양" in title else "other"


# ---------------------------------------------------------------- 빈집·남은 집
LEFT = ["공가", "공실", "빈집", "잔여세대", "잔여물량", "잔여", "미계약", "미임대", "미분양", "선착순", "수의계약", "즉시입주", "무순위", "임의공급", "계약취소", "취소분", "재공급", "동호지정", "빈세대", "빈주택", "해약세대", "해지세대", "미입주", "유휴세대", "유휴주택"]
EXTRA = ["추가모집", "추가입주자", "수시모집", "상시모집", "재모집", "자격완화", "선계약후검증"]


def vacancy(title, raw="", body=""):
    """
    kind
      left  : 남은 집(잔여·미계약·무순위·선착순 등)을 공급한다는 문구가 제목·공식 유형에 있음
      extra : 추가·수시 모집. 남은 물량일 수 있으나 빈집이라고 확인된 것은 아님
      wait  : 예비입주자 모집. 지금 빈 집이 아니라 순번을 받는 공고
    immediate: 공식 문서에 '즉시입주 가능' 문구가 그대로 있을 때만 True
    """
    # '추가(2차) 모집', '수시 모집', '동·호 지정'처럼 띄어쓰기·괄호가 섞여도 같은 말로 봅니다.
    squash = lambda s: re.sub(r"[\s·ㆍ/]", "", re.sub(r"(추가|수시|상시)\s*\([^)]{1,12}\)", r"\1", s))
    head, body = squash(f"{title} {raw}"), squash(body)
    words = [k for k in LEFT + EXTRA if k in head]
    words = [k for k in words if not any(k != o and k in o for o in words)]
    body_words = [k for k in LEFT + EXTRA if k in body and k not in words and k not in ("잔여", "공가", "공실", "재공급")]
    wait = bool(re.search(r"예비\s*(입주자|자)|입주\s*대기자", title)) and not re.search(r"입주자\s*및\s*예비", title)
    physical = [k for k in words if k in LEFT and (not wait or k not in ("잔여", "재공급", "무순위"))]
    kind = "left" if physical else "wait" if wait else "extra" if [k for k in words if k in EXTRA] else None
    return {"kind": kind, "words": words, "bodyWords": body_words,
            "immediate": bool(re.search(r"즉시입주(가능|할수)", f"{head} {body}"))}


# ---------------------------------------------------------------- 걸러내기·정정·중복
NOT_HOUSE = r"상가|점포|어린이집|토지|용지|주차장|운영기관\s*모집|운영예정자|매입\s*공고|매입약정|당첨|발표|결과|선정|설명회|채용|입찰|공사|용역|일정\s*안내|마감\s*안내|매각"


AGENCY = r"한국토지주택공사|경기주택도시공사|[가-힣]{2}도시공사"   # 기관 이름 속 '토지·공사' 때문에 공고가 빠지지 않게
_skipped = set()


def is_housing(title):
    t = re.sub(AGENCY + r"|토지\s*임대부", "", title)   # 토지임대부는 땅이 아니라 분양주택의 한 종류입니다.
    if re.search(r"공가|빈집|잔여|세대|주택", t):   # '공가세대 일반매각'은 남은 집을 파는 공고입니다.
        t = t.replace("매각", "")
    bad = re.search(NOT_HOUSE, t)
    if bad and title not in _skipped and place_tier(title) in ("dongtan", "near"):
        _skipped.add(title)
        print(f"집 공고가 아니라고 보고 뺌({bad[0]}): {title}", flush=True)   # 잘못 뺀 것이 없는지 기록으로 확인합니다.
    return not bad


def is_cancelled(title, status=""):
    return bool(re.search(r"(모집|공고)\s*(를|을)?\s*(취소|철회)|^\s*[\[(](취소|철회)(공고)?[\])]|취소\s*공고", f"{title}")) or "취소" in (status or "")


def is_correction(title, status=""):
    return bool(re.search(r"정정|변경공고|수정공고", title)) or status == "정정공고"


def base_title(title):
    """비교용 제목: 정정 표시·괄호 안 날짜·기호를 뺍니다. 차수·블록·로마자는 남깁니다."""
    t = re.sub(r"[\[(【]\s*(정정|변경|수정|재)\s*(공고)?(문)?\s*[\])】]", "", title)
    t = re.sub(r"정정\s*공고", "", t)
    t = re.sub(r"[\[(][^\])]*20?\d\d\s*[.년][^\])]*[\])]", "", t)
    t = t.replace("Ⅰ", "1").replace("Ⅱ", "2").replace("’", "").replace("'", "")
    t = re.sub(r"(입주자|예비자|모집|공고문?|분양광고|분양주택|주택|공공분양|입주)", "", t)
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t)


def block_sign(title):
    """'수원당수지구 B-3블록 공공분양'처럼 기관마다 이름이 다른 같은 단지를 잇는 표지."""
    if is_correction(title):
        return None
    m = re.search(r"(주복|주상|[A-Za-z]{1,2})[-\s]?(\d{1,3})(?:-\d)?\s*(블록|블럭|BL)", title, re.I)
    place = re.search(r"[가-힣]{2,}", title)
    if not m or not place:
        return None
    nth = re.search(r"(\d+)\s*(차|회차)", title)
    return "|".join([place[0][:4], (m[1] + m[2]).upper(), "지분" if "지분" in title else "", "오피스텔" if "오피스텔" in title else "",
                     (re.search(r"국민임대|행복주택|영구임대|통합공공|장기전세|매입임대|든든|임대", title) or [""])[0], nth[1] if nth else "",
                     "남은집" if vacancy(title)["kind"] in ("left", "extra") else ""])   # 본모집과 잔여세대 모집은 블록이 같아도 다른 공고입니다.
