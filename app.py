import os
from flask import Flask, render_template, request
from dotenv import load_dotenv

from gpt_service import analyze_user_query
from scraper import search_real_estate

load_dotenv()

app = Flask(__name__)


@app.route("/", methods=["GET", "POST"])
def index():
    query = ""
    results = []
    params = None
    message = ""
    source_status = None

    use_idp_mode = False

    if request.method == "POST":
        query = request.form.get("query", "").strip()
        use_idp_mode = request.form.get("use_idp_mode") == "on"

        if not query:
            message = "Введіть запит для пошуку житла."

        else:
            params = analyze_user_query(query)

            if use_idp_mode:
                params["idp"] = True

                if "ВПО" not in params["keywords"]:
                    params["keywords"].append("ВПО")

                if "переселенці" not in params["keywords"]:
                    params["keywords"].append("переселенці")

            search_data = search_real_estate(
                params=params,
                limit=30
            )

            results = search_data.get("results", [])
            message = search_data.get("message", "")
            source_status = search_data.get("source_status", {})

    return render_template(
        "index.html",
        query=query,
        results=results,
        params=params,
        message=message,
        source_status=source_status,
        use_idp_mode=use_idp_mode
    )


@app.route("/health")
def health():
    return {
        "status": "ok",
        "openai_key_exists": bool(os.getenv("OPENAI_API_KEY"))
    }


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5050,
        debug=True
    )