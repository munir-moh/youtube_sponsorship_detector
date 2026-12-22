import hashlib
import hmac
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app
from sponsorship import analyze
from youtube import InputError, YouTubeAPI, YouTubeError, channel_reference, video_id

VIDEO = "abcdefghijk"
OTHER = "lmnopqrstuv"
CHANNEL = "UC" + "a" * 22


class FakeYouTube:
    def __init__(self):
        self.ids = [VIDEO]
        self.description = "This video is sponsored by Acme. Use code SAVE20."
        self.calls = 0

    def video(self, ident):
        self.calls += 1
        if ident not in [VIDEO, OTHER]:
            raise InputError("Video was not found.")
        return {"id": ident, "title": "=Example video", "channel_id": CHANNEL,
                "channel_title": "Example", "description": self.description,
                "published_at": "2026-01-01T00:00:00Z", "thumbnail": "", "statistics": {}}

    def channel(self, reference):
        return {"id": CHANNEL, "title": "Example", "uploads": "uploads"}

    def recent_uploads(self, playlist):
        return self.ids


class DetectionTests(unittest.TestCase):
    def test_urls_and_channels(self):
        for value in [VIDEO, "https://youtu.be/" + VIDEO, "https://www.youtube.com/watch?v=" + VIDEO,
                      "https://youtube.com/shorts/" + VIDEO, "https://youtube.com/live/" + VIDEO]:
            self.assertEqual(video_id(value), VIDEO)
        with self.assertRaises(InputError):
            video_id("https://youtube.com.evil.example/watch?v=" + VIDEO)
        with self.assertRaises(InputError):
            video_id("http://[invalid")
        self.assertEqual(channel_reference("https://youtube.com/@creator"), {"forHandle": "@creator"})
        self.assertEqual(channel_reference(CHANNEL), {"id": CHANNEL})

    def test_evidence_and_no_false_brand_mention(self):
        text = "This video is sponsored by Acme. Use code SAVE20. Some affiliate links."
        result = analyze(text)
        self.assertTrue(result["sponsorship_detected"])
        self.assertEqual(result["findings"][0]["brand"], "Acme")
        self.assertEqual({f["type"] for f in result["findings"]},
                         {"explicit_sponsorship", "discount_code", "affiliate"})
        for finding in result["findings"]:
            self.assertIn(finding["evidence"], text)
        self.assertFalse(analyze("I bought a camera from Acme yesterday.")["sponsorship_detected"])
        links = analyze("Shop https://example.com/?affiliate_id=123 and https://example.com/?ref=abc")
        self.assertEqual({f["type"] for f in links["findings"]}, {"affiliate", "possible_promotion"})

    def test_brand_names_and_code_context(self):
        result = analyze("Sponsored by Acme. Use code SAVE20 at Acme. Discount code DEAL10.")
        self.assertEqual(result["brands"], ["Acme"])
        code = next(f for f in result["findings"] if f["discount_code"] == "SAVE20")
        self.assertEqual(code["brand"], "Acme")
        unknown = next(f for f in result["findings"] if f["discount_code"] == "DEAL10")
        self.assertIsNone(unknown["brand"])

    @patch("sponsorship.ai_findings")
    def test_ai_evidence_is_verified(self, ai):
        ai.return_value = [
            {"type": "possible_promotion", "brand": "Fake", "evidence": "not in description"},
            {"type": "possible_promotion", "brand": "Acme", "evidence": "Try Acme today"},
        ]
        result = analyze("Try Acme today", use_ai=True)
        self.assertEqual(len(result["findings"]), 1)
        ai.side_effect = ValueError()
        self.assertTrue(analyze("Sponsored by Acme.", use_ai=True)["warnings"])

    def test_missing_key(self):
        with self.assertRaises(YouTubeError):
            YouTubeAPI(api_key="").video(VIDEO)


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.youtube = FakeYouTube()
        self.app = create_app({
            "TESTING": True, "DATABASE": str(Path(self.temp.name) / "test.sqlite3"),
            "YOUTUBE_CLIENT": self.youtube, "AI_ENABLED": False,
            "WEBHOOK_BASE_URL": "https://example.com", "WEBHOOK_TOKEN": "a" * 20,
            "WEBSUB_SECRET": "test-secret",
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def test_dashboard_analysis_cache_history_export(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        response = self.client.post("/api/analyze", json={"url": "https://youtu.be/" + VIDEO})
        self.assertEqual(response.status_code, 200)
        first = response.json
        self.assertTrue(first["result"]["sponsorship_detected"])
        second = self.client.post("/api/analyze", json={"url": VIDEO}).json
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.youtube.calls, 1)
        self.client.post("/api/analyze", json={"url": VIDEO, "force": True})
        self.assertEqual(len(self.client.get("/api/analyses?q=Acme&status=detected").json), 2)
        self.assertEqual(len(self.client.get("/api/analyses?offset=1").json), 1)
        self.assertEqual(self.client.get("/api/analyses?offset=-1").status_code, 400)
        self.assertEqual(self.client.get("/api/analyses/" + str(first["id"])).json["id"], first["id"])
        self.assertEqual(self.client.get("/api/brands").json[0]["name"], "Acme")
        self.assertIn("'=Example video", self.client.get("/api/export").text)
        self.assertEqual(len(self.client.get("/api/export?format=json").json), 2)

    def test_validation(self):
        self.assertEqual(self.client.post("/api/analyze", json={"url": "bad"}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", json={"url": VIDEO, "use_ai": True}).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", json={"url": VIDEO},
                                          headers={"Origin": "https://evil.example"}).status_code, 403)
        self.assertEqual(self.client.get("/api/analyses/999").status_code, 404)

    def test_monitor_baseline_and_removal(self):
        self.assertEqual(self.client.post("/api/channels", json={"channel": CHANNEL}).status_code, 201)
        self.assertEqual(self.client.post("/api/channels/check").json[0]["processed"], 0)
        self.youtube.ids = [OTHER, VIDEO]
        self.assertEqual(self.client.post("/api/channels/check").json[0]["processed"], 1)
        self.assertEqual(self.client.post("/api/channels/check").json[0]["processed"], 0)
        self.assertEqual(len(self.client.get("/api/analyses").json), 1)
        self.assertEqual(self.client.delete("/api/channels/" + CHANNEL).status_code, 200)
        self.assertEqual(self.client.get("/api/channels").json, [])

    def test_webhook_verification_and_updated_description(self):
        self.client.post("/api/channels", json={"channel": CHANNEL})
        path = "/webhooks/youtube/" + "a" * 20
        topic = "https://www.youtube.com/xml/feeds/videos.xml?channel_id=" + CHANNEL
        response = self.client.get(path, query_string={"hub.mode": "subscribe", "hub.topic": topic,
                                                       "hub.challenge": "test+challenge"})
        self.assertEqual(response.text, "test+challenge")
        xml = (f'<feed xmlns="http://www.w3.org/2005/Atom" '
               f'xmlns:yt="http://www.youtube.com/xml/schemas/2015"><entry>'
               f'<yt:videoId>{VIDEO}</yt:videoId><yt:channelId>{CHANNEL}</yt:channelId>'
               f'</entry></feed>').encode()
        self.assertEqual(self.client.post(path, data=xml).status_code, 403)
        signature = hmac.new(b"test-secret", xml, hashlib.sha1).hexdigest()
        headers = {"X-Hub-Signature": "sha1=" + signature}
        self.assertEqual(self.client.post(path, data=xml, headers=headers).status_code, 200)
        self.assertEqual(self.client.post(path, data=xml, headers=headers).status_code, 200)
        self.assertEqual(len(self.client.get("/api/analyses").json), 1)
        self.youtube.description = "Sponsored by ExampleBrand."
        self.assertEqual(self.client.post(path, data=xml, headers=headers).status_code, 200)
        self.assertEqual(len(self.client.get("/api/analyses").json), 2)

    def test_monitor_records_failure(self):
        self.client.post("/api/channels", json={"channel": CHANNEL})
        with patch.object(self.youtube, "recent_uploads", side_effect=YouTubeError("Quota exceeded")):
            result = self.client.post("/api/channels/check").json
        self.assertEqual(result[0]["error"], "Quota exceeded")
        self.assertEqual(self.client.get("/api/channels").json[0]["error"], "Quota exceeded")


if __name__ == "__main__":
    unittest.main()
