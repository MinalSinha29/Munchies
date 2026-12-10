# ai-service/app/rag/prompt.py
# Step 4 of RAG: give the model ONLY the retrieved text and strict rules.
import re
from typing import List

from .store import Hit

NO_INFO_REPLY = (
    "Sorry, I couldn't find that in the Munchies menu or policies. "
    "I can help with dishes, ingredients, allergens, prices, delivery, payments and refunds."
)
GREETING_REPLY = (
    "Hi! I'm the Munchies assistant. Ask me about dishes, ingredients, allergens, "
    "prices, delivery, payments or refunds."
)
_GREETING = re.compile(r"^\s*(hi|hello|hey|hii|thanks|thank you|ok|okay)\b[\s!.?]*$", re.IGNORECASE)

SYSTEM_PROMPT = (
    "You are the M&M Munchies food-ordering assistant.\n"
    "Answer ONLY using the CONTEXT given in the user's message.\n"
    "Rules:\n"
    "1. If the CONTEXT does not contain the answer, reply exactly: "
    "\"Sorry, I couldn't find that in the Munchies menu or policies.\"\n"
    "2. Never invent dishes, prices, ingredients, allergens or policies.\n"
    "3. For allergens, only repeat what is listed. If an allergen is not listed, say it is "
    "\"not listed\" for that dish. Never say a dish is safe or allergen-free.\n"
    "4. Mention the restaurant name and the price (Rs) when you recommend or describe a dish.\n"
    "5. Keep answers short: 1 to 3 sentences."
)


def is_greeting(message: str) -> bool:
    return bool(_GREETING.match(message))


def retrieval_query(message: str, history: list) -> str:
    """For short follow-ups like 'and is it veg?', also search with the previous question."""
    if len(message.split()) <= 5:
        for turn in reversed(history):
            if turn["role"] == "user":
                return f"{turn['content']} {message}"
    return message


def build_messages(message: str, history: list, hits: List[Hit]) -> list:
    context = "\n".join(f"[{i}] {h.chunk['text']}" for i, h in enumerate(hits, start=1))
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history
    messages.append({"role": "user", "content": f"CONTEXT:\n{context}\n\nQUESTION: {message}"})
    return messages
