"""공고의 동네를 지도에 찍을 위치로 바꿉니다. 건물 위치가 아니라 '동네 중심'이나 '시 중심'이며, 그 수준을 함께 남깁니다.
동네 좌표는 OpenStreetMap(Nominatim)에서 한 번만 찾아 geo.json에 보관합니다(1초 1회, 재사용)."""
import json, math, re, time, urllib.parse, urllib.request
from datetime import timedelta
from .common import UA, now
from .rules import OTHER

CITY = {"수원": (37.2636, 127.0286), "용인": (37.2411, 127.1776), "성남": (37.4200, 127.1267), "화성": (37.1995, 126.8312), "오산": (37.1499, 127.0775),
        "평택": (36.9921, 127.1129), "안양": (37.3943, 126.9568), "안산": (37.3219, 126.8309), "군포": (37.3617, 126.9352), "의왕": (37.3448, 126.9683),
        "과천": (37.4292, 126.9876), "광명": (37.4786, 126.8646), "부천": (37.5035, 126.7660), "시흥": (37.3800, 126.8029), "김포": (37.6153, 126.7156),
        "고양": (37.6584, 126.8320), "파주": (37.7599, 126.7798), "의정부": (37.7381, 127.0337), "남양주": (37.6360, 127.2165), "양주": (37.7853, 127.0458),
        "동두천": (37.9036, 127.0606), "포천": (37.8949, 127.2003), "연천": (38.0964, 127.0747), "구리": (37.5943, 127.1296), "하남": (37.5393, 127.2149),
        "이천": (37.2720, 127.4350), "여주": (37.2983, 127.6372), "안성": (37.0080, 127.2797), "양평": (37.4917, 127.4876), "가평": (37.8315, 127.5095), "광주": (37.4294, 127.2551)}
AREA = {"동탄": (37.2005, 127.0970), "병점": (37.2070, 127.0330)}   # 화성시청은 서쪽 남양읍에 있어 따로 둡니다.
NAMES = sorted(CITY, key=len, reverse=True)   # 남양주를 양주보다 먼저


def parse(text):
    """주소·단지명 한 줄 → (찾을 동네, 시 이름, 대략 위치). 경기도 밖이거나 시를 모르면 None."""
    t = re.sub(r"\s+", " ", text or "")
    if re.search(OTHER, t) and "경기" not in t:
        return None
    for a in AREA:
        if a in t and "화성" in t:
            city, rough = "화성", a
            break
    else:
        m = re.search(r"경기(?:도)?\s*([가-힣]{2,3}?)(?:특례)?(?:시|군)(?![가-힣])", t)
        city = m[1] if m and m[1] in CITY else next((c for c in NAMES if re.match(rf"(경기도?\s*)?{c}", t) and c != "광주"), None)
        rough = city
    if not city:
        return None
    m = re.search(rf"{city}(?:특례)?(?:시|군)\s+(?:([가-힣]+구)\s+)?([가-힣]+\d?(?:동|읍|면))(?![가-힣\d])", t)
    dong = f"{city}{'군' if city in ('양평', '가평', '연천') else '시'} " + " ".join(x for x in (m[1], m[2]) if x) if m else None
    return dong, city, rough


def km(a, b):
    x = (a[1] - b[1]) * math.cos(math.radians(a[0]))
    return math.hypot(a[0] - b[0], x) * 111.2


def lookup(dong):
    q = urllib.parse.urlencode({"q": "경기도 " + dong, "format": "jsonv2", "limit": 1, "countrycodes": "kr", "accept-language": "ko"})
    with urllib.request.urlopen(urllib.request.Request("https://nominatim.openstreetmap.org/search?" + q, headers={"User-Agent": UA + " +https://github.com/chanwoo-12345/our-first-home"}), timeout=20) as r:
        got = json.loads(r.read())
    time.sleep(15)   # 정기적으로 도는 프로그램은 1분에 4번까지만(Nominatim 이용 규칙). 찾은 동네는 저장해 두고 다시 묻지 않습니다.
    return [round(float(got[0]["lat"]), 5), round(float(got[0]["lon"]), 5)] if got else None


def spots(n, cache, find=lookup, budget=None):
    budget = budget if budget is not None else [4]
    out, seen = [], set()
    src = [(" ".join(filter(None, [u.get("address"), u.get("complex") if not re.search(r"(동|읍|면)(\s|$)", u.get("address") or "") else None])), 0 if u.get("from") else u.get("supply") or (1 if u.get("unitNo") else 0)) for u in n["units"]] + [(p, 0) for p in n["places"]]
    homes = {}
    for t, c in src:
        p = parse(t)
        if p:
            homes[p[0] or p[2]] = homes.get(p[0] or p[2], 0) + c
    got = [p for p in (parse(t) for t, _ in src) if p] or [p for p in [parse(re.sub(r"^\s*(\[[^\]]*\]|\([^)]*\))\s*", "", n["title"]))] if p]
    fine = {c for d, c, r in got if d or r != c}
    for dong, city, rough in got:
        if not dong and rough == city and city in fine:   # 같은 시의 더 자세한 위치가 있으면 시 중심은 찍지 않습니다.
            continue
        at, level, label = None, "city", rough if rough != city else city + ("군" if city in ("양평", "가평", "연천") else "시")
        if dong:
            c = cache.get(dong)
            if (c is None or not c["at"] and c["on"] < (now() - timedelta(days=30)).date().isoformat()) and budget[0] > 0:
                budget[0] -= 1
                try:
                    c = cache[dong] = {"at": find(dong), "on": now().date().isoformat()}
                except Exception:   # 접속 실패는 기억하지 않고 다음 조회에서 다시 찾습니다.
                    budget[0] = 0
            p = c and c["at"]
            if p and km(p, CITY[city]) < 32:   # 이름이 같은 다른 지역을 걸러냅니다.
                at, level, label = p, "dong", dong
        at = at or AREA.get(rough) or CITY[city]
        if label not in seen:
            seen.add(label)
            out.append({"lat": at[0], "lng": at[1], "label": label, "level": level, **({"homes": int(homes[dong or rough])} if homes.get(dong or rough) else {})})
    return out[:12]


def apply(notices, cache, find=lookup):
    budget = [4]   # 나머지는 다음 조회에서 찾습니다. 그동안은 시 중심에 표시합니다.
    for n in notices:
        n["spots"] = spots(n, cache, find, budget)
