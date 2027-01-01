"""날짜 검증: 공고 화면과 공고문 원문(PDF)을 직접 읽어 접수일이 맞는지 대조하고, 믿기 어려운 날짜는 '모집 중'에서 뺍니다."""
import html, io, json, os, re, urllib.parse
from datetime import date
from .common import MEMO, clean, day, get, iso_now, page as saved

WEEK = "월화수목금토일"
MYHOME = "https://www.myhome.go.kr/hws/portal/sch/selectRsdtRcritNtcDetailView.do?pblancId="


def tokens(text, posted):
    """글에 나온 날짜와 위치. 연도가 없는 '1.8(금)'은 요일이 맞는 해를 찾습니다(12월 공고의 1월 접수를 지난해로 읽지 않기 위해)."""
    t, out, base = re.sub(r"\s+", " ", text or ""), [], int((posted or iso_now())[:4])
    for m in re.finditer(r"(?<!\d)(?:20)?(\d\d)\s*[.년/-]\s*(\d{1,2})\s*[.월/-]\s*(\d{1,2})(?!\d)", t):
        d = day(f"20{m[1]}-{m[2]}-{m[3]}")
        if d and abs(int(d[:4]) - base) <= 2:
            out.append((m.start(), m.end(), d))
    for m in re.finditer(r"(?<![\d.])(\d{1,2})\s*[.월/]\s*(\d{1,2})\s*[.일]?\s*\(([월화수목금토일])\)", t):
        for y in (base, base + 1):
            d = day(f"{y}-{m[1]}-{m[2]}")
            if d and d >= (posted or "")[:10] and WEEK[date.fromisoformat(d).weekday()] == m[3]:
                out.append((m.start(), m.end(), d))
                break
    return t, sorted(out)


def dates(text, posted):
    return {d for _, _, d in tokens(text, posted)[1]}


def ranges(text, posted):
    """'시작 ~ 마감'처럼 한 구간으로 붙어 적힌 날짜 쌍만."""
    t, k = tokens(text, posted)
    return {(a[2], b[2]) for a, b in zip(k, k[1:]) if b[0] - a[1] < 30 and re.fullmatch(r"[.일]?\s*(\([월화수목금토일]\))?[\s\d:시분오전후]*(~|∼|～|–|-|부터)[\s'’‘`]*", t[a[1]:b[0]])}


def pdf_text(b, pages=15):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages[:pages])


def matches(n, found):
    """공고일과 발표일이 우연히 글에 있다고 맞는 것이 아닙니다. 청약홈은 접수일이 순위별로 나뉘어 있어 시작일과 마감일이 모두 있는지 보고,
    HUG는 접수 기간이 공식 목록에 따로 적혀 있어 같은 방식으로 보고, 마이홈은 '시작 ~ 마감'이 한 구간으로 적혀 있을 때만 일치로 봅니다."""
    s, e = ((n.get(k) or "")[:10] for k in ("start", "end"))
    if not s or not e:
        return False
    return s in found["d"] and e in found["d"] if n["id"].startswith(("AH-", "HUG-")) else [s, e] in found["r"]


def read(text, posted):
    return {"d": sorted(dates(text, posted)), "r": sorted(map(list, ranges(text, posted)))}


def gh_board(n):
    """GH 첫 화면 '청약공고' 칸의 신청기간. 상세 화면과 따로 적힌 값이라 서로 맞는지 볼 수 있습니다."""
    t = clean(saved("GH 첫 화면", iso_now()[:13], 1, lambda: get("https://apply.gh.or.kr/co/coa/selectMainView.do", tries=1, timeout=40)))
    found = {(m[1], m[2]) for m in re.finditer(re.escape(n["title"]) + r"\s*신청기간\s*(20\d\d-\d\d-\d\d)\s*~\s*(20\d\d-\d\d-\d\d)", t)}
    return {"GH 첫 화면 공고": {"d": [], "r": [list(x) for x in found]}} if found else {}


def look(n):
    if n["id"].startswith("GH-"):
        return gh_board(n)
    """이 공고를 확인할 수 있는 공식 화면과 공고문을 읽어 {자료 이름: 날짜 목록}으로."""
    got, pdf = {}, next((a["url"] for a in n["attachments"] if a.get("url") and re.search(r"공고문.*\.pdf$", a["name"])), None)
    url = n["url"] if n["id"].startswith("AH-") else MYHOME + n["id"][3:] if n["id"].startswith("MH-") else None
    if url:
        page = get(url, tries=1, timeout=25)
        got["청약홈 공고 화면" if n["id"].startswith("AH-") else "마이홈 공고 화면"] = read(clean(page), n["posted"])
        m = re.search(r"[\"'(](https?://static\.applyhome\.co\.kr/[^\"')\s]+getAtchmnfl\.do\?[^\"')\s]+|[^\"'(\s]*cvplFileDownload\.do\?[^\"')\s]+)", page)
        pdf = urllib.parse.urljoin(url, html.unescape(m[1])) if m else None
    if pdf:
        try:
            got["공고문 원문"] = read(pdf_text(get(pdf, binary=True, tries=1, timeout=60)), n["posted"])
        except Exception as e:
            print("공고문을 읽지 못함:", n["id"], type(e).__name__, str(e)[:60])
    return got


def check(n):
    name, sig = "대조2:" + n["id"], "|".join(str(n.get(k)) for k in ("title", "start", "end"))

    def fetch():
        try:
            return look(n)
        except Exception as e:
            print("공고 화면을 읽지 못함:", n["id"], type(e).__name__, str(e)[:60])
            return {}

    got = saved(name, sig, 24 if (MEMO.get(name) or {}).get("data") else 3, fetch)
    for src, found in got.items():
        if matches(n, found) and src not in n["checks"]:
            n["checks"].append(src)


def originals(notices, today):
    """아직 아무 자료와도 대조하지 못한, 마감 전 공고만 원문을 찾아 읽습니다."""
    for n in notices:
        if re.match(r"(AH|MH|HUG|GH)-", n["id"]) and not n["cancelled"] and not n["superseded"] and (n["end"] or "")[:10] >= today and not n["conflict"]:
            check(n)


def doubt(n):
    """공식 자료에 적혀 있어도 접수 기간으로 보기 어려운 날짜. 예: 마이홈이 '공고일~당첨 발표일'을 접수 기간처럼 준 경우."""
    s, e, a, p = ((n.get(k) or "")[:10] for k in ("start", "end", "announce", "posted"))
    if s and e and s > e:
        return "접수 시작일이 마감일보다 늦게 적혀 있어요"
    if not e:
        return None
    long = s and (date.fromisoformat(e) - date.fromisoformat(s)).days
    if [c for c in n.get("checks") or [] if c != "마이홈 공고 화면"]:
        return None
    if a and (e > a or e == a and (not s or long > 14)):
        return "마감일이 당첨 발표일과 겹쳐요"
    if s and s == p and long > 45 and not re.search(r"수시|상시|선착순", n["title"]):
        return "공고일부터 마감까지가 너무 길어요"
    return None


def reviewed():
    """사람이 공식 게시판을 직접 보고 확인한 기록. 기관이 날짜를 바꾸면(start·end가 달라지면) 자동으로 무시합니다."""
    with open(os.path.join(os.path.dirname(__file__), "reviewed.json"), encoding="utf-8") as f:
        return {r["id"]: r for r in json.load(f)}


def mark(notices):
    seen = reviewed()
    for n in notices:
        r = seen.get(n["id"])
        r = r if r and [r["start"], r["end"]] == [(n.get(k) or "")[:10] for k in ("start", "end")] else None
        why = r["why"] if r and r.get("closed") else doubt(n)
        if r and not r.get("closed") and r["name"] not in n["checks"]:
            n["checks"].append(r["name"])
        n.pop("doubt", None)
        if why:
            n["doubt"] = why
