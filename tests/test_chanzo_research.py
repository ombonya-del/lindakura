import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import chanzo_episode  # noqa: E402
import chanzo_research as cr  # noqa: E402
from x_watch import XError  # noqa: E402

ENV = {"SUPABASE_URL": "https://sb.example", "SUPABASE_SERVICE_KEY": "svc", "ANTHROPIC_API_KEY": "ak"}
CLAIM = {"id": "11111111-2222-3333-4444-555555555555", "kind": "text", "channel": "radar", "text": "MPs say IEBC will close registration in January 2027",
         "summary": "MPs say IEBC will close registration in January 2027", "on_air": None, "source_name": "Seen in 3 places: X, Nation",
         "seen_in": [{"source": "Nation", "url": "https://nation.example/a"}], "research_note": None, "research_status": None}

ANSWER = {"verdict": "MISLEADING", "confidence": "medium", "on_air": "Some MPs say IEBC will close voter registration in January 2027.",
          "evidence": "IEBC's notice of 2 December says continuous registration runs to March 2027. Africa Check found the January date came from 2022.",
          "sources": [{"title": "Public notice", "publisher": "IEBC", "url": "https://www.iebc.or.ke/notice.pdf", "date": "2026-12-02"},
                      {"title": "Invented", "publisher": "Nowhere", "url": "https://made-up.example/x", "date": ""}],
          "unconfirmed": "Whether mass registration drives will run in January.", "right_of_reply": "", "warnings": [], "other_claims": ""}


def claude_reply(answer, pause=False):
    content = [{"type": "server_tool_use", "name": "web_search"},
               {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": "https://iebc.or.ke/notice.pdf", "title": "Notice"}]}]
    if not pause:
        content.append({"type": "text", "text": "Here is the fact-check.\n```json\n" + json.dumps(answer) + "\n```"})
    return {"content": content, "stop_reason": "pause_turn" if pause else "end_turn"}


class Fake:
    def __init__(self, rows, answers, fetch_refused=False):
        self.rows, self.answers, self.fetch_refused = rows, list(answers), fetch_refused
        self.patches, self.bodies, self.beats = [], [], []

    def __call__(self, method, url, headers=None, data=None, timeout=60):
        if url.startswith("https://sb.example/rest/v1/chanzo_submissions?select"):
            assert "channel=neq.factcheck" in url or "id=eq." in url
            return json.dumps(self.rows).encode()
        if method == "PATCH":
            self.patches.append(json.loads(data))
            return b""
        if url == cr.API:
            body = json.loads(data)
            self.bodies.append((headers, body))
            if self.fetch_refused and any(t["name"] == "web_fetch" for t in body["tools"]):
                raise XError("POST https://api.anthropic.com/v1/messages answered 400: web_fetch is not available")
            return json.dumps(self.answers.pop(0)).encode()
        if url.endswith("/rpc/job_heartbeat"):
            self.beats.append(json.loads(data))
            return b""
        raise AssertionError(url)


class ResearchTest(unittest.TestCase):
    def test_researches_and_drops_links_it_never_found(self):
        f = Fake([CLAIM], [claude_reply(ANSWER)])
        stats = cr.Researcher(ENV, fetch=f, today=dt.date(2026, 12, 30)).run()
        self.assertEqual(stats, {"researched": 1, "failed": 0, "verdicts": {"MISLEADING": 1}})
        self.assertEqual(f.patches[0], {"research_status": "researching"})
        done = f.patches[-1]
        self.assertEqual(done["research_status"], "done")
        res = done["research"]
        self.assertEqual([s["url"] for s in res["sources"]], ["https://www.iebc.or.ke/notice.pdf"])   # www. ignored; the invented link dropped
        self.assertIn("1 cited link(s) dropped: not found in the research", res["warnings"])
        self.assertEqual(res["verdict"], "MISLEADING")
        headers, body = f.bodies[0]
        self.assertIn("2026-12-30", body["system"])
        self.assertIn("Seen at: Nation https://nation.example/a", body["messages"][0]["content"])
        self.assertEqual(headers["anthropic-beta"], cr.BETA)

    def test_no_confirmed_source_means_unverified(self):
        bad = dict(ANSWER, verdict="FALSE", confidence="high", sources=[{"url": "https://made-up.example/x"}])
        f = Fake([CLAIM], [claude_reply(bad)])
        cr.Researcher(ENV, fetch=f).run()
        res = f.patches[-1]["research"]
        self.assertEqual((res["verdict"], res["confidence"]), ("UNVERIFIED", "low"))
        self.assertIn("no source could be confirmed", res["warnings"])

    def test_pause_turn_continues(self):
        f = Fake([CLAIM], [claude_reply(ANSWER, pause=True), claude_reply(ANSWER)])
        cr.Researcher(ENV, fetch=f).run()
        self.assertEqual(len(f.bodies), 2)
        self.assertEqual(f.bodies[1][1]["messages"][-1]["role"], "assistant")
        self.assertEqual(f.patches[-1]["research_status"], "done")

    def test_falls_back_to_search_only(self):
        f = Fake([CLAIM], [claude_reply(ANSWER)], fetch_refused=True)
        cr.Researcher(ENV, fetch=f).run()
        self.assertEqual([t["name"] for t in f.bodies[-1][1]["tools"]], ["web_search"])
        self.assertNotIn("anthropic-beta", f.bodies[-1][0])

    def test_editor_note_and_failure(self):
        row = dict(CLAIM, research_note="Check whether this applies to 2027", research_status="queued")
        f = Fake([row], [{"content": [{"type": "text", "text": "I could not finish."}], "stop_reason": "end_turn"}])
        stats = cr.Researcher(ENV, fetch=f).run(one=row["id"])
        self.assertIn("The editor asks you to dig further: Check whether this applies to 2027", f.bodies[0][1]["messages"][0]["content"])
        self.assertEqual(stats["failed"], 1)
        self.assertEqual(f.patches[-1]["research_status"], "failed")

    def test_episode_prompt_uses_the_full_fact_check(self):
        brief = chanzo_episode.claim_brief(1, {"claim": "X", "verdict": "MISLEADING", "evidence": "E",
                                               "sources": [{"publisher": "IEBC", "title": "Public notice", "date": "2026-12-02", "url": "https://iebc.or.ke/n"}],
                                               "unconfirmed": "January drives"})
        self.assertIn("Sources: IEBC - Public notice - 2026-12-02", brief)
        self.assertIn("Not yet confirmed (say so, don't fill the gap): January drives", brief)


if __name__ == "__main__":
    unittest.main()


class IntroNumberTest(unittest.TestCase):
    def test_hosts_name_the_episode(self):
        sent = []
        def fetch(method, url, headers=None, data=None, timeout=60):
            sent.append(json.loads(data)["messages"][0]["content"])
            script = "TITLE: T\n## INTRO\nCHANZO: Karibu.\n## CLAIM 1\nCHANZO: Chanzo?\n[BUZZER]\nFACTCHEKA: False.\n## OUTRO\nCHANZO: Kwaheri."
            return json.dumps({"choices": [{"message": {"content": script}}]}).encode()
        st = chanzo_episode.Studio("https://sb", "k", "oa", fetch=fetch) if hasattr(chanzo_episode, "Studio") else None
        if st is None:
            self.skipTest("no Studio class")
        claims = [{"claim": "X", "verdict": "FALSE", "evidence": "E"}]
        st.write("en", claims, [], "episode", 3)
        st.write("sw", claims, [], "episode", 3)
        st.write("en", claims, [], "bulletin", 3)
        self.assertIn("to Episode 3", sent[0])
        self.assertIn("kipindi namba 3", sent[1])
        self.assertNotIn("Episode 3", sent[2])
