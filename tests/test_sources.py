"""소스 파서 검증. 실제 사이트의 구조를 흉내 낸 작은 조각으로 확인한다 (네트워크 없음)."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from radar import classify, dates, net, sources  # noqa: E402
from radar.sources import aifactory, aifilmcontests, devpost, linkareer, wevity  # noqa: E402

TODAY = "2026-12-23"


def ld(data) -> str:
    return f'<html><head><script type="application/ld+json">{json.dumps(data)}</script></head><body></body></html>'


class ClassifyTests(unittest.TestCase):
    def test_won(self):
        self.assertEqual(classify.parse_won("1억 2천만원"), 120_000_000)
        self.assertEqual(classify.parse_won("3억 5000만 원"), 350_000_000)
        self.assertEqual(classify.parse_won("1,200만 원"), 12_000_000)
        self.assertIsNone(classify.parse_won("추후 공지"))

    def test_host_type(self):
        self.assertEqual(classify.host_type("과학기술정보통신부 · NIA"), "정부·공공")
        self.assertEqual(classify.host_type("대전광역시"), "지자체")
        self.assertEqual(classify.host_type("SK텔레콤"), "대기업")
        self.assertEqual(classify.host_type("부산과학기술대학교"), "기타")
        self.assertEqual(classify.host_type("국립현대미술관"), "기타")

    def test_host_type_ignores_company_names_that_look_public(self):
        self.assertEqual(classify.host_type("(주)케이미디어진흥원"), "기타")
        self.assertEqual(classify.host_type("한국콘텐츠진흥원"), "정부·공공")

    def test_ai_word_needs_a_word_boundary(self):
        for title in ("AI 영상 공모전", "서울국제AI광고영상제", "ChatGPT 활용 대회", "생성형AI 아이디어"):
            self.assertTrue(classify.has_ai_word(title), title)
        for title in ("BANDAI NAMCO 오디션", "SOURCE MUSIC DAILY AUDITION", "MAX 챌린지"):
            self.assertFalse(classify.has_ai_word(title), title)

    def test_board_posts_that_are_not_contests(self):
        for title in ("뉴테이크 AI 영상 공모전", "DEEPX NPU Physical AI Challenge 2027", "한국인공지능올림피아드 (KOAI) 2027",
                      "아시아창의력올림피아드 참가자 모집", "AI 신약개발 캠프"):
            self.assertTrue(classify.looks_like_contest(title), title)
        for title in ("한국AI융합사회복지평생교육협회 자원봉사자(경기북부) 모집", "AI 서포터즈 3기",
                      "공모전 준비 중이라면? AI 교정 서비스와 함께!"):
            self.assertFalse(classify.looks_like_contest(title), title)

    def test_ai_contest(self):
        banned = ("생성형 AI로 만든 작품은 응모 불가", "AI 사용 불가: 생성형 AI 활용 제작물은 전면 제외",
                  "AI로 생성한 이미지는 접수받지 않습니다")
        for text in banned:
            self.assertEqual(classify.ai_contest(text), (False, "AI 생성물 응모 금지"), text)
        self.assertEqual(classify.ai_contest("제출 형식: PSD, AI 파일")[0], False)
        allowed = ("AI 부문 신설. 일반 부문은 AI 사용 금지", "생성형 AI를 활용한 영상",
                   "약관 미동의 시 심사에서 제외됩니다.\nAI 사용 내역이 사실과 다르면 심사에서 제외합니다",
                   "생성형 AI는 창작 과정에서의 보조 수단으로 활용 가능하며")
        for text in allowed:
            self.assertTrue(classify.ai_contest(text)[0], text)

    def test_ai_welcome_means_ai_made_works_are_accepted(self):
        welcome = ("AI 도구를 자유롭게 활용할 수 있어 전공과 관계없이 누구나 참여할 수 있습니다",
                   "직접 촬영·편집 또는 AI 활용 모두 가능합니다", "직접 촬영한 영상과 AI로 만든 영상 모두 환영합니다",
                   "생성형 AI 사용 가능", "AI를 활용한 작품도 응모 가능합니다", "AI 활용 여부 무관")
        for text in welcome:
            self.assertTrue(classify.ai_welcome(text), text)
        not_welcome = ("AI 활용 가능 여부를 기재해 주세요", "생성형 AI는 창작 과정에서의 보조 수단으로 활용 가능하며",
                       "AI 활용 가능 (단, 보조 수단에 한함)", "AI 활용 가능.\nAI로 생성한 이미지는 접수받지 않습니다",
                       "영상의 최대 30%까지 AI 기반 요소를 포함할 수 있습니다", "심사위원: AI 전문가", "DAILY 사용 가능", "")
        for text in not_welcome:
            self.assertFalse(classify.ai_welcome(text), text)

    def test_ai_track_needs_an_explicit_section(self):
        self.assertTrue(classify.has_ai_track("· AI 생성 이미지 부문\n- AI 특별상 (3명)"))
        self.assertTrue(classify.has_ai_track("- AI 게임 부문 : AI와의 상호작용을 핵심 요소로 활용한 창작 게임"))
        self.assertFalse(classify.has_ai_track("일반 게임 부문"))
        self.assertFalse(classify.has_ai_track("생성형 AI는 보조 수단으로 활용 가능"))
        self.assertFalse(classify.has_ai_track("DAILY 부문"))

    def test_kr_category(self):
        cases = {"서울대학교 AI 게임잼": "해커톤·개발", "'대놓고 AI' 작곡 공모전": "음악",
                 "AI 기본사회를 위한 아이디어 경진대회": "아이디어·기획", "AI 온이음 챌린지 - AI 경진대회": "데이터·알고리즘",
                 "AI 패션 디자인 콘테스트": "AI 이미지·아트", "AI 플레이 콘텐츠 제작 공모전": "AI영상·콘텐츠"}
        for title, want in cases.items():
            self.assertEqual(classify.kr_category(title), want, title)
        self.assertEqual(classify.kr_category("AI 등단전", "캐릭터/만화/게임"), "AI 이미지·아트")   # 제목에 단서가 없을 때만
        self.assertEqual(classify.kr_category("AI 해커톤", "캐릭터/만화/게임"), "해커톤·개발")

    def test_prize_is_not_confused_with_fees_or_credits(self):
        cases = {
            "A branded $50,000 AI film contest: make a short audition film.": (50000, None),
            "Low entry fees ($10–$40 depending on deadline tier). Awards night in Berlin.": (None, None),
            "Rolling grant fund offering $5K–$1M+ per project plus up to $2M in Runway credits.": (1000000, 2000000),
            "Student Awards; $450,000+ in cash and travel perks.": (450000, None),
            "$1K+ cash and $25K+ in promotional/partner awards on the line.": (1000, None),
            "Seven awards. Entries run to March 1 at US$99 per work.": (None, None),
            "16 competition categories and tiered entry fees as low as $10 for Gold members.": (None, None),
            "Two categories split by budget so a £900 film is not judged against a £30,000 one.": (None, None),
            "Nine film awards pay 18 winning places at €1,000 each.": (1080, None),
            "Laurels and screening only": (None, None),
        }
        for text, (cash, credit) in cases.items():
            found = classify.prize_usd(text)
            self.assertEqual((found["cash"], found["credit"]), (cash, credit), text)
        self.assertTrue(classify.prize_usd("The prize pool is valued at $150,000, including computing credits.")["rough"])
        self.assertFalse(classify.prize_usd("$30,000 prize pool for AI-made drama series.")["rough"])

    def test_global_category_uses_the_title_only(self):
        self.assertEqual(classify.global_category("Global AI Music Video Awards"), "음악·MV")
        self.assertEqual(classify.global_category("AI Film & Ads Awards India"), "AI 광고")
        self.assertEqual(classify.global_category("Chroma Awards — Season 2"), "AI 필름")

    def test_creative_filter(self):
        self.assertTrue(classify.is_creative("Agentic Cinema Hackathon", strict=True))
        self.assertFalse(classify.is_creative("3D Websites Design Hackathon", strict=True))
        self.assertTrue(classify.is_creative("3D Websites Design Hackathon"))


    def test_org_tier_trusts_only_unmistakable_names(self):
        self.assertEqual(classify.org_tier("Runway"), "top")
        self.assertEqual(classify.org_tier("Magnific & Kling (Kuaishou)"), "top")
        self.assertEqual(classify.org_tier("Unknown Studio", "Adobe Firefly Film Challenge"), "top")
        self.assertEqual(classify.org_tier("Chroma Awards (incubated by ElevenLabs)"), "major")
        self.assertEqual(classify.org_tier("ITU / UN AI for Good"), "major")
        for name in ("Big Apple Film Festival", "MetaMorph × TapNow", "World Film Festival in Cannes",
                     "Un festival de cine con IA", "Leonardo da Vinci Film Society", "Amazonas Film Fest", ""):
            self.assertEqual(classify.org_tier(name), "mid", name)


class DateTests(unittest.TestCase):
    def test_epoch_is_read_in_korean_time(self):
        self.assertEqual(dates.iso_from_any(1798729140000), "2026-12-31")     # 12/31 23:59 KST
        self.assertEqual(dates.iso_from_any("2027-01-05T23:59:00+09:00"), "2027-01-05")
        self.assertIsNone(dates.iso_from_any(""))

    def test_find_dates_skips_impossible_days(self):
        self.assertEqual(dates.find_dates("2026.12.01 ~ 2027.1.15, 2026.13.40"), ["2026-12-01", "2027-01-15"])


class LinkareerTests(unittest.TestCase):
    def list_html(self):
        cache = {
            "ROOT_QUERY": {"__typename": "Query"},
            "Activity:101": {"id": 101, "title": "2026 생성형 AI 영상 공모전", "organizationName": "한국콘텐츠진흥원",
                             "recruitCloseAt": 1798729140000, "viewCount": 4664, "scrapCount": 350},
            "Activity:102": {"id": 102, "title": "지난 AI 공모전", "recruitCloseAt": "2026-01-01"},
            "Activity:103": {"id": 103, "title": "마케팅 서포터즈 모집", "recruitCloseAt": "2027-01-01"},
            "Activity:104": {"id": 104, "title": "달력 일러스트 공모전", "recruitCloseAt": "2027-01-01"},
        }
        data = {"props": {"pageProps": {"__APOLLO_STATE__": cache}}}
        return f'<html><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></body></html>'

    def test_list_keeps_open_ai_and_creative_candidates(self):
        candidates, seen = linkareer.parse_list(self.list_html(), TODAY)
        self.assertEqual(seen, 4)
        self.assertEqual([(c["id"], c["ai_in_title"]) for c in candidates], [("101", True), ("104", False)])
        self.assertEqual(candidates[0]["close"], "2026-12-31")
        self.assertEqual((candidates[0]["views"], candidates[0]["scraps"]), (4664, 350))
        self.assertEqual((candidates[1]["views"], candidates[1]["scraps"]), (None, None))

    def test_list_reports_a_broken_page(self):
        self.assertIsNone(linkareer.parse_list("<html><body>점검 중</body></html>", TODAY))

    def detail_html(self, extra=""):
        return f"""<html><body><h1>2026 생성형 AI 영상 공모전</h1>
          <div>참여대상</div><div>대학생</div>
          <div>시상규모</div><div>1,200만 원</div>
          <div>접수기간</div><div>2026.12.01 ~ 2027.01.15</div>
          <div>홈페이지</div><div>https://example.org/contest.</div>
          <div>활동혜택</div><div>전시기회, 기타</div>
          <div>공모분야</div><div>영상/UCC</div>
          <div>추가혜택</div><div>입상자 인턴 채용 연계</div>
          <p>대상: 500만 원</p><p>{extra}</p></body></html>"""

    def candidate(self, **kw):
        return {"id": "101", "title": "2026 생성형 AI 영상 공모전", "host": "한국콘텐츠진흥원",
                "close": "2026-12-31", "ai_in_title": True, **kw}

    def test_detail_builds_a_record(self):
        record, reason = linkareer.parse_detail(self.detail_html(), self.candidate(), "https://linkareer.com/activity/101")
        self.assertEqual(reason, "")
        self.assertEqual(record["id"], "lk-101")
        self.assertEqual((record["start"], record["deadline"]), ("2026-12-01", "2027-01-15"))
        self.assertEqual(record["prizeTotal"], 12_000_000)
        self.assertEqual(record["topPrize"], "1등 500만 원")
        self.assertEqual(record["hostType"], "정부·공공")
        self.assertEqual(record["cat"], "AI영상·콘텐츠")
        self.assertEqual(record["whoType"], "대학생")
        self.assertEqual(record["bonus"], ["전시기회", "입상자 인턴 채용 연계"])
        self.assertEqual(record["url"], "https://example.org/contest")
        self.assertEqual(record["verify"], [])
        self.assertEqual((record["views"], record["scraps"]), (None, None))
        seen, _ = linkareer.parse_detail(self.detail_html(), self.candidate(views=4664, scraps=350), "https://x")
        self.assertEqual((seen["views"], seen["scraps"]), (4664, 350))

    def test_conflicting_deadline_is_flagged_even_with_a_known_prize(self):
        record, _ = linkareer.parse_detail(self.detail_html("접수 기간 : ~ 2026. 12. 20"), self.candidate(), "u")
        self.assertEqual((record["deadline"], record["verify"]), ("2027-01-15", ["deadline"]))

    def test_detail_rejects_contests_that_ban_ai(self):
        record, reason = linkareer.parse_detail(
            self.detail_html("생성형 AI로 제작한 작품은 응모 불가"), self.candidate(), "u")
        self.assertIsNone(record)
        self.assertEqual(reason, "AI 생성물 응모 금지")

    def test_detail_without_ai_in_the_title_needs_a_track_or_a_welcome(self):
        plain = self.candidate(title="달력 일러스트 공모전", ai_in_title=False)
        self.assertIsNone(linkareer.parse_detail(self.detail_html("심사위원: AI 전문가"), plain, "u")[0])
        self.assertIsNone(linkareer.parse_detail(self.detail_html("생성형 AI는 보조 수단으로 활용 가능"), plain, "u")[0])
        track, _ = linkareer.parse_detail(self.detail_html("올해는 AI 부문을 신설했습니다"), plain, "u")
        self.assertNotIn("AI 활용 가능", track["tags"])
        welcome, _ = linkareer.parse_detail(self.detail_html("직접 그린 그림과 AI 활용 모두 가능합니다"), plain, "u")
        self.assertEqual(welcome["tags"][0], "AI 활용 가능")
        self.assertIn("AI로 만든 작품도 받는다고", welcome["note"])
        titled, _ = linkareer.parse_detail(self.detail_html("AI 활용 모두 가능합니다"), self.candidate(), "u")
        self.assertNotIn("AI 활용 가능", titled["tags"])          # 제목이 AI 공모전이면 표시하지 않는다


class WevityTests(unittest.TestCase):
    LIST = """<html><body><ul class="list">
      <li class="top"><div class="tit">공모전명</div><div class="organ">주최사</div></li>
      <li><div class="tit"><a href="?c=find&amp;s=1&amp;gub=1&amp;sw=AI&amp;gbn=view&amp;gp=1&amp;ix=112589">
            뉴테이크 AI 영상 공모전 <span class="stat new">신규</span><span class="stat spec">SPECIAL</span></a>
            <div class="sub-tit">분야 : 영상/UCC/사진</div></div>
          <div class="organ">뉴테이크</div><div class="day">D-13 <span class="dday ing">접수중</span></div></li>
      <li><div class="tit"><a href="?c=find&amp;ix=200">AI 서포터즈 3기 모집</a></div><div class="organ">어느 협회</div></li>
      <li><div class="tit"><a href="?c=find&amp;ix=300">공모전 준비 중이라면? AI 교정 서비스와 함께!</a></div></li>
      <li><div class="tit"><a href="?c=find&amp;ix=400">우리 동네 홍보영상 공모전</a></div><div class="organ">어느 군청</div></li>
      <li><div class="tit"><a href="?c=find&amp;ix=500">East of Taiwan 여행 수기 모음</a></div></li>
    </ul></body></html>"""

    def detail_html(self, prize="3천만원~1천만원", first="300만원", body="AI로 만든 30초 영상을 받습니다.",
                    period="2026-12-07 ~ 2027-01-05"):
        return f"""<html><body><div class="contest-detail"><div class="cd-area"><ul class="cd-info-list">
          <li><span class="tit">분야</span> 영상/UCC/사진</li>
          <li><span class="tit">응모대상</span> 일반인, 대학생</li>
          <li><span class="tit">주최/주관</span> 뉴테이크 / 어느 스튜디오</li>
          <li class="dday-area"><span class="tit">접수기간</span> {period} <span class="cil-dday">D-13</span></li>
          <li><span class="tit">총 상금</span> {prize}</li>
          <li><span class="tit">1등 상금</span> {first}</li>
          <li><span class="tit">홈페이지</span> <a href="https://example.org/event" target="_blank">https://example.org/event</a></li>
          <li class="sns"><span class="tit"></span><a href="javascript:void(0)">공유</a></li>
        </ul></div><div class="comm-desc">{body}</div></div></body></html>"""

    def candidate(self, **kw):
        return {"id": "112589", "title": "뉴테이크 AI 영상 공모전", "host": "뉴테이크", "ai_in_title": True, **kw}

    def test_list_reads_rows_without_badges(self):
        rows = wevity.parse_list(self.LIST)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0], {"id": "112589", "title": "뉴테이크 AI 영상 공모전", "host": "뉴테이크"})

    def test_list_tells_a_broken_page_from_an_empty_one(self):
        self.assertIsNone(wevity.parse_list("<html><body>점검 중</body></html>"))
        self.assertEqual(wevity.parse_list('<html><body><ul class="list"><li class="top">공모전명</li></ul></body></html>'), [])

    def test_pick_drops_recruiting_posts_and_adverts(self):
        picked = wevity.pick(wevity.parse_list(self.LIST))
        self.assertEqual([(c["id"], c["ai_in_title"]) for c in picked], [("112589", True), ("400", False)])
        game = [{"id": "9", "title": "제3회 글로벌 게임개발 공모전", "host": ""}, {"id": "10", "title": "단편영화 공모전", "host": ""},
                {"id": "11", "title": "대학생 논문 공모전", "host": ""}]
        self.assertEqual([c["id"] for c in wevity.pick(game)], ["9", "10"])    # 게임 · 영화도 본문을 확인해 본다

    def test_detail_builds_a_record(self):
        url = wevity.VIEW_URL.format(id="112589")
        record, reason = wevity.parse_detail(self.detail_html(), self.candidate(), url)
        self.assertEqual(reason, "")
        self.assertEqual(record["id"], "wv-112589")
        self.assertEqual((record["start"], record["deadline"]), ("2026-12-07", "2027-01-05"))
        self.assertEqual((record["prizeTotal"], record["prizeMin"], record["prizeMax"], record["prizeApprox"]),
                         (None, 10_000_000, 30_000_000, True))
        self.assertEqual(record["topPrize"], "1등 300만원")
        self.assertEqual(record["verify"], ["prize"])
        self.assertEqual(record["cat"], "AI영상·콘텐츠")
        self.assertEqual((record["who"], record["whoType"]), ("일반인, 대학생", "전국민"))
        self.assertEqual(record["url"], "https://example.org/event")
        self.assertEqual(record["source"], "wevity")

    def test_prize_column(self):
        self.assertEqual(wevity.read_prize("5,024만 원 상당"), {"prizeTotal": 50_240_000})
        self.assertEqual(wevity.read_prize("1천만원이하"), {"prizeMax": 10_000_000, "prizeApprox": True})
        self.assertEqual(wevity.read_prize("5천만원이상"), {"prizeMin": 50_000_000, "prizeApprox": True})
        self.assertEqual(wevity.read_prize("다양한 혜택"), {})
        exact, _ = wevity.parse_detail(self.detail_html(prize="2,000만 원", first=""), self.candidate(), "u")
        self.assertEqual((exact["prizeTotal"], exact["verify"], exact["topPrize"]), (20_000_000, [], ""))
        self.assertNotIn("prizeApprox", exact)

    def test_detail_falls_back_to_the_listing_page(self):
        html = self.detail_html().replace('<a href="https://example.org/event" target="_blank">https://example.org/event</a>', "")
        record, _ = wevity.parse_detail(html, self.candidate(), "https://www.wevity.com/?ix=1")
        self.assertEqual(record["url"], "https://www.wevity.com/?ix=1")

    def test_detail_without_ai_in_the_title_needs_a_track_or_a_welcome(self):
        plain = self.candidate(id="400", title="우리 동네 홍보영상 공모전", ai_in_title=False)
        self.assertEqual(wevity.parse_detail(self.detail_html(body="심사위원: AI 전문가"), plain, "u"), (None, ""))
        track, _ = wevity.parse_detail(self.detail_html(body="올해는 AI 영상 부문을 신설했습니다."), plain, "u")
        self.assertEqual((track["id"], track["tags"]), ("wv-400", []))
        welcome, _ = wevity.parse_detail(self.detail_html(body="직접 촬영한 영상과 AI로 만든 영상 모두 환영합니다."), plain, "u")
        self.assertEqual(welcome["tags"], ["AI 활용 가능"])
        self.assertIn("AI로 만든 작품도 받는다고", welcome["note"])

    def test_detail_rejects_banned_ai_and_missing_dates(self):
        banned = wevity.parse_detail(self.detail_html(body="생성형 AI로 제작한 작품은 응모 불가"), self.candidate(), "u")
        self.assertEqual(banned, (None, "AI 생성물 응모 금지"))
        undated = wevity.parse_detail(self.detail_html(period="상시"), self.candidate(), "u")
        self.assertEqual(undated, (None, "접수기간 없음"))
        self.assertEqual(wevity.parse_detail("<html><body>점검 중</body></html>", self.candidate(), "u"), (None, "정보 표 없음"))


class AifactoryTests(unittest.TestCase):
    HTML = """<ul class="taskList_task_list__x1y2">
      <li><p class="w-full text-center truncate">참가 접수중</p>
          <p style="background: linear-gradient(red, blue)">전국민 AI 경진대회</p>
          <p class="text-lg font-bold">AI 오류 탐지 챌린지</p>
          <span>총상금 9,000만원</span><span>2026.12.01</span><span>2027.02.28</span></li>
      <li><p class="w-full text-center truncate">종료</p><p class="text-lg font-bold">끝난 AI 대회</p></li>
      <li><p class="w-full text-center truncate">접수중</p><p class="text-lg font-bold">수학 퀴즈 대회</p></li>
    </ul>"""

    def test_open_ai_cards_only(self):
        records = aifactory.parse(self.HTML)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["title"], "전국민 AI 경진대회 — AI 오류 탐지 챌린지")
        self.assertEqual(record["prizeTotal"], 90_000_000)
        self.assertEqual((record["start"], record["deadline"]), ("2026-12-01", None))      # 카드의 끝 날짜는 본선 끝이다
        self.assertEqual(record["verify"], ["deadline"])
        self.assertEqual(aifactory.read_deadline("<p>참가 접수</p><p>2026.12.11 13:00 ~ 2027.01.07 18:00</p><p>대회 기간</p><p>2026.12.11 ~ 2027.02.22</p>"),
                         ["2026-12-11", "2027-01-07"])

    def test_missing_list_is_reported(self):
        self.assertIsNone(aifactory.parse("<html><body></body></html>"))


class FilmContestTests(unittest.TestCase):
    def event(self, **over):
        return {"@context": "https://schema.org", "@type": "Event", "name": "Example AI Film Awards",
                "description": "Grand prize of $25,000 for the best AI short film.",
                "endDate": "2027-03-01T00:00:00Z", "url": "https://example.org/awards",
                "organizer": {"@type": "Organization", "name": "Example Studio"},
                "offers": {"@type": "Offer", "price": "25", "priceCurrency": "USD",
                           "validThrough": "2027-02-10T23:59:00Z"}, **over}

    def test_sitemap_keeps_contest_pages_open_ones_first(self):
        def url(loc, priority=None):
            extra = f"<priority>{priority}</priority>" if priority else ""
            return f"<url>\n<loc> {loc} </loc>\n<lastmod>2026-12-01</lastmod>{extra}</url>"
        base = "https://aifilmcontests.com"
        xml = "<urlset>" + url(base, "1") + url(f"{base}/contests/old", "0.35") + url(f"{base}/contests/plain") \
            + url(f"{base}/contests/open-a", "0.9") + url(f"{base}/blog/x", "0.9") + url(f"{base}/contests/open-b", "0.9") + "</urlset>"
        self.assertEqual(aifilmcontests.parse_sitemap(xml),
                         [f"{base}/contests/open-a", f"{base}/contests/open-b", f"{base}/contests/plain", f"{base}/contests/old"])

    def test_event_becomes_a_record(self):
        record = aifilmcontests.parse_detail(ld(self.event()), "https://aifilmcontests.com/contests/example-awards/", TODAY)
        self.assertEqual(record["id"], "afc-example-awards")
        self.assertEqual(record["deadline"], "2027-02-10")       # 접수 마감(validThrough)이 행사 종료일보다 우선
        self.assertEqual((record["cash"], record["fee"], record["feeText"]), (25000, "paid", "참가비 USD 25"))
        self.assertEqual(record["org"], "Example Studio")
        self.assertEqual(record["verify"], [])
        self.assertEqual(record["listing"], "https://aifilmcontests.com/contests/example-awards/")
        self.assertNotIn("Grand prize", record["note"])          # 소개글은 옮겨 싣지 않는다
        self.assertIn("2027-03-01", record["note"])

    def test_free_freeform_and_unpublished_prices(self):
        def parse(price):
            return aifilmcontests.parse_detail(ld(self.event(offers={"price": price})), "u/x", TODAY)
        self.assertEqual((parse("0")["fee"], parse("0")["deadline"]), ("free", "2027-03-01"))
        self.assertEqual((parse("Tiered on FilmFreeway")["fee"], parse("Tiered on FilmFreeway")["feeText"]),
                         ("paid", "참가비 있음 · Tiered on FilmFreeway"))
        unknown = parse("Not published — check official site")
        self.assertEqual((unknown["fee"], unknown["feeText"], "fee" in unknown["verify"]), (None, "참가비 미공개", True))

    def test_fee_in_the_description_is_not_a_prize(self):
        record = aifilmcontests.parse_detail(ld(self.event(
            name="Global AI Music Video Awards", description="Low entry fees ($10–$40 by deadline tier). Awards gala in May.")), "u/x", TODAY)
        self.assertEqual((record["cash"], record["verify"], record["cat"]), (None, [], "음악·MV"))

    def test_estimated_prize_is_flagged(self):
        record = aifilmcontests.parse_detail(ld(self.event(
            description="The prize pool is valued at $150,000, including cash awards and computing credits.")), "u/x", TODAY)
        self.assertEqual((record["cash"], record["verify"]), (150000, ["prize"]))

    def test_ended_cancelled_or_missing_events_are_skipped(self):
        self.assertIsNone(aifilmcontests.parse_detail(ld(self.event(offers={}, endDate="2026-01-01")), "u/x", TODAY))
        self.assertIsNone(aifilmcontests.parse_detail(
            ld(self.event(eventStatus="https://schema.org/EventCancelled")), "u/x", TODAY))
        self.assertIsNone(aifilmcontests.parse_detail("<html></html>", "u/x", TODAY))


class QuoteTests(unittest.TestCase):
    """권리와 시상 방식은 공고 문장을 그대로 옮긴다. 문장은 실제 공고의 꼴을 따랐다."""

    def test_rights_with_the_condition_that_follows(self):
        line = "- 수상한 곡과 영상은 주최 측에 귀속됩니다. 수익이 나면 원작자와 별도로 계약합니다. 문의는 메일로 받습니다."
        self.assertEqual(classify.rights_quotes([line]),
                         ["수상한 곡과 영상은 주최 측에 귀속됩니다. 수익이 나면 원작자와 별도로 계약합니다."])

    def test_owner_sentence_comes_before_usage(self):
        usage = [f"수상작은 {place}에 활용될 수 있습니다." for place in ("전시", "광고", "공식 SNS", "행사 홍보")]
        owner = "저작권은 창작자에게 있습니다."
        self.assertEqual(classify.rights_quotes(usage + [owner]), usage[:3] + [owner])     # 최대 4개, 권리가 먼저

    def test_rules_about_other_peoples_rights_are_not_quoted(self):
        for line in ("출품작은 제3자의 저작권, 초상권을 침해해서는 안 됩니다.",
                     "브랜드 자산의 소유권 및 지식재산권은 주최사에 있습니다.",
                     "원금 손실이 발생할 수 있으며 투자자에게 귀속됩니다.",
                     "출품작을 SNS에 전체 공개로 업로드한 뒤 URL을 제출합니다.",
                     "저작권 신탁단체에 등록된 곡은 제출할 수 없습니다.",
                     "출품작의 저작권을 적법하게 보유한 경우에 한함"):
            self.assertEqual(classify.rights_quotes([line]), [], line)

    def test_the_proviso_on_the_next_line_is_never_dropped(self):
        self.assertEqual(
            classify.rights_quotes(["- 저작권은 응모자에게 있습니다.", "- 단, 수상작의 저작재산권은 주최기관에 양도하여야 합니다."]),
            ["저작권은 응모자에게 있습니다. 단, 수상작의 저작재산권은 주최기관에 양도하여야 합니다."])

    def test_transfer_and_exclusivity_are_always_quoted(self):
        for line in ("수상자는 저작재산권을 주최기관에 양도해야 합니다.",
                     "수상작의 저작권 일체는 주최기관에 귀속되며, 주최기관은 이를 자유롭게 활용할 수 있습니다.",
                     "수상작의 저작권은 주최 측에 귀속되며, 원본 파일 제출을 요청할 수 있습니다.",
                     "수상작은 1년까지 우리 앱에서만 운영합니다. 지키지 않으면 수상이 취소됩니다.",
                     "수상 캐릭터는 웹툰으로 재탄생해 공식 SNS에 게시될 수 있습니다",
                     "1등 곡의 음원 수익과 권리 지분은 수상 후 별도로 협의합니다."):
            self.assertEqual(classify.rights_quotes([line]), [line])

    def test_procedures_are_not_rights(self):
        for line in ("작품 접수는 홈페이지에 있는 양식을 이용합니다.", "수상작은 1월 20일 홈페이지에 공개합니다.",
                     "수상작 발표: 2027년 1월 10일 홈페이지에 게시합니다.",
                     "작품 제출 시 저작권 관련 문제가 발생할 경우 모든 책임은 응모자에게 있습니다."):
            self.assertEqual(classify.rights_quotes([line]), [], line)

    def test_vouchers_inside_a_total_worth(self):
        row = "참가상 (추첨 10명) 상품권 5만원권"
        self.assertEqual(classify.mixed_prize(["시상내역 : 총상금 200만원 상당", row]), row)
        self.assertEqual(classify.mixed_prize(["총상금 200만원", row]), "")
        self.assertTrue(classify.mixed_prize(["총상금 200만원 (전액 온누리상품권)"]))
        self.assertEqual(classify.mixed_prize(["총상금 500만원 전액 현금 지급 (상품권 지급 아님)"]), "")
        self.assertEqual(classify.mixed_prize(["총상금에는 이용권이 포함되지 않습니다."]), "")

    def test_long_quote_is_cut_visibly(self):
        quote = classify.rights_quotes(["저작권은 창작자에게 있으며 " + "그리고 조건이 " * 60 + "붙습니다."])[0]
        self.assertTrue(len(quote) <= 241 and quote.endswith("…"))

    def test_mixed_prize(self):
        for line in ("● 시상규모: 총 상금 500만원(2개 부문 총 10편, 온누리상품권 지급)",
                     "현금 2,200만 원과 크레딧·플랜 2,824만 원 상당으로 구성됩니다.",
                     "총상금 최대 1,000만 원 규모 (AI 제작 크레딧 포함)",
                     "※ 시상금액 상당의 상품(상품권 등) 지급"):
            self.assertTrue(classify.mixed_prize([line]), line)
        for line in ("[Track2] 10팀, 총상금 2,000만원 + 크레딧 $1,000", "참가상 (추첨 10명) 상품권 5만원권 지급",
                     "총상금 500만원, 참가자 전원 이용권 지급", "총상금 500만원 및 상품권 지급", "총상금 400만 원"):
            self.assertEqual(classify.mixed_prize([line]), "", line)

    def test_body_lines_stay_inside_the_notice(self):
        html = ("<article id='DETAIL'><p>저작권은 <b>창작자</b>에게<span> 있습니다.</span></p><div>둘<br>셋</div></article>"
                "<p>남의 자기소개서</p>")
        self.assertEqual(net.body_lines(html, "article#DETAIL"), ["저작권은 창작자에게 있습니다.", "둘", "셋"])
        self.assertEqual(net.body_lines(html, "#none"), [])


class NoticeBodyTests(unittest.TestCase):
    """공고 본문을 읽어 게시판 칸의 틀린 값을 바로잡는 규칙. 예문은 실제 공고에서 가져왔다."""

    def test_school_or_region_only(self):
        for text in ("● 모집 대상: 서울대학교 학생 누구나 (전공 무관)", "📌 대상: 중원대 학생 및 괴산 지역민 (개인/팀)",
                     "■ 모집 대상 | 만 19~29세 서울/경기 청년 누구나", "참가 자격\n- 남서울대학교 재학생 (대학생, 대학원생)",
                     "◼ 참가 자격\n참여대학 재학생 총 40명\n(성균관대학교, 동국대학교)",
                     "참가자격\n부산 지역 대학 소속 대학생 개인 또는 팀(최대 5인)"):
            self.assertEqual((classify.eligibility(text) or ("", ""))[1], "지역·소속한정", text)
        self.assertEqual(classify.eligibility("■ 모집 대상\n졸업예정자\n졸업생\n미취업 지역청년(지역무관/34세이하)")[1], "취업준비생")

    def test_open_contests_stay_open(self):
        for text in ("참가 자격\n전국 대학생 및 대학원생", "지원 자격\n국내 대학교 재학생 누구나", "대상 : 200만원",
                     "■ 지원 자격\n- 만 19세 이상 누구나", "참가 자격\n4년제 대학교 재학생",
                     "참가 대상\n국내 거주 대학생\n졸업 예정자, 대학원생 포함", "● 참가 자격\n공통: 국내·외 누구나, 개인 또는 팀\n졸업예정자는 증빙 제출", ""):
            self.assertIsNone(classify.eligibility(text), text)

    def test_body_deadline_wins_when_earlier(self):
        amt = "참가 접수 :\n2026. 12. 14.(월) ~ 12. 20.(일)\n음원 게시 및 좋아요 집계 :\n2026. 12. 21.(월) ~ 12. 31.(목)"
        self.assertEqual(classify.true_deadline(amt, "2026-12-14", "2026-12-31"), ("2026-12-20", "", False))
        longer = "접수 기간 : ~ 2026. 10. 31"                       # 연장된 공고일 수 있다
        self.assertEqual(classify.true_deadline(longer, "2026-10-10", "2027-01-10"), ("2027-01-10", "", True))
        same = "접수기간\n2026.12.01 ~ 2027.01.15"
        self.assertEqual(classify.true_deadline(same, "2026-12-01", "2027-01-15"), ("2027-01-15", "", False))
        self.assertEqual(classify.true_deadline("심사 2027.1.1 ~ 1.5", "2026-12-01", "2027-01-15"), ("2027-01-15", "", False))
        self.assertEqual(dates.period_end("접수: ~ 2027. 1. 10.(일)", "2026-12-01"), "2027-01-10")
        self.assertEqual(dates.period_end("모집 기간 : ~ 1/10 (일) 자정까지", "2026-12-01"), "2027-01-10")

    def test_split_deadlines_show_the_next_one(self):
        far = "■ 고등부\n- 접수기간: 2998년 12월 14일 (월) ~ 2999년 1월 8일 (금)\n■ 중등부\n- 접수기간: 2998년 12월 14일 ~ 2999년 1월 24일"
        far = far.replace("2998", "2098").replace("2999", "2099")
        deadline, note, _ = classify.true_deadline(far, "2098-12-14", "2099-01-24")
        self.assertEqual(deadline, "2099-01-08")
        self.assertIn("마감이 달라요", note)

    def test_exact_prize_in_the_body(self):
        self.assertEqual(classify.body_prize("시상내역 : 총상금 200만원 상당"), 2_000_000)
        self.assertEqual(classify.body_prize("- 총상금 1,000만 원"), 10_000_000)
        self.assertEqual(classify.body_prize("총상금 : 2,100만원"), 21_000_000)
        self.assertIsNone(classify.body_prize("1등 상금 300만원"))
        self.assertIsNone(classify.body_prize("총 상금\n1천만원이하\n1등 상금 300만원"))    # 정보 표의 구간

    def test_notice_link(self):
        page = "https://linkareer.com/activity/1"
        for front in ("https://www.moe.go.kr", "https://www.tcs-asia.org/ko/main/", "https://www.instagram.com/some_shop", None):
            self.assertEqual(net.notice_url(front, page), page)
        for real in ("https://example.org/contest", "https://example.org/?p=3", "https://www.instagram.com/p/abc/"):
            self.assertEqual(net.notice_url(real, page), real)

    def test_prize_box(self):
        def box(text):
            found = classify.prize_box(text)
            return found["cash"], found["credit"], found["kind"]
        self.assertEqual(box("$100,000 total: $50,000 / $30,000 / $20,000"), (100000, None, ""))
        self.assertEqual(box("18 winning places × €1,000 ( €18,000 total film-competition prize fund)")[0], 19440)
        self.assertEqual(box("₩21,000,000 total (roughly $15,000 ) across 32 winners")[0], 15217)
        self.assertEqual(box("$10,000 cash top prize (Best Film) plus six further awards Best Animation: $5,000 cash"), (10000, None, "top"))
        self.assertEqual(box("$5,000–$1,000,000+ per project Up to $2,000,000 in Runway credits"), (None, 2000000, "grant"))
        self.assertEqual(box("Not yet published for 2027; the prior (4th) edition awarded a €3,000 Jury Prize"), (None, None, "unknown"))
        self.assertEqual(box("$450,000+ in cash and travel perks Genre categories pay $2,000 first"), (450000, None, ""))
        self.assertEqual(box("CNY 1.2 million total")[0], 168000)
        self.assertEqual(box("JPY 1,000,000 grand prize")[0], 6600)
        self.assertEqual(box("Trophies and laurels only, no cash prize")[0], 0)
        for text in ("Festival selection (no cash prize published)", "30+ awards (no cash published)", "no cash or sponsored prize unless formally announced"):
            self.assertIsNone(box(text)[0], text)                 # 공개하지 않은 것이지 없는 것이 아니다

    def test_global_eligibility(self):
        for text in ("Residents of India, 18+", "Open only to creators of, or legally residing in: Benin", "Ages 16 and over, creators from Spain and Latin America."):
            self.assertEqual(classify.global_who(text)[1], "지역 제한")
        self.assertEqual(classify.global_who("Open worldwide to any nationality; 18 or older")[1], "전세계 누구나")
        self.assertEqual(classify.global_who("")[1], "공고 확인")

    def test_categories(self):
        self.assertEqual(classify.kr_category("GenRank.com 개발·영상 공모전"), "AI영상·콘텐츠")
        self.assertEqual(classify.kr_category("크리스마스 AI 음악 챌린지"), "음악")
        self.assertEqual(classify.kr_category("피지컬 AI 메이커톤"), "해커톤·개발")
        self.assertEqual(classify.kr_category("AI와 신학 논문 공모전"), "기타")
        self.assertEqual(classify.kr_category("Global AI Marketing Challenge"), "AI영상·콘텐츠")
        self.assertEqual(classify.kr_category("NPU Physical AI Challenge"), "데이터·알고리즘")


class DevpostTests(unittest.TestCase):
    def item(self, **over):
        return {"id": 7, "title": "Agentic Cinema: The Blockbuster Hackathon", "invite_only": False,
                "prize_amount": '$<span data-currency-value>75,000</span>',
                "submission_period_dates": "Dec 20, 2026 - Jan 18, 2027", "organization_name": "Example Labs",
                "themes": [{"name": "Machine Learning/AI"}], "url": "https://example.devpost.com/",
                "displayed_location": {"location": "Online"}, "registrations_count": 1200, **over}

    def parse(self, *items):
        return devpost.parse_page({"hackathons": list(items)}, TODAY)

    def test_creative_hackathon_is_kept_as_film(self):
        record = self.parse(self.item())[0]
        self.assertEqual((record["id"], record["cash"], record["deadline"]), ("dp-7", 75000, "2027-01-18"))
        self.assertEqual(record["cat"], "AI 필름")
        self.assertIn("온라인", record["tags"])

    def test_filters(self):
        self.assertEqual(self.parse(self.item(title="AI Agents Build-a-thon")), [])           # 창작 대회 아님
        self.assertEqual(self.parse(self.item(invite_only=True)), [])
        self.assertEqual(self.parse(self.item(prize_amount="₹<span>500,000</span>")), [])     # 달러 아님
        self.assertEqual(self.parse(self.item(prize_amount="$<span>500</span>")), [])         # 상금 미달
        self.assertEqual(self.parse(self.item(submission_period_dates="Nov 1 - 30, 2026")), [])  # 이미 끝남


class Fake:
    def __init__(self, name, result=None, error=None, warn=""):
        self.NAME, self.result, self.error, self.message = name, result or [], error, warn

    def fetch(self, **options):
        if self.error:
            raise self.error
        if self.message:
            net.warn(self.message)
        return self.result


class CollectTests(unittest.TestCase):
    def setUp(self):
        net.warnings.clear()

    def test_failure_means_an_error_or_nothing_with_a_warning(self):
        modules = [
            Fake("good", [{"id": "1"}]),
            Fake("crashed", error=RuntimeError("boom")),
            Fake("blocked", warn="403"),
            Fake("quiet"),                                   # 조건에 맞는 대회가 없을 뿐이다
            Fake("partial", [{"id": "2"}], warn="3쪽을 읽지 못했습니다"),
            Fake("skipped", error=RuntimeError("never called")),
        ]
        records, failed = sources.collect(modules, {}, {"skipped"})
        self.assertEqual([r["id"] for r in records], ["1", "2"])
        self.assertEqual(failed, {"crashed", "blocked"})
        self.assertEqual(len(net.warnings), 3)


class JsonLdTests(unittest.TestCase):
    def test_find_type_handles_lists_and_nesting(self):
        page = ld([{"@type": ["Event", "Festival"], "name": "A"}, {"@graph": [{"@type": "Event", "name": "B"}]}])
        self.assertEqual([e["name"] for e in net.find_type(net.jsonld(page), "Event")], ["A", "B"])

    def test_broken_blocks_are_ignored(self):
        self.assertEqual(net.jsonld('<script type="application/ld+json">{ nope</script>'), [])


if __name__ == "__main__":
    unittest.main()
