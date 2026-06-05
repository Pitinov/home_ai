import re
import time
import random
import urllib.parse
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "uk-UA,uk;q=0.9,ru;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
}

REQUEST_TIMEOUT = 18
MAX_RESULTS_PER_SOURCE = 25


REAL_ESTATE_WORDS = [
    "квартира", "квартиру", "квартири", "квартиры",
    "кімнатна", "кімнатну", "комнатная", "комнатную",
    "студія", "студия", "смарт", "жк", "поверх", "этаж",
    "будинок", "будинку", "дом", "котедж", "таунхаус",
    "кімната", "комната",
]

BAD_PRODUCT_WORDS = [
    "футболка", "сандалі", "сандали", "кросівки", "кроссовки", "туфлі",
    "купальник", "підгузки", "подгузники", "антена", "шина", "диск",
    "телефон", "ноутбук", "планшет", "машинка", "игрушка", "іграшка",
    "одяг", "одежда", "взуття", "обувь", "рюкзак", "сумка", "запчастини",
    "авто", "велосипед", "коляска", "книга", "книги", "годинник",
]


def search_olx(params: Dict) -> List[Dict]:
    category_path = get_olx_category_path(params)
    url = build_olx_url(params, category_path)

    html = fetch_html(url)
    soup = BeautifulSoup(html, "lxml")

    cards = soup.select('[data-cy="l-card"]')
    results = []

    for card in cards[:MAX_RESULTS_PER_SOURCE]:
        item = parse_olx_card(card)

        if item and is_probably_real_estate(item, params):
            results.append(item)

    return remove_duplicates(results)


def build_olx_url(params: Dict, category_path: str) -> str:
    base = "https://www.olx.ua/uk/nedvizhimost"
    url = f"{base}/{category_path}/"

    query_params = {}

    if params.get("max_price"):
        query_params["search[filter_float_price:to]"] = str(params["max_price"])

    if params.get("min_price"):
        query_params["search[filter_float_price:from]"] = str(params["min_price"])

    query = build_keyword_query(params)

    if query:
        query_params["q"] = query

    if query_params:
        return url + "?" + urllib.parse.urlencode(query_params)

    return url


def get_olx_category_path(params: Dict) -> str:
    estate_type = params.get("type")
    deal_type = params.get("deal_type")

    if deal_type == "buy":
        if estate_type == "house":
            return "doma/prodazha-domov"
        if estate_type == "room":
            return "komnaty/prodazha-komnat"
        return "kvartiry/prodazha-kvartir"

    if estate_type == "room":
        return "komnaty/dolgosrochnaya-arenda-komnat"

    if estate_type == "house":
        return "doma/dolgosrochnaya-arenda-domov"

    return "kvartiry/dolgosrochnaya-arenda-kvartir"


def parse_olx_card(card) -> Optional[Dict]:
    title_tag = card.select_one("h4, h6, [data-cy='ad-card-title']")
    link_tag = card.select_one("a[href]")
    price_tag = card.select_one('[data-testid="ad-price"], p[data-testid="ad-price"]')
    location_tag = card.select_one('[data-testid="location-date"], p[data-testid="location-date"]')
    img_tag = card.select_one("img")

    if not title_tag or not link_tag:
        return None

    title = clean_text(title_tag.get_text(" ", strip=True))
    url = link_tag.get("href", "")

    if url.startswith("/"):
        url = "https://www.olx.ua" + url

    price_text = clean_text(price_tag.get_text(" ", strip=True)) if price_tag else ""
    location_text = clean_text(location_tag.get_text(" ", strip=True)) if location_tag else ""

    image = None

    if img_tag:
        image = (
                img_tag.get("src")
                or img_tag.get("data-src")
                or img_tag.get("data-original")
                or img_tag.get("data-testid")
        )

        if not image:
            srcset = img_tag.get("srcset") or img_tag.get("data-srcset")
            if srcset:
                image = srcset.split(",")[0].strip().split(" ")[0]

    return {
        "source": "OLX",
        "title": title,
        "price": price_text,
        "price_number": extract_price_number(price_text),
        "location": location_text,
        "description": "",
        "url": url,
        "image": image,
        "relevance": 0,
        "relevance_label": "",
        "matched_reasons": [],
        "warning": "",
    }


def build_keyword_query(params: Dict) -> str:
    words = []

    if params.get("city"):
        words.append(params["city"])

    if params.get("district"):
        words.append(params["district"])

    return " ".join(words).strip()


def is_probably_real_estate(item: Dict, params: Dict) -> bool:
    title = (item.get("title") or "").lower()
    url = (item.get("url") or "").lower()
    location = (item.get("location") or "").lower()
    description = (item.get("description") or "").lower()

    text = f"{title} {url} {location} {description}"

    if contains_any(text, BAD_PRODUCT_WORDS):
        return False

    if "nedvizhimost" in url:
        return True

    if contains_any(text, REAL_ESTATE_WORDS):
        return True

    return False


def fetch_html(url: str) -> str:
    time.sleep(random.uniform(0.6, 1.5))

    response = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)

    if response.status_code in [403, 429]:
        raise Exception(f"сайт обмежив доступ, код {response.status_code}")

    if response.status_code >= 400:
        raise Exception(f"помилка відповіді сайту, код {response.status_code}")

    text = response.text

    if not text or len(text) < 1000:
        raise Exception("сайт повернув порожню сторінку")

    return text


def clean_text(text: str) -> str:
    if not text:
        return ""

    text = text.replace("\n", " ")
    text = text.replace("\t", " ")
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def extract_price_number(price_text: str) -> Optional[int]:
    if not price_text:
        return None

    cleaned = price_text.replace(" ", "")
    numbers = re.findall(r"\d+", cleaned)

    if not numbers:
        return None

    try:
        return int(numbers[0])
    except Exception:
        return None


def contains_any(text: str, words: List[str]) -> bool:
    if not text:
        return False

    text = text.lower()

    for word in words:
        if word.lower() in text:
            return True

    return False


def remove_duplicates(results: List[Dict]) -> List[Dict]:
    seen_urls = set()
    unique = []

    for item in results:
        url = item.get("url")

        if not url:
            continue

        clean_url = url.split("?")[0]

        if clean_url in seen_urls:
            continue

        seen_urls.add(clean_url)
        unique.append(item)

    return unique