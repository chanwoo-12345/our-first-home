"""첨부파일 읽기: xlsx·xls·pdf·hwpx·hwp → (표에서 읽은 주택, 본문 텍스트)."""
import io, re, struct, zipfile, zlib
import xml.etree.ElementTree as ET
from .units import table_units

MAX = 25 * 1024 * 1024


def _xlsx(b):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True, read_only=False)
    units, text = [], []
    for ws in wb.worksheets:
        rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c not in (None, "") for c in r)]
        units += table_units(rows, ws.title)
        text += [" ".join(str(c) for c in r if c is not None) for r in rows[:6]]
    return units, "\n".join(text)


def _xls(b):
    import xlrd
    units = []
    for ws in xlrd.open_workbook(file_contents=b).sheets():
        units += table_units([ws.row_values(i) for i in range(ws.nrows)], ws.name)
    return units, ""


def _pdf(b):
    import pdfplumber
    units, text = [], []
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        for p in pdf.pages[:40]:
            t = p.extract_text() or ""
            text.append(t)
            if re.search(r"보증금|소재지|주소|주택형|공급호수", t):
                for tb in p.extract_tables():
                    units += table_units([[re.sub(r"\s+", " ", c) if c else c for c in r] for r in tb], t[:1500])
    return units, "\n".join(text)


def _local(e):
    return e.tag.rsplit("}", 1)[-1]


def _hwpx(b):
    units, text = [], []
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names = sorted(n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n))
        if sum(z.getinfo(n).file_size for n in names) > 80 * 1024 * 1024:
            raise ValueError("문서가 너무 큼")
        for n in names:
            root = ET.fromstring(z.read(n))
            for p in root.iter():
                if _local(p) == "p":
                    s = "".join(t.text or "" for t in p.iter() if _local(t) == "t")
                    if s.strip():
                        text.append(s.strip())
            for tb in root.iter():
                if _local(tb) != "tbl":
                    continue
                rows = []
                for tr in (c for c in tb if _local(c) == "tr"):
                    row = {}
                    for tc in (c for c in tr if _local(c) == "tc"):
                        at = next((int(a.get("colAddr", 0)) for a in tc if _local(a) == "cellAddr"), len(row))
                        row[at] = "".join(t.text or "" for t in tc.iter() if _local(t) == "t").strip()
                    rows.append([row.get(i) for i in range(max(row, default=-1) + 1)])
                units += table_units(rows, " ".join(text[-3:]))
    return units, "\n".join(text)


def _hwp(b):
    """HWP 5.0 본문 문단 텍스트. 표 구조는 복원하지 않으므로 금액은 뽑지 않습니다."""
    import olefile
    o = olefile.OleFileIO(io.BytesIO(b))
    flags = struct.unpack("<I", o.openstream("FileHeader").read()[36:40])[0]
    if flags & 2 or flags & 4:
        raise ValueError("암호화 또는 배포용 한글 문서")
    out = []
    for s in sorted(x for x in o.listdir() if x[0] == "BodyText"):
        d = o.openstream(s).read()
        d = zlib.decompressobj(-15).decompress(d, 60 * 1024 * 1024) if flags & 1 else d
        i = 0
        while i + 4 <= len(d):
            h = struct.unpack("<I", d[i:i + 4])[0]
            tag, size = h & 0x3FF, h >> 20
            i += 4
            if size == 0xFFF:
                size = struct.unpack("<I", d[i:i + 4])[0]
                i += 4
            if tag == 67:
                out.append(_hwp_para(d[i:i + size]))
            i += size
    return [], "\n".join(x for x in out if x.strip())


def _hwp_para(b):
    s, i = [], 0
    while i + 2 <= len(b):
        c = struct.unpack("<H", b[i:i + 2])[0]
        if c in (0, 10, 13) or 24 <= c <= 31:
            s.append(" ")
            i += 2
        elif c < 32:
            i += 16
        else:
            s.append(b[i:i + 2].decode("utf-16-le", "ignore"))
            i += 2
    return "".join(s)


READERS = {"xlsx": _xlsx, "xls": _xls, "pdf": _pdf, "hwpx": _hwpx, "hwp": _hwp}


def read(name, data):
    ext = name.lower().rsplit(".", 1)[-1]
    if ext not in READERS:
        raise ValueError("읽을 수 없는 형식")
    if len(data) > MAX:
        raise ValueError("25MB 초과 파일")
    return READERS[ext](data)


def sentences(text):
    """예비신혼부부·혼인 증빙과 직접 관련된 공고문 문장만 짧게 골라 둡니다(해석하지 않음)."""
    out = []
    for s in re.split(r"(?<=[.다])\s+|\n|[•▪■※]", text or ""):
        s = re.sub(r"\s+", " ", s).strip(" -·")
        s = re.sub(r"\s*\d+\s*(순위|-\s*\d+\.?|\.)$", "", s)
        if 12 <= len(s) <= 170 and re.search(r"예비\s*신혼부부|혼인신고|혼인관계증명서|혼인\s*사실", s) and s not in out:
            out.append(s)
    out.sort(key=lambda s: not re.search(r"(까지|전일|이내).*(혼인|증명)|혼인.*(까지|전일|이내)", s))
    return out[:4]
