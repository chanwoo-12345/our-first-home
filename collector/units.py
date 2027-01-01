"""주택 표 → 공통 형식. API·HTML·엑셀·PDF·한글 표가 모두 이 함수를 거칩니다."""
import re
from .common import number, unit_of, won

COLS = [
    ("deposit", r"임대보증금|^보증금|전세금액|전세보증금"), ("rent", r"월임대료|월세|^임대료"),
    ("price", r"분양가|공급금액|분양최고|매각금액|매매가"),
    ("address", r"주소|소재지|^위치|공급위치"), ("complex", r"단지명|주택정보|지구명|건물명|주택명|^단지"),
    ("unitNo", r"^호$|^호수$|호실|동호"), ("floor", r"층"),
    ("area", r"전용(면적)?"), ("type", r"주택형|형명|공급형|^타입|^형별|주택유형"),
    ("supply", r"금회공급|공급호수|공급세대|모집호수|모집세대"), ("recruit", r"모집인원|예비자"),
    ("place", r"지자체|모집지역|지역명|시군|^시도"), ("moveIn", r"입주(예정|가능)"), ("total", r"^세대수|총세대"),
]

LABEL = r"모집호수|전용면적.*|난방방식|입주예정월|전화번호|소재지|지구명|단지명|주택형"


def field(label):
    s = re.sub(r"\s", "", str(label or ""))
    if re.search(r"전환(보증금|이율|가능)|계약금|잔금|최대전환|감액|증액", s):
        return None
    return next((k for k, p in COLS if re.search(p, s)), None)


def rows_to_units(labels, rows, default_unit=None):
    """labels: 머리글, rows: 값 목록. 금액 단위는 머리글 → 표 주변 표기 순서로만 정합니다."""
    cols = [(i, field(l), unit_of(re.sub(r"월임대료|임대보증금|분양가격|공급금액|보증금", "", str(l or ""))) or default_unit)
            for i, l in enumerate(labels)]
    out = []
    for r in rows:
        u = {}
        for i, k, mul in cols:
            if not k or i >= len(r) or r[i] in (None, ""):
                continue
            v = r[i]
            if k in ("deposit", "rent", "price"):
                v = won(v, mul)
            elif k in ("area", "supply", "recruit", "total"):
                v = number(v)
            else:
                v = re.sub(r"\s+", " ", str(v)).strip()
            if v not in (None, "") and k not in u:
                u[k] = v
        if re.fullmatch(r"(합계|총계|소계|계)", str(u.get("place") or u.get("type") or u.get("complex") or "")):
            continue
        if u.get("type") in ("지도", "홍보물"):
            u.pop("type")
        if u.get("area") and not 9 <= u["area"] <= 300:
            u.pop("area")
        if any(re.fullmatch(LABEL, str(u.get(k) or "")) for k in ("address", "complex")):
            continue  # 표의 항목 이름을 집으로 읽지 않습니다.
        if any(k in u for k in ("address", "complex", "type", "place")):
            if "place" in u:
                u["address"] = u.get("address") or " ".join(filter(None, [u["place"], u.get("complex")]))
            out.append(u)
    return out


def find_header(rows):
    """여러 줄 머리글을 포함해 표의 시작을 찾습니다. (머리글, 본문 시작 줄)"""
    for i, r in enumerate(rows[:25]):
        hit = {field(c) for c in r} - {None}
        if len(hit) == 1 and hit & {"address", "complex", "type"} and i + 1 < len(rows):  # 머리글이 두 줄로 나뉜 표
            if not any(re.search(r"\d", str(c or "")) for c in rows[i + 1]):
                hit |= {field(c) for c in rows[i + 1]} - {None}
        if len(hit) >= 2 and hit & {"address", "complex", "type", "area"}:
            head = [str(c or "") for c in r]
            j = i + 1
            while j < min(i + 3, len(rows)) and not any(re.search(r"\d", str(c or "")) for c in rows[j]):
                last = ""
                for k, c in enumerate(rows[j]):
                    if k < len(head):
                        last = head[k] or last
                        head[k] = f"{last} {c or ''}".strip()
                j += 1
            return head, j
    return None, 0


def table_units(rows, around=""):
    head, start = find_header(rows)
    if not head:
        return []
    m = re.search(r"단위\s*[:：]?\s*(백만원|천원|만원|원)", around + " " + " ".join(str(c or "") for r in rows[:start] for c in r))
    body, carry = [], {}
    for r in rows[start:]:
        r = list(r) + [None] * (len(head) - len(r))
        for i, h in enumerate(head):  # 병합 셀: 주소·단지명만 윗줄 값을 이어받습니다(금액은 이어받지 않음).
            if field(h) in ("address", "complex", "place"):
                if r[i] in (None, ""):
                    r[i] = carry.get(i)
                carry[i] = r[i]
        body.append(r)
    return rows_to_units(head, body, unit_of(m[1]) if m else None)


def span(units, key):
    v = [u[key] for u in units if u.get(key)]
    return [min(v), max(v)] if v else None
