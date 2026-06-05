from typing import Dict, List

from olx_scraper import search_olx


def search_real_estate(
    params: Dict,
    limit: int = 30
) -> Dict:
    all_results = []

    source_status = {
        "olx": {
            "enabled": True,
            "ok": False,
            "message": ""
        }
    }

    try:
        olx_results = search_olx(params)
        all_results.extend(olx_results)

        source_status["olx"]["ok"] = True
        source_status["olx"]["message"] = f"Знайдено {len(olx_results)} оголошень"

    except Exception as error:
        source_status["olx"]["ok"] = False
        source_status["olx"]["message"] = f"OLX не віддав коректні результати: {error}"

    unique_results = remove_duplicates(all_results)
    filtered_results = strict_filter_real_estate(unique_results, params)
    ranked_results = rank_results(filtered_results, params)

    return {
        "params": params,
        "results": ranked_results[:limit],
        "total": len(ranked_results),
        "source_status": source_status,
        "message": build_result_message(ranked_results, params),
    }


def strict_filter_real_estate(results: List[Dict], params: Dict) -> List[Dict]:
    filtered = []

    for item in results:
        if not is_probably_real_estate(item):
            continue

        if not matches_requested_type(item, params):
            continue

        filtered.append(item)

    return filtered


def is_probably_real_estate(item: Dict) -> bool:
    title = (item.get("title") or "").lower()
    url = (item.get("url") or "").lower()
    location = (item.get("location") or "").lower()
    description = (item.get("description") or "").lower()

    text = f"{title} {url} {location} {description}"

    bad_words = [
        "футболка", "сандалі", "сандали", "кросівки", "кроссовки", "туфлі",
        "купальник", "підгузки", "подгузники", "антена", "шина", "диск",
        "телефон", "ноутбук", "планшет", "машинка", "игрушка", "іграшка",
        "одяг", "одежда", "взуття", "обувь", "рюкзак", "сумка", "запчастини",
        "авто", "велосипед", "коляска", "книга", "книги", "годинник",
    ]

    estate_words = [
        "квартира", "квартиру", "квартири", "квартиры",
        "кімната", "кімнату", "кімнати", "комната", "комнату",
        "будинок", "будинку", "дом", "котедж", "таунхаус",
        "оренда", "аренда", "продаж", "продажа",
        "здам", "сдам", "продам",
        "кімнатна", "комнатная", "студія", "студия",
        "realty", "nedvizhimost",
    ]

    if contains_any(text, bad_words):
        return False

    if "olx.ua" in url and "nedvizhimost" in url:
        return True

    if contains_any(text, estate_words):
        return True

    return False


def matches_requested_type(item: Dict, params: Dict) -> bool:
    estate_type = params.get("type")

    title = (item.get("title") or "").lower()
    url = (item.get("url") or "").lower()
    description = (item.get("description") or "").lower()

    text = f"{title} {url} {description}"

    if estate_type == "any":
        return True

    if estate_type == "apartment":
        return contains_any(text, [
            "квартира", "квартиру", "квартири", "квартиры",
            "квартир", "кв.", "кв ",
            "1к", "2к", "3к", "4к",
            "1-к", "2-к", "3-к", "4-к",
            "1 кім", "2 кім", "3 кім", "4 кім",
            "1 кімнат", "2 кімнат", "3 кімнат", "4 кімнат",
            "1 комнат", "2 комнат", "3 комнат", "4 комнат",
            "студія", "студия", "смарт",
        ])

    if estate_type == "room":
        return contains_any(text, [
            "кімната", "кімнату", "кімнати",
            "комната", "комнату", "комнаты",
        ])

    if estate_type == "house":
        return contains_any(text, [
            "будинок", "будинку", "дом", "дома",
            "котедж", "коттедж", "таунхаус"
        ])

    return True


def rank_results(results: List[Dict], params: Dict) -> List[Dict]:
    ranked = []

    for item in results:
        score = 0
        reasons = []
        warning_parts = []

        title = (item.get("title") or "").lower()
        location = (item.get("location") or "").lower()
        url = (item.get("url") or "").lower()
        description = (item.get("description") or "").lower()

        text = f"{title} {location} {url} {description}"

        price_number = item.get("price_number")
        city = (params.get("city") or "").lower()
        district = (params.get("district") or "").lower()
        max_price = params.get("max_price")
        rooms = params.get("rooms")

        if "olx.ua" in url:
            score += 30
            reasons.append("це реальне оголошення OLX")

        if city:
            city_variants = get_city_variants(city)

            if any(v.lower() in text for v in city_variants):
                score += 30
                reasons.append("місто збігається")
            else:
                warning_parts.append("місто не вдалося точно підтвердити")

        if district:
            if district in text:
                score += 15
                reasons.append("район збігається")
            else:
                warning_parts.append("район не підтверджено")

        if max_price and price_number:
            if price_number <= max_price:
                score += 25
                reasons.append("ціна в межах бюджету")
            else:
                score -= 20
                warning_parts.append("ціна може бути вища за бюджет")

        if params.get("type") == "apartment":
            if contains_any(text, [
                "квартира", "квартиру", "квартири",
                "квартиры", "1к", "2к", "3к",
                "студія", "студия"
            ]):
                score += 20
                reasons.append("це квартира")

        if params.get("type") == "room":
            if contains_any(text, [
                "кімната", "комната"
            ]):
                score += 20
                reasons.append("це кімната")

        if params.get("type") == "house":
            if contains_any(text, [
                "будинок", "дом", "котедж"
            ]):
                score += 20
                reasons.append("це будинок")

        if rooms:
            room_patterns = [
                f"{rooms}-кім",
                f"{rooms} кім",
                f"{rooms}к",
                f"{rooms}-к",
                f"{rooms} комнат",
                f"{rooms}-ком",
            ]

            if contains_any(text, room_patterns):
                score += 12
                reasons.append("кількість кімнат збігається")

        if params.get("idp"):
            if contains_any(text, [
                "впо", "переселен", "переселенці",
                "переселенц", "внутрішньо переміщ"
            ]):
                score += 25
                reasons.append("є згадка про ВПО або переселенців")
            else:
                warning_parts.append("ВПО не підтверджено в короткому описі")

            if contains_any(text, [
                "терміново", "срочно", "вільна", "свободна",
                "можна заселятися", "можно заселяться",
                "заселення сьогодні", "заезд сегодня",
                "готова до заселення", "готова к заселению"
            ]):
                score += 15
                reasons.append("можливе швидке заселення")

            if contains_any(text, [
                "без комісії", "без комиссии",
                "від власника", "от владельца",
                "власник", "хозяин", "хазяїн"
            ]):
                score += 12
                reasons.append("можливо без посередників або комісії")

            if max_price and price_number:
                if price_number <= max_price * 0.85:
                    score += 15
                    reasons.append("ціна нижча за вказаний бюджет")

            if contains_any(text, [
                "без дітей", "без детей",
                "без тварин", "без животных",
                "без котів", "без собак",
                "тільки одна людина", "только один человек",
                "для одного", "для однієї"
            ]):
                score -= 20
                warning_parts.append("є потенційні обмеження для сімʼї, дітей або тварин")

        if params.get("children"):
            if contains_any(text, [
                "дітьми", "детьми", "сім", "семь", "родин"
            ]):
                score += 10
                reasons.append("можливо підходить для сімʼї")
            else:
                warning_parts.append("умови щодо дітей треба уточнювати")

        if params.get("pets"):
            if contains_any(text, [
                "тварин", "животн", "кот", "кіт", "собак"
            ]):
                score += 10
                reasons.append("можливо дозволені тварини")
            else:
                warning_parts.append("умови щодо тварин треба уточнювати")

        item["relevance"] = score
        item["matched_reasons"] = reasons[:5]
        item["warning"] = "; ".join(warning_parts)

        if score >= 75:
            item["relevance_label"] = "Добре підходить"
        elif score >= 45:
            item["relevance_label"] = "Можливо підходить"
        else:
            item["relevance_label"] = "Потрібна перевірка"

        ranked.append(item)

    ranked.sort(
        key=lambda x: x.get("relevance", 0),
        reverse=True
    )

    return ranked


def get_city_variants(city: str) -> List[str]:
    city = city.lower()

    mapping = {
        "київ": ["київ", "киев", "kyiv", "kiev"],
        "киев": ["київ", "киев", "kyiv", "kiev"],

        "львів": ["львів", "львов", "lviv", "lvov"],
        "львов": ["львів", "львов", "lviv", "lvov"],

        "одеса": ["одеса", "одесса", "odesa", "odessa"],
        "одесса": ["одеса", "одесса", "odesa", "odessa"],

        "харків": ["харків", "харьков", "kharkiv", "kharkov"],
        "харьков": ["харків", "харьков", "kharkiv", "kharkov"],

        "дніпро": ["дніпро", "днепр", "dnipro", "dnepr"],
        "днепр": ["дніпро", "днепр", "dnipro", "dnepr"],

        "івано-франківськ": [
            "івано-франківськ",
            "ивано-франковск",
            "франківськ",
            "франковск",
            "ivano-frankivsk",
            "ivano-frankovsk"
        ],

        "тернопіль": [
            "тернопіль",
            "тернополь",
            "ternopil",
            "ternopol"
        ],
    }

    return mapping.get(city, [city])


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


def contains_any(text: str, words: List[str]) -> bool:
    if not text:
        return False

    text = text.lower()

    for word in words:
        if word.lower() in text:
            return True

    return False


def build_result_message(results: List[Dict], params: Dict) -> str:
    if results:
        return f"Знайдено {len(results)} реальних оголошень за вашим запитом."

    city = params.get("city")

    if city:
        return (
            f"За містом {city} не знайдено "
            f"коректних оголошень житла."
        )

    return (
        "Коректні оголошення житла не знайдено. "
        "Спробуйте уточнити місто або бюджет."
    )