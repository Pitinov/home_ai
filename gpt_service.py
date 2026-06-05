import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def analyze_user_query(user_query: str) -> dict:
    if not user_query or not user_query.strip():
        return default_search_params(user_query)

    system_prompt = """
Ти — AI-помічник для вебсайту пошуку житла в Україні.

Твоє завдання:
Перетворити будь-який запит користувача про пошук житла в Україні
у строгий JSON для подальшого пошуку реальних оголошень на OLX.

Користувач може писати українською, російською або англійською.

Ти повинен розуміти:
- місто;
- область;
- район;
- тип нерухомості;
- оренда або купівля;
- бюджет;
- кількість кімнат;
- наявність дітей;
- наявність тварин;
- ВПО / переселенці / internally displaced people;
- терміновість заселення;
- дешеве або бюджетне житло;
- додаткові побажання.

Важливо:
1. Не вигадуй місто, якщо користувач його не вказав.
2. Якщо місто вказане, поверни його українською мовою.
3. Якщо область вказана, поверни її українською мовою.
4. Якщо район вказаний, поверни його як є, але бажано українською мовою.
5. Якщо користувач написав "Франковск", "Франківськ" або "Ивано-Франковск", поверни "Івано-Франківськ".
6. Якщо користувач написав "Киев", "Kyiv" або "Kiev", поверни "Київ".
7. Якщо користувач написав "Львов" або "Lviv", поверни "Львів".
8. Якщо користувач написав "Одесса" або "Odessa", поверни "Одеса".
9. Якщо користувач написав "Харьков" або "Kharkiv", поверни "Харків".
10. Якщо користувач написав "Днепр" або "Dnipro", поверни "Дніпро".
11. Якщо користувач написав "Тернополь" або "Ternopil", поверни "Тернопіль".
12. Якщо користувач не вказав район, district має бути null.
13. Якщо користувач не вказав ціну, max_price має бути null.
14. Якщо користувач пише "недорого", "дешево", "бюджетно", "доступно", "affordable", став affordable = true.
15. Якщо користувач ВПО, переселенець, біженець, внутрішньо переміщена особа, internally displaced person, став idp = true.
16. Якщо користувач пише "срочно", "терміново", "якнайшвидше", "как можно быстрее", "немає де жити", "негде жить", "потрібно сьогодні", "заїхати сьогодні", став urgent = true.
17. Якщо користувач шукає житло для сімʼї, родини або дитини, став children = true.
18. Якщо користувач пише про кота, кішку, собаку або інших тварин, став pets = true.
19. Якщо користувач просить кімнату, type = "room".
20. Якщо користувач просить квартиру, type = "apartment".
21. Якщо користувач просить будинок або дім, type = "house".
22. Якщо тип житла неясний, type = "any".
23. Якщо користувач явно хоче оренду, deal_type = "rent".
24. Якщо користувач явно хоче купівлю, deal_type = "buy".
25. Якщо тип операції неясний, deal_type = "rent".
26. Якщо користувач вказує гривні, грн або ₴, currency = "UAH".
27. Якщо користувач вказує долари, USD або $, currency = "USD".
28. Якщо користувач вказує євро, EUR або €, currency = "EUR".
29. keywords заповнюй короткими корисними словами для ранжування: ВПО, переселенці, терміново, без комісії, діти, тварини, район.
30. negative_keywords заповнюй тільки якщо користувач прямо щось забороняє або не хоче.
31. search_summary завжди пиши українською мовою.
32. Поверни тільки JSON. Без пояснень, без Markdown, без ```.

Формат JSON:
{
  "original_query": "string",
  "language": "ru | uk | en | unknown",
  "city": "string or null",
  "region": "string or null",
  "district": "string or null",
  "type": "apartment | room | house | any",
  "deal_type": "rent | buy",
  "min_price": number or null,
  "max_price": number or null,
  "currency": "UAH | USD | EUR | unknown",
  "rooms": number or null,
  "idp": true or false,
  "children": true or false,
  "pets": true or false,
  "affordable": true or false,
  "urgent": true or false,
  "keywords": ["string"],
  "negative_keywords": ["string"],
  "search_summary": "short string in Ukrainian"
}
"""

    try:
        response = client.responses.create(
            model="gpt-4.1-mini",
            input=[
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": user_query
                }
            ],
            temperature=0.1
        )

        raw_text = response.output_text.strip()

        if raw_text.startswith("```json"):
            raw_text = raw_text.replace("```json", "").replace("```", "").strip()
        elif raw_text.startswith("```"):
            raw_text = raw_text.replace("```", "").strip()

        data = json.loads(raw_text)

        return normalize_search_params(data, user_query)

    except Exception as error:
        print("GPT analysis error:", error)
        return default_search_params(user_query)


def normalize_search_params(data: dict, original_query: str) -> dict:
    result = default_search_params(original_query)

    for key in result:
        if key in data:
            result[key] = data[key]

    result["original_query"] = original_query

    if result["language"] not in ["ru", "uk", "en", "unknown"]:
        result["language"] = "unknown"

    if result["type"] not in ["apartment", "room", "house", "any"]:
        result["type"] = "any"

    if result["deal_type"] not in ["rent", "buy"]:
        result["deal_type"] = "rent"

    if result["currency"] not in ["UAH", "USD", "EUR", "unknown"]:
        result["currency"] = "unknown"

    result["city"] = clean_text_or_none(result.get("city"))
    result["region"] = clean_text_or_none(result.get("region"))
    result["district"] = clean_text_or_none(result.get("district"))

    result["min_price"] = clean_number_or_none(result.get("min_price"))
    result["max_price"] = clean_number_or_none(result.get("max_price"))
    result["rooms"] = clean_number_or_none(result.get("rooms"))

    result["idp"] = bool(result.get("idp"))
    result["children"] = bool(result.get("children"))
    result["pets"] = bool(result.get("pets"))
    result["affordable"] = bool(result.get("affordable"))
    result["urgent"] = bool(result.get("urgent"))

    if not isinstance(result.get("keywords"), list):
        result["keywords"] = []

    if not isinstance(result.get("negative_keywords"), list):
        result["negative_keywords"] = []

    result["keywords"] = clean_list(result["keywords"])
    result["negative_keywords"] = clean_list(result["negative_keywords"])

    add_auto_keywords(result)

    if not result.get("search_summary"):
        result["search_summary"] = build_search_summary(result)

    result["search_summary"] = clean_text_or_none(result.get("search_summary")) or build_search_summary(result)

    return result


def default_search_params(original_query: str) -> dict:
    return {
        "original_query": original_query or "",
        "language": "unknown",
        "city": None,
        "region": None,
        "district": None,
        "type": "any",
        "deal_type": "rent",
        "min_price": None,
        "max_price": None,
        "currency": "unknown",
        "rooms": None,
        "idp": False,
        "children": False,
        "pets": False,
        "affordable": False,
        "urgent": False,
        "keywords": [],
        "negative_keywords": [],
        "search_summary": "Пошук житла за запитом користувача"
    }


def add_auto_keywords(params: dict) -> None:
    if params.get("idp"):
        append_unique(params["keywords"], "ВПО")
        append_unique(params["keywords"], "переселенці")

    if params.get("children"):
        append_unique(params["keywords"], "діти")
        append_unique(params["keywords"], "сімʼя")

    if params.get("pets"):
        append_unique(params["keywords"], "тварини")

    if params.get("urgent"):
        append_unique(params["keywords"], "терміново")
        append_unique(params["keywords"], "швидке заселення")

    if params.get("affordable"):
        append_unique(params["keywords"], "бюджетно")

    if params.get("district"):
        append_unique(params["keywords"], params["district"])


def append_unique(items: list, value: str) -> None:
    if not value:
        return

    for item in items:
        if str(item).strip().lower() == value.strip().lower():
            return

    items.append(value)


def clean_list(value: list) -> list:
    result = []

    for item in value:
        if item is None:
            continue

        text = str(item).strip()

        if not text:
            continue

        if text.lower() in ["null", "none", "undefined", "unknown"]:
            continue

        if text not in result:
            result.append(text)

    return result


def clean_text_or_none(value):
    if value is None:
        return None

    if not isinstance(value, str):
        value = str(value)

    value = value.strip()

    if not value:
        return None

    if value.lower() in [
        "null",
        "none",
        "undefined",
        "unknown",
        "не указано",
        "не вказано"
    ]:
        return None

    return value


def clean_number_or_none(value):
    if value is None:
        return None

    try:
        if isinstance(value, str):
            value = value.replace(" ", "").replace(",", ".")
        number = float(value)

        if number <= 0:
            return None

        if number.is_integer():
            return int(number)

        return number

    except Exception:
        return None


def build_search_summary(params: dict) -> str:
    parts = []

    if params.get("type") == "apartment":
        parts.append("квартира")
    elif params.get("type") == "room":
        parts.append("кімната")
    elif params.get("type") == "house":
        parts.append("будинок")
    else:
        parts.append("житло")

    if params.get("city"):
        parts.append(f"у місті {params['city']}")

    if params.get("district"):
        parts.append(f"район {params['district']}")

    if params.get("max_price"):
        currency = params.get("currency")
        if not currency or currency == "unknown":
            currency = "UAH"

        parts.append(f"до {params['max_price']} {currency}")

    if params.get("rooms"):
        parts.append(f"{params['rooms']} кімн.")

    if params.get("idp"):
        parts.append("для ВПО")

    if params.get("children"):
        parts.append("з дітьми")

    if params.get("pets"):
        parts.append("з тваринами")

    if params.get("urgent"):
        parts.append("терміново")

    if params.get("affordable"):
        parts.append("бюджетно")

    return ", ".join(parts)