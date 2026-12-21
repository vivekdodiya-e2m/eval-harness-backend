# Technical Decisions & Trade-offs

## 1. PostgreSQL + SQLAlchemy 2.0 + Alembic
- **Decision**: Use PostgreSQL (Neon in cloud, `postgres:16-alpine` in Docker Compose) with SQLAlchemy 2.0 and Alembic migrations.
- **Trade-off**: Requires managing migrations (`alembic upgrade head`) instead of `create_all()`, but guarantees reproducible schema evolution across local, CI, and production environments.
- **Neon Pooling**: Runtime queries use `DATABASE_URL` (pooled, `prepare_threshold=None` for PgBouncer transaction mode), while Alembic uses `DATABASE_URL_UNPOOLED` (direct) so DDL never fails over PgBouncer.

## 2. Deterministic Engine First + Optional Live LLM Adapter
- **Decision**: Port the deterministic support bot and evaluation judge into `backend/app/services/bot.py` and `eval_engine.py`, with an optional `LLM_API_KEY` adapter in `llm_client.py`.
- **Trade-off**: Deterministic mode cannot generalize to arbitrary unseen prompts like a live LLM, but it guarantees zero-cost, reproducible CI runs and immediate local demos without API keys.

## 3. Hybrid Evaluation (Exact-Match + Rubric Scoring)
- **Decision**: Combine exact-match checks for factual invariants (plan prices, refund windows, SLA figures) with rubric-based scoring for policy adherence and tone.
- **Trade-off**: Exact-match rules are strict on formatting, so they are reserved for high-stakes factual cases while rubric scoring handles open-ended responses.

## 4. Frontend Hydration + Vite Proxy
- **Decision**: Keep `frontend/src/lib/store.ts` as an in-memory cache hydrated from `/api/v1/*` on startup (`hydrateStore()`), with Vite dev proxy (`/api` -> `127.0.0.1:8000`) locally and `VITE_API_BASE_URL` for Vercel.
- **Trade-off**: Avoids rewriting every page component while persisting all evaluations, prompts, settings, and conversations in PostgreSQL.
