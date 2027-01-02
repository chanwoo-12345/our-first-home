"""배포 직전에 화면 파일 이름 뒤에 내용으로 만든 번호를 붙입니다. 카카오톡처럼 옛 파일을 오래 붙들고 있는 앱에서도 바뀐 화면이 바로 보이게 합니다.
번호는 화면 파일이 바뀔 때만 달라지고, 공고가 새로 들어온 것만으로는 달라지지 않습니다."""
import hashlib
import json
import os
import re
import sys

FILES = ("style.css", "calc.js", "content.js", "app.js")


def stamp(d):
    page = os.path.join(d, "index.html")
    with open(page, encoding="utf-8") as f:
        html = re.sub(r'((?:href|src)="(?:style\.css|calc\.js|content\.js|app\.js))\?v=\w+"', r'\1"', f.read())
    h = hashlib.sha256(html.encode())
    for name in FILES:
        with open(os.path.join(d, name), "rb") as f:
            h.update(f.read())
    v = h.hexdigest()[:10]
    for name in FILES:
        if f'="{name}"' not in html:
            raise SystemExit(f"index.html에 {name}이 없습니다")
        html = html.replace(f'="{name}"', f'="{name}?v={v}"')
    with open(page, "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(d, "version.json"), "w", encoding="utf-8") as f:
        json.dump({"v": v}, f)
    return v


if __name__ == "__main__":
    print("화면 번호", stamp(sys.argv[1]))
