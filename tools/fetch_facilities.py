#!/usr/bin/env python3
"""장난감도서관·동네 도서관·동네 공원 수집 → docs/toy-libraries.json, libraries.json, parks.json.

    python tools/fetch_facilities.py --out docs

전부 인증키 없이 받는 공개 파일이다(공공데이터포털 파일·표준데이터, 서울 열린데이터광장 XLSX).
원본 하나가 실패하거나, 비었거나, 이전의 절반 미만으로 줄면 그 원본은 이전 지점을 그대로 둔다. 지점이 바뀌지 않았으면 파일을 쓰지 않는다.
출처에 없는 값은 만들지 않는다. 사람이 확인한 것(서울 장난감도서관 주소, 어린이자료실)은 data/ 의 파일에 근거 주소와 함께 둔다.
"""
import argparse
import csv
import hashlib
import http.cookiejar
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date

ROOT = os.path.join(os.path.dirname(__file__), "..")
PORTAL = "https://www.data.go.kr"
MIN_KEEP_RATIO = 0.5


class SourceError(Exception):
    pass


# ---------------------------------------------------------------- 공통

SIDO = {"서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전", "울산": "울산", "세종": "세종", "경기": "경기",
        "강원": "강원", "충청북": "충북", "충청남": "충남", "충북": "충북", "충남": "충남", "전북": "전북", "전라북": "전북",
        "전남광주": "전남광주", "전라남": "전남", "전남": "전남", "경상북": "경북", "경상남": "경남", "경북": "경북", "경남": "경남", "제주": "제주"}


def region_of(address):
    """주소 앞 두 낱말 → (짧은 시도 이름, 시군구). 시도를 모르면 ("", "")."""
    words = (address or "").split()
    if not words:
        return "", ""
    # "전남광주"가 "전남"보다, "광주광역시"가 "광주"로 먼저 맞도록 긴 이름부터 본다
    sido = next((SIDO[k] for k in sorted(SIDO, key=len, reverse=True) if words[0].startswith(k)), "")
    if not sido:
        return "", ""
    second = words[1] if len(words) > 1 else ""
    if second and second[-1] in "시군구":
        return sido, second
    stuck = re.match(r"(.{1,4}?[시군구])(?=.+[동로길리면읍])", second)      # "강서구염창동"처럼 붙여 쓴 주소
    return sido, stuck[1] if stuck else ""


def short_id(*parts):
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]


def squash(text):
    return re.sub(r"[\s·․.\-()]", "", text or "")


def coords(lat, lng):
    try:
        la, ln = float(lat), float(lng)
    except (TypeError, ValueError):
        return {}
    if not (33.0 <= la <= 39.0 and 124.0 <= ln <= 132.0):
        return {}
    return {"lat": round(la, 6), "lng": round(ln, 6)}


def compact(item):
    """빈 값은 싣지 않는다."""
    return {k: v for k, v in item.items() if v not in (None, "", [], False)}


def web_url(text):
    t = (text or "").strip()
    if t.startswith(("http://", "https://")):
        return t
    return "https://" + t if t.startswith("www.") else ""


def clean(text):
    return re.sub(r"\s+", " ", (text or "").replace("+", "·")).strip()


# ---------------------------------------------------------------- 공원

# 표기 → 화면에 보일 이름. 여기에 없는 낱말(놀이터·놀이시설·보호대·포장 등)은 놀이기구로 보지 않는다
EQUIPMENT = {
    "조합놀이대": "조합놀이대", "조합놀이": "조합놀이대", "조합놀이기구": "조합놀이대", "조합놀이시설": "조합놀이대",
    "그네": "그네", "미끄럼틀": "미끄럼틀", "미끄럼대": "미끄럼틀", "시소": "시소",
    "흔들놀이기구": "흔들놀이기구", "흔들놀이": "흔들놀이기구", "흔들놀이대": "흔들놀이기구", "흔들말": "흔들놀이기구", "흔들기구": "흔들놀이기구",
    "회전놀이기구": "회전놀이기구", "회전놀이": "회전놀이기구", "회전놀이대": "회전놀이기구", "회전무대": "회전놀이기구",
    "정글짐": "정글짐", "오르는기구": "오르는 기구", "건너는기구": "건너는 기구", "공중놀이기구": "공중놀이기구", "짚라인": "짚라인",
}
EQUIPMENT_ORDER = list(dict.fromkeys(EQUIPMENT.values()))


def equipment(text):
    found = set()
    for token in re.split(r"[+,/·、ㆍ\s]+", re.sub(r"\([^)]*\)", "", text or "")):
        token = re.sub(r"^\d+[.)]", "", token)
        token = re.sub(r"(외\d*종?|등|\d+(개소|개|식|조|대|기|종|EA|ea)?)+$", "", token)
        if token in EQUIPMENT:
            found.add(EQUIPMENT[token])
    return [name for name in EQUIPMENT_ORDER if name in found]


def parse_parks(rows):
    items, used = [], set()
    for r in rows:
        name = (r.get("공원명") or "").strip()
        address = (r.get("소재지도로명주소") or "").strip() or (r.get("소재지지번주소") or "").strip()
        if not name or not address:
            continue
        kind = (r.get("공원구분") or "").strip()
        if "공원" not in name and kind.endswith("공원"):      # 원본에 "연희"처럼만 적힌 곳
            name = "%s %s" % (name, kind)
        key = "park-%s-%s" % (r.get("제공기관코드", ""), r.get("관리번호", ""))
        if key in used:
            key += "-" + short_id(name, address)[:6]
        if key in used:
            continue
        used.add(key)
        sido, sigungu = region_of(address)
        play = equipment(r.get("공원보유시설(유희시설)"))
        convenience = clean(r.get("공원보유시설(편익시설)"))
        items.append(compact(dict(
            id=key, name=name, kind=kind, sido=sido, sigungu=sigungu, address=address,
            child="놀이기구" if play else "", tags=play,
            info=[["편익시설", convenience]] if convenience else [],
            date=r.get("데이터기준일자"), source="parks", **coords(r.get("위도"), r.get("경도")),
        )))
    return items


# ---------------------------------------------------------------- 도서관

OPEN_LIBRARY_KINDS = {"공공도서관", "작은도서관", "어린이도서관"}


def hours(r, prefix):
    start, end = (r.get(prefix + "운영시작시각") or "").strip(), (r.get(prefix + "운영종료시각") or "").strip()
    if not start or not end or start == end:          # 00:00~00:00 은 "적지 않음"이다
        return ""
    return "%s~%s" % (start, end)


def parse_libraries(rows, verified):
    """[verified]: 공식 홈페이지에서 어린이자료실·어린이 전용을 확인한 목록(data/library-children.json)."""
    checked = {(squash(v["name"]), v["sigungu"]): v for v in verified}
    newest = {}
    for r in rows:
        if r.get("도서관유형") not in OPEN_LIBRARY_KINDS:
            continue
        name = (r.get("도서관명") or "").strip()
        address = (r.get("소재지도로명주소") or "").strip()
        if not name or not address:
            continue
        key = (squash(name), squash(address))
        if key not in newest or (r.get("데이터기준일자") or "") > (newest[key].get("데이터기준일자") or ""):
            newest[key] = r
    items, used = [], set()
    for r in newest.values():
        name = r["도서관명"].strip()
        address = r["소재지도로명주소"].strip()
        sido, sigungu = region_of(address)
        if not sido:
            sido, sigungu = region_of("%s %s" % (r.get("시도명", ""), r.get("시군구명", "")))
        key = "lib-" + short_id(r.get("제공기관코드", ""), squash(name))
        if key in used:
            key += "-" + short_id(squash(address))[:6]
        used.add(key)
        info = [[label, value] for label, value in (
            ("평일", hours(r, "평일")), ("토요일", hours(r, "토요일")), ("공휴일", hours(r, "공휴일")), ("휴관", clean(r.get("휴관일")))) if value]
        v = checked.get((squash(name), sigungu))
        child = ""
        if r.get("도서관유형") == "어린이도서관" or "어린이도서관" in squash(name):
            child = "어린이 전용"
        extra = {}
        if v:
            child = "어린이 전용" if v["child"] == "only" else "어린이자료실"
            if v.get("floor"):
                info.append(["어린이자료실" if v["child"] == "room" else "위치", v["floor"]])
            if v.get("hours"):
                info.append(["어린이자료실 운영", v["hours"]])
            extra = {"evidence": v["evidence"], "checkedAt": v["checkedAt"]}
        items.append(compact(dict(
            id=key, name=name, kind=r["도서관유형"], sido=sido, sigungu=sigungu, address=address, child=child, info=info,
            tel=(r.get("도서관전화번호") or "").strip(), url=web_url(r.get("홈페이지주소")), date=r.get("데이터기준일자"), source="libraries",
            **extra, **coords(r.get("위도"), r.get("경도")),
        )))
    return items


# ---------------------------------------------------------------- 장난감도서관

# 원본마다 열 이름이 다르다. name·address 는 반드시 있어야 한다
TOY_FILES = {
    "gyeongbuk": dict(pk="15147156", org="경상북도", name="장난감도서관명", address="주소", tel="전화번호"),
    "suwon": dict(pk="15127372", org="경기도 수원시", prefix="수원시 ", name="장난감도서관명", address="도로명주소", tel="전화번호", date="데이터기준일자",
                  info=[("운영", "대여가능시간"), ("대여 요금", "대여금액"), ("대여 기간", "대여기간")]),
    "yangju": dict(pk="15098556", org="경기도 양주시", name="장난감도서관 지점", prefix="양주시 ", address="소재지주소", tel="전화번호", date="데이터기준일자",
                   info=[("운영 요일", "운영요일"), ("운영 시작", "운영시작시간"), ("운영 종료", "운영종료시간"), ("대상", "대상자"), ("연회비(원)", "연회비")]),
    "yangcheon": dict(pk="15089904", org="서울특별시 양천구", name="명칭", address="도로명", tel="전화번호", date="데이터기준일",
                      info=[("운영", "대여가능시간"), ("대여 요금", "대여금액"), ("대여 기간", "대여기간")]),
    "gyeyang": dict(pk="15117131", org="인천광역시 계양구", prefix="도담도담장난감월드 ", name="지점명", address="위치", tel="연락처", date="데이터기준일"),
    "namdong": dict(pk="15090847", org="인천광역시 남동구", prefix="도담도담 장난감월드 ", name="시설명", address="위치", tel="전화번호", date="데이터기준일자",
                    info=[("이용일", "이용일"), ("휴관", "휴관일")]),
    "gwangyang": dict(pk="15174318", org="광양시", name="장난감도서관명", address="소재지도로명주소", tel="도서관 전화번호", date="데이터기준일자",
                      info=[("평일 시작", "평일이용시작시각"), ("평일 종료", "평일이용종료시각"), ("휴관", "휴관일")]),
    "gwangju-namgu": dict(pk="15139078", org="광주광역시 남구", name="시설명", address="소재지", tel="전화번호", date="데이터기준일자",
                          info=[("운영", "운영시간"), ("휴관", "휴관일")]),
}


def parse_toy_rows(source, rows):
    spec = TOY_FILES[source]
    header = [h.strip() for h in rows[0]] if rows else []
    for need in (spec["name"], spec["address"]):
        if need not in header:
            raise SourceError("필수 열이 없다: " + need)
    items = []
    for cells in rows[1:]:
        r = {h: (cells[i].strip() if i < len(cells) else "") for i, h in enumerate(header)}
        name, address = clean(r.get(spec["name"])), re.sub(r"\s+", " ", r.get(spec["address"], "")).strip()
        if not name or not address:
            continue
        sido, sigungu = region_of(address)
        info = [[label, clean(r.get(col))] for label, col in spec.get("info", []) if clean(r.get(col))]
        note = re.search(r"\(([^()]*(공사|휴관|이전|재개관)[^()]*)\)", name)
        if note:
            name = name.replace(note[0], "").strip()
            info.insert(0, ["안내", note[1]])
        prefix = spec.get("prefix", "")
        if prefix and prefix.split()[0] not in name:
            name = prefix + name
        items.append(compact(dict(
            id="toy-%s-%s" % (source, short_id(squash(name))), name=name, sido=sido, sigungu=sigungu, address=address,
            tel=r.get(spec.get("tel", ""), ""), info=info, date=r.get(spec.get("date", ""), ""), source=source,
        )))
    return items


def parse_seoul(rows, addresses):
    """서울 XLSX 에는 주소가 없어, 공식 홈페이지에서 확인한 [addresses] 가 있는 지점만 싣는다. → (지점, 주소를 못 확인한 이름)
    서울형 키즈카페는 키즈카페 메뉴에, 양천구는 주소가 있는 양천구 파일에 있으므로 뺀다."""
    known = {(a["district"], squash(a["name"])): a for a in addresses}
    items, missing, district = [], [], ""
    for cells in rows:
        cells = [(c or "").strip() for c in cells] + [""] * 7
        if not cells[0].isdigit():
            continue
        if cells[1]:
            district = re.sub(r"\(.*|\s", "", cells[1])
        name, tel = re.sub(r"\s+", " ", cells[2]), cells[3]
        if district == "양천구" or "키즈카페" in name:
            continue
        a = known.get((district, squash(name)))
        if not a:
            missing.append("%s %s" % (district, name))
            continue
        if re.match(r"\d{3,4}-\d{4}", tel):
            tel = "02-" + tel
        link = next((c for c in cells[4:] if c.startswith("http")), "")
        items.append(compact(dict(
            id="toy-seoul-" + short_id(district, squash(name)), name=name, sido="서울", sigungu=district, address=a["address"],
            tel=tel, url=link or a["evidence"], evidence=a["evidence"], checkedAt=a.get("checkedAt"), source="seoul",
        )))
    if not items and not missing:
        raise SourceError("서울 파일에서 지점을 찾지 못했다")
    return items, missing


# ---------------------------------------------------------------- 받기

def opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def fetch(op, url, data=None, referer=PORTAL, wait=20):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                 headers={"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest", "Referer": referer})
    for left in (2, 1, 0):
        try:
            with op.open(req, timeout=120) as r:
                return r.read()
        except OSError:      # 접속 실패·시간 초과. GitHub 에서 공공데이터포털 접속이 가끔 안 된다
            if not left:
                raise
            time.sleep(wait)


def download_file(pk):
    """파일데이터: 화면의 다운로드 단추와 같은 순서. 자동등록방지를 요구하면 받지 않는다. → (내용, 파일 이름의 날짜)"""
    op = opener()
    page = "%s/data/%s/fileData.do" % (PORTAL, pk)
    m = re.search(r"fn_fileDataDown\('(\d+)', '([^']*)', '([^']*)',\s*'([^']*)'", fetch(op, page).decode("utf-8"))
    if not m:
        raise SourceError("다운로드 단추를 찾지 못했다")
    q = {"publicDataPk": m[1], "publicDataDetailPk": m[2], "atchFileId": m[3], "fileDetailSn": m[4], "publicDataTyCode": "PR0051"}
    info = json.loads(fetch(op, PORTAL + "/tcs/dss/selectFileDataDownload.do?" + urllib.parse.urlencode(q), referer=page))
    if info.get("status") is not True:
        raise SourceError("다운로드 정보를 받지 못했다")
    key = {"atchFileId": info["atchFileId"], "fileDetailSn": info["fileDetailSn"]}
    if json.loads(fetch(op, PORTAL + "/cmm/cmm/check-limit.json", key, referer=page)).get("needCaptcha"):
        raise SourceError("자동등록방지를 요구해 받지 않았다")
    body = fetch(op, PORTAL + "/cmm/cmm/fileDownload.do?" + urllib.parse.urlencode(key), referer=page)
    stamp = re.search(r"_(\d{4})(\d{2})(\d{2})$", info["dataSetFileDetailInfo"].get("dataNm", ""))
    return body, "-".join(stamp.groups()) if stamp else ""


def read_csv(body):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return list(csv.reader(io.StringIO(body.decode(enc))))
        except UnicodeDecodeError:
            pass
    raise SourceError("글자 인코딩을 알 수 없다")


def read_xlsx(body):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    z = zipfile.ZipFile(io.BytesIO(body))
    shared = ["".join(t.text or "" for t in si.iter(ns + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(ns + "si")]
    rows = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(ns + "row"):
        cells = {}
        for c in row.findall(ns + "c"):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r"))[0]:
                col = col * 26 + ord(ch) - 64
            v = c.find(ns + "v")
            if v is not None:
                cells[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
        # B열부터가 표다(A열은 비어 있다)
        if cells:
            rows.append([cells.get(i, "") for i in range(2, max(cells) + 1)])
    return rows


SEOUL_PAGE = "https://data.seoul.go.kr/dataList/OA-21722/F/1/datasetView.do"


def download_seoul():
    """서울 열린데이터광장의 가장 새 XLSX(목록 맨 위). → (내용, 기준 월)"""
    op = opener()
    page = fetch(op, SEOUL_PAGE).decode("utf-8", "replace")
    m = re.search(r'title="([^"]*\((\d\d)\.(\d{1,2})\.[^"]*\.xlsx)" onclick="javascript:downloadFile\(\'(\d+)\'\)', page)
    if not m:
        raise SourceError("서울 파일 목록을 읽지 못했다")
    body = fetch(op, "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false",
                 {"infId": "OA-21722", "seq": m[4], "infSeq": "1"}, referer=SEOUL_PAGE)
    if body[:2] != b"PK":
        raise SourceError("받은 것이 엑셀 파일이 아니다")
    return body, "20%s-%02d" % (m[2], int(m[3]))


def download_standard(pk):
    """전국 표준데이터: 화면의 CSV 다운로드 단추가 쓰는 JSON 을 쪽 단위로 받는다."""
    op = opener()
    page = "%s/data/%s/standard.do" % (PORTAL, pk)
    fetch(op, page)
    head = json.loads(fetch(op, "%s/download/columList.json?pk=%s&ext=CSV" % (PORTAL, pk), referer=page))
    total, table, cols = head["totalCount"], head["tableVO"]["svcTableNm"], head["tableVO"]["colNmList"]
    names = {c["columCode"]: c["columNm"] for c in head["columList"]}
    rows = []
    for n in range(1, (total + 9999) // 10000 + 1):
        q = urllib.parse.urlencode({"publicDataPk": pk, "colNmList": cols, "totalCount": total, "svcTableNm": table, "perPage": 10000, "page": n}, doseq=True)
        rows += [{names[k]: ("" if v is None else str(v)) for k, v in r.items() if k in names}
                 for r in json.loads(fetch(op, PORTAL + "/download/standard.json?" + q, referer=page))]
    if len(rows) < total:
        raise SourceError("%d건 중 %d건만 받았다" % (total, len(rows)))
    return rows


# ---------------------------------------------------------------- 합치기·쓰기

def merge(old, fresh, today):
    """[fresh]: 원본 id → (원본 설명, 지점 목록) 또는 SourceError. → (새 파일 내용 또는 바뀐 게 없으면 None, 원본별 결과)"""
    old_items = {}
    for item in (old or {}).get("items", []):
        old_items.setdefault(item["source"], []).append(item)
    old_sources = {s["id"]: s for s in (old or {}).get("sources", [])}
    sources, items, report = [], [], {}
    for sid, result in fresh.items():
        before = old_items.get(sid, [])
        error = result if isinstance(result, SourceError) else None
        if not error and (not result[1] or len(result[1]) < len(before) * MIN_KEEP_RATIO):
            error = SourceError("지점이 %d곳에서 %d곳으로 줄었다" % (len(before), len(result[1])))
        if error:
            report[sid] = "실패: %s (이전 %d곳 유지)" % (error, len(before))
            if before:
                sources.append(old_sources[sid])
                items += before
            continue
        sources.append(result[0])
        items += result[1]
        was = {i["id"]: i for i in before}
        now = {i["id"]: i for i in result[1]}
        report[sid] = "%d곳 (신규 %d, 수정 %d, 빠짐 %d)" % (
            len(now), len(now.keys() - was.keys()), sum(1 for k in now.keys() & was.keys() if now[k] != was[k]), len(was.keys() - now.keys()))
    if not items:
        raise SourceError("실을 지점이 없다: %s" % report)
    items.sort(key=lambda i: i["id"])
    if old and sorted(old.get("items", []), key=lambda i: i["id"]) == items:
        return None, report
    return {"schemaVersion": 1, "generatedAt": today, "sources": sources, "items": items}, report


def source(sid, name, org, url, base):
    return {"id": sid, "name": name, "organization": org, "url": url, "baseDate": base}


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fp:
        return json.load(fp)


def attempt(fn):
    try:
        return fn()
    except SourceError as e:
        return e
    except Exception as e:                       # 원본 하나가 어떤 식으로 깨져도 다른 원본은 계속한다
        return SourceError("%s: %s" % (type(e).__name__, e))


def collect_toys():
    def one(sid):
        spec = TOY_FILES[sid]
        body, stamp = download_file(spec["pk"])
        items = parse_toy_rows(sid, read_csv(body))
        base = stamp or max((i.get("date", "") for i in items), default="")
        return source(sid, spec["org"] + " 장난감도서관 현황", spec["org"], "%s/data/%s/fileData.do" % (PORTAL, spec["pk"]), base), items

    def seoul():
        body, base = download_seoul()
        addresses = load_json(os.path.join(ROOT, "data", "toy-addresses.json"), {"items": []})["items"]
        items, missing = parse_seoul(read_xlsx(body), addresses)
        print("서울: 주소를 확인하지 못해 뺀 곳 %d: %s" % (len(missing), ", ".join(missing)))
        return source("seoul", "서울시 및 자치구 장난감도서관 운영 현황", "서울특별시", SEOUL_PAGE, base), items

    fresh = {sid: attempt(lambda s=sid: one(s)) for sid in TOY_FILES}
    fresh["seoul"] = attempt(seoul)
    return fresh


def collect_standard(sid, pk, name, parse):
    def run():
        items = parse(download_standard(pk))
        base = max((i.get("date", "") for i in items), default="")
        return source(sid, name, "행정안전부 · 지방자치단체", "%s/data/%s/standard.do" % (PORTAL, pk), base), items
    return {sid: attempt(run)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=os.path.join(ROOT, "docs"))
    p.add_argument("--only", choices=["toys", "libraries", "parks"])
    args = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    verified = load_json(os.path.join(ROOT, "data", "library-children.json"), {"items": []})["items"]
    jobs = {
        "toys": ("toy-libraries.json", collect_toys),
        "libraries": ("libraries.json", lambda: collect_standard("libraries", "15013109", "전국도서관표준데이터", lambda r: parse_libraries(r, verified))),
        "parks": ("parks.json", lambda: collect_standard("parks", "15012890", "전국도시공원정보표준데이터", parse_parks)),
    }
    failed = False
    for key, (file, collect) in jobs.items():
        if args.only and key != args.only:
            continue
        path = os.path.join(args.out, file)
        try:
            data, report = merge(load_json(path, None), collect(), date.today().isoformat())
        except SourceError as e:
            print("%s: 실패 — %s" % (file, e))
            failed = True
            continue
        for sid, line in report.items():
            print("%s / %s: %s" % (file, sid, line))
            failed = failed or line.startswith("실패")
        if data is None:
            print(file, "변경 없음")
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as fp:
            json.dump(data, fp, ensure_ascii=False, separators=(",", ":"))
            fp.write("\n")
        print(file, "저장", len(data["items"]), "곳", os.path.getsize(path), "바이트")
    # 일부 원본이 실패해도 성공한 것은 저장했다. 종료 코드로 실패를 알린다
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
