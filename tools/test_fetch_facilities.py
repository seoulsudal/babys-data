"""fetch_facilities.py 의 변환·병합 규칙 시험(네트워크 없음). python -m unittest discover -s tools -p "test_*.py" """
import io
import unittest
import urllib.error

import fetch_facilities as f


class RetryTest(unittest.TestCase):
    def flaky(self, failures):
        calls = []

        class Op:
            def open(self, req, timeout):
                calls.append(1)
                if len(calls) <= failures:
                    raise urllib.error.URLError("handshake timed out")
                return io.BytesIO(b"ok")

        return Op(), calls

    def test_접속이_안_되면_두_번까지_다시_해_본다(self):
        op, calls = self.flaky(2)
        self.assertEqual(b"ok", f.fetch(op, "https://example.invalid", wait=0))
        self.assertEqual(3, len(calls))

    def test_세_번_다_안_되면_실패한다(self):
        op, calls = self.flaky(3)
        with self.assertRaises(urllib.error.URLError):
            f.fetch(op, "https://example.invalid", wait=0)
        self.assertEqual(3, len(calls))


class RegionTest(unittest.TestCase):
    def test_주소에서_시도와_시군구를_뽑고_시도는_짧게_쓴다(self):
        self.assertEqual(("서울", "양천구"), f.region_of("서울특별시 양천구 지양로 37 (신월동)"))
        self.assertEqual(("경기", "수원시"), f.region_of("경기도 수원시 장안구 송정로24번길 47"))
        self.assertEqual(("전남광주", "광양시"), f.region_of("전남광주통합특별시 광양시 중동로 108"))
        self.assertEqual(("세종", ""), f.region_of("세종특별자치시 한누리대로 2130"))

    def test_시군구_뒤_띄어쓰기가_빠져도_읽는다(self):
        self.assertEqual(("서울", "강서구"), f.region_of("서울특별시 강서구염창동 309-1"))
        self.assertEqual(("강원", "춘천시"), f.region_of("강원특별자치도 춘천시중앙로 107번길 14"))
        self.assertEqual(("경북", ""), f.region_of("경상북도 후포삼율로 194-1"))

    def test_시도를_모르는_주소는_빈_값(self):
        self.assertEqual(("", ""), f.region_of("지양로 37"))


class PlaygroundTest(unittest.TestCase):
    def test_명시된_놀이기구만_같은_이름으로_모은다(self):
        text = "고무칩포장+그네+그네보호대+시소(4인용)+조합놀이대 2개소+흔들놀이+흔들말"
        self.assertEqual(["조합놀이대", "그네", "시소", "흔들놀이기구"], f.equipment(text))

    def test_놀이터라고만_적었거나_보호대_포장만_있으면_기구가_없다(self):
        self.assertEqual([], f.equipment("어린이놀이터"))
        self.assertEqual([], f.equipment("놀이시설+모래밭+고무매트포장+그네보호대"))
        self.assertEqual([], f.equipment(""))
        self.assertEqual([], f.equipment(None))

    def test_번호와_쉼표_표기도_읽는다(self):
        self.assertEqual(["그네", "미끄럼틀"], f.equipment("1.그네, 2.미끄럼틀 등"))


def park(no="1", name="새싹 어린이공원", play="그네", **extra):
    row = {"관리번호": no, "공원명": name, "공원구분": "어린이공원", "소재지도로명주소": "", "소재지지번주소": "경기도 평택시 시험동 1",
           "위도": "37.0", "경도": "127.0", "공원보유시설(유희시설)": play, "공원보유시설(편익시설)": "화장실", "데이터기준일자": "2026-01-01", "제공기관코드": "391"}
    row.update(extra)
    return row


class ParksTest(unittest.TestCase):
    def test_놀이기구가_있으면_어린이_놀이터_이름만_어린이공원이면_일반(self):
        items = f.parse_parks([park("1", play="그네+시소"), park("2", name="하늘 어린이공원", play="")])
        self.assertEqual([True, False], [bool(i.get("child")) for i in items])
        self.assertEqual(["그네", "시소"], items[0]["tags"])
        self.assertNotIn("tags", items[1])
        self.assertEqual("경기도 평택시 시험동 1", items[0]["address"])        # 도로명이 없으면 지번
        self.assertEqual((37.0, 127.0), (items[0]["lat"], items[0]["lng"]))

    def test_이름에_공원이_없으면_공원_구분을_붙인다(self):
        names = [i["name"] for i in f.parse_parks([park("1", name="연희"), park("2", name="새싹 어린이공원"), park("3", name="솔숲", 공원구분="기타")])]
        self.assertEqual(["연희 어린이공원", "새싹 어린이공원", "솔숲"], names)

    def test_번호는_관리번호로_만들고_겹치면_서로_다르게(self):
        a, b = f.parse_parks([park("7", name="가"), park("7", name="나")])
        self.assertNotEqual(a["id"], b["id"])
        again = f.parse_parks([park("7", name="가"), park("7", name="나")])
        self.assertEqual([a["id"], b["id"]], [i["id"] for i in again])

    def test_한국_밖_좌표는_버리고_지점은_남긴다(self):
        (item,) = f.parse_parks([park(위도="127.0", 경도="37.0")])
        self.assertNotIn("lat", item)


def library(name="가온도서관", kind="공공도서관", address="경기도 고양시 덕양구 시험로 1", **extra):
    row = {"도서관명": name, "도서관유형": kind, "소재지도로명주소": address, "위도": "37.6", "경도": "126.8", "시도명": "경기도", "시군구명": "고양시",
           "휴관일": "월요일", "평일운영시작시각": "09:00", "평일운영종료시각": "18:00", "토요일운영시작시각": "00:00", "토요일운영종료시각": "00:00",
           "공휴일운영시작시각": "", "공휴일운영종료시각": "", "도서관전화번호": "031-000-0000", "홈페이지주소": "www.example.go.kr", "데이터기준일자": "2026-01-01", "제공기관코드": "394"}
    row.update(extra)
    return row


class LibrariesTest(unittest.TestCase):
    def test_학교_대학_전문_장애인_도서관은_뺀다(self):
        items = f.parse_libraries([library(), library("나", "작은도서관"), library("다", "학교도서관"), library("라", "대학도서관"), library("마", "전문도서관"), library("바", "장애인도서관")], [])
        self.assertEqual(["가온도서관", "나"], [i["name"] for i in items])

    def test_어린이도서관은_전용_확인한_자료실은_자료실_나머지는_일반(self):
        verified = [{"name": "가온 도서관", "sigungu": "고양시", "child": "room", "floor": "1층", "evidence": "https://example.go.kr/a", "checkedAt": "2026-12-11"}]
        items = f.parse_libraries([library(), library("꿈나무어린이도서관", "공공도서관"), library("별빛", "어린이도서관"), library("어린이청소년센터 마루", "작은도서관")], verified)
        by = {i["name"]: i for i in items}
        self.assertEqual("어린이자료실", by["가온도서관"]["child"])
        self.assertEqual("1층", dict(by["가온도서관"]["info"])["어린이자료실"])
        self.assertEqual("https://example.go.kr/a", by["가온도서관"]["evidence"])
        self.assertEqual("어린이 전용", by["꿈나무어린이도서관"]["child"])
        self.assertEqual("어린이 전용", by["별빛"]["child"])
        self.assertNotIn("child", by["어린이청소년센터 마루"])

    def test_운영시간이_00_00이면_적지_않는다(self):
        (item,) = f.parse_libraries([library()], [])
        info = dict(item["info"])
        self.assertEqual("09:00~18:00", info["평일"])
        self.assertNotIn("토요일", info)
        self.assertEqual("https://www.example.go.kr", item["url"])

    def test_같은_이름과_주소는_기준일이_새로운_것_하나(self):
        items = f.parse_libraries([library(휴관일="화요일", 데이터기준일자="2025-01-01"), library(휴관일="수요일", 데이터기준일자="2026-05-01")], [])
        self.assertEqual(1, len(items))
        self.assertEqual("수요일", dict(items[0]["info"])["휴관"])

    def test_주소가_바뀌어도_번호는_그대로(self):
        (a,) = f.parse_libraries([library()], [])
        (b,) = f.parse_libraries([library(address="경기도 고양시 덕양구 새길 9")], [])
        self.assertEqual(a["id"], b["id"])


class ToysTest(unittest.TestCase):
    def test_원본마다_다른_열_이름을_읽는다(self):
        rows = [["연번", "시설명", "소재지", "전화번호", "운영시간", "휴관일", "장난감 보유 현황", "데이터기준일자"],
                ["1", "남구 구립 방젯골 장난감도서관", "광주광역시 남구 용대로183번길 13", "062-671-8400", "월+화 09:00~18:00", "공휴일", "525점", "2026-05-11"]]
        (item,) = f.parse_toy_rows("gwangju-namgu", rows)
        self.assertEqual(("남구 구립 방젯골 장난감도서관", "광주", "남구", "062-671-8400"), (item["name"], item["sido"], item["sigungu"], item["tel"]))
        self.assertEqual([["운영", "월·화 09:00~18:00"], ["휴관", "공휴일"]], item["info"])
        self.assertEqual("2026-05-11", item["date"])

    def test_필수_열이_없으면_실패한다(self):
        with self.assertRaises(f.SourceError):
            f.parse_toy_rows("gwangju-namgu", [["연번", "이름"], ["1", "가"]])

    def test_서울은_주소를_확인한_지점만_싣고_키즈카페와_양천은_뺀다(self):
        rows = [["", "제목"], ["연번", "자치구(개소수)", "명칭", "연락처"],
                ["1", "종로구(2)", "창신동장난감도서관", "766-0891", "o", "o", "https://example.org"],
                ["2", "", "명륜동장난감도서관", "735-0890", "o", "o"],
                ["3", "양천구(1)", "해누리장난감도서관", "6952-7989", "o", "-"],
                ["4", "동작구(1)", "서울형키즈카페 대방동점", "823-4587", "o", "o"]]
        addresses = [{"district": "종로구", "name": "창신동 장난감도서관", "address": "서울특별시 종로구 창신5길 65-4", "evidence": "https://example.org/a"},
                     {"district": "양천구", "name": "해누리장난감도서관", "address": "서울특별시 양천구 목동동로 81", "evidence": "x"},
                     {"district": "동작구", "name": "서울형키즈카페 대방동점", "address": "서울특별시 동작구 여의대방로36길 11", "evidence": "x"}]
        items, missing = f.parse_seoul(rows, addresses)
        self.assertEqual(["창신동장난감도서관"], [i["name"] for i in items])
        self.assertEqual("02-766-0891", items[0]["tel"])
        self.assertEqual("https://example.org", items[0]["url"])
        self.assertEqual(["종로구 명륜동장난감도서관"], missing)


class MergeTest(unittest.TestCase):
    old = {"schemaVersion": 1, "generatedAt": "2026-11-01", "sources": [{"id": "a", "baseDate": "2026-01"}, {"id": "b", "baseDate": "2026-01"}],
           "items": [{"id": "a1", "source": "a"}, {"id": "a2", "source": "a"}, {"id": "b1", "source": "b"}]}

    def fresh(self, **by):
        return {k: v if isinstance(v, f.SourceError) else ({"id": k, "baseDate": "2026-02"}, v) for k, v in by.items()}

    def test_실패한_원본은_이전_지점을_남기고_다른_원본은_바꾼다(self):
        data, report = f.merge(self.old, self.fresh(a=[{"id": "a9", "source": "a"}], b=f.SourceError("접속 실패")), "2026-12-01")
        self.assertEqual(["a9", "b1"], sorted(i["id"] for i in data["items"]))
        self.assertIn("실패", report["b"])

    def test_절반_미만으로_줄거나_비면_이전_것을_남긴다(self):
        data, report = f.merge(self.old, self.fresh(a=[], b=[{"id": "b2", "source": "b"}]), "2026-12-01")
        self.assertEqual(["a1", "a2", "b2"], sorted(i["id"] for i in data["items"]))
        self.assertIn("실패", report["a"])

    def test_지점이_같으면_생성일을_올리지_않는다(self):
        same = self.fresh(a=[{"id": "a1", "source": "a"}, {"id": "a2", "source": "a"}], b=[{"id": "b1", "source": "b"}])
        data, _ = f.merge(self.old, same, "2026-12-01")
        self.assertIsNone(data)

    def test_이전_파일이_없으면_새로_만든다(self):
        data, _ = f.merge(None, self.fresh(a=[{"id": "a1", "source": "a"}]), "2026-12-01")
        self.assertEqual("2026-12-01", data["generatedAt"])

    def test_이전_파일도_없는데_전부_실패하면_만들지_않는다(self):
        with self.assertRaises(f.SourceError):
            f.merge(None, self.fresh(a=f.SourceError("x")), "2026-12-01")


if __name__ == "__main__":
    unittest.main()
