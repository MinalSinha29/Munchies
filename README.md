# M&M Munchies

[![CI](https://github.com/MinalSinha29/Munchies/actions/workflows/ci.yml/badge.svg)](https://github.com/MinalSinha29/Munchies/actions/workflows/ci.yml)
![License](https://img.shields.io/badge/license-MIT-blue)

A full-stack food ordering app with an **AI chatbot that answers from the restaurant's own data**.
The chatbot uses retrieval-augmented generation (RAG) with a small LLM that runs **locally**, so it is free to run and no data leaves your computer.

<!-- Add screenshots after you take them (see docs/screenshots/README.md):
![Chatbot answering an allergen question](docs/screenshots/chatbot.png)
-->

## What it does

**Food ordering**
- Browse 17 restaurants and 85 dishes with filters; each dish shows veg/non-veg, spice level, description and allergens
- Cart, checkout and order history with JWT login
- Prices, GST (5%) and delivery fee are calculated **on the server**, never trusted from the browser

**AI chatbot (RAG)**
- Ask about dishes, ingredients, allergens, prices, delivery, payments and refunds
- Answers come only from the menu and policy text it retrieves; each answer shows which sources it used
- If nothing relevant is found, the model is **not called** and the bot says it doesn't know, instead of guessing
- Runs on a local model (`llama3.2:3b` through Ollama): no API key, no cost

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + chat widget] -->|/api/*| E[Express API<br/>Node.js]
    E <--> M[(MongoDB)]
    E -->|/api/assistant/chat| F[FastAPI service<br/>Python]
    F --> R[FAISS index<br/>+ Sentence Transformers]
    F --> O[Ollama<br/>llama3.2:3b]
```

The browser only talks to Express. Express forwards chat messages to the Python service, which retrieves relevant text and asks the local model to answer from it.

### How the chatbot answers a question

```
Question
  -> embed the question (Sentence Transformers, all-MiniLM-L6-v2)
  -> FAISS finds the 5 most similar chunks (cosine similarity)
  -> keep chunks with score >= RAG_MIN_SCORE (default 0.30)
       none left?  -> reply "I couldn't find that" (model is not called)
  -> send the chunks + strict rules to the local LLM
  -> reply + the sources it used
```

The knowledge base has about 118 chunks, built by `python -m app.rag.ingest`: one per restaurant, one per dish, and one per section of the policy and FAQ files in [`knowledge/`](knowledge/).

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React, React Router, Axios |
| API | Node.js, Express, Mongoose, JWT, bcryptjs |
| Database | MongoDB |
| AI service | Python, FastAPI, Ollama (`llama3.2:3b`), Sentence Transformers, FAISS |
| Tests / CI | node:test, pytest, GitHub Actions |

## Project structure

```
Munchies/
├── src/                  React app (pages, components, cart context, chat widget)
├── backend/              Express API
│   ├── routes/           auth, restaurants, orders, assistant (proxy to AI service)
│   ├── models/           User, Restaurant, Order
│   ├── utils/            billing (GST, delivery fee), order validation
│   ├── data/             seed data and dish details
│   ├── scripts/          sample users and orders generator
│   └── tests/
├── ai-service/           FastAPI service
│   ├── app/main.py       /chat, /search, /health
│   ├── app/rag/          chunking, embeddings, FAISS store, prompt, ingest script
│   └── tests/
├── knowledge/            policy and FAQ text the chatbot can use
└── docs/
```

## Getting started

**You need:** Node.js 18+, MongoDB, Python 3.10+, and [Ollama](https://ollama.com).

### 1. Local model
```bash
ollama pull llama3.2:3b
```

### 2. Backend (port 5000)
```bash
cd backend
npm install
cp .env.example .env        # Windows: copy .env.example .env
# open .env and set JWT_SECRET to a long random string:
#   node -e "console.log(require('crypto').randomBytes(48).toString('hex'))"
npm run seed                # loads 17 restaurants and 85 dishes
npm run seed:orders         # optional: sample users and orders
npm run dev
```

### 3. AI service (port 8000)
```bash
cd ai-service
python -m venv .venv
.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python -m app.rag.ingest    # backend must be running; builds the FAISS index
python -m uvicorn app.main:app --reload --port 8000
```
The first `ingest` run downloads the embedding model (about 90 MB).

### 4. Website (port 3000)
```bash
npm install
npm start
```
Open http://localhost:3000 and click the chat button at the bottom-right.

### Tests
```bash
cd backend && npm test              # order logic, server-side totals, assistant route
cd ai-service && python -m pytest   # chunking, retrieval, refusal behaviour, chat API
```
The Python tests use a small fake embedder, so they run quickly and need neither the model download nor Ollama.

## API overview

| Method | Path | Notes |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | returns a JWT |
| GET | `/api/restaurants`, `/api/restaurants/:id` | menus include dish details |
| POST | `/api/orders` | JWT required; body has only `itemId` and `qty`, the server sets names, prices and totals |
| GET | `/api/orders/mine`, `/api/orders/:id` | JWT required; only the owner can read an order |
| POST | `/api/assistant/chat` | `{ message, history }` returns `{ reply, grounded, sources, latencyMs }` |
| GET | `/api/assistant/health` | checks Express -> AI service -> Ollama and the index |

The AI service also exposes `GET /search?q=...`, which shows the retrieved chunks with their similarity scores. It is useful for tuning `RAG_MIN_SCORE`.

## Design decisions

- **Local model.** A 3B model runs on a normal laptop CPU, costs nothing and keeps data on the machine. The trade-off is lower answer quality and speed, which retrieval makes up for.
- **Refuse instead of guess.** If no chunk is similar enough to the question, the model is never called. This is what keeps the bot from inventing dishes or policies.
- **Allergen wording.** The bot may only say an allergen is "not listed" for a dish. It never says a dish is safe or allergen-free.
- **Server-side pricing.** The browser sends dish IDs and quantities only. This closes the hole where a client could send its own prices.
- **One public API.** The browser never talks to Python or Ollama directly. Express is the single gateway, so login and limits can be added in one place.

## Limitations

- Menu, orders and users are **sample data**, and the refund and cancellation policy is a sample policy written for this project. No real payment gateway is connected: the chosen payment method is saved with the order.
- Search by meaning is weak with numbers, so questions like "vegetarian under ₹400" or "cheapest burger" are not answered reliably yet.
- The 3B model is small. It can occasionally phrase things badly even when the retrieved text is correct.

## Roadmap (planned, not built yet)

- Agent with tool calling for filtered search and cart actions (LangGraph)
- Personalised recommendations from order history
- Evaluation set measuring answer accuracy and latency
- Docker Compose setup for all services

## License

MIT, see [LICENSE](LICENSE).
