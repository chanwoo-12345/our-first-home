"""공통 도구: 시간, 날짜·금액 변환, HTTP(재시도·robots 확인), HTML 표 읽기."""
import html, http.cookiejar, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (compatible; our-first-home/1.0; public housing notice reader)"


def now():
    return datetime.now(KST)


def iso_now():
    return now().isoformat(timespec="minutes")


# ---------------------------------------------------------------- 날짜·금액
def day(v):
    """20270111 / 2027.01.11 / 2027-01-11 → 2027-01-11. 읽을 수 없으면 None."""
    m = re.search(r"(20\d\d)\s*[.\-/년]?\s*(\d{1,2})\s*[.\-/월]?\s*(\d{1,2})(?!\d)", str(v or ""))
    if not m:
        return None
    try:
        return datetime(*map(int, m.groups())).date().isoformat()
    except ValueError:
        return None


def period(v):
    """'2027.01.11 10:00 ~ 2027.01.13 16:10' → (시작, 마감). 시각이 있으면 함께 보관."""
    out = []
    for part in re.split(r"[~∼～]", str(v or ""))[:2]:
        d = day(part)
        t = re.search(r"\b(\d{1,2}):(\d{2})", part)
        out.append(f"{d}T{int(t[1]):02d}:{t[2]}" if d and t else d)
    return (out + [None, None])[:2]


UNITS = {"원": 1, "천원": 1000, "만원": 10000, "백만원": 1000000, "억원": 100000000}


def unit_of(label):
    """머리글의 괄호에서 금액 단위를 찾습니다. 단위 표기가 없으면 None(추측 금지)."""
    m = re.search(r"(백만원|천원|만원|억원|원)", re.sub(r"\s", "", str(label or "")))
    return UNITS[m[1]] if m else None


def won(value, unit):
    """표의 금액을 원으로 바꿉니다. 단위를 모르거나 숫자가 아니면 None."""
    s = re.sub(r"[,\s]", "", str(value if value is not None else ""))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(백만원|천원|만원|억원|원)?", s)
    if not m:
        return None
    mul = UNITS[m[2]] if m[2] else unit
    n = float(m[1])
    return int(round(n * mul)) if mul and n > 0 else None


def number(v):
    m = re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*(?:호|세대|명|㎡|m²)?\s*", str(v if v is not None else ""))
    if not m:
        return None
    n = float(m[1].replace(",", ""))
    return int(n) if n == int(n) else n


# ---------------------------------------------------------------- HTTP
class Blocked(Exception):
    """robots.txt가 자동 접근을 허용하지 않는 주소."""


_jar = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_robots = {}
API_HOSTS = ("apis.data.go.kr", "api.odcloud.kr")  # 신청해서 쓰는 공식 API


def _raw(url, data=None, referer=None, timeout=40):
    h = {"User-Agent": UA, "Accept-Language": "ko"}
    if referer:
        h["Referer"] = referer
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    with _jar.open(urllib.request.Request(url, data=body, headers=h), timeout=timeout) as r:
        return r.read()


def allowed(url):
    u = urllib.parse.urlsplit(url)
    if u.hostname in API_HOSTS:
        return True
    host = f"{u.scheme}://{u.netloc}"
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            for i in range(3):
                try:
                    text = _raw(host + "/robots.txt", timeout=45).decode("utf-8", "replace")
                    break
                except urllib.error.HTTPError:
                    raise
                except Exception:
                    if i == 2:
                        raise
                    time.sleep(3)
            rp.parse(text.splitlines())
        except urllib.error.HTTPError as e:
            rp.allow_all = e.code < 500
            rp.disallow_all = e.code >= 500
        except Exception as e:  # 접속 오류는 차단과 다르므로 따로 알립니다.
            raise ConnectionError(f"사이트에 접속하지 못함 ({type(e).__name__})")
        _robots[host] = rp
    return _robots[host].can_fetch(UA, url)


def text_of(b):
    """예전 한글 인코딩(EUC-KR)으로 보내는 기관 화면도 읽습니다."""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        old = re.search(rb"charset=[\"']?(euc-kr|ks_c_5601|cp949)", b[:3000], re.I) or b.decode("cp949", "replace").count("\ufffd") < b.decode("utf-8", "replace").count("\ufffd")
        return b.decode("cp949" if old else "utf-8", "replace")


def get(url, data=None, referer=None, tries=3, timeout=40, binary=False):
    if not allowed(url):
        raise Blocked("robots.txt가 자동 접근을 허용하지 않음")
    for i in range(tries):
        try:
            b = _raw(url, data, referer, timeout)
            time.sleep(0.4)  # 기관 서버 부담을 줄이기 위한 간격
            return b if binary else text_of(b)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429 or i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(2 * (i + 1))


BOARD_DAYS = 45   # LH 공지사항을 읽는 기간. 마감일 없는 선착순 글은 한 달 뒤 화면에서 '오래된 공고'로 옮겨지고, 이 기간이 지나면 기록에서 뺍니다.
DOWN = {}   # 서버별 연속 실패 횟수
CALLS, _count = {}, threading.Lock()   # 오늘 쓴 API 호출 수(기관이 정한 하루 한도와 비교)
MEMO = {}                              # 안 바뀐 공고의 상세 응답을 다시 쓰는 보관함


def memo_path():
    return os.environ.get("MEMO") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache", "api.json")


def memo_load(path):
    try:
        MEMO.update(json.load(open(path, encoding="utf-8")))
    except (OSError, ValueError):
        pass


def memo_save(path):
    old = (now() - timedelta(days=7)).isoformat()
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in MEMO.items() if v["used"] > old}, f, ensure_ascii=False)
    except OSError as e:
        print("보관 파일을 쓰지 못함(수집은 계속):", type(e).__name__)


def get_json(url, params, sig=None, hours=6, timeout=20, **kw):
    """sig(제목·마감일·상태 등)가 그대로면 hours 동안 지난 응답을 씁니다. 목록은 sig 없이 늘 새로 묻습니다."""
    secret = next((v for k, v in params.items() if k.lower() == "servicekey"), None)
    name = url + "?" + urllib.parse.urlencode({k: v for k, v in params.items() if k.lower() != "servicekey"})
    m = MEMO.get(name)
    if sig and m and m["sig"] == sig and m["at"] > (now() - timedelta(hours=hours)).isoformat():
        m["used"] = now().isoformat()
        return m["data"]
    with _count:
        api = "/".join(urllib.parse.urlsplit(url).path.strip("/").split("/")[:2])
        CALLS[api] = CALLS.get(api, 0) + 1
    host = urllib.parse.urlsplit(url).hostname
    if DOWN.get(host, 0) >= 3:
        raise RuntimeError("정부 API 서버가 응답하지 않음")
    try:
        text = get(url + "?" + urllib.parse.urlencode(params), timeout=timeout, tries=2, **kw)
        DOWN[host] = 0
    except urllib.error.HTTPError:
        raise
    except OSError:   # 시간 초과가 잇따르면 이번 조회에서는 같은 서버를 더 기다리지 않습니다.
        DOWN[host] = DOWN.get(host, 0) + 1
        raise RuntimeError("정부 API 서버가 응답하지 않음")
    try:
        data = json.loads(text)
    except ValueError:
        # 인증키 오류는 XML로 옵니다. 키가 섞이지 않게 메시지만 꺼냅니다.
        m = re.search(r"<(?:returnAuthMsg|errMsg)>([^<]+)", text)
        raise RuntimeError("API 응답 오류: " + (m[1] if m else "JSON이 아닌 응답"))
    if sig and not (secret and secret in text):
        MEMO[name] = {"sig": sig, "at": now().isoformat(), "used": now().isoformat(), "data": data}
    return data


def page(name, sig, hours, fetch):
    """공고 상세 화면도 제목·마감일·상태가 그대로면 hours 동안 다시 읽지 않습니다."""
    m = MEMO.get(name)
    if m and m["sig"] == sig and m["at"] > (now() - timedelta(hours=hours)).isoformat():
        m["used"] = now().isoformat()
        return m["data"]
    data = fetch()
    MEMO[name] = {"sig": sig, "at": now().isoformat(), "used": now().isoformat(), "data": data}
    return data


def each(fn, items, n=4):
    """같은 기관에 동시에 최대 n건만 묻습니다."""
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


# ---------------------------------------------------------------- HTML
def clean(s):
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s or "", flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.stack, self.cell, self.cap = [], [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.stack.append({"caption": "", "rows": []})
        elif tag == "caption":
            self.cap = []
        elif tag == "tr" and self.stack:
            self._close()
            self.stack[-1]["rows"].append([])
        elif tag in ("td", "th") and self.stack:
            self._close()  # 닫는 태그가 빠진 기관 화면도 읽습니다.
            self.cell = []

    def _close(self):
        if self.cell is not None and self.stack:
            if not self.stack[-1]["rows"]:
                self.stack[-1]["rows"].append([])
            self.stack[-1]["rows"][-1].append(re.sub(r"\s+", " ", " ".join(self.cell)).strip())
        self.cell = None

    def handle_data(self, d):
        if self.cell is not None:
            self.cell.append(d)
        elif self.cap is not None:
            self.cap.append(d)

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr", "tbody") and self.cell is not None and self.stack:
            self._close()
        elif tag == "caption" and self.cap is not None and self.stack:
            self.stack[-1]["caption"] = re.sub(r"\s+", " ", " ".join(self.cap)).strip()
            self.cap = None
        elif tag == "table" and self.stack:
            self._close()
            self.tables.append(self.stack.pop())


def tables(page):
    p = _Tables()
    p.feed(page)
    return p.tables
