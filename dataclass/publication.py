"""Parse video notifications from YouTube's Atom feed."""
from dataclasses import dataclass
import xml.etree.ElementTree as ET

ATOM = "{http://www.w3.org/2005/Atom}"
YOUTUBE = "{http://www.youtube.com/xml/schemas/2015}"


@dataclass
class Publication:
    id: str
    channel_id: str
    title: str = ""
    published_at: str = ""

    @classmethod
    def from_xml(cls, xml):
        root = ET.fromstring(xml)
        entries = [root] if root.tag == ATOM + "entry" else root.findall(ATOM + "entry")
        return [cls(
            id=entry.findtext(YOUTUBE + "videoId", ""),
            channel_id=entry.findtext(YOUTUBE + "channelId", ""),
            title=entry.findtext(ATOM + "title", ""),
            published_at=entry.findtext(ATOM + "published", ""),
        ) for entry in entries]
