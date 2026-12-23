
#!/usr/bin/env python3

import json
import logging
import re
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path


# ==========================================
# CONFIGURATION: EDIT YOUR NEWS SOURCES HERE
# ==========================================

FEEDS = [
    {
        "name": "BBC Technology",
        "category": "Technology",
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml"
    },
    {
        "name": "BBC Asia",
        "category": "Asia",
        "url": "https://feeds.bbci.co.uk/news/world/asia/rss.xml"
    },
    {
        "name": "CNA Singapore",
        "category": "Singapore",
        "url": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=10416"
    },
    {
        "name": "The Verge",
        "category": "Technology",
        "url": "https://www.theverge.com/rss/index.xml"
    }
]

MAX_ARTICLES = 15
OUTPUT_FILE = Path(__file__).parent / "news.json"


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)


# ==========================================
# HTML CLEANER
# ==========================================

class TextExtractor(HTMLParser):

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean_text(value):

    if not value:
        return ""

    extractor = TextExtractor()
    extractor.feed(unescape(value))

    text = " ".join(extractor.parts)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


# ==========================================
# DATE PARSER
# ==========================================

def parse_date(value):

    if not value:
        return ""

    try:
        date = parsedate_to_datetime(value)

        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        return date.astimezone(
            timezone.utc
        ).isoformat()

    except (ValueError, TypeError, OverflowError):
        return ""


# ==========================================
# XML HELPERS
# ==========================================

def get_child_text(element, *names):

    for child in element:
        tag = child.tag.split("}")[-1].lower()

        if tag in names:
            return child.text or ""

    return ""


def get_article_link(element):

    for child in element:
        tag = child.tag.split("}")[-1].lower()

        if tag == "link":

            # Atom feeds
            href = child.attrib.get("href")

            if href:
                return href

            # RSS feeds
            if child.text:
                return child.text.strip()

    return ""


# ==========================================
# FETCH RSS FEED
# ==========================================

def fetch_feed(feed):

    logging.info("Fetching: %s", feed["name"])

    request = urllib.request.Request(
        feed["url"],
        headers={
            "User-Agent": "DailyNewsApp/1.0",
            "Accept": "application/rss+xml, application/xml, text/xml"
        }
    )

    with urllib.request.urlopen(
        request,
        timeout=25
    ) as response:

        xml_data = response.read()

    root = ET.fromstring(xml_data)

    articles = []

    for item in root.iter():

        tag = item.tag.split("}")[-1].lower()

        if tag not in ("item", "entry"):
            continue

        title = get_child_text(item, "title")
        link = get_article_link(item)

        description = get_child_text(
            item,
            "description",
            "summary",
            "content",
            "encoded"
        )

        published = get_child_text(
            item,
            "pubdate",
            "published",
            "updated",
            "date"
        )

        title = clean_text(title)
        summary = clean_text(description)

        if not title or not link:
            continue

        articles.append({
            "title": title,
            "summary": summary[:600],
            "link": link,
            "source": feed["name"],
            "category": feed["category"],
            "published": parse_date(published)
        })

    logging.info(
        "Found %d articles from %s",
        len(articles),
        feed["name"]
    )

    return articles


# ==========================================
# MAIN FUNCTION
# ==========================================

def main():

    all_articles = []

    for feed in FEEDS:

        try:
            articles = fetch_feed(feed)
            all_articles.extend(articles)

        except Exception as error:

            logging.error(
                "Could not fetch %s: %s",
                feed["name"],
                error
            )

    # Remove duplicate URLs
    unique_articles = []
    seen_links = set()

    for article in all_articles:

        link = article["link"]

        if link in seen_links:
            continue

        seen_links.add(link)
        unique_articles.append(article)

    # Sort newest first
    unique_articles.sort(
        key=lambda article: article["published"],
        reverse=True
    )

    # Do not replace existing news with an empty result
    if not unique_articles:

        raise RuntimeError(
            "No articles retrieved. Keeping existing news.json."
        )

    # Keep only the latest 15
    latest_articles = unique_articles[:MAX_ARTICLES]

    result = {
        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "total_articles": len(latest_articles),

        "articles": latest_articles
    }

    # Write JSON
    with OUTPUT_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            result,
            file,
            ensure_ascii=False,
            indent=2
        )

    logging.info(
        "Successfully saved %d articles to %s",
        len(latest_articles),
        OUTPUT_FILE
    )


if __name__ == "__main__":
    main()
