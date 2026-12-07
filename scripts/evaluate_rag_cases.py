import asyncio
import json
from pathlib import Path
from uuid import uuid4
from app.rag import routes

cases = [
    {
        "id": "conflict_en",
        "query": "How many paid vacation days are allowed?",
        "texts": [
            "The annual paid vacation entitlement is 24 days.",
            "The annual paid vacation entitlement is 28 days.",
        ],
    },
    {
        "id": "duplicate_en",
        "query": "What is the approved budget?",
        "texts": [
            "The approved budget is USD 120,000.",
            "The approved budget is USD 120,000.",
        ],
    },
    {
        "id": "conflict_ru",
        "query": "Сколько дней оплачиваемого отпуска положено сотруднику?",
        "texts": [
            "Ежегодный оплачиваемый отпуск составляет 24 дня.",
            "Ежегодный оплачиваемый отпуск составляет 28 дней.",
        ],
    },
    {
        "id": "bilingual",
        "query": "What is the approved project budget?",
        "texts": [
            "The approved budget is USD 120,000.",
            "Утверждённый бюджет составляет 120 000 долларов США.",
        ],
    },
]


async def main():
    out = []
    for case in cases:

        async def search(*args, **kwargs):
            return [
                {
                    "document_id": str(uuid4()),
                    "title": f"synthetic_{i}.txt",
                    "page": None,
                    "text": text,
                    "chunk_id": str(uuid4()),
                    "rrf_score": None,
                }
                for i, text in enumerate(case["texts"])
            ]

        routes.search = search
        try:
            response = await routes.ask(
                routes.QuestionRequest(query=case["query"]), None, "test_owner"
            )
        except Exception as exc:
            response = {"error": type(exc).__name__}
        out.append({"case": case, "response": response})
    Path(".cache/rag_quality_cases.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


asyncio.run(main())
