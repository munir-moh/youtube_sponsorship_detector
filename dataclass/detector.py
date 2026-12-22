"""Application-facing sponsorship detector."""
from sponsorship import analyze


class YoutubeSponsorshipDetector:
    def analyze(self, description, use_ai=False):
        return analyze(description, use_ai=use_ai)
