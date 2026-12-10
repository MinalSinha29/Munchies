# ai-service/app/rag/knowledge.py
# Step 1 of RAG: turn your data into small pieces of text ("chunks").
# One chunk = one thing the assistant can look up (a dish, a restaurant, or a policy section).
from pathlib import Path
from typing import Dict, List

SPICE_WORDS = {0: "not spicy", 1: "mildly spicy", 2: "spicy", 3: "very spicy"}


def dish_chunk(restaurant: dict, dish: dict) -> dict:
    veg = "Vegetarian" if dish.get("veg", True) else "Non-vegetarian"
    allergens = ", ".join(dish.get("allergens") or []) or "none"
    ingredients = ", ".join(dish.get("ingredients") or [])
    spice = SPICE_WORDS.get(dish.get("spiceLevel", 0), "not spicy")
    text = (
        f"{dish['name']} at {restaurant['name']}. {veg}. Price: Rs {dish['price']}. "
        f"Category: {dish.get('category', '')}. Spice level: {spice}. "
        f"{dish.get('description', '')} "
        f"Ingredients: {ingredients}. Allergens listed: {allergens}."
    )
    return {
        "id": f"dish:{dish.get('itemId', dish['name'])}",
        "type": "dish",
        "title": f"{dish['name']} ({restaurant['name']})",
        "text": text,
    }


def restaurant_chunk(restaurant: dict) -> dict:
    cuisines = ", ".join(restaurant.get("cuisines") or [])
    menu = ", ".join(f"{d['name']} (Rs {d['price']})" for d in restaurant.get("menu", []))
    text = (
        f"{restaurant['name']} serves {cuisines}. "
        f"Rating {restaurant.get('rating', 'n/a')}. About Rs {restaurant.get('priceForTwo', 'n/a')} for two. "
        f"Estimated delivery time about {restaurant.get('eta', 'n/a')} minutes. "
        f"Menu: {menu}."
    )
    return {
        "id": f"restaurant:{restaurant['id']}",
        "type": "restaurant",
        "title": restaurant["name"],
        "text": text,
    }


def markdown_chunks(path: Path) -> List[dict]:
    """Split a markdown file into one chunk per '## ' section."""
    lines = path.read_text(encoding="utf-8").splitlines()
    title = path.stem
    sections: List[tuple] = []  # (heading, [body lines])
    heading, body = None, []
    for line in lines:
        if line.startswith("# ") and not line.startswith("## "):
            title = line[2:].strip()
        elif line.startswith("## "):
            if heading is not None:
                sections.append((heading, body))
            heading, body = line[3:].strip(), []
        elif heading is not None and line.strip():
            body.append(line.strip().lstrip("-").strip())
    if heading is not None:
        sections.append((heading, body))

    chunks = []
    for i, (head, body_lines) in enumerate(sections):
        text = f"{title} - {head}. " + " ".join(body_lines)
        chunks.append({
            "id": f"{path.stem}:{i}",
            "type": "policy" if path.stem == "policies" else "faq",
            "title": f"{title}: {head}",
            "text": text,
        })
    return chunks


def build_chunks(restaurants: List[dict], knowledge_dir: Path) -> List[dict]:
    chunks: List[dict] = []
    for r in restaurants:
        chunks.append(restaurant_chunk(r))
        for dish in r.get("menu", []):
            chunks.append(dish_chunk(r, dish))
    if knowledge_dir.exists():
        for md in sorted(knowledge_dir.glob("*.md")):
            if md.name.lower() == "readme.md":
                continue  # notes for you, not for the assistant
            chunks.extend(markdown_chunks(md))
    return chunks


def count_by_type(chunks: List[dict]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for c in chunks:
        counts[c["type"]] = counts.get(c["type"], 0) + 1
    return counts
