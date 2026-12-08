"""제휴 링크 모듈 단위 테스트 (네트워크·브라우저 없이 도는 부분).

- 브랜드 커넥트: 응답 JSON 에서 상품 목록 고르기, 제휴 링크 뽑기, 숫자 정리, 화면 글자 대체 파싱
- 인포크링크: 공개 JSON 블록 정리(번호·이미지 주소), 번호/제목으로 블록 찾기, 입력 검사

실행: python tools/test_affiliate.py
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import inpock
from modules import naver_brand_connect as bc

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


# ---------------------------------------------------------------- 브랜드 커넥트: 숫자
check("가격 '12,900원'", bc._num("12,900원") == 12900)
check("수수료 '7.5%'", bc._num("7.5%") == 7.5)
check("빈 값", bc._num("") is None and bc._num(None) is None)
check("이미 숫자", bc._num(3900) == 3900)

# ---------------------------------------------------------------- 상품 목록 고르기
payload = {
    "result": {
        "totalCount": 492,
        "products": [
            {"productId": 1234567890, "productName": "루메나 벽걸이 온풍기 WARMER FRAME",
             "salePrice": 125000, "originalPrice": 189000, "commissionRate": 3.0,
             "expectedProfit": 3750, "brandName": "루메나", "mallName": "루메나공식",
             "imageUrl": "https://img/1.jpg"},
            {"productId": 987654321, "productName": "김서림방지 코팅제 안티포그 120ml",
             "salePrice": "9,400원", "commissionRate": "4%", "brandName": "더클래스"},
        ],
        "banners": [{"title": "광고", "price": 0}],
    }
}
rows, source = bc.pick_products([("https://api/.../search", payload)])
check("상품 2개", len(rows) == 2, len(rows))
check("이름", rows[0]["name"].startswith("루메나"), rows[0]["name"])
check("가격", rows[0]["price"] == 125000)
check("수수료", rows[0]["commission_rate"] == 3.0)
check("예상 수익", rows[0]["expected_profit"] == 3750)
check("브랜드", rows[0]["brand"] == "루메나")
check("id 문자열", rows[0]["id"] == "1234567890")
check("문자열 가격·수수료", rows[1]["price"] == 9400 and rows[1]["commission_rate"] == 4.0)
check("출처", source == "https://api/.../search", source)

# 목록이 여러 개면 '상품처럼 보이는' 큰 목록을 고릅니다 (배너 목록에 속지 않기)
messy = {"a": [{"name": "배너", "price": 0}], "b": {"deep": {"list": [
    {"goodsName": f"상품{i}", "salePrice": 1000 + i, "feeRate": 5} for i in range(7)]}}}
rows2, _ = bc.pick_products([("x", messy)])
check("큰 목록 선택", len(rows2) == 7, len(rows2))
check("goodsName 인식", rows2[0]["name"] == "상품0")
check("feeRate 인식", rows2[0]["commission_rate"] == 5)

check("상품 없으면 빈 목록", bc.pick_products([("x", {"foo": [{"a": 1}, {"b": 2}]})])[0] == [])

# ---------------------------------------------------------------- 제휴 링크 뽑기
resp = {"data": {"shortUrl": "https://naver.me/G1aBcD2e", "productUrl": "https://smartstore.naver.com/x"}}
check("naver.me", bc.extract_links(resp) == ["https://naver.me/G1aBcD2e"], bc.extract_links(resp))
check("링크 없음", bc.extract_links({"a": "그냥 글"}) == [])
check("NaPm 링크", bc.extract_links(
    {"u": "https://search.shopping.naver.com/catalog/1?NaPm=ct%3Dabc%7Cci%3Dxyz"})
    == ["https://search.shopping.naver.com/catalog/1?NaPm=ct%3Dabc%7Cci%3Dxyz"])
check("중복 제거", bc.extract_links([{"a": "https://naver.me/AAA"}, {"b": "https://naver.me/AAA"}])
      == ["https://naver.me/AAA"])

# ---------------------------------------------------------------- 상품 카드 글자 파싱
card = ("수수료 7% 판매가 3,499,000원 할인율 2% 할인가 3,419,000 원 "
        "삼성 비스포크 AI콤보 WD80H25THY 오토오픈도어 세탁25kg 건조18kg 5 리뷰 8")
row = bc.parse_card_text(card)
check("카드 수수료", row["commission_rate"] == 7.0)
check("카드 판매가", row["list_price"] == 3499000)
check("카드 할인가", row["price"] == 3419000)
check("카드 이름", row["name"] == "삼성 비스포크 AI콤보 WD80H25THY 오토오픈도어 세탁25kg 건조18kg", row["name"])

card2 = "수수료+ 수수료 5% 추가 3% 판매가 119,800원 할인율 54% 할인가 54,400 원 겨울 방한 장갑"
row2 = bc.parse_card_text(card2)
check("카드2 수수료", row2["commission_rate"] == 5.0)
check("카드2 이름", row2["name"] == "겨울 방한 장갑", row2["name"])

card3 = "수수료 8% 45,600 원 동국제약 센텔리안24 더 마데카크림 주름개선 보습 크림"
row3 = bc.parse_card_text(card3)
check("판매가 없이 금액만", row3["price"] == 45600 and row3["name"].startswith("동국제약"), row3)

check("상품 id 뽑기", bc.PRODUCT_ID_RE.search("/1020977189976384/affiliate/products/971168917702592").group(1)
      == "971168917702592")
check("스토어 주소는 상품 아님",
      bool(bc.PRODUCT_ID_RE.search("/1020977189976384/affiliate/products/store/805829534204896")) is False)

# ---------------------------------------------------------------- 인포크: 공개 JSON 정리
raw = {"id": 8724734, "block_type": "link", "title": "108 쿠팡 휴대용 점프스타터 (GOOLOO)",
       "url": "https://link.coupang.com/a/jjmLzHpW32", "image": "images/2026/12/8/a.webp",
       "style": "thumbnail", "is_open": True}
b = inpock.normalize_block(raw)
check("번호 추출", b["number"] == "108", b["number"])
check("이미지 절대주소", b["image"].startswith("https://link.inpock.co.kr/images/"), b["image"])
check("url", b["url"] == "https://link.coupang.com/a/jjmLzHpW32")
check("id", b["id"] == "8724734")

b2 = inpock.normalize_block({"id": 1, "title": "공지사항", "block_type": "text"})
check("번호 없음", b2["number"] == "")
check("108번 꼴도 번호로", inpock.normalize_block({"title": "108번 상품"})["number"] == "108")

# ---------------------------------------------------------------- 인포크: 찾기·입력 검사
SAMPLE = {"ok": True, "blocks": [
    inpock.normalize_block({"id": 1, "title": "104 쿠팡 루메나 온풍기", "url": "https://link.coupang.com/a/x"}),
    inpock.normalize_block({"id": 2, "title": "107 쿠팡 김서림방지", "url": "https://link.coupang.com/a/y"}),
]}
inpock.blocks = lambda handle_name="": SAMPLE     # 네트워크 대신 고정값
check("번호로 찾기", (inpock.find_block(number="107") or {}).get("id") == "2")
check("제목으로 찾기", (inpock.find_block(title="루메나") or {}).get("id") == "1")
check("없는 번호", inpock.find_block(number="999") is None)

res = inpock.update(number="999", url="https://naver.me/AAA", dry_run=True)
check("없는 블록은 실패로", res["ok"] is False and "찾지 못했" in res["message"], res)

try:
    inpock.update(number="104")
    check("빈 수정 거부", False)
except ValueError:
    check("빈 수정 거부", True)

for bad in ("ftp://x", "javascript:alert(1)", "그냥글자"):
    try:
        inpock.add("109 테스트", bad, dry_run=True)
        check(f"주소 검사 {bad}", False)
    except ValueError:
        check(f"주소 검사 {bad}", True)

try:
    inpock.add("", "https://naver.me/AAA", dry_run=True)
    check("빈 제목 거부", False)
except ValueError:
    check("빈 제목 거부", True)

# ---------------------------------------------------------------- 서버 라우트가 있는지 (소스 검사)
server_src = open(os.path.join(BASE, "server.py"), encoding="utf-8").read()
for route in ("/api/affiliate/naver/status", "/api/affiliate/naver/search", "/api/affiliate/naver/link",
              "/api/affiliate/naver/links", "/api/inpock/blocks", "/api/inpock/status",
              "/api/inpock/login", "/api/inpock/add", "/api/inpock/update"):
    check(f"라우트 {route}", f'"{route}"' in server_src)

print(f"\n{ok}개 통과")
