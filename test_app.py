#!/usr/bin/env python3
"""남은날수 · 생활 D-day PWA · 자동 검증

    LD_LIBRARY_PATH=/workspace/.browserlibs/lib python3 test_app.py

검증 항목
  · PWA 자원(manifest·sw·아이콘)과 첫 화면 빈 상태
  · 메인 화면 1, 2, 3… 순번 · 임박순 정렬(D+N → 오늘! → D-1 …) · 큰 D-day 색상
  · 상단 요약(진행 중·오늘·내일·완료됨)과 진행 중/완료함 탭
  · 원터치 생활 프리셋 6종 · '며칠 뒤' 날짜 계산기(+1일 … +1달, 요일 표시)
  · 카드에서 바로 ✓ 완료 · +1일/+3일 미루기, 완료함 되돌리기·삭제
  · 카테고리 필터·검색·빈 결과 안내
  · 보관증 사진 크롭 모달(자동 맞춤·비율 칩·회전·드래그·원본/적용)과 900px JPEG 압축
  · JSON 내보내기/가져오기(사진 포함), 잘못된 파일 안내
  · 새로고침 유지 · 오프라인 실행 · 390/1280 가로 넘침 0 · 콘솔 오류 0
  · 스크린샷 downloads/days_left/01_home_390.png · 02_add_modal_390.png · 03_crop_modal_390.png
"""
import asyncio
import base64
import calendar
import io
import json
import os
import socket
import sys
import threading
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw
from playwright.async_api import async_playwright

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
SHOTS = os.path.join(ROOT, "downloads", "days_left")
FIX = os.path.join(BASE, ".dev", "fixtures")
TODAY = date.today()
WEEK = ["월", "화", "수", "목", "금", "토", "일"]  # date.weekday(): 월=0

PASS, FAIL, WARN, ERRORS, EXTERNAL = [], [], [], [], []


def check(name, cond, detail=""):
    if cond:
        PASS.append(name)
        print(f"  ✓ {name}")
    else:
        FAIL.append(f"{name} — {detail}")
        print(f"  ✗ {name} — {detail}")


def warn(name, detail=""):
    WARN.append(f"{name} — {detail}")
    print(f"  ! {name} — {detail}")


# ── 날짜 (app.js 와 같은 방식) ──────────────────────────
def iso(d):
    return d.isoformat()


def add_days(d, n):
    return d + timedelta(days=n)


def add_months(d, n):
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    last = calendar.monthrange(y, m)[1]
    return date(y, m, min(d.day, last))


def pretty(d):
    names = ["월", "화", "수", "목", "금", "토", "일"]
    return f"{d.month}월 {d.day}일 ({names[d.weekday()]})"


def diff(d):
    return (d - TODAY).days


def rel(n):
    if n == 0:
        return "오늘!"
    return f"{n}일 남음" if n > 0 else f"{-n}일 지남"


def dday(n):
    if n == 0:
        return "오늘!"
    return f"D-{n}" if n > 0 else f"D+{-n}"


# ── 테스트 사진 ─────────────────────────
def data_url_of(path):
    with open(path, "rb") as fh:
        return "data:image/jpeg;base64," + base64.b64encode(fh.read()).decode()


def make_receipt(path):
    W, H = 760, 1000
    img = Image.new("RGB", (W, H), "#FBFAF7")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 150], fill="#1B64DA")
    from PIL import ImageFont
    kr = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf"

    def font(size):
        try:
            return ImageFont.truetype(kr, size)
        except Exception:
            return ImageFont.load_default()

    big, mid, small = font(44), font(26), font(22)
    d.text((44, 40), "맑은세탁", fill="white", font=big)
    d.text((44, 100), "보관증 · RECEIPT", fill="#CFE2FF", font=mid)
    rows = [("와이셔츠 3장", "9,000"), ("코트 1장", "12,000"), ("합계", "21,000")]
    y = 210
    for label, price in rows:
        d.text((52, y), label, fill="#333333", font=mid)
        d.text((W - 210, y), price, fill="#333333", font=mid)
        y += 64
    d.line([52, y + 6, W - 52, y + 6], fill="#CCCCCC", width=3)
    y += 52
    d.text((52, y), "접수 2026-11-27", fill="#555555", font=small)
    d.text((52, y + 44), "찾는 날 11-30 오후", fill="#555555", font=small)
    d.text((52, y + 88), "02-123-4567", fill="#555555", font=small)
    img.save(path, "JPEG", quality=80)
    return path


def make_doc_photo(path, w=1400, h=1900, rect=(0.18, 0.22, 0.86, 0.80)):
    """어두운 책상 위에 놓인 밝은 영수증 — 자동 맞춤 확인용."""
    img = Image.new("RGB", (w, h), (26, 28, 32))
    d = ImageDraw.Draw(img)
    for i in range(0, h, 9):
        d.line([(0, i), (w, i)], fill=(30 + (i * 5) % 7, 29, 34), width=2)
    x0, y0, x1, y1 = [int(v * (w if k % 2 == 0 else h)) for k, v in enumerate(rect)]
    d.rectangle([x0, y0, x1, y1], fill=(248, 246, 240))
    d.rectangle([x0 + 12, y0 + 12, x1 - 12, y1 - 12], outline=(212, 208, 198), width=5)
    for i in range(13):
        yy = y0 + 80 + i * 70
        if yy > y1 - 90:
            break
        d.line([(x0 + 70, yy), (x1 - 70 - (i % 3) * 80, yy)], fill=(148, 150, 156), width=10)
    d.rectangle([x0 + 70, y1 - 150, x0 + 430, y1 - 70], fill=(60, 62, 70))
    img.save(path, "JPEG", quality=90)
    return path, rect


def make_flat(path, w=1600, h=1200):
    """단색 사진 — 자동 맞춤이 찾을 게 없어 기본 사각형으로 돌아가는지 확인용"""
    Image.new("RGB", (w, h), (176, 178, 182)).save(path, "JPEG", quality=88)
    return path


# ── 서버 ─────────────────────────
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start_server():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    handler = lambda *a, **kw: QuietHandler(*a, directory=BASE, **kw)
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


# ── 시드 데이터 ─────────────────────────
def seed_item(item_id, title, cat, day, memo="", photo="", done=False, done_at=0, created=0):
    return dict(
        id=item_id, title=title, cat=cat, date=iso(day), memo=memo, photo=photo,
        done=done, doneAt=done_at or None, createdAt=created, updatedAt=created,
    )


def build_seed(receipt_url):
    return [
        seed_item("seed-laundry", "세탁물 찾기", "laundry", add_days(TODAY, -2),
                  memo="맑은세탁 · 접수 1234 · 02-123-4567", photo=receipt_url, created=1),
        seed_item("seed-today", "택배 도착", "parcel", TODAY,
                  memo="현관 앞 · 010-1234-5678", created=2),
        seed_item("seed-d1", "결혼기념일", "anniv", add_days(TODAY, 1),
                  memo="결혼 9주년", created=3),
        seed_item("seed-d2", "수리 접수", "repair", add_days(TODAY, 2), created=4),
        seed_item("seed-d5", "서류 제출", "document", add_days(TODAY, 5),
                  memo="주민센터 3번 창구", created=5),
        seed_item("seed-done1", "약국 처방전", "etc", add_days(TODAY, -1),
                  done=True, done_at=1000, created=6),
        seed_item("seed-done2", "건강검진 결과", "document", add_days(TODAY, 4),
                  done=True, done_at=2000, created=7),
    ]


# ── 페이지 ─────────────────────────
async def new_page(browser, width=390, height=844, seed=None, extra_script=None):
    ctx = await browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2,
        accept_downloads=True,
        locale="ko-KR",
    )
    page = await ctx.new_page()
    page.on("console", lambda m: ERRORS.append(f"[{m.type}] {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: ERRORS.append(f"[pageerror] {e}"))
    page.on("request", lambda r: EXTERNAL.append(r.url) if r.url.startswith("http") and "127.0.0.1" not in r.url else None)
    if seed is not None:
        payload = json.dumps({"version": 1, "items": seed})
        await page.add_init_script(
            "(function () { try { if (!localStorage.getItem('daysleft.v1'))"
            " localStorage.setItem('daysleft.v1', " + json.dumps(payload) + "); } catch (e) {} })();"
        )
    else:
        await page.add_init_script("try { localStorage.clear(); } catch (e) {}")
    if extra_script:
        await page.add_init_script(extra_script)
    return ctx, page


async def goto(page, port):
    await page.goto(f"http://127.0.0.1:{port}/index.html", wait_until="networkidle")
    await page.wait_for_function("document.documentElement.dataset.ready === '1'")


async def form_open(page):
    await page.click("#addBtn")
    await page.wait_for_selector("#addWrap:not([hidden])")
    await page.wait_for_timeout(220)


async def crop_ready(page, timeout=15000):
    await page.wait_for_selector("#cropWrap:not([hidden])", timeout=timeout)
    await page.wait_for_function("() => !window.CropKit || !window.CropKit.state.busy", timeout=timeout)
    await page.wait_for_timeout(120)


async def pass_crop(page, action="original"):
    """크롭 모달이 떠 있으면 원본 그대로 / 자르기 적용으로 넘긴다."""
    for _ in range(40):
        if await page.is_visible("#cropWrap"):
            break
        await page.wait_for_timeout(50)
    if await page.is_visible("#cropWrap"):
        await page.wait_for_function("() => !window.CropKit.state.busy", timeout=15000)
        await page.click("#cropApply" if action == "apply" else "#cropOriginal")
        await page.wait_for_timeout(200)


def card_texts(page):
    return page.locator(".item").all_inner_texts()


async def stored_items(page):
    return await page.evaluate("() => JSON.parse(localStorage.getItem('daysleft.v1')).items")


async def run():
    os.makedirs(SHOTS, exist_ok=True)
    os.makedirs(FIX, exist_ok=True)
    receipt_path = make_receipt(os.path.join(FIX, "receipt.jpg"))
    doc_path, doc_rect = make_doc_photo(os.path.join(FIX, "receipt_dark.jpg"))
    flat_path = make_flat(os.path.join(FIX, "flat.jpg"))
    receipt_url = data_url_of(receipt_path)
    SEED = build_seed(receipt_url)

    srv, port = start_server()
    print(f"· 검증 서버 http://127.0.0.1:{port}")

    async with async_playwright() as p:
        browser = await p.chromium.launch()

        # ─────────────────────────────────────────────
        print("\n[1] 첫 화면 · PWA 자원")
        ctx0, page0 = await new_page(browser)
        await goto(page0, port)
        check("앱 제목", "남은날수" in (await page0.title()))
        check("브랜드 제목", (await page0.inner_text(".brand-title")) == "남은날수")
        check("브랜드 부제", (await page0.inner_text(".brand-sub")) == "생활 D-day")
        check("빈 상태 안내", await page0.is_visible("#emptyState"))
        check("빈 상태 문구", "아직 챙길 게 없어요" in (await page0.inner_text("#emptyTitle")))
        check("빈 상태 첫 항목 안내", "＋ 새 항목" in (await page0.inner_text("#emptyDesc")))
        check("처음엔 카드 0개", await page0.locator(".item").count() == 0)
        check("요약 진행 중 0", (await page0.inner_text("#statActive")) == "0")
        check("요약 오늘·내일 0", (await page0.inner_text("#statSoon")) == "0")
        check("요약 완료됨 0", (await page0.inner_text("#statDone")) == "0")
        check("탭 진행 중 선택", await page0.get_attribute('#tabSeg button[data-tab="active"]', "aria-selected") == "true")
        check("하단 추가 버튼", await page0.is_visible("#addBtn"))
        check("빈 상태에 버튼 중복 없음", await page0.locator("#emptyState .btn").count() == 0)
        check("첫 실행은 빈 목록 저장 안 함", await page0.evaluate(
            "() => (localStorage.getItem('daysleft.v1') ? JSON.parse(localStorage.getItem('daysleft.v1')).items.length : 0)") == 0)

        manifest = await page0.evaluate("fetch('./manifest.webmanifest').then(r => r.json())")
        check("manifest 이름", manifest.get("short_name") == "남은날수", str(manifest.get("short_name")))
        check("manifest 아이콘 3종", len(manifest.get("icons", [])) == 3)
        check("manifest 테마", manifest.get("theme_color") == "#F2F4F6")
        check("manifest standalone", manifest.get("display") == "standalone")
        sw = await page0.evaluate("fetch('./sw.js').then(r => r.text())")
        check("sw 캐시 이름 days-left-v2", "days-left-v2" in sw)
        check("sw에 crop.js 프리캐시", "crop.js" in sw)
        html = await page0.evaluate("fetch('./index.html').then(r => r.text())")
        check("index ?v=2", "styles.css?v=2" in html and "app.js?v=2" in html and "crop.js?v=2" in html)
        check("아이폰 화면 고정(viewport)", "user-scalable=no" in html and "viewport-fit=cover" in html)
        css = await page0.evaluate("fetch('./styles.css').then(r => r.text())")
        check("가로 넘침 방지(css)", "overflow-x: hidden" in css)
        check("입력 글자 16px 이상", "font-size: max(16px, 1em)" in css)
        check("safe-area 사용", "env(safe-area-inset-bottom)" in css and "env(safe-area-inset-top)" in css)
        check("앱 최대 폭 480", "max-width: 480px" in css)
        for asset in ["icon.svg", "icon-192.png", "icon-512.png", "icon-maskable-512.png",
                      "apple-touch-icon.png", "manifest.webmanifest"]:
            ok = await page0.evaluate(f"fetch('./{asset}').then(r => r.ok)")
            check(f"{asset} 제공", ok)
        for name, size in [("icon-192.png", (192, 192)), ("icon-512.png", (512, 512)),
                           ("apple-touch-icon.png", (180, 180))]:
            with Image.open(os.path.join(BASE, name)) as im:
                check(f"{name} {size[0]}×{size[1]}", im.size == size, str(im.size))
        with Image.open(os.path.join(BASE, "icon-512.png")) as im:
            core = im.convert("L").crop((150, 140, 400, 420))
            light = sum(1 for px in core.tobytes() if px > 235)
            check("아이콘에 흰 모래시계", light > 800, f"{light}px")
        app_src = open(os.path.join(BASE, "app.js"), encoding="utf-8").read()
        check("저장 키 daysleft.v1", "daysleft.v1" in app_src)
        check("외부 전송 코드 없음", "firebase" not in app_src.lower() and "fetch(" not in app_src)
        check("사진 900px 압축", "compressImage(picked[0], 900" in app_src)
        await ctx0.close()

        # ─────────────────────────────────────────────
        print("\n[2] 번호 리스트 · 임박순 정렬 · 큰 D-day")
        ctx1, page1 = await new_page(browser, seed=SEED)
        await goto(page1, port)
        await page1.wait_for_timeout(250)
        check("시드 5개 진행 중", await page1.locator(".item").count() == 5,
              f"{await page1.locator('.item').count()}개")
        nums = await page1.locator(".item .num").all_inner_texts()
        check("순번 1~5", nums == ["1", "2", "3", "4", "5"], str(nums))
        ddays = [t.strip() for t in await page1.locator(".item .dday").all_inner_texts()]
        check("D-day 순서 D+2 → 오늘! → D-1 → D-2 → D-5",
              ddays == ["D+2", "오늘!", "D-1", "D-2", "D-5"], str(ddays))
        titles = [t.strip() for t in await page1.locator(".item .item-title").all_inner_texts()]
        check("임박순 제목 순서", titles == ["세탁물 찾기", "택배 도착", "결혼기념일", "수리 접수", "서류 제출"], str(titles))
        classes = await page1.evaluate("() => Array.from(document.querySelectorAll('.item')).map(el => el.className)")
        check("지난 항목은 빨강(past)", "tone-past" in classes[0], classes[0])
        check("오늘 항목은 빨강(today)", "tone-today" in classes[1], classes[1])
        check("D-1·D-2는 주의(soon)", "tone-soon" in classes[2] and "tone-soon" in classes[3], str(classes[2:4]))
        check("D-3 이후는 파랑(later)", "tone-later" in classes[4], classes[4])
        color = await page1.evaluate("getComputedStyle(document.querySelector('.item .dday')).color")
        check("큰 D-day 글자 20px 이상",
              float(await page1.evaluate("parseFloat(getComputedStyle(document.querySelector('.item .dday')).fontSize)")) >= 20)
        check("D-day 색상 긴급 #F04452", color == "rgb(240, 68, 82)", color)
        check("요약 진행 중 5", (await page1.inner_text("#statActive")) == "5")
        check("요약 오늘·내일 2", (await page1.inner_text("#statSoon")) == "2",
              await page1.inner_text("#statSoon"))
        check("요약 완료됨 2", (await page1.inner_text("#statDone")) == "2")
        check("탭 진행 중 5", (await page1.inner_text("#tabActiveCount")) == "5")
        check("탭 완료함 2", (await page1.inner_text("#tabDoneCount")) == "2")
        first = await page1.inner_text(".item:nth-child(1)")
        check("카드에 날짜·요일", pretty(add_days(TODAY, -2)) in first, first)
        check("카드에 지남 표시", "2일 지남" in first, first)
        check("카드에 한 줄 메모", "맑은세탁 · 접수 1234" in first, first)
        check("카드에 사진 썸네일", await page1.locator(".item:nth-child(1) .item-thumb img").count() == 1)
        check("카테고리 표시", "🧺 세탁물" in first, first)
        overflow = await page1.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check("390 홈 가로 넘침 0", overflow <= 1, f"{overflow}px")
        await page1.screenshot(path=os.path.join(SHOTS, "01_home_390.png"))
        check("01_home_390.png", os.path.getsize(os.path.join(SHOTS, "01_home_390.png")) > 20000)

        # ─────────────────────────────────────────────
        print("\n[3] 완료함 탭")
        await page1.click('#tabSeg button[data-tab="done"]')
        await page1.wait_for_timeout(250)
        check("완료함 2개", await page1.locator(".item").count() == 2)
        check("완료함 탭 선택", await page1.get_attribute('#tabSeg button[data-tab="done"]', "aria-selected") == "true")
        done_titles = [t.strip() for t in await page1.locator(".item .item-title").all_inner_texts()]
        check("최근 완료가 먼저", done_titles == ["건강검진 결과", "약국 처방전"], str(done_titles))
        done_badges = [t.strip() for t in await page1.locator(".item .dday").all_inner_texts()]
        check("완료 배지", done_badges == ["완료", "완료"], str(done_badges))
        check("완료 카드는 초록 테두리", "tone-done" in (await page1.evaluate(
            "() => document.querySelector('.item').className")))
        check("되돌리기 버튼", await page1.locator('[data-restore="seed-done2"]').count() == 1)
        check("삭제 버튼", await page1.locator('[data-del="seed-done2"]').count() == 1)
        check("완료함엔 완료 버튼 없음", await page1.locator("[data-done]").count() == 0)
        await page1.click('#tabSeg button[data-tab="active"]')
        await page1.wait_for_timeout(200)
        check("진행 중으로 돌아오면 5개", await page1.locator(".item").count() == 5)

        # ─────────────────────────────────────────────
        print("\n[4] 카드 원터치 완료 · 미루기")
        await page1.click('[data-snooze="seed-d5"]')
        await page1.wait_for_timeout(350)
        saved = {it["id"]: it for it in await stored_items(page1)}
        check("+1일 미루기 날짜 +1", saved["seed-d5"]["date"] == iso(add_days(TODAY, 6)),
              saved["seed-d5"]["date"])
        check("+1일 미루기 토스트", "1일 미뤘어요" in (await page1.inner_text("#toast")),
              await page1.inner_text("#toast"))
        check("미룬 카드 D-day 갱신", "D-6" in (await page1.inner_text('[data-id="seed-d5"]')))

        await page1.click('[data-snooze="seed-d2"][data-days="3"]')
        await page1.wait_for_timeout(350)
        saved = {it["id"]: it for it in await stored_items(page1)}
        check("+3일 미루기 날짜 +3", saved["seed-d2"]["date"] == iso(add_days(TODAY, 5)),
              saved["seed-d2"]["date"])
        check("+3일 미루기 토스트", "3일 미뤘어요" in (await page1.inner_text("#toast")))

        await page1.click('[data-done="seed-today"]')
        await page1.wait_for_timeout(400)
        check("완료하면 진행 중 4", (await page1.inner_text("#statActive")) == "4",
              await page1.inner_text("#statActive"))
        check("완료하면 완료됨 3", (await page1.inner_text("#statDone")) == "3")
        check("완료한 카드는 진행 중 목록에서 사라짐",
              await page1.locator('[data-id="seed-today"]').count() == 0)
        check("완료 토스트", "완료함으로 옮겼어요" in (await page1.inner_text("#toast")))
        saved = {it["id"]: it for it in await stored_items(page1)}
        check("완료 저장", saved["seed-today"]["done"] is True and saved["seed-today"]["doneAt"])

        await page1.click('#tabSeg button[data-tab="done"]')
        await page1.wait_for_timeout(250)
        check("완료함 3개", await page1.locator(".item").count() == 3)
        check("방금 완료한 항목이 맨 위", "택배 도착" in (await page1.inner_text(".item:nth-child(1)")))
        await page1.click('[data-restore="seed-today"]')
        await page1.wait_for_timeout(400)
        check("되돌리면 완료함 2개", await page1.locator(".item").count() == 2)
        check("되돌리기 토스트", "진행 중으로 되돌렸어요" in (await page1.inner_text("#toast")))
        saved = {it["id"]: it for it in await stored_items(page1)}
        check("되돌리기 저장", saved["seed-today"]["done"] is False and saved["seed-today"]["doneAt"] is None)

        await page1.click('[data-del="seed-done2"]')
        await page1.wait_for_timeout(300)
        check("삭제 확인 창", await page1.is_visible("#confirmWrap"))
        check("확인 창에 항목명", "건강검진 결과" in (await page1.inner_text("#confirmTitle")),
              await page1.inner_text("#confirmTitle"))
        check("확인 버튼은 위험 색", "danger" in (await page1.get_attribute("#confirmOk", "class")))
        await page1.click("#confirmCancel")
        await page1.wait_for_timeout(300)
        check("취소하면 그대로 2개", await page1.locator(".item").count() == 2)
        await page1.click('[data-del="seed-done2"]')
        await page1.wait_for_timeout(250)
        await page1.click("#confirmOk")
        await page1.wait_for_timeout(450)
        check("삭제 후 완료함 1개", await page1.locator(".item").count() == 1)
        check("삭제 후 저장소에도 없음", await page1.evaluate(
            "() => !JSON.parse(localStorage.getItem('daysleft.v1')).items.some(i => i.id === 'seed-done2')"))
        check("삭제 토스트", "삭제했어요" in (await page1.inner_text("#toast")))

        # ─────────────────────────────────────────────
        print("\n[5] 카테고리 필터 · 검색")
        ctx2, page2 = await new_page(browser, seed=SEED)
        await goto(page2, port)
        await page2.wait_for_timeout(250)
        await page2.click('#catFilters button[data-cat="laundry"]')
        await page2.wait_for_timeout(250)
        check("세탁물 필터 1개", await page2.locator(".item").count() == 1)
        check("세탁물 필터 결과", "세탁물 찾기" in (await page2.inner_text(".item")))
        check("필터 선택 표시", await page2.get_attribute('#catFilters button[data-cat="laundry"]', "aria-selected") == "true")
        check("필터에서도 순번 1부터", (await page2.inner_text(".item .num")) == "1")
        await page2.click('#catFilters button[data-cat="anniv"]')
        await page2.wait_for_timeout(250)
        check("기념일 필터 1개", await page2.locator(".item").count() == 1
              and "결혼기념일" in (await page2.inner_text(".item")))
        await page2.click('#catFilters button[data-cat="all"]')
        await page2.wait_for_timeout(200)

        await page2.fill("#searchInput", "010-1234")
        await page2.wait_for_timeout(300)
        check("메모 검색", await page2.locator(".item").count() == 1
              and "택배 도착" in (await page2.inner_text(".item")))
        await page2.fill("#searchInput", "세탁")
        await page2.wait_for_timeout(300)
        check("제목 검색", await page2.locator(".item").count() == 1)
        await page2.fill("#searchInput", "없는항목")
        await page2.wait_for_timeout(300)
        check("검색 결과 없음 안내", await page2.is_visible("#emptyState")
              and "조건에 맞는" in (await page2.inner_text("#emptyTitle")))
        check("검색 지우기 버튼", await page2.is_visible("#searchClear"))
        await page2.click("#searchClear")
        await page2.wait_for_timeout(300)
        check("검색 지우면 5개", await page2.locator(".item").count() == 5)
        check("검색어도 비워짐", (await page2.input_value("#searchInput")) == "")

        # ─────────────────────────────────────────────
        print("\n[5-2] 예전 종류 키 호환(베페/예약 · 티켓/쿠폰 → 시험 · 기념일)")
        legacy = [
            seed_item("old-booking", "버스 필기시험", "booking", add_days(TODAY, 2), created=1),
            seed_item("old-ticket", "결혼기념일", "ticket", add_days(TODAY, 3), created=2),
            seed_item("old-babyfair", "장신대 원서접수", "babyfair", add_days(TODAY, 4), created=3),
            seed_item("old-coupon", "아이 생일", "coupon", add_days(TODAY, 5), created=4),
        ]
        ctx2b, page2b = await new_page(browser, seed=legacy)
        await goto(page2b, port)
        await page2b.wait_for_timeout(250)
        check("예전 키 항목 4개 유지", await page2b.locator(".item").count() == 4,
              f"{await page2b.locator('.item').count()}개")
        cats = await page2b.evaluate("() => window.__daysleft.items.map(i => i.cat)")
        check("예전 키 → 새 키로 읽음", cats == ["exam", "anniv", "exam", "anniv"], str(cats))
        cards = await page2b.locator(".item").all_inner_texts()
        check("booking → 📝 시험 표시", "📝 시험" in cards[0], cards[0])
        check("ticket → 🎉 기념일 표시", "🎉 기념일" in cards[1], cards[1])
        check("babyfair/coupon 도 매핑", "📝 시험" in cards[2] and "🎉 기념일" in cards[3], str(cards[2:]))
        check("예전 제목은 그대로", [t.strip() for t in await page2b.locator(".item .item-title").all_inner_texts()]
              == ["버스 필기시험", "결혼기념일", "장신대 원서접수", "아이 생일"])
        await page2b.click('#catFilters button[data-cat="exam"]')
        await page2b.wait_for_timeout(250)
        check("시험 필터에 예전 항목 2개", await page2b.locator(".item").count() == 2)
        await page2b.click('#catFilters button[data-cat="anniv"]')
        await page2b.wait_for_timeout(250)
        check("기념일 필터에 예전 항목 2개", await page2b.locator(".item").count() == 2)
        await page2b.click('#catFilters button[data-cat="all"]')
        await page2b.wait_for_timeout(250)
        chips = " ".join(await page2b.locator("#catFilters button").all_inner_texts())
        check("필터 칩에 베페·티켓 없음", "베페" not in chips and "티켓" not in chips, chips)
        check("필터 칩에 시험·기념일", "📝 시험" in chips and "🎉 기념일" in chips, chips)
        overflow = await page2b.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check("390 홈 가로 넘침 0(새 칩)", overflow <= 1, f"{overflow}px")
        await page2b.screenshot(path=os.path.join(SHOTS, "06_updated_home_390.png"))
        check("06_updated_home_390.png", os.path.getsize(os.path.join(SHOTS, "06_updated_home_390.png")) > 20000)
        await page2b.click(".item:nth-child(1) [data-done]")
        await page2b.wait_for_timeout(400)
        saved = await stored_items(page2b)
        check("저장할 때도 새 키로 기록", sorted(i["cat"] for i in saved) == ["anniv", "anniv", "exam", "exam"],
              str(sorted(i["cat"] for i in saved)))
        await ctx2b.close()

        # ─────────────────────────────────────────────
        print("\n[6] 새 항목 · 생활 프리셋 · 며칠 뒤 계산기")
        ctx3, page3 = await new_page(browser)
        await goto(page3, port)
        await form_open(page3)
        check("추가 시트 열림", await page3.is_visible("#addWrap"))
        check("제목 '새 항목'", (await page3.inner_text("#addTitle")) == "새 항목")
        check("프리셋 6종", await page3.locator("#presetGrid button").count() == 6)
        preset_text = " ".join(await page3.locator("#presetGrid button").all_inner_texts())
        check("프리셋 문구", all(k in preset_text for k in ["세탁물 찾기", "택배 도착예정", "시험", "수리/AS 찾기", "서류·민원", "기념일"]),
              preset_text)
        check("프리셋에 베페·티켓 없음", "베페" not in preset_text and "티켓" not in preset_text, preset_text)
        placeholder = (await page3.get_attribute("#fTitle", "placeholder")) or ""
        check("placeholder 수정", "베페" not in placeholder and "시험" in placeholder, placeholder)
        cat_chips = " ".join(await page3.locator("#catSeg button").all_inner_texts())
        check("종류 칩 시험·기념일", "📝 시험" in cat_chips and "🎉 기념일" in cat_chips
              and "베페" not in cat_chips and "티켓" not in cat_chips, cat_chips)
        check("종류 칩 7종", await page3.locator("#catSeg button").count() == 7)
        check("기본 날짜 = 내일", (await page3.input_value("#fDate")) == iso(add_days(TODAY, 1)),
              await page3.input_value("#fDate"))
        check("기본 날짜 미리보기", pretty(add_days(TODAY, 1)) + " · 1일 남음" == (await page3.inner_text("#datePreview")),
              await page3.inner_text("#datePreview"))
        await page3.click('#presetGrid button[data-preset="laundry"]')
        await page3.wait_for_timeout(150)
        check("프리셋 → 제목 채움", (await page3.input_value("#fTitle")) == "세탁물 찾기")
        check("프리셋 → 카테고리 채움",
              await page3.get_attribute('#catSeg button[data-cat="laundry"]', "aria-selected") == "true")
        check("프리셋 선택 표시",
              await page3.get_attribute('#presetGrid button[data-preset="laundry"]', "aria-pressed") == "true")
        await page3.click('#presetGrid button[data-preset="parcel"]')
        await page3.wait_for_timeout(120)
        check("다른 프리셋으로 바꾸기", (await page3.input_value("#fTitle")) == "택배 도착예정"
              and await page3.get_attribute('#catSeg button[data-cat="parcel"]', "aria-selected") == "true")
        await page3.screenshot(path=os.path.join(SHOTS, "02_add_modal_390.png"))
        check("02_add_modal_390.png", os.path.getsize(os.path.join(SHOTS, "02_add_modal_390.png")) > 20000)

        await page3.click('#presetGrid button[data-preset="exam"]')
        await page3.wait_for_timeout(150)
        check("시험 프리셋 → 제목", (await page3.input_value("#fTitle")) == "시험",
              await page3.input_value("#fTitle"))
        check("시험 프리셋 → 종류",
              await page3.get_attribute('#catSeg button[data-cat="exam"]', "aria-selected") == "true")
        check("시험 프리셋 선택 표시",
              await page3.get_attribute('#presetGrid button[data-preset="exam"]', "aria-pressed") == "true")
        await page3.click('#presetGrid button[data-preset="anniv"]')
        await page3.wait_for_timeout(150)
        check("기념일 프리셋 → 제목", (await page3.input_value("#fTitle")) == "기념일",
              await page3.input_value("#fTitle"))
        check("기념일 프리셋 → 종류",
              await page3.get_attribute('#catSeg button[data-cat="anniv"]', "aria-selected") == "true")
        await page3.screenshot(path=os.path.join(SHOTS, "05_updated_add_390.png"))
        check("05_updated_add_390.png", os.path.getsize(os.path.join(SHOTS, "05_updated_add_390.png")) > 20000)

        quick_labels = [t.strip() for t in await page3.locator("#dateQuick button").all_inner_texts()]
        check("며칠 뒤 버튼 7개", quick_labels == ["+1일", "+2일", "+3일", "+5일", "+1주", "+2주", "+1달"], str(quick_labels))
        await page3.click('#dateQuick button[data-quick="+3일"]')
        await page3.wait_for_timeout(150)
        check("+3일 날짜", (await page3.input_value("#fDate")) == iso(add_days(TODAY, 3)))
        check("+3일 요일 표시", pretty(add_days(TODAY, 3)) + " · 3일 남음" == (await page3.inner_text("#datePreview")),
              await page3.inner_text("#datePreview"))
        check("+3일 선택 표시", await page3.get_attribute('#dateQuick button[data-quick="+3일"]', "aria-pressed") == "true")
        await page3.click('#dateQuick button[data-quick="+1주"]')
        await page3.wait_for_timeout(120)
        check("+1주 날짜", (await page3.input_value("#fDate")) == iso(add_days(TODAY, 7)))
        await page3.click('#dateQuick button[data-quick="+2주"]')
        await page3.wait_for_timeout(120)
        check("+2주 날짜", (await page3.input_value("#fDate")) == iso(add_days(TODAY, 14)))
        await page3.click('#dateQuick button[data-quick="+1달"]')
        await page3.wait_for_timeout(120)
        check("+1달 날짜(말일 보정)", (await page3.input_value("#fDate")) == iso(add_months(TODAY, 1)),
              await page3.input_value("#fDate"))

        await page3.fill("#fDate", iso(add_days(TODAY, 10)))
        await page3.wait_for_timeout(200)
        check("직접 고른 날짜 요일", pretty(add_days(TODAY, 10)) + " · 10일 남음" == (await page3.inner_text("#datePreview")),
              await page3.inner_text("#datePreview"))
        check("직접 고르면 빠른 버튼 해제", await page3.locator('#dateQuick button[aria-pressed="true"]').count() == 0)
        await page3.fill("#fDate", iso(add_days(TODAY, -3)))
        await page3.wait_for_timeout(200)
        check("지난 날짜는 '지남' 표시", "3일 지남" in (await page3.inner_text("#datePreview")),
              await page3.inner_text("#datePreview"))

        await page3.fill("#fTitle", "")
        await page3.click("#addSave")
        await page3.wait_for_timeout(300)
        check("제목 없이 저장하면 안내", "무엇을 챙길지" in (await page3.inner_text("#toast")),
              await page3.inner_text("#toast"))
        check("제목 없으면 저장 안 됨", await page3.locator(".item").count() == 0)
        check("시트는 그대로", await page3.is_visible("#addWrap"))

        await page3.fill("#fTitle", "세탁물 찾기")
        await page3.fill("#fMemo", "맑은세탁 · 접수 5678")
        await page3.click('#catSeg button[data-cat="laundry"]')
        await page3.click('#dateQuick button[data-quick="+2일"]')
        await page3.click("#addSave")
        await page3.wait_for_timeout(450)
        check("새 항목 저장", await page3.locator(".item").count() == 1)
        check("저장 후 시트 닫힘", await page3.is_hidden("#addWrap"))
        check("저장 토스트", "새 항목을 담았어요" in (await page3.inner_text("#toast")))
        card = await page3.inner_text(".item")
        check("카드 제목", "세탁물 찾기" in card)
        check("카드 D-2", "D-2" in card, card)
        check("카드 메모", "접수 5678" in card)
        saved = (await stored_items(page3))[0]
        check("저장 날짜", saved["date"] == iso(add_days(TODAY, 2)), saved["date"])
        check("저장 카테고리", saved["cat"] == "laundry")
        check("저장 메모", saved["memo"] == "맑은세탁 · 접수 5678")
        check("새 항목은 완료 아님", saved["done"] is False)
        check("저장 후 순번 1", (await page3.inner_text(".item .num")) == "1")

        await form_open(page3)
        await page3.fill("#fTitle", "저장 안 할 항목")
        await page3.click("#addClose")
        await page3.wait_for_timeout(300)
        check("닫기로는 저장 안 됨", await page3.locator(".item").count() == 1)

        # ─────────────────────────────────────────────
        print("\n[7] 수정 · 폼에서 삭제")
        await page3.click('[data-edit]')
        await page3.wait_for_timeout(300)
        check("카드 누르면 수정 시트", await page3.is_visible("#addWrap")
              and (await page3.inner_text("#addTitle")) == "항목 수정")
        check("수정 제목 채워짐", (await page3.input_value("#fTitle")) == "세탁물 찾기")
        check("수정 날짜 채워짐", (await page3.input_value("#fDate")) == iso(add_days(TODAY, 2)))
        check("수정 메모 채워짐", (await page3.input_value("#fMemo")) == "맑은세탁 · 접수 5678")
        check("수정 카테고리 유지", await page3.get_attribute('#catSeg button[data-cat="laundry"]', "aria-selected") == "true")
        check("수정엔 삭제 버튼", await page3.is_visible("#formDelete"))
        item_id = (await stored_items(page3))[0]["id"]
        created_before = (await stored_items(page3))[0]["createdAt"]
        await page3.fill("#fTitle", "세탁물 찾기 (급해요)")
        await page3.fill("#fDate", iso(add_days(TODAY, 4)))
        await page3.click("#addSave")
        await page3.wait_for_timeout(450)
        saved = (await stored_items(page3))[0]
        check("수정 제목 반영", saved["title"] == "세탁물 찾기 (급해요)" and "급해요" in (await page3.inner_text(".item")))
        check("수정 날짜 반영", saved["date"] == iso(add_days(TODAY, 4)))
        check("수정해도 id 유지", saved["id"] == item_id)
        check("수정해도 등록 시각 유지", saved["createdAt"] == created_before)
        check("수정 토스트", "수정했어요" in (await page3.inner_text("#toast")))
        check("수정 후 D-day", "D-4" in (await page3.inner_text(".item")))
        await page3.click('[data-edit]')
        await page3.wait_for_timeout(250)
        await page3.click("#formDelete")
        await page3.wait_for_timeout(300)
        check("폼 삭제 확인", await page3.is_visible("#confirmWrap"))
        await page3.click("#confirmOk")
        await page3.wait_for_timeout(450)
        check("폼 삭제 후 0개", await page3.locator(".item").count() == 0)
        check("폼 삭제 후 시트 닫힘", await page3.is_hidden("#addWrap"))
        check("폼 삭제 저장소 0개", len(await stored_items(page3)) == 0)
        await ctx1.close()
        await ctx2.close()
        await ctx3.close()

        # ─────────────────────────────────────────────
        print("\n[8] 보관증 사진 · 크롭 모달")
        ctx4, page4 = await new_page(browser)
        await goto(page4, port)
        await form_open(page4)
        await page4.fill("#fTitle", "세탁물 찾기")
        scroll_before = await page4.evaluate("window.scrollY")

        await page4.set_input_files("#photoInput", [doc_path])
        await crop_ready(page4)
        check("사진 고르면 크롭 모달", await page4.is_visible("#cropWrap"))
        check("크롭 제목", "사진 자르기" in (await page4.inner_text(".crop-title")))
        check("1 / 1 표시", (await page4.inner_text("#cropStep")).strip() == "1 / 1")
        check("모달 aria-modal", await page4.get_attribute(".crop-panel", "aria-modal") == "true")
        check("비율 칩 4개", await page4.locator("#cropChips button").all_inner_texts() == ["자유", "1:1", "3:4", "4:3"],
              await page4.locator("#cropChips button").all_inner_texts())
        check("기본 자유 비율", await page4.get_attribute('#cropChips button[data-ratio="free"]', "aria-pressed") == "true")
        check("모서리 핸들 4개", await page4.locator(".crop-handle").count() == 4)
        check("자동 맞춤·회전·원본·적용 버튼", all([
            await page4.is_visible("#cropAuto"), await page4.is_visible("#cropRotate"),
            await page4.is_visible("#cropOriginal"), await page4.is_visible("#cropApply")]))
        check("자동 맞춤 버튼 이름", "자동 맞춤" in (await page4.inner_text("#cropAuto")))
        st = await page4.evaluate("window.CropKit.state")
        check("열면 자동 맞춤 적용", st["auto"] is True, str(st))
        auto_rect = st["autoRect"] or {}
        dr_l, dr_t, dr_r, dr_b = doc_rect
        check("자동 영역 왼쪽", abs(auto_rect.get("x", 0) - dr_l) <= 0.05, str(auto_rect))
        check("자동 영역 위", abs(auto_rect.get("y", 0) - dr_t) <= 0.05, str(auto_rect))
        check("자동 영역 오른쪽", abs((auto_rect.get("x", 0) + auto_rect.get("w", 0)) - dr_r) <= 0.06, str(auto_rect))
        check("자동 영역 아래", abs((auto_rect.get("y", 0) + auto_rect.get("h", 0)) - dr_b) <= 0.06, str(auto_rect))
        check("자동 박스는 사진보다 작다",
              st["box"]["w"] < st["fit"]["w"] - 10 and st["box"]["h"] < st["fit"]["h"] - 10, str(st["box"]))
        check("자동 박스는 사진 안쪽",
              st["box"]["x"] >= st["fit"]["x"] - 1 and st["box"]["y"] >= st["fit"]["y"] - 1
              and st["box"]["x"] + st["box"]["w"] <= st["fit"]["x"] + st["fit"]["w"] + 1
              and st["box"]["y"] + st["box"]["h"] <= st["fit"]["y"] + st["fit"]["h"] + 1, str(st["box"]))
        paint = await page4.evaluate("""() => {
            const c = document.getElementById('cropCanvas');
            const d = c.getContext('2d').getImageData(Math.round(c.width / 2), Math.round(c.height / 2), 1, 1).data;
            return [d[0], d[1], d[2], d[3]];
        }""")
        check("캔버스에 사진이 그려짐", paint[3] > 0 and sum(paint[:3]) > 40, str(paint))
        check("크롭 중 배경 스크롤 잠금", await page4.evaluate(
            "document.documentElement.classList.contains('crop-open')"))
        check("스테이지 touch-action none", "none" in (await page4.evaluate(
            "getComputedStyle(document.getElementById('cropStage')).touchAction")))
        check("크롭 중 가로 넘침 0", (await page4.evaluate(
            "document.documentElement.scrollWidth - window.innerWidth")) <= 1)

        await page4.click('#cropChips button[data-ratio="1:1"]')
        await page4.wait_for_timeout(150)
        st = await page4.evaluate("window.CropKit.state")
        check("1:1 칩 → 정사각", abs(st["box"]["w"] - st["box"]["h"]) <= 1, str(st["box"]))
        await page4.click('#cropChips button[data-ratio="3:4"]')
        await page4.wait_for_timeout(150)
        st34 = await page4.evaluate("window.CropKit.state")
        check("3:4 칩 → 세로 긴 3:4", abs(st34["box"]["w"] / st34["box"]["h"] - 0.75) <= 0.02, str(st34["box"]))
        check("3:4 선택 표시", await page4.get_attribute('#cropChips button[data-ratio="3:4"]', "aria-pressed") == "true")
        await page4.click('#cropChips button[data-ratio="4:3"]')
        await page4.wait_for_timeout(150)
        st43 = await page4.evaluate("window.CropKit.state")
        check("4:3 칩 → 가로 긴 4:3", abs(st43["box"]["w"] / st43["box"]["h"] - 4 / 3) <= 0.02, str(st43["box"]))

        fit_before = st43["fit"]
        await page4.click("#cropRotate")
        await page4.wait_for_timeout(300)
        st_rot = await page4.evaluate("window.CropKit.state")
        check("↺ 90° 회전", st_rot["rotation"] == 90, str(st_rot["rotation"]))
        check("회전하면 사진 방향이 90°", abs((st_rot["fit"]["w"] / st_rot["fit"]["h"]) - (fit_before["h"] / fit_before["w"])) <= 0.03,
              f'{fit_before["w"]:.0f}x{fit_before["h"]:.0f} → {st_rot["fit"]["w"]:.0f}x{st_rot["fit"]["h"]:.0f}')

        box_px = await page4.locator("#cropBox").bounding_box()
        await page4.mouse.move(box_px["x"] + box_px["width"], box_px["y"] + box_px["height"])
        await page4.mouse.down()
        await page4.mouse.move(box_px["x"] + box_px["width"] - 70, box_px["y"] + box_px["height"] - 70, steps=6)
        await page4.mouse.up()
        await page4.wait_for_timeout(150)
        st_drag = await page4.evaluate("window.CropKit.state")
        check("모서리 드래그 → 박스 작아짐", st_drag["box"]["w"] < st_rot["box"]["w"] - 20,
              f'{st_rot["box"]["w"]:.0f} → {st_drag["box"]["w"]:.0f}')
        check("손으로 만지면 자동 표시 해제", st_drag["auto"] is False)
        check("모서리 드래그해도 비율 유지", abs(st_drag["box"]["w"] / st_drag["box"]["h"] - 4 / 3) <= 0.03,
              str(st_drag["box"]))

        body_px = await page4.locator("#cropBox").bounding_box()
        await page4.mouse.move(body_px["x"] + body_px["width"] / 2, body_px["y"] + body_px["height"] / 2)
        await page4.mouse.down()
        await page4.mouse.move(body_px["x"] + body_px["width"] / 2 - 26, body_px["y"] + body_px["height"] / 2 - 26, steps=6)
        await page4.mouse.up()
        await page4.wait_for_timeout(150)
        st_move = await page4.evaluate("window.CropKit.state")
        check("박스 몸통 드래그로 이동",
              abs(st_move["box"]["x"] - st_drag["box"]["x"]) > 5 or abs(st_move["box"]["y"] - st_drag["box"]["y"]) > 5,
              f'{st_drag["box"]["x"]:.0f},{st_drag["box"]["y"]:.0f} → {st_move["box"]["x"]:.0f},{st_move["box"]["y"]:.0f}')
        check("드래그해도 배경은 안 움직임", (await page4.evaluate("window.scrollY")) == scroll_before)

        await page4.click("#cropAuto")
        await page4.wait_for_timeout(250)
        st_auto = await page4.evaluate("window.CropKit.state")
        check("✨ 자동 맞춤 다시 적용", st_auto["auto"] is True)
        check("자동 맞춤 안내 문구", "찾아" in (await page4.inner_text("#cropHint")), await page4.inner_text("#cropHint"))

        await page4.click('#cropChips button[data-ratio="3:4"]')
        await page4.wait_for_timeout(150)
        await page4.click("#cropAuto")
        await page4.wait_for_timeout(300)
        await page4.screenshot(path=os.path.join(SHOTS, "03_crop_modal_390.png"))
        check("03_crop_modal_390.png", os.path.getsize(os.path.join(SHOTS, "03_crop_modal_390.png")) > 20000)

        await page4.click("#cropApply")
        await page4.wait_for_selector("#cropWrap", state="hidden", timeout=15000)
        await page4.wait_for_selector("#photoCell", timeout=15000)
        check("자르기 적용 → 사진 담김", await page4.locator("#photoCell").count() == 1)
        check("적용 후 모달 닫힘", await page4.is_hidden("#cropWrap"))
        check("적용 후 스크롤 잠금 해제", await page4.evaluate(
            "() => !document.documentElement.classList.contains('crop-open')"))
        cropped = await page4.evaluate("() => window.__daysleft.form.photo")
        check("사진은 data URL JPEG", cropped.startswith("data:image/jpeg;base64,"), cropped[:32])
        raw = base64.b64decode(cropped.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as im:
            check("자른 사진은 3:4", abs(im.size[0] / im.size[1] - 0.75) <= 0.03, str(im.size))
            check("자른 사진도 900px 이하", max(im.size) <= 900, str(im.size))
        check("원본보다 작게 압축", len(raw) < os.path.getsize(doc_path) / 4,
              f"{len(raw)} vs {os.path.getsize(doc_path)}")

        await page4.click("#photoCell")
        await page4.wait_for_timeout(250)
        check("폼에서 사진 크게 보기", await page4.is_visible("#zoomWrap"))
        check("확대 사진 = 첨부 사진", (await page4.get_attribute("#zoomImg", "src")) == cropped)
        await page4.click("#zoomClose")
        await page4.wait_for_timeout(150)
        check("확대 닫힘", await page4.is_hidden("#zoomWrap"))

        await page4.set_input_files("#photoInput", [doc_path])
        await crop_ready(page4)
        await page4.click("#cropCancel")
        await page4.wait_for_timeout(350)
        check("취소하면 모달만 닫힘", await page4.is_hidden("#cropWrap"))
        check("취소하면 원래 사진 유지", (await page4.evaluate("() => window.__daysleft.form.photo")) == cropped)

        await page4.set_input_files("#photoInput", [flat_path])
        await crop_ready(page4)
        st_flat = await page4.evaluate("window.CropKit.state")
        check("찾을 게 없으면 자동 맞춤 건너뜀", st_flat["auto"] is False)
        check("폴백은 사진 전체 박스",
              abs(st_flat["box"]["w"] - st_flat["fit"]["w"]) <= 1
              and abs(st_flat["box"]["h"] - st_flat["fit"]["h"]) <= 1, str(st_flat["box"]))
        await page4.click("#cropOriginal")
        await page4.wait_for_timeout(500)
        plain = await page4.evaluate("() => window.__daysleft.form.photo")
        with Image.open(io.BytesIO(base64.b64decode(plain.split(",", 1)[1]))) as im:
            check("원본 그대로는 4:3 유지", abs(im.size[0] / im.size[1] - 4 / 3) < 0.02, str(im.size))
            check("원본 그대로도 900px 이하", max(im.size) <= 900, str(im.size))

        await page4.click("#photoDel")
        await page4.wait_for_timeout(200)
        check("사진 빼기", await page4.is_visible("#photoAdd")
              and (await page4.evaluate("() => window.__daysleft.form.photo")) == "")

        # 저장하고 카드에서 확인
        await page4.set_input_files("#photoInput", [doc_path])
        await crop_ready(page4)
        await page4.click('#cropChips button[data-ratio="3:4"]')
        await page4.click("#cropApply")
        await page4.wait_for_selector("#photoCell", timeout=15000)
        await page4.fill("#fMemo", "맑은세탁 · 접수 1234")
        await page4.click("#addSave")
        await page4.wait_for_timeout(500)
        check("사진과 함께 저장", await page4.locator(".item").count() == 1)
        check("카드에 사진 썸네일", await page4.locator(".item .item-thumb img").count() == 1)
        saved_photo = await page4.evaluate("() => JSON.parse(localStorage.getItem('daysleft.v1')).items[0].photo")
        check("사진도 저장", saved_photo.startswith("data:image/jpeg"))
        with Image.open(io.BytesIO(base64.b64decode(saved_photo.split(",", 1)[1]))) as im:
            check("저장 사진 900px 이하", max(im.size) <= 900, str(im.size))
        await page4.click(".item .item-thumb")
        await page4.wait_for_timeout(250)
        check("카드 사진 크게 보기", await page4.is_visible("#zoomWrap")
              and (await page4.get_attribute("#zoomImg", "src")) == saved_photo)
        await page4.click("#zoomWrap", position={"x": 8, "y": 8})
        await page4.wait_for_timeout(150)
        check("배경 누르면 확대 닫힘", await page4.is_hidden("#zoomWrap"))
        await ctx4.close()

        # ─────────────────────────────────────────────
        print("\n[9] JSON 내보내기 · 가져오기")
        ctx5, page5 = await new_page(browser, seed=SEED)
        await goto(page5, port)
        await page5.wait_for_timeout(250)
        await page5.click("#backupBtn")
        await page5.wait_for_timeout(250)
        check("백업 시트", await page5.is_visible("#backupWrap"))
        info = await page5.inner_text("#backupInfo")
        check("백업 정보", "항목 7개" in info and "사진 1장" in info, info)
        backup_path = None
        try:
            async with page5.expect_download(timeout=12000) as dl_info:
                await page5.click("#exportBtn")
            dl = await dl_info.value
            backup_path = os.path.join(FIX, "backup.json")
            await dl.save_as(backup_path)
            check("백업 파일 이름", dl.suggested_filename == f"days-left-backup-{TODAY.isoformat()}.json",
                  dl.suggested_filename)
            data = json.load(open(backup_path, encoding="utf-8"))
            check("백업 app", data.get("app") == "days-left")
            check("백업 항목 7개", len(data.get("items", [])) == 7, str(len(data.get("items", []))))
            check("백업에 사진 포함", any(it.get("photo") for it in data["items"]))
            check("백업에 완료 항목 포함", sum(1 for it in data["items"] if it.get("done")) == 2)
            check("백업 후 시트 닫힘", await page5.is_hidden("#backupWrap"))
            check("백업 토스트", "내려받았어요" in (await page5.inner_text("#toast")))
        except Exception as exc:
            check("백업 내려받기", False, str(exc))

        if backup_path:
            ctx6, page6 = await new_page(browser)
            await goto(page6, port)
            check("복원 전 빈 목록", await page6.locator(".item").count() == 0)
            await page6.click("#backupBtn")
            await page6.wait_for_timeout(200)
            await page6.set_input_files("#importInput", backup_path)
            await page6.wait_for_timeout(500)
            check("가져오기 확인 창", await page6.is_visible("#confirmWrap"))
            check("가져오기 개수 안내", "7개 항목" in (await page6.inner_text("#confirmTitle")),
                  await page6.inner_text("#confirmTitle"))
            await page6.click("#confirmOk")
            await page6.wait_for_timeout(600)
            check("복원 후 진행 중 5", await page6.locator(".item").count() == 5,
                  f"{await page6.locator('.item').count()}개")
            check("복원 후 완료됨 2", (await page6.inner_text("#statDone")) == "2")
            check("복원된 사진 썸네일", await page6.locator(".item-thumb img").count() == 1)
            restored = await stored_items(page6)
            laundry = [it for it in restored if it["id"] == "seed-laundry"][0]
            check("복원 사진 동일", laundry["photo"] == receipt_url)
            check("복원 메모 동일", laundry["memo"] == "맑은세탁 · 접수 1234 · 02-123-4567")

            bad = os.path.join(FIX, "bad.json")
            open(bad, "w", encoding="utf-8").write('{"hello": "world"}')
            await page6.click("#backupBtn")
            await page6.wait_for_timeout(200)
            await page6.set_input_files("#importInput", bad)
            await page6.wait_for_timeout(500)
            check("잘못된 파일 안내", "백업 파일이 아니에요" in (await page6.inner_text("#toast")),
                  await page6.inner_text("#toast"))
            check("잘못된 파일은 목록 유지", await page6.locator(".item").count() == 5)
            await ctx6.close()

        # ─────────────────────────────────────────────
        print("\n[10] 새로고침 유지 · 오프라인 · 1280 레이아웃")
        ctx7, page7 = await new_page(browser, seed=[])
        await goto(page7, port)
        await form_open(page7)
        await page7.click('#presetGrid button[data-preset="anniv"]')
        await page7.fill("#fMemo", "결혼 9주년")
        await page7.click("#addSave")
        await page7.wait_for_timeout(450)
        check("새 항목 1개", await page7.locator(".item").count() == 1)
        await page7.reload(wait_until="networkidle")
        await page7.wait_for_function("document.documentElement.dataset.ready === '1'")
        await page7.wait_for_timeout(200)
        check("새로고침해도 남아 있음", await page7.locator(".item").count() == 1
              and "🎉 기념일" in (await page7.inner_text(".item")))
        check("새로고침해도 D-1", "D-1" in (await page7.inner_text(".item")))

        try:
            await page7.evaluate("navigator.serviceWorker.ready.then(r => !!(r && r.active))")
            await page7.wait_for_timeout(700)
            await ctx7.set_offline(True)
            await page7.reload(wait_until="domcontentloaded")
            await page7.wait_for_function("document.documentElement.dataset.ready === '1'", timeout=12000)
            check("오프라인에서도 앱이 열림", True)
            check("오프라인에서도 목록 유지", await page7.locator(".item").count() == 1)
        except Exception as exc:
            check("오프라인 실행", False, str(exc))
        finally:
            try:
                await ctx7.set_offline(False)
            except Exception:
                pass
            await ctx7.close()

        ctx8, page8 = await new_page(browser, width=1280, height=900, seed=SEED)
        await goto(page8, port)
        await page8.wait_for_timeout(250)
        overflow = await page8.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check("1280 가로 넘침 0", overflow <= 1, f"{overflow}px")
        box = await page8.locator(".app").bounding_box()
        check("1280에서도 480 폭", 460 <= box["width"] <= 482, str(box["width"]))
        await page8.screenshot(path=os.path.join(SHOTS, "04_desktop_1280.png"))
        await form_open(page8)
        overflow = await page8.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check("1280 시트 가로 넘침 0", overflow <= 1, f"{overflow}px")
        sheet_box = await page8.locator(".sheet-full").bounding_box()
        check("1280 시트는 480 폭", sheet_box["width"] <= 482, str(sheet_box["width"]))
        await page8.click("#addClose")
        await page8.wait_for_timeout(200)

        # 시트를 열면 배경 스크롤 잠금·닫으면 위치 복원
        await page8.evaluate("window.scrollTo(0, 200)")
        await page8.wait_for_timeout(150)
        before_y = await page8.evaluate("window.scrollY")
        await page8.click("#addBtn")
        await page8.wait_for_timeout(250)
        check("시트 열면 배경 잠금", await page8.evaluate(
            "() => document.body.classList.contains('modal-open')"))
        check("배경 top = 열기 전 스크롤", (await page8.evaluate("document.body.style.top")) == f"-{before_y}px",
              await page8.evaluate("document.body.style.top"))
        await page8.click("#addClose")
        await page8.wait_for_timeout(300)
        check("시트 닫으면 스크롤 복원", abs((await page8.evaluate("window.scrollY")) - before_y) <= 1,
              f"{before_y} → {await page8.evaluate('window.scrollY')}")
        await ctx8.close()
        await ctx5.close()

        await browser.close()
    srv.shutdown()

    # ─────────────────────────────────────────────
    print("\n[11] 외부 전송 · 콘솔 오류")
    check("외부 서버로 보내는 요청 0", len(EXTERNAL) == 0, " | ".join(EXTERNAL[:3]))
    real_errors = [e for e in ERRORS if "favicon" not in e.lower()]
    check("콘솔 오류 0", len(real_errors) == 0, " | ".join(real_errors[:4]))

    print("\n" + "─" * 58)
    print(f"통과 {len(PASS)} · 실패 {len(FAIL)} · 경고 {len(WARN)}")
    if WARN:
        for w in WARN:
            print("  ! ", w)
    if FAIL:
        print("\n실패 항목:")
        for f in FAIL:
            print("  ✗ ", f)
        sys.exit(1)
    print("🎉 모든 검증 통과!")
    print("스크린샷:", SHOTS)


if __name__ == "__main__":
    asyncio.run(run())
