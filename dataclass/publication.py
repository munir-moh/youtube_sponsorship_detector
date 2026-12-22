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
<<<<<<< HEAD
    def from_xml(cls, xml):
        root = ET.fromstring(xml)
        entries = [root] if root.tag == ATOM + "entry" else root.findall(ATOM + "entry")
        return [cls(
            id=entry.findtext(YOUTUBE + "videoId", ""),
            channel_id=entry.findtext(YOUTUBE + "channelId", ""),
            title=entry.findtext(ATOM + "title", ""),
            published_at=entry.findtext(ATOM + "published", ""),
        ) for entry in entries]
=======
    def from_xml(cls, xml_string: str) -> 'Publication':
        root = ET.fromstring(xml_string)
        entry = root.find("{http://www.w3.org/2005/Atom}entry")
        
        publication_data = {
            "id": entry.find("{http://www.youtube.com/xml/schemas/2015}videoId").text,
            "title": entry.find("{http://www.w3.org/2005/Atom}title").text,
            "publishedAt": datetime.strptime(entry.find("{http://www.w3.org/2005/Atom}published").text, "%Y-%m-%dT%H:%M:%S%z"),
            "channel_id": entry.find("{http://www.youtube.com/xml/schemas/2015}channelId").text,
            "description": None  
        }
        return cls(**publication_data)
>>>>>>> 4215df41f2b64beec0a37445668ad00c610ebaa5
