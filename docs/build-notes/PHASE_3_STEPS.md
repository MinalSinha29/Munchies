# Phase 3: the Munchies chatbot (RAG), step by step

Goal: a chat button inside the Munchies website. You ask about dishes, ingredients, allergens, prices,
delivery or refunds, and the bot answers using ONLY your real Munchies data.

## The idea in plain words (read this once)
Think of an open-book exam.
- The small AI model (llama3.2:3b) is the student. It is smart, but it does not know your menu and it
  will happily make things up if you ask about it.
- Your menu and policies are the textbook.
- RAG (Retrieval-Augmented Generation) = before the student answers, we FIND the right pages of the
  textbook and put them in front of the student, and say "answer only from these pages".

How we find the right pages:
1. CHUNKS: we cut your data into small pieces. One dish = one chunk, one restaurant = one chunk, one
   policy/FAQ section = one chunk. About 118 chunks in total.
2. EMBEDDINGS: a small model (Sentence Transformers, "all-MiniLM-L6-v2") turns every chunk into a list
   of 384 numbers. Texts with similar MEANING get similar numbers, even if the words differ.
   ("Is it spicy?" and "Spice level: very spicy" end up close together.)
3. FAISS: a library that stores all those number-lists and finds the closest ones to your question,
   very fast. That is the "vector search".
4. SCORE: how close a chunk is to the question, from 0 (unrelated) to 1 (same meaning).
5. GROUNDING: if no chunk is close enough, we do NOT ask the AI at all. The bot says "I couldn't find
   that". This is what stops it from inventing menu items.

The full journey of one question:
    Chat box -> Express (/api/assistant/chat) -> FastAPI (/chat)
       -> embed the question -> FAISS finds top 5 chunks -> keep those with score >= 0.30
       -> give llama3.2:3b the chunks + strict rules -> answer comes back with its sources

## What the bot is good at / not good at (be honest in interviews)
GOOD: "Does the Tandoori Paneer Pizza contain nuts?", "What does Subway have?", "How spicy is the
      Zinger Burger?", "What is the delivery fee?", "How long do refunds take?", "Which dish has dairy?"
WEAK: filtering and maths, like "a vegetarian meal under Rs 400" or "the cheapest burger". Search by
      meaning is not good at numbers. That is what the agent with tools does later (search_menu with
      filters). For now the bot may answer such questions only partly. That is normal for plain RAG.

---------------------------------------------------------------------------------------------------

## PART A: Put the new files into your project

1. Unzip Munchies_Phase3.zip to your Desktop.
2. Copy everything inside it into  C:\Users\Minal Sinha\Munchies  (the folder with .git).
   Click "Replace the files in the destination" when asked.
   You get: ai-service\app\rag\ (new), updated ai-service\app\main.py, requirements.txt, .env.example,
   new tests, backend\routes\assistantRoutes.js, backend\tests\assistant.test.js,
   src\components\ChatWidget.jsx (new) and src\index.js (updated).
   Your real ai-service\.env and backend\.env are NOT in the zip, so they are untouched.

## PART B: Install the new Python packages (one time, about 5-10 minutes, 1-2 GB)

3. Stop the AI service if it is running: click its window and press Ctrl + C.
4. In a Command Prompt or PowerShell:
       cd "C:\Users\Minal Sinha\Munchies\ai-service"
   Activate the venv:
       Command Prompt:   .venv\Scripts\activate.bat
       PowerShell:       .\.venv\Scripts\Activate.ps1
   The prompt must start with (.venv).
5. Install:
       pip install -r requirements.txt
   It installs numpy, faiss-cpu and sentence-transformers (which brings PyTorch, the big one).
   Wait until you see "Successfully installed ...". Warnings about pip versions are harmless.
   If it fails with "No space left on device", free up 3 GB on C: and run it again.

## PART C: Run the tests (they need no internet and no Ollama)

6.     python -m pytest -q
   Expected: 26 passed (plus 1 harmless warning). They use a fake, light embedder, so they only
   check your logic: chunking, saving/loading the index, retrieval, "I don't know" behaviour,
   greeting handling, error messages. If any test fails, send me the full error.

## PART D: Make sure the backend and the menu are ready

7. MongoDB must be running (Get-Service MongoDB, or net start MongoDB in an Administrator window).
8. In a NEW window:
       cd "C:\Users\Minal Sinha\Munchies\backend"
       npm test           -> expect: # pass 12
       npm run dev        -> expect: MongoDB Connected / Server running on port 5000
   Leave it running. If you never ran the seed, or are unsure:
       (stop with Ctrl+C) npm run seed   then npm run dev again.
   Quick check in your browser:  http://localhost:5000/api/restaurants
   You should see JSON where each dish has "itemId", "veg", "allergens", etc.

## PART E: Build the knowledge index (this is the "ingestion" step)

9. Back in the ai-service window (venv active, backend running):
       python -m app.rag.ingest
   What it does, and what you will see:
       1) Reading menu from http://127.0.0.1:5000/api/restaurants ...
       2) Reading knowledge files ...   118 chunks: {'restaurant': 17, 'dish': 85, 'policy': 8, 'faq': 8}
       3) Embedding and building the FAISS index ...   (FIRST RUN downloads the embedding model,
          about 90 MB, so you need internet. It can take 1-3 minutes.)
       4) Saved to ...\ai-service\data  ->  {'embed_model': ..., 'dim': 384, 'count': 118, ...}
   This creates the folder ai-service\data (index.faiss + chunks.json). It is ignored by git.
   Run this command again any time you change the menu or the knowledge files.
   If it says "Could not read the menu": the backend is not running (step 8).
   If it says "no item details yet": run npm run seed in the backend folder.

## PART F: Start the AI service and check health

10.    python -m uvicorn app.main:app --reload --port 8000
11. Open http://127.0.0.1:8000/health . Expected:
       {"status":"ok","ollama":true,"model":"llama3.2:3b","model_available":true,
        "index_ready":true,"chunks":118}
    index_ready false -> redo step 9. ollama false -> open the Ollama app.

## PART G: Look inside retrieval (no AI model involved), to understand scores

12. Open this in your browser:
       http://127.0.0.1:8000/search?q=Does the Tandoori Paneer Pizza contain nuts
    You see the top 5 chunks, each with a "score" and "used": true/false.
    - The Tandoori Paneer Pizza chunk should be first, with a clearly higher score.
    - "used": true means the score is at least RAG_MIN_SCORE (0.30).
13. Try an unrelated question:
       http://127.0.0.1:8000/search?q=Who won the cricket world cup
    The scores should be LOW and "used" should be false for all.
14. Tuning (important, and a great thing to mention in an interview): write down the scores for
    5 questions the bot should answer and 5 it should refuse.
    - Good questions are scoring below 0.30 and getting refused -> lower RAG_MIN_SCORE (e.g. 0.22).
    - Unrelated questions are scoring above 0.30 and getting answered -> raise it (e.g. 0.38).
    Set it in ai-service\.env:   RAG_MIN_SCORE=0.25   then restart the service (Ctrl+C, run step 10).

## PART H: Chat through the website

15. Window 3, in the main Munchies folder:
       cd "C:\Users\Minal Sinha\Munchies"
       npm start
    The site opens at http://localhost:3000 . You need these running together:
       Ollama (background), AI service (port 8000), backend (port 5000), website (port 3000).
16. Click the round pink chat button at the bottom-right. Try these:
    | Question                                       | What you should see                                  |
    |------------------------------------------------|------------------------------------------------------|
    | hi                                             | Friendly greeting, instant (no AI used)              |
    | Does the Tandoori Paneer Pizza contain nuts?   | Gluten and dairy listed; nuts "not listed"           |
    | What does Subway have?                         | Subway dishes with prices                            |
    | How spicy is the Zinger Burger?                | "spicy" (spice level 2), at KFC, with price          |
    | How much is the delivery fee?                  | Rs 40 under Rs 500, free from Rs 500                 |
    | How long do refunds take?                      | 5 to 7 working days                                  |
    | Is it veg? (right after a dish question)       | Uses the previous question (follow-up works)         |
    | Who won the cricket world cup?                 | "Sorry, I couldn't find that..." (no guessing)       |
    Under each grounded answer you see "Based on: ..." listing the chunks it used.
    The first answer is slow (model loading); later ones take a few seconds on your CPU.
    Weak spots to expect: "vegetarian under Rs 400", "cheapest burger" (see the note above).

## PART I: Save your work
17.    cd "C:\Users\Minal Sinha\Munchies"
       git status        (you must NOT see .venv, .env, or ai-service\data)
       git add .
       git commit -m "Phase 3: RAG chatbot with FAISS, Sentence Transformers and chat widget"
       git push

---------------------------------------------------------------------------------------------------

## Your start-up routine from now on (4 things)
 1. Ollama: runs by itself (llama icon near the clock).
 2. Window 1  ai-service:  activate venv, then  python -m uvicorn app.main:app --reload --port 8000
 3. Window 2  backend:     npm run dev
 4. Window 3  main folder: npm start
Close Chrome tabs, Edge, WhatsApp and Teams first, so the model has free memory.

## If something goes wrong
| You see                                         | Cause / fix                                                        |
|-------------------------------------------------|--------------------------------------------------------------------|
| "knowledge index is not built yet"              | Run step 9 (python -m app.rag.ingest).                             |
| "Index was built with X but the service uses Y" | Rebuild with step 9 after changing EMBED_MODEL.                    |
| Ingest: "Could not read the menu"               | Backend is off (step 8) or wrong BACKEND_URL in ai-service\.env.   |
| Ingest stuck on "Embedding" at first run        | It is downloading the model (~90 MB). Wait, check your internet.   |
| Bot always says "couldn't find that"            | Scores are under the threshold. Use /search (step 12), lower RAG_MIN_SCORE. |
| Bot answers things it should not                | Threshold too low. Raise RAG_MIN_SCORE.                            |
| Chat box shows "assistant is not available"     | The AI service (port 8000) is not running.                         |
| Very slow answers / timeout                     | Not enough free RAM. Close apps; or use ollama pull llama3.2:1b.   |
| Changed the menu, bot shows old data            | Run step 9 again, then restart the AI service.                     |
| pip install fails                               | Send me the last 15 lines of the error.                            |

## What you should be able to explain (interview)
1. Why RAG: models do not know your private data and make things up; RAG gives them the right facts
   at question time, with no retraining.
2. The pipeline: chunk -> embed -> FAISS index (offline, "ingest"); question -> embed -> top-k search
   -> prompt with context -> answer (online).
3. Cosine similarity and why vectors are normalised (dot product = cosine).
4. The grounding choices you made: a score threshold, "answer only from CONTEXT", an "allergen not
   listed, never say safe" rule, and refusing without calling the model when nothing is relevant.
5. How you checked quality: the /search page, the score threshold tuning, the 26 + 12 automated tests.
6. The honest limits: numeric filters ("under Rs 400") are weak with semantic search, which is why an
   agent with tools comes next. Also: the data is sample data, and the model is small (3B).

## Resume status after Phase 3 works
TRUE: "RAG menu assistant using Sentence Transformers, FAISS and a local LLM (Ollama) via FastAPI,
      with answers grounded in menu data"  (only after steps 12-16 work for you).
NOT YET TRUE (build first, or remove the line): LangGraph agent with tool calling, personalised
      recommendations (scikit-learn), MySQL analytics, Docker.
Since you want only the chatbot for now, update the Munchies bullets to just: full-stack app + RAG
chatbot. Ask me and I will rewrite that section and the tech line.
