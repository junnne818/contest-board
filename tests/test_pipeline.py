"""파이프라인 규칙 검증. 네트워크를 쓰지 않는다.

  python -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import update  # noqa: E402
from radar import net, pipeline  # noqa: E402

TODAY = "2026-12-23"


def rec(id_, title, **fields):
    return {"id": id_, "title": title, "source": "linkareer", **fields}


class LastDayTests(unittest.TestCase):
    def test_contests_closing_today_stay(self):
        before = {"contests": [rec("a", "오늘 마감", deadline="2026-12-28"), rec("b", "내일 마감", deadline="2026-12-29"),
                               rec("c", "오늘 마감, 다시 읽힘", deadline="2026-12-28")]}
        kept = pipeline.keep_last_day([rec("c", "오늘 마감, 다시 읽힘", deadline="2026-12-28")], before, "2026-12-28")
        self.assertEqual([r["id"] for r in kept], ["a"])          # 마감 전에 내려간 b 는 취소된 공고일 수 있다


class CrossCheckTests(unittest.TestCase):
    def test_other_date_is_kept_after_the_twin_closes(self):
        state = {"g": {"firstSeen": "2026-12-01"}}
        other = {"contests": [rec("k", "NEXMUSE Contest", deadline="2026-12-28")]}
        record = rec("g", "NEXMUSE Contest", deadline="2027-01-31", verify=[])
        pipeline.cross_check([record], other, state)
        self.assertEqual((record["deadlineAlt"], record["verify"]), ("2026-12-28", ["deadline"]))
        later = rec("g", "NEXMUSE Contest", deadline="2027-01-31", verify=[])
        pipeline.cross_check([later], {"contests": []}, state)      # 국내 쪽은 마감되어 빠졌다
        self.assertEqual((later["deadlineAlt"], later["verify"]), ("2026-12-28", ["deadline"]))

    def test_agreement_clears_the_mark(self):
        state = {"g": {"deadlineAlt": "2026-12-28"}}
        record = rec("g", "NEXMUSE Contest", deadline="2027-01-31", verify=[])
        pipeline.cross_check([record], {"contests": [rec("k", "NEXMUSE Contest", deadline="2027-01-31")]}, state)
        self.assertNotIn("deadlineAlt", record)
        self.assertEqual((record["verify"], state), ([], {"g": {}}))


class PlainListTests(unittest.TestCase):
    def test_a_mistyped_date_does_not_stop_the_update(self):
        for bad in ("2027.02.28", "2027-02", 20270228):
            self.assertIn("마감일은 공고에서 확인", pipeline.plain_list([rec("a", "손으로 넣음", deadline=bad)], "2026-12-28"))

    def test_other_date_is_not_copied_when_merging(self):
        kept, _ = pipeline.dedupe([rec("lk-1", "같은 AI 영상 공모전", deadline="2027-01-31", prizeTotal=100),
                                   rec("wv-1", "같은 AI 영상 공모전", source="wevity", deadline="2027-01-29", deadlineAlt="2027-01-31")])
        self.assertEqual(len(kept), 1)
        self.assertNotIn("deadlineAlt", kept[0])

    def test_escapes_and_skips_closed(self):
        html = pipeline.plain_list([
            rec("a", 'A <b>"공모전"', host="가&나", deadline="2027-01-05", url="https://e.org/?a=1&b=2"),
            rec("b", "끝난 것", deadline="2026-12-27", url="https://e.org"),
            rec("c", "날짜 없음", deadline=None, url="javascript:alert(1)")], "2026-12-28")
        self.assertIn('<li><a href="https://e.org/?a=1&amp;b=2" rel="noopener">A &lt;b&gt;&quot;공모전&quot;</a> · 가&amp;나 · 2027년 1월 5일 마감</li>', html)
        self.assertIn("<li>날짜 없음 · 마감일은 공고에서 확인</li>", html)
        self.assertNotIn("끝난 것", html)
        self.assertNotIn("javascript", html)

    def test_rewrites_only_between_the_marks(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "p.html"
            path.write_text("앞<!-- 목록:시작 -->옛것<!-- 목록:끝 -->뒤", encoding="utf-8")
            for title in ("하나", r"둘 \1"):
                self.assertTrue(pipeline.write_plain(path, [rec("a", title, deadline=None)], "2026-12-28"))
            html = path.read_text(encoding="utf-8")
            self.assertTrue(html.startswith("앞<!-- 목록:시작 -->") and html.endswith("<!-- 목록:끝 -->뒤"))
            self.assertIn(r"둘 \1", html)
            self.assertNotIn("하나", html)
            path.write_text("표시 없음", encoding="utf-8")
            self.assertFalse(pipeline.write_plain(path, [], "2026-12-28"))


class MergeTests(unittest.TestCase):
    def test_block_by_id_and_by_title(self):
        auto = [rec("a", "첫 번째 공모전"), rec("b", "[2026] 둘째 공모전!"), rec("c", "셋째")]
        manual = {"overrides": {}, "extra": [], "block": ["a", "2026 둘째 공모전"]}
        self.assertEqual([r["id"] for r in pipeline.merge(auto, manual)], ["c"])

    def test_manual_entry_replaces_auto_with_same_title_or_id(self):
        auto = [rec("a", "AI 영상 공모전"), rec("m1", "다른 제목"), rec("c", "남는 항목")]
        manual = {"overrides": {}, "block": [],
                  "extra": [{"id": "m1", "title": "수동 항목"}, {"id": "m2", "title": "AI영상 공모전"}]}
        merged = pipeline.merge(auto, manual)
        self.assertEqual([r["id"] for r in merged], ["c", "m1", "m2"])
        self.assertEqual(merged[1]["source"], "manual")

    def test_blocked_manual_entry_is_dropped(self):
        manual = {"overrides": {}, "extra": [{"id": "m1", "title": "끝난 대회"}], "block": ["m1"]}
        self.assertEqual(pipeline.merge([], manual), [])


class SameContestTests(unittest.TestCase):
    def test_identical_after_normalizing(self):
        self.assertTrue(pipeline.same_contest(rec("a", "AI 영상 공모전"), rec("b", "ai영상-공모전")))

    def test_containment_needs_close_deadlines(self):
        a = rec("a", "NHN 게임 X AI 해커톤", deadline="2026-12-30")
        near = rec("b", "[NHN] 게임 X AI 해커톤 (NAN2026)", deadline="2027-01-01")
        far = rec("c", "[NHN] 게임 X AI 해커톤 (NAN2026)", deadline="2027-02-01")
        self.assertTrue(pipeline.same_contest(a, near))
        self.assertFalse(pipeline.same_contest(a, far))

    def test_containment_without_a_deadline_counts(self):
        a = rec("a", "NHN 게임 X AI 해커톤")
        b = rec("b", "[NHN] 게임 X AI 해커톤 (NAN2026)", deadline="2027-01-01")
        self.assertTrue(pipeline.same_contest(a, b))

    def test_short_titles_are_never_fuzzy_matched(self):
        self.assertFalse(pipeline.same_contest(rec("a", "AI 공모전"), rec("b", "AI 공모전 2")))

    def test_similar_titles_need_identical_deadline(self):
        a = rec("a", "2026 포항시 AI 영상 콘텐츠 공모전", deadline="2027-01-10")
        b = rec("b", "2026년 포항시 AI 영상 콘텐츠 공모전", deadline="2027-01-10")
        c = rec("c", "2026년 포항시 AI 영상 콘텐츠 공모전", deadline="2027-01-11")
        self.assertTrue(pipeline.same_contest(a, b))
        self.assertFalse(pipeline.same_contest(a, c))

    def test_different_numbers_mean_different_contests(self):
        a = rec("a", "AI 영상 크리에이터 챌린지 시즌 1", deadline="2027-01-10")
        b = rec("b", "AI 영상 크리에이터 챌린지 시즌 2", deadline="2027-01-10")
        self.assertFalse(pipeline.same_contest(a, b))


class WordOrderTests(unittest.TestCase):
    """소스마다 제목 표기가 다른 같은 대회 (실제로 겹쳐 올라온 사례)."""

    def same(self, a, b):
        return pipeline.same_contest(a, b) and pipeline.same_contest(b, a)

    def test_same_words_in_another_order(self):
        a = rec("wv-1", "VIVID RE:PLAY 2.5 AI 영상 창작 공모전", deadline="2027-01-11", url="https://vo.la/Gd4R49p")
        b = rec("lk-1", "[VIVID] AI 영상 창작 공모전 RE:PLAY 2.5 (총상금 800만원)", deadline="2027-01-11", url="https://vivid.ing")
        self.assertTrue(self.same(a, b))
        self.assertFalse(self.same(a, {**b, "deadline": "2027-01-12"}))

    def test_same_official_site_allows_a_changed_word(self):
        a = rec("wv-2", "2026 SCENE AI·실사 숏드라마 공모전 (내용 수정)", deadline="2026-12-31", url="https://scenedramas.com/competition")
        b = rec("lk-2", "[SCENE] 2026 SCENE AI·실사 웹드라마 공모전", deadline="2026-12-31", url="https://www.scenedramas.com/")
        self.assertTrue(self.same(a, b))
        self.assertFalse(self.same({**a, "url": "https://linkareer.com/activity/1"}, {**b, "url": "https://linkareer.com/activity/2"}))

    def test_different_contests_stay_apart(self):
        day = "2026-12-31"
        pairs = [("2026 강남구 AI 영상 공모전", "2026 서초구 AI 영상 공모전"),
                 ("제3회 한빛 AI 영상 공모전", "제3회 한빛 AI 숏폼 공모전"),
                 ("AI Film Festival Berlin 2027", "AI Film Festival Paris 2027"),
                 ("새봄 AI 영상 공모전 시즌 1", "새봄 AI 영상 공모전 시즌 2"),
                 ("2026 AI 영상 공모전", "2026 부산 AI 홍보 영상 공모전")]
        for one, other in pairs:
            self.assertFalse(self.same(rec("a", one, deadline=day), rec("b", other, deadline=day)), one)

    def test_shared_sites_are_not_evidence(self):
        self.assertEqual(pipeline.site({"url": "https://www.scenedramas.com/competition"}), "scenedramas.com")
        for url in ("https://linkareer.com/activity/1", "https://www.instagram.com/someone/", "https://forms.gle/abc", "", None):
            self.assertEqual(pipeline.site({"url": url}), "", url)


class DedupeTests(unittest.TestCase):
    def test_richer_record_wins_and_blanks_are_filled(self):
        thin = rec("thin", "AI 영상 공모전 2026", source="aifactory", deadline="2027-01-05",
                   start="2026-12-01", note="보조 소스 설명")
        rich = rec("rich", "AI 영상 공모전 2026", source="linkareer", deadline="2027-01-05",
                   prizeTotal=5_000_000, note="")
        kept, merged = pipeline.dedupe([thin, rich])
        self.assertEqual(merged, 1)
        self.assertEqual(kept[0]["id"], "rich")
        self.assertEqual(kept[0]["start"], "2026-12-01")       # 빈 칸은 채운다
        self.assertEqual(kept[0]["note"], "보조 소스 설명")
        self.assertEqual(kept[0]["prizeTotal"], 5_000_000)      # 있던 값은 지킨다
        self.assertEqual(kept[0]["alsoFrom"], ["aifactory"])

    def test_warnings_of_the_weaker_record_are_not_inherited(self):
        full = rec("full", "Chroma Awards — Season 2", source="aifilmcontests", deadline="2027-01-07", cash=450000, verify=[])
        bare = rec("bare", "Chroma Awards — Season 2", source="melies", verify=["prize", "deadline"], tags=["영화제"])
        kept, _ = pipeline.dedupe([bare, full])
        self.assertEqual((kept[0]["id"], kept[0]["verify"], kept[0]["tags"]), ("full", [], ["영화제"]))

    def test_manual_beats_auto(self):
        auto = rec("a", "같은 대회 이름입니다", prizeTotal=1, deadline="2027-01-01", start="2026-12-01")
        manual = rec("m", "같은 대회 이름입니다", source="manual")
        kept, _ = pipeline.dedupe([auto, manual])
        self.assertEqual(kept[0]["id"], "m")

    def test_a_prize_range_fills_a_blank_but_never_replaces_an_exact_amount(self):
        ranged = dict(source="wevity", deadline="2027-01-05", prizeMin=10_000_000, prizeMax=30_000_000, prizeApprox=True)
        exact = [rec("lk-1", "뉴테이크 AI 영상 공모전", deadline="2027-01-05", prizeTotal=12_000_000),
                 rec("wv-1", "뉴테이크 AI 영상 공모전", **ranged)]
        kept, merged = pipeline.dedupe(exact)
        self.assertEqual((len(kept), merged, kept[0]["id"]), (1, 1, "lk-1"))
        self.assertEqual(kept[0]["prizeTotal"], 12_000_000)
        self.assertFalse({"prizeMin", "prizeMax", "prizeApprox"} & set(kept[0]))
        self.assertEqual(kept[0]["alsoFrom"], ["wevity"])

        blank = [rec("lk-1", "뉴테이크 AI 영상 공모전", deadline="2027-01-05", prizeTotal=None, verify=["prize"]),
                 rec("wv-1", "뉴테이크 AI 영상 공모전", **ranged)]
        kept, _ = pipeline.dedupe(blank)
        self.assertEqual(kept[0]["id"], "lk-1")
        self.assertEqual((kept[0]["prizeMin"], kept[0]["prizeMax"], kept[0]["prizeApprox"]), (10_000_000, 30_000_000, True))

    def test_duplicate_ids_collapse(self):
        kept, merged = pipeline.dedupe([rec("x", "제목 하나"), rec("x", "전혀 다른 제목")])
        self.assertEqual((len(kept), merged), (1, 1))

    def test_input_is_not_mutated(self):
        a, b = rec("a", "같은 대회 이름입니다", prizeTotal=1), rec("b", "같은 대회 이름입니다", start="2026-12-01")
        pipeline.dedupe([a, b])
        self.assertNotIn("start", a)


class OverrideTests(unittest.TestCase):
    def test_by_id_title_and_containment(self):
        records = [rec("a", "첫째 공모전"), rec("b", "둘째 공모전 (제2회)"), rec("c", "[주최] 셋째 인공지능 공모전 2026")]
        unused = pipeline.apply_overrides(records, {
            "a": {"note": "id"}, "둘째공모전 제2회": {"note": "title"},
            "셋째 인공지능 공모전": {"note": "part"}, "없는 대회 이름입니다": {"note": "x"}})
        self.assertEqual([r["note"] for r in records], ["id", "title", "part"])
        self.assertEqual(unused, ["없는 대회 이름입니다"])

    def test_exact_prize_clears_range(self):
        records = [rec("a", "구간 상금 공모전", prizeMin=1, prizeMax=2, prizeApprox=True)]
        pipeline.apply_overrides(records, {"a": {"prizeTotal": 80_000_000}})
        self.assertEqual(records[0]["prizeTotal"], 80_000_000)
        self.assertFalse(records[0]["prizeApprox"])
        self.assertNotIn("prizeMin", records[0])


class ExpiryTests(unittest.TestCase):
    def test_past_deadline_is_dropped_with_grace(self):
        records = [rec("y", "어제 마감", deadline="2026-12-22"), rec("t", "오늘 마감", deadline=TODAY)]
        kept, expired, _ = pipeline.drop_expired(records, {}, TODAY, grace_days=0)
        self.assertEqual(([r["id"] for r in kept], expired), (["t"], 1))
        kept, expired, _ = pipeline.drop_expired(records, {}, TODAY, grace_days=1)
        self.assertEqual((len(kept), expired), (2, 0))

    def test_undated_entries_age_out(self):
        state = {"old": {"firstSeen": "2026-11-01"}, "new": {"firstSeen": "2026-12-01"}}
        records = [rec("old", "오래된 미정"), rec("new", "최근 미정"), rec("unseen", "처음 본 미정")]
        kept, _, stale = pipeline.drop_expired(records, state, TODAY)
        self.assertEqual(([r["id"] for r in kept], stale), (["new", "unseen"], 1))

    def test_recurring_entries_stay(self):
        state = {"w": {"firstSeen": "2025-01-01"}}
        records = [rec("w", "주간 챌린지", recur="weekly"), rec("d", "지난 회차", recur="daily", deadline="2020-01-01")]
        kept, expired, stale = pipeline.drop_expired(records, state, TODAY)
        self.assertEqual((len(kept), expired, stale), (2, 0, 0))

    def test_touch_state_keeps_first_seen(self):
        state = {"a": {"firstSeen": "2026-01-01"}}
        pipeline.touch_state(state, [rec("a", "x"), rec("b", "y")], TODAY)
        self.assertEqual(state["a"], {"firstSeen": "2026-01-01", "lastSeen": TODAY})
        self.assertEqual(state["b"], {"firstSeen": TODAY, "lastSeen": TODAY})

    def test_prune_state_forgets_long_gone_entries(self):
        state = {"gone": {"firstSeen": "2025-01-01", "lastSeen": "2026-01-01"},
                 "here": {"firstSeen": "2025-01-01", "lastSeen": TODAY}}
        pipeline.prune_state(state, TODAY)
        self.assertEqual(list(state), ["here"])


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "index.html").write_text(
            '<script src="data/kr.js?v=0"></script>\n<script src="assets/core.js"></script>\n', encoding="utf-8")
        net.warnings.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, auto, **kwargs):
        return pipeline.build(pipeline.PAGES["kr"], auto, today=TODAY, state={}, root=self.root, **kwargs)

    def records(self, n):
        return [rec(f"id{i}", f"서로 다른 공모전 번호 {i:03d}", deadline="2027-01-15") for i in range(n)]

    def test_writes_bundle_and_stamps_html(self):
        self.assertTrue(self.build(self.records(3)))
        bundle = pipeline.read_bundle(self.root / "data" / "kr.js")
        self.assertEqual(bundle["_meta"]["finalCount"], 3)
        self.assertEqual(bundle["_meta"]["bySource"], {"linkareer": 3})
        self.assertTrue((self.root / "data" / "kr.js").read_text(encoding="utf-8").rstrip().endswith("};"))
        html = (self.root / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'src="data/kr\.js\?v=\d{12}"')
        self.assertIn('src="assets/core.js"', html)

    def test_guard_refuses_a_collapse(self):
        self.build(self.records(10))
        before = (self.root / "data" / "kr.js").read_text(encoding="utf-8")
        self.assertFalse(self.build(self.records(4)))
        self.assertEqual((self.root / "data" / "kr.js").read_text(encoding="utf-8"), before)
        self.assertTrue(self.build(self.records(5)))            # 정확히 절반은 통과
        self.assertTrue(self.build(self.records(1), force=True))

    def test_first_seen_is_stamped_from_the_state(self):
        state = {"id0": {"firstSeen": "2026-11-02"}}
        pipeline.build(pipeline.PAGES["kr"], self.records(2), today=TODAY, state=state, root=self.root,
                       tracked_since="2026-11-01")
        bundle = pipeline.read_bundle(self.root / "data" / "kr.js")
        seen = {c["id"]: c["firstSeen"] for c in bundle["contests"]}
        self.assertEqual(seen, {"id0": "2026-11-02", "id1": TODAY})
        self.assertEqual(bundle["_meta"]["trackedSince"], "2026-11-01")

    def test_failed_source_keeps_its_previous_records(self):
        side = [rec("f1", "보조 소스에만 있는 대회 하나", deadline="2027-01-15", source="aifactory"),
                rec("f2", "보조 소스에만 있는 대회 둘", deadline=TODAY, source="aifactory")]
        self.assertTrue(self.build(self.records(3) + side))
        # 다음 날 보조 소스가 막혔다. 그 소스의 대회는 남고, 그 사이 마감된 것만 빠진다.
        later = "2026-12-25"
        self.assertTrue(pipeline.build(pipeline.PAGES["kr"], self.records(3), today=later, state={}, root=self.root,
                                       failed={"aifactory"}))
        bundle = pipeline.read_bundle(self.root / "data" / "kr.js")
        self.assertEqual(sorted(c["id"] for c in bundle["contests"]), ["f1", "id0", "id1", "id2"])
        self.assertEqual(bundle["_meta"]["staleSources"], ["aifactory"])
        # 소스가 되살아나면 예전 수집분은 쓰지 않는다.
        self.assertTrue(self.build(self.records(3)))
        bundle = pipeline.read_bundle(self.root / "data" / "kr.js")
        self.assertEqual(len(bundle["contests"]), 3)
        self.assertEqual(bundle["_meta"]["staleSources"], [])

    def test_guard_lets_go_once_the_old_contests_have_closed(self):
        """직전 목록이 마감으로 줄어든 만큼은 정상이다. 막힌 채로 굳으면 안 된다."""
        before = {"contests": [rec(f"a{n}", f"공모전 {n}", deadline="2026-12-05") for n in range(9)] + [rec("z", "남은 것", deadline="2026-12-30")]}
        self.assertEqual(len(pipeline.still_open(before, "2026-12-01")), 10)
        self.assertEqual(len(pipeline.still_open(before, "2026-12-10")), 1)

    def test_a_source_that_reads_only_a_part_counts_as_failed(self):
        before = {"contests": [rec(f"a{n}", f"공모전 {n}", deadline="2026-12-30", source="linkareer") for n in range(10)]}
        self.assertEqual(pipeline.shrunken(before["contests"][:4], before, "2026-12-01"), {"linkareer"})
        self.assertEqual(pipeline.shrunken(before["contests"][:5], before, "2026-12-01"), set())
        self.assertEqual(pipeline.shrunken([], before, "2027-01-05"), set())       # 다 마감됐으면 정상

    def test_dry_run_writes_nothing(self):
        self.assertTrue(self.build(self.records(2), dry_run=True))
        self.assertFalse((self.root / "data" / "kr.js").exists())

    def test_manual_file_is_applied(self):
        (self.root / "data" / "manual.kr.json").write_text(json.dumps({
            "overrides": {"id0": {"prizeTotal": 3_000_000}},
            "extra": [{"id": "m1", "title": "수동으로 넣은 공모전", "deadline": "2027-02-01"}],
            "block": ["id1"]}, ensure_ascii=False), encoding="utf-8")
        self.build(self.records(3))
        contests = pipeline.read_bundle(self.root / "data" / "kr.js")["contests"]
        by_id = {c["id"]: c for c in contests}
        self.assertEqual(sorted(by_id), ["id0", "id2", "m1"])
        self.assertEqual(by_id["id0"]["prizeTotal"], 3_000_000)
        self.assertEqual(by_id["m1"]["source"], "manual")

    def test_broken_manual_file_stops_the_run(self):
        (self.root / "data" / "manual.kr.json").write_text("{ not json", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.build(self.records(1))
        (self.root / "data" / "manual.kr.json").write_text('{"extra": [{"title": "id 없음"}]}', encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.build(self.records(1))

    def test_off_topic_entries_leave_the_global_list(self):
        (self.root / "global.html").write_text('<script src="data/global.js"></script>', encoding="utf-8")
        auto = [{"id": "dp-1", "title": "Agent Builder Hackathon", "source": "devpost", "deadline": "2027-01-15"},
                {"id": "dp-2", "title": "Agentic Cinema Hackathon", "source": "devpost", "deadline": "2027-01-15"},
                {"id": "afc-1", "title": "Chroma Awards", "source": "aifilmcontests", "deadline": "2027-01-15"}]
        pipeline.build(pipeline.PAGES["global"], auto, today=TODAY, state={}, root=self.root)
        ids = [c["id"] for c in pipeline.read_bundle(self.root / "data" / "global.js")["contests"]]
        self.assertEqual(sorted(ids), ["afc-1", "dp-2"])
        self.assertIn('data/global.js?v=', (self.root / "global.html").read_text(encoding="utf-8"))



class HealthTests(unittest.TestCase):
    def test_alerts_only_after_repeated_failures(self):
        health = {"sources": {}, "trackedSince": None}
        ran = {"linkareer", "aifactory"}
        self.assertEqual(pipeline.note_health(health, ran, {"aifactory"}, "2026-12-01"), [])
        self.assertEqual(health["trackedSince"], "2026-12-01")
        self.assertEqual(pipeline.note_health(health, ran, {"aifactory"}, "2026-12-03"), ["aifactory"])
        self.assertEqual(health["sources"]["linkareer"], {"fails": 0, "lastOk": "2026-12-03"})
        self.assertEqual(pipeline.note_health(health, ran, set(), "2026-12-05"), [])       # 되살아나면 0으로
        self.assertEqual(health["sources"]["aifactory"], {"fails": 0, "lastOk": "2026-12-05"})
        self.assertEqual(health["trackedSince"], "2026-12-01")                             # 처음 날짜를 지킨다

    def test_sources_that_did_not_run_are_left_alone(self):
        health = {"sources": {"melies": {"fails": 1, "lastOk": None}}, "trackedSince": "2026-12-01"}
        pipeline.note_health(health, {"linkareer"}, set(), "2026-12-03")
        self.assertEqual(health["sources"]["melies"]["fails"], 1)

    def test_state_file_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            health = {"sources": {"linkareer": {"fails": 0, "lastOk": TODAY}}, "trackedSince": "2026-12-01"}
            pipeline.save_state(path, {"a": {"firstSeen": TODAY, "lastSeen": TODAY}}, health)
            self.assertEqual(pipeline.load_state(path), {"a": {"firstSeen": TODAY, "lastSeen": TODAY}})
            self.assertEqual(pipeline.load_health(path), health)
            path.write_text("고장난 파일", encoding="utf-8")
            self.assertEqual(pipeline.load_state(path), {})
            self.assertEqual(pipeline.load_health(path), {"sources": {}, "trackedSince": None})



class ReportTests(unittest.TestCase):
    def run_report(self, held, failed, persistent):
        net.warnings.clear()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.txt"
            with mock.patch.object(pipeline, "ROOT", Path(tmp)), \
                    mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}):
                update.report(TODAY, held, failed, persistent)
            return (Path(tmp) / "update-report.md").read_text(encoding="utf-8"), output.read_text(encoding="utf-8")

    def test_healthy_run_does_not_alert(self):
        text, output = self.run_report([], set(), [])
        self.assertIn("문제 없음", text)
        self.assertEqual(output, "alert=false\n")

    def test_single_failure_is_noted_but_does_not_alert(self):
        text, output = self.run_report([], {"melies"}, [])
        self.assertIn("melies", text)
        self.assertEqual(output, "alert=false\n")

    def test_held_page_or_repeated_failure_alerts(self):
        text, output = self.run_report(["국내"], {"linkareer"}, [])
        self.assertIn("국내 목록을 갱신하지 않았습니다", text)
        self.assertEqual(output, "alert=true\n")
        text, output = self.run_report([], {"melies"}, ["melies"])
        self.assertIn("연달아 실패", text)
        self.assertEqual(output, "alert=true\n")


if __name__ == "__main__":
    unittest.main()
