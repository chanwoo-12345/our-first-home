"""기록할 만한 변화가 있는지: 있으면 0, 없으면 1. 조회 시각만 바뀐 결과까지 15분마다 쌓으면 저장소가 끝없이 커집니다.
변화가 없어도 화면은 늘 새 결과로 배포하고, 기록은 한 시간에 한 번 남깁니다."""
import json, subprocess, sys
from datetime import datetime


def old(name):
    return json.loads(subprocess.run(["git", "show", f"HEAD:public/data/{name}.json"], capture_output=True, check=True).stdout)


def core(d):
    return [{k: ([{a: b for a, b in u.items() if a != "applied"} for u in v] if k == "units" else v) for k, v in n.items() if k not in ("checked", "checks")} for n in d["notices"]]


def changed(a, b, was, at):
    return core(a) != core(b) or (datetime.fromisoformat(at) - datetime.fromisoformat(was)).total_seconds() >= 55 * 60


if __name__ == "__main__":
    new = lambda name: json.load(open(f"public/data/{name}.json", encoding="utf-8"))
    try:
        yes = any(old(n) != new(n) for n in ("trades", "geo", "complexes")) or changed(old("notices"), new("notices"), old("status")["at"], new("status")["at"]) or old("status").get("alarm") != new("status").get("alarm")
    except Exception as e:
        print("비교하지 못해 그대로 기록:", type(e).__name__)
        yes = True
    print("기록함" if yes else "바뀐 공고가 없어 기록은 건너뜀(화면은 새로 배포)")
    sys.exit(0 if yes else 1)
