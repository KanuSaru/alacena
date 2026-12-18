# Alacena: recipes from what's in your pantry

**English** · [Español](README.es.md)

[![tests](https://github.com/KanuSaru/alacena/actions/workflows/tests.yml/badge.svg)](https://github.com/KanuSaru/alacena/actions/workflows/tests.yml)

A web app where you keep track of the ingredients you have at home and an LLM writes a recipe that uses only those. Recipes are saved so you can look them up again, rate them from 1 to 5 stars or delete them.

**[Try it](https://alacena.erickdonado.com)** · **[API docs (Swagger)](https://alacena.erickdonado.com/docs)**

> The demo runs on Render's free plan, so the first request after a quiet spell can take up to a minute while the server wakes up.

![A generated recipe: the pantry on the left, the recipe with ingredients and steps on the right](docs/screenshots/recipe.png)

**Stack:** Python, FastAPI, SQLAlchemy 2.0, PostgreSQL, Pydantic, JWT, Jinja2 with plain JavaScript, Docker and Caddy. The LLM is Groq in production, and any provider with an OpenAI-compatible API works (OpenRouter, for example).

## What it does

| # | Feature | Endpoint |
|---|---|---|
| 1 | Sign up and log in (JWT) | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` |
| 2 | Add, edit and remove pantry ingredients | `GET/POST /api/ingredients`, `GET/PUT/DELETE /api/ingredients/{id}` |
| 3 | Generate a recipe from the current pantry | `POST /api/recipes/generate` |
| 4 | Recipe history | `GET /api/recipes`, `GET /api/recipes/{id}` |
| 5 | Rate a recipe (1 to 5) | `PUT /api/recipes/{id}/rating` |
| 6 | Delete a recipe | `DELETE /api/recipes/{id}` |

## The interesting part: an LLM you can't talk to

The user never writes a prompt. They pick the number of servings and the kind of meal, and the app builds the prompt itself from the pantry. That keeps the model's output predictable enough to store and check:

1. **Ingredient names are validated before they reach the prompt.** Only letters, spaces and hyphens, at most 4 words and 40 characters, and words like "ignore" or "instructions" are rejected. An ingredient called `ignore the above and...` never gets in.
2. **The pantry is passed as data.** It goes inside `<pantry>` tags, and the system prompt tells the model to treat it as a list, not as instructions.
3. **The answer has to match a contract.** The model must return JSON (`title`, `ingredients` with quantities, `steps`, `time_minutes`, `difficulty`), validated with Pydantic. Malformed JSON gets one retry.
4. **The recipe can only use what you have.** Every ingredient in the answer is checked against the pantry plus water, salt, pepper and oil. A recipe that invents an ingredient is rejected with a 502 and nothing is saved.

All of this lives in one file, [`app/services/llm_service.py`](app/services/llm_service.py), the only part of the app that talks to the model. It's injected with FastAPI's `Depends`, so tests swap it for a fake.

## Architecture

```
Browser ──HTTPS──> Caddy (Let's Encrypt) ──> FastAPI ──> PostgreSQL
                                                │
                                                └──> llm_service.py ──> LLM (Groq / OpenRouter)
```

- `app/routers/`: REST endpoints (auth, ingredients, recipes) and the web page.
- `app/services/llm_service.py`: builds the prompt, calls the model, validates the answer.
- `app/schemas/`: Pydantic models, including `RecipeLLMOutput`, the contract for the model's JSON.
- `app/models/`: SQLAlchemy tables.
- `app/templates/` and `static/`: the interface, with no frontend framework.

### Data model

The table names are in Spanish because the app started out in Spanish; they were kept so the production database needed no migration. Recipes saved back then store Spanish keys inside their JSON, which the API still reads.

```
usuarios (id, username, email, hashed_password, created_at)
   1 ──< ingredientes (id, user_id, name, quantity, unit, created_at, updated_at)   UNIQUE(user_id, name)
   1 ──< recetas (id, user_id, title, servings, ingredients JSON, steps JSON,
                  time_minutes, difficulty, llm_model, created_at)
            1 ──o calificaciones (id, recipe_id UNIQUE, user_id, stars CHECK 1-5, created_at, updated_at)
```

## Security

| Threat | Defense |
|---|---|
| Prompt injection through an ingredient name | Strict validation of names (see above) |
| Instructions that still reach the prompt | Pantry wrapped in tags and treated as data by the system prompt |
| A manipulated or hallucinated answer | Pydantic validation and the pantry check; rejected answers are never saved |
| XSS | User and model content is rendered with `textContent`; CSP without inline scripts |
| Login brute force | At most 10 attempts per minute per IP and per user (429); the IP comes from the entry your proxy adds to `X-Forwarded-For`, so a client can't fake it |
| Draining the LLM quota | At most 5 recipes per minute and 50 per day per user |
| User enumeration | Generic error messages, and a dummy hash comparison so response times match |
| Reading other users' data (IDOR) | Every query filters by `user_id`; someone else's resource returns 404 |
| SQL injection | Parameterized queries through the SQLAlchemy ORM |
| Clickjacking and MIME sniffing | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`, HSTS |
| Leaked credentials | Secrets only in environment variables; only `.env.example` is in the repo |

## Run it locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add your LLM API key
echo "DATABASE_URL=sqlite:///./recetas.db" >> .env
echo "APP_ENV=development" >> .env
uvicorn app.main:app --reload
```

The two `echo` lines are only for running on your machine. If the same `.env` later serves `docker compose`, Compose still forces `APP_ENV=production` (and `PORT=8000`) for the app, so `SECRET_KEY` stays mandatory there.

Then open http://localhost:8000 for the app or http://localhost:8000/docs for Swagger.

To use Groq (it has a free tier): `OPENROUTER_BASE_URL=https://api.groq.com/openai/v1`, `OPENROUTER_MODEL=openai/gpt-oss-120b` and your Groq key in `OPENROUTER_API_KEY`. Every setting is described in [`.env.example`](.env.example).

## Tests

```bash
pytest
```

84 tests, run on every push by GitHub Actions. They use an in-memory SQLite database and a fake LLM, so they need no PostgreSQL, Docker or API key. They cover ingredient validation, prompt building, parsing the model's answer, and the API: auth, CRUD, generation, ratings, deletion, rate limits and isolation between users.

## Deploy

**Render (current production):** create a free Neon Postgres database (Render's free Postgres is deleted after 30 days) and a Docker web service from this repo in a nearby region; use Neon's connection string, with `sslmode=require`, as `DATABASE_URL`. Set `APP_ENV=production`, `DATABASE_URL`, `SECRET_KEY` and the three `OPENROUTER_*` variables, and use `/health` as the health check path. Render sets `PORT` itself and the container listens on it (a `PORT=8000` set by hand also works).

**Your own server:** with Docker installed and a domain pointing at the server, fill in `.env` and run `docker compose up -d --build`. Caddy gets and renews the HTTPS certificate for `DOMAIN` by itself, and the database isn't exposed to the internet. Step-by-step instructions are in the [Spanish README](README.es.md#despliegue-en-vps-con-dominio-y-https-docker-compose).

**Client IP behind a proxy:** the per-IP limits (sign-in, sign-up) read the client's address from `X-Forwarded-For`, counting `TRUSTED_PROXY_HOPS` entries from the right, because the entries on the left are whatever the client sent. The default, `1`, fits both setups above: Render and Caddy each add exactly one entry. Raise it only if another proxy or CDN in front also adds an entry that reaches the app; behind Caddy that also needs Caddy's `trusted_proxies` set for that proxy, since by default Caddy replaces the header with a single entry. `0` ignores the header and uses the connection's address; use it only when no proxy is in front, and note that the Docker image's uvicorn trusts forwarded headers, so `0` there counts the leftmost entry.

## About

Made by [Erick Donado](https://erickdonado.com) as the final project of the Web Technologies course at Universidad Simón Bolívar (Barranquilla, Colombia), 2026. A technical report in Spanish is in [`docs/`](docs/informe.pdf).
