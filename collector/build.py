"""수집 결과 정리: 판단 → 중복 합치기 → 정정·취소 → 이전 기록과 비교 → 저장."""
import json, os, re
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from .attach import sentences
from .common import BOARD_DAYS, now
from .rules import TIERS, base_title, block_sign, house_type, is_cancelled, is_correction, place_tier, region, vacancy
from .units import span

RANK = ["HUG 안심전세포털", "LH 청약플러스", "GH 주택청약센터", "청약홈", "마이홈포털", "LH 공지사항", "화성시 시정알림", "경기주거복지포털"]
COMPLETE = {"HUG 안심전세포털", "LH 청약플러스", "GH 주택청약센터", "마이홈포털", "청약홈", "LH 공지사항"}  # 진행 중 공고를 빠짐없이 주는 출처
WATCH = {"title": "공고명", "start": "접수 시작", "end": "접수 마감", "deposit": "보증금", "rent": "월 임대료", "price": "분양가", "announce": "당첨 발표", "cancelled": "취소 여부", "unitCount": "공급 수"}


def key_of(n):
    m = re.search(r"panId=(\d+)", n["url"] or "")
    return "LH-" + m[1] if m else n["id"]


def same_time(a, b, days=21):
    """블록 이름이 같아도 때가 다르면 다른 모집입니다. 옛 공고와 합쳐져 새로 나온 남은 집이 '마감'으로 숨는 일을 막습니다."""
    for k in ("end", "posted"):
        if a.get(k) and b.get(k):
            return abs((datetime.fromisoformat(a[k][:10]) - datetime.fromisoformat(b[k][:10])).days) <= days
    return True


def merge(ns):
    """같은 공고를 하나로. 공급기관 원문을 우선하고 빈칸만 다른 출처로 채웁니다."""
    groups, alias, signs = {}, {}, {}
    for n in sorted(ns, key=lambda x: RANK.index(x["src"]) if x["src"] in RANK else 99):
        ks = [key_of(n), n["id"]]
        b = base_title(n["title"])
        if len(b) >= 6 and n["posted"] and not is_correction(n["title"]):
            ks.append(f"{b}|{n['posted']}")
        elif n["posted"]:
            ks.append(f"{b}|{n['posted']}|정정")
        g = next((alias[k] for k in ks if k in alias), None)
        fixed = is_correction(n["title"]) and n["src"] in ("LH 청약플러스", "GH 주택청약센터")
        sign = block_sign(re.sub(r"[\[(【]?\s*(정정|변경|수정)\s*(공고)?(문)?\s*[\])】]?", "", n["title"], count=1) if fixed else n["title"])
        if fixed and sign:   # 청약홈에는 정정 표시 없이 하나만 올라옵니다. 정정 전 공고가 아니라 정정공고와 잇습니다.
            signs[sign] = (g or ks[0], {n["src"]}, n)
        if not g and sign in signs:  # 청약홈과 다른 기관 사이에서만 블록 이름으로 잇습니다(순서 무관).
            sg, srcs, first = signs[sign]
            if n["src"] not in srcs and "청약홈" in srcs | {n["src"]} and same_time(first, n):
                g = sg
        g = g or ks[0]
        if sign:
            signs.setdefault(sign, (g, set(), n))[1].add(n["src"])
        for k in ks:
            alias.setdefault(k, g)
        groups.setdefault(g, []).append(n)
    out = []
    for g, items in groups.items():
        a = dict(items[0])
        a["id"] = g
        a["sources"] = [{"name": x["src"], "url": x["url"]} for x in items]
        for x in items[1:]:
            if x["src"] != a["src"] and x["src"] != "경기주거복지포털":
                from .sources import compare
                compare(a, {k: x.get(k) for k in ("end", "announce")}, x["src"])
            for k, v in x.items():
                if k in ("conflict", "checks"):
                    continue
                if k in ("units", "places", "attachments"):
                    if not a[k]:
                        a[k] = v
                    elif k == "places":
                        a[k] = a[k] + v
                elif k == "start" and v and (not a["start"]):
                    a["start"] = v
                elif v and not a.get(k):
                    a[k] = v
        if not any(u.get("deposit") or u.get("rent") or u.get("price") for u in a["units"]):
            alt = next((x["units"] for x in items[1:] if any(u.get("deposit") or u.get("price") for u in x["units"])), None)
            if alt:
                a["units"] = a["units"] + [{**u, "from": "마이홈포털"} for u in alt]
        out.append(a)
    return out


OFFICIAL = re.compile(r"(^|\.)(lh\.or\.kr|gh\.or\.kr|myhome\.go\.kr|applyhome\.co\.kr|go\.kr|gmuc\.co\.kr|auc\.or\.kr|khug\.or\.kr)$")


def official(n):
    """사람이 올린 매물이 섞이지 않도록, 공공기관 원문 주소가 있는 공고만 통과시킵니다."""
    return bool(n["title"].strip()) and any(OFFICIAL.search(urlsplit(s["url"] or "").hostname or "") for s in n["sources"] + [{"url": n["url"]}])


def finish(n):
    if not official(n):
        return None
    t, basis, text = region(n)
    if not t:
        return None
    for u in n["units"]:
        u["tier"] = place_tier(" ".join(filter(None, [u.get("address"), u.get("complex")]))) or t
    # 가까운 집부터, 너무 긴 목록은 줄이되 몇 집인지는 남깁니다.
    seen, uniq = set(), []
    for u in sorted(n["units"], key=lambda u: -len(u)):  # 같은 집이 여러 표에 반복되면 자세한 줄만 남깁니다.
        full = " ".join(filter(None, [u.get("address"), u.get("complex")]))
        bare = not set(u) - {"address", "complex", "place", "tier"}
        k = re.sub(r"\s", "", u["complex"] if u.get("complex") and u["complex"] in full else full)
        if bare and k in seen:
            continue
        seen.add(k)
        uniq.append(u)
    n["units"] = [u for u in n["units"] if any(u is x for x in uniq)]
    units = sorted(n["units"], key=lambda u: TIERS.index(u["tier"]))
    keep = [u for u in units if not u.get("unitNo") or TIERS.index(u["tier"]) <= 2] or units
    near = [u for u in units if u["tier"] == t]
    priced = near if any(u.get("deposit") or u.get("rent") or u.get("price") for u in near) else units
    odd = False
    for u in n["units"]:  # 공식 화면의 단위 표기가 어긋난 값은 고쳐 쓰지 않고 비웁니다.
        for k, low in (("price", 10_000_000), ("deposit", 100_000), ("rent", 1_000)):
            if u.get(k) and u[k] < low:
                u.pop(k)
                odd = True
    if odd:
        n["warn"] = n["warn"] + ["원문의 금액 단위가 이상해 표시하지 않음"]
    v = vacancy(n["title"], n["typeRaw"], n["body"])
    if n["src"] == "HUG 안심전세포털":   # 주소가 정해진 집을 한 채씩 골라 신청하는 공고
        v["kind"] = "pick"
    supply = [u.get("supply") for u in near if u.get("supply") and not u.get("from")]
    o = {k: n[k] for k in ("id", "org", "title", "url", "typeRaw", "posted", "start", "end", "officialStatus", "moveIn", "announce", "contractStart", "contractEnd", "docStart", "docEnd", "contact", "prevId")}
    o.update(type=kind_of(n), tier=t, basis=basis, basisText=(text or "")[:90], vacancy=v, units=keep[:120], unitRows=len(units),
             unitCount=sum(supply) if supply else (len(near) if near and all(u.get("unitNo") for u in near) else None),
             recruit=sum(u.get("recruit") or 0 for u in near) or None, deposit=span(priced, "deposit"), rent=span(priced, "rent"), price=span(priced, "price"),
             places=list(dict.fromkeys(n["places"]))[:8], attachments=n["attachments"][:12], sources=n["sources"], warn=n["warn"], quotes=sentences(n["body"]),
             conditions=conditions(n["body"]), correction=is_correction(n["title"], n["officialStatus"]), cancelled=is_cancelled(n["title"], n["officialStatus"]), superseded=None)
    # 마이홈은 단지마다 대표 금액 하나만 줍니다. 전체 범위처럼 보이지 않게 표시합니다.
    money = [u for u in priced if u.get("deposit") or u.get("rent")]
    if o["moveIn"] and o["posted"] and o["moveIn"] < o["posted"][:7]:
        o["moveIn"] = None  # 기존 단지의 최초 입주월이라 지금 공고의 입주 예정이 아닙니다.
    o["checks"], o["conflict"] = list(dict.fromkeys(n.get("checks", []))), list(dict.fromkeys(n.get("conflict", [])))
    if n.get("thin"):
        o["thin"] = True
    o["repPrice"] = bool(money) and (n["src"] == "마이홈포털" or all(u.get("from") for u in money))
    o["listFile"] = any(re.search(r"목록|내역", a["name"]) for a in o["attachments"])
    return o


def kind_of(n):
    k = house_type(n["title"], n["typeRaw"])
    return "private_sale" if k == "other" and n["src"] == "청약홈" else k


def conditions(body):
    """소득·자산 기준은 공식 문구를 그대로 짧게 보여 줍니다."""
    out = {}
    for k, pat in (("income", r"[^.\n※•]{0,60}월평균소득[^.\n※•]{0,70}\d+\s*%[^.\n※•]{0,40}"), ("asset", r"총\s*자산[^.\n※•]{0,40}만\s*원[^.\n※•]{0,40}")):
        m = re.search(pat, body or "")
        if m:
            s = re.sub(r"\s+", " ", m[0])
            s = s[s.find("전년도"):] if k == "income" and "전년도" in s else s
            s = re.split(r"\s-\s|\)?\s*\d순위", s)[0].strip(" ,-·:")
            out[k] = (s + ")" if s.count("(") > s.count(")") else s.rstrip(")") if s.count(")") > s.count("(") else s)[:150]
    return out


def corrections(ns):
    """정정 전 공고는 숨기지 않고 '정정됨'으로 내려, 새 공고로 연결합니다."""
    by = {}
    for n in ns:
        by.setdefault((n["org"], base_title(n["title"])), []).append(n)
        if n.get("prevId"):
            for o in ns:
                if o["id"] == f"MH-{n['prevId']}" or any(f"pblancId={n['prevId']}" in (s["url"] or "") for s in o["sources"]):
                    if o is not n:
                        o["superseded"] = n["id"]
    for g in by.values():
        new = [n for n in g if n["correction"]]
        if new:
            top = max(new, key=lambda n: (n["posted"] or "", n["id"]))
            for n in g:
                if n is not top and (n["posted"] or "") <= (top["posted"] or "9") and (n["officialStatus"] == "정정공고중" or n["correction"]):
                    n["superseded"] = top["id"]


DAYS = {"start", "docStart", "docEnd", "announce", "contractStart", "contractEnd", "moveIn"}
KEEP = ("start", "end", "docStart", "docEnd", "announce", "contractStart", "contractEnd", "moveIn", "posted", "contact", "deposit", "rent", "price", "units", "unitRows", "unitCount", "recruit", "places", "attachments", "quotes", "url")


def links(n):
    """공고마다 하나뿐인 공식 주소(LH 공고번호·청약홈 관리번호). 여러 공고가 함께 쓰는 목록 주소는 세지 않습니다."""
    return {u for u in [n.get("url")] + [s["url"] for s in n["sources"]] if re.search(r"panId=\d|houseManageNo=\d", u or "")}


def guard(old, new, at):
    """저장 직전 마지막 검문. 접수가 끝나지 않은 공고가 이유 없이 없어졌으면 되돌리고, 무엇을 되돌렸는지 알려 줍니다."""
    today, have, back = at[:10], {n["id"]: n for n in new}, []
    signs, blocks = {(base_title(n["title"]), n["posted"]) for n in new}, {}
    for n in new:
        blocks.setdefault(block_sign(n["title"]), []).append(n)
    seen = set().union(*map(links, new)) if new else set()
    for p in old:
        alive = p.get("listed", True) and not p.get("cancelled") and not p.get("superseded") and (p.get("end") or "")[:10] >= today
        if alive and p["id"] not in have and not links(p) & seen and (base_title(p["title"]), p["posted"]) not in signs and not (block_sign(p["title"]) and any(same_time(p, n) for n in blocks.get(block_sign(p["title"]), []))):
            new.append(p)
            back.append(p["id"])
    return back


VALUES = ("supply", "recruit", "area", "deposit", "rent", "price")
detail = lambda us: sum(1 for u in us or [] for k in VALUES if u.get(k))


def combine(old, fresh, ok_sources, at):
    """이전 기록과 비교해 처음 본 시각·변경 이력을 남기고, 실패한 기관의 공고는 지우지 않습니다."""
    prev, out, first_run, moved = {n["id"]: n for n in old}, [], not old, {}
    same = lambda a, b: (a["posted"] and a["posted"] == b["posted"] and base_title(a["title"]) == base_title(b["title"]) and a["correction"] == b["correction"]
                         or block_sign(a["title"]) and block_sign(a["title"]) == block_sign(b["title"]) and same_time(a, b))
    for n in fresh:
        p = prev.pop(n["id"], None)
        if not p:  # 출처가 바뀌어 번호만 달라진 같은 공고
            p = next((x for x in prev.values() if same(x, n) and x["id"] not in {f["id"] for f in fresh}), None)
            if p:
                prev.pop(p["id"])
                if not p.get("seed"):
                    moved[n["id"]] = p["id"]
                    n["id"] = p["id"]
        n["firstSeen"] = p["firstSeen"] if p else at
        n["checked"] = at
        n["seed"] = False
        n["baseline"] = p.get("baseline", False) if p else first_run  # 첫 수집분은 '신규'가 아님
        n["changes"] = list(p.get("changes", [])) if p else []
        thin = all(s["name"] == "경기주거복지포털" for s in n["sources"])
        if p and thin:  # 경기포털은 제목과 지역만 줍니다. 더 자세한 기존 공식 정보를 지우지 않습니다.
            for k, v in p.items():
                if n.get(k) in (None, "", [], {}) and k not in ("superseded", "goneAt"):
                    n[k] = v
            n["url"], have = p["url"], {s["name"] for s in n["sources"]}
            n["sources"] = n["sources"] + [s for s in p["sources"] if s["name"] not in have]
        if p:
            # 원칙: 한 번 공식 자료에서 확인한 값은 '빈칸'으로 덮지 않습니다. 다른 값이 왔을 때만 바꾸고 이력을 남깁니다.
            moved_end = n.get("end") and p.get("end") and n["end"][:10] != p["end"][:10]   # 마감일이 바뀐 공고에는 옛 일정을 섞지 않습니다.
            for k in KEEP:
                if moved_end and k in DAYS:
                    continue
                if n.get(k) in (None, "", [], {}) and p.get(k) not in (None, "", [], {}):
                    n[k] = p[k]
        # API가 멈춰 덜 자세한 화면을 읽은 회차에는, 같은 공고라면 전에 공식 API에서 확인한 집별 호수·면적·금액을 지킵니다.
        if n.pop("thin", False) and p and not n["cancelled"] and (p.get("end") or "x")[:10] == (n.get("end") or "y")[:10] and base_title(p["title"]) == base_title(n["title"]) and detail(p.get("units")) > detail(n["units"]):
            for k in ("units", "unitRows", "unitCount", "recruit", "deposit", "rent", "price"):
                n[k] = p.get(k) if p.get(k) is not None else n.get(k)
        if p and not n["cancelled"] and (p.get("end") or "x")[:10] == (n.get("end") or "y")[:10]:
            # 마감일이 그대로면, 이번 화면에 비어 있는 값은 전에 공식 자료에서 확인한 값을 유지합니다.
            if len(p["end"]) > len(n["end"]):
                n["end"] = p["end"]
            for k in ("start", "docStart", "docEnd", "announce", "contractStart", "contractEnd", "moveIn"):
                n[k] = n.get(k) or p.get(k)
            if n["start"] and p.get("start") and n["start"] == p["start"][:10]:
                n["start"] = p["start"]  # 날짜가 같으면 시각까지 확인한 값을 남깁니다.
            if n["warn"] and len(p["units"]) > len(n["units"]):
                for k in ("units", "unitRows", "unitCount", "recruit", "deposit", "rent", "price"):
                    n[k] = p.get(k)
            if n["unitCount"] is None and p.get("unitCount"):
                for k in ("unitCount", "recruit", "units", "unitRows"):
                    n[k] = p[k]
            if not (n["deposit"] or n["rent"] or n["price"]):
                for k in ("deposit", "rent", "price", "repPrice"):
                    n[k] = p.get(k)
        if p:
            for k in ("deposit", "rent", "price", "start", "announce", "moveIn"):
                # 세부 화면을 못 읽은 회차에는 이전에 공식 문서에서 확인한 값을 유지합니다.
                if n.get(k) is None and p.get(k) is not None and n["warn"]:
                    n[k] = p[k]
            if n["warn"] and not n["units"]:
                n["units"] = p["units"]
        if p and not n.get("conflict") and all((p.get(k) or "")[:10] == (n.get(k) or "")[:10] for k in ("start", "end")):
            # 접수 날짜가 그대로면 전에 대조한 기록도 유효합니다. 날짜가 하루라도 바뀌면 처음부터 다시 대조합니다.
            n["checks"] = list(dict.fromkeys(n.get("checks", []) + p.get("checks", [])))
        if p and not p.get("seed"):
            for k, label in WATCH.items():
                if p.get(k) != n.get(k) and not (p.get(k) is None or n.get(k) is None and k != "end"):
                    n["changes"].append({"at": at, "field": k, "label": label, "from": p.get(k), "to": n.get(k)})
        n["changes"] = n["changes"][-12:]
        n["listed"] = True
        out.append(n)
    for n in out:
        n["superseded"] = moved.get(n["superseded"], n["superseded"])
    limit = (now() - timedelta(days=30)).isoformat()
    seen = set().union(*map(links, out)) if out else set()
    for p in prev.values():
        if p["id"].startswith("LHB-") and (p.get("posted") or "9") < (now() - timedelta(days=BOARD_DAYS - 1)).date().isoformat():
            continue   # 게시판을 읽는 기간이 지났을 뿐이라 '기관 목록에서 사라진 공고'라고 적지 않습니다.
        if links(p) & seen:   # 기관 장애 때 다른 번호로 잡혔던 같은 공고. 지금 것이 있으니 두 번 보여 주지 않습니다.
            continue
        # 최신 몇 건만 보여 주는 목록(경기포털·게시판)은 빠졌다고 사라진 공고로 보지 않습니다.
        names = [s["name"] for s in p["sources"] if s["name"] in COMPLETE]
        if names and all(x in ok_sources for x in names) and p.get("listed", True):
            # 한두 번 안 보였다고 지우지 않습니다. 한 시간 넘게, 네 번 이상 계속 없을 때만 내려간 공고로 봅니다.
            p["miss"] = p.get("miss", 0) + 1
            p.setdefault("missAt", at)
            if p["miss"] >= 4 and (datetime.fromisoformat(at) - datetime.fromisoformat(p["missAt"])) >= timedelta(hours=1):
                p["listed"] = False
                p["goneAt"] = at
        if names and not all(x in ok_sources for x in names):
            out.append(p)  # 기관 접속에 실패한 회차에는 아무것도 지우지 않습니다.
            continue
        if not (names and p.get("listed", True)) and not p.get("end") and (p.get("posted") or "9") < (now() - timedelta(days=45)).date().isoformat():
            continue
        if (p.get("goneAt") or at) > limit and ((p.get("end") or "9") > limit[:10] or p.get("listed", True)):
            out.append(p)
    return out


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
