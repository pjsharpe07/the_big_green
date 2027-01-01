# the_big_green

NWSL data from [American Soccer Analysis](https://www.americansocceranalysis.com/)
in DuckDB, modelled with dbt, with a chatbot to ask questions about it.

| Folder | What it does |
|---|---|
| `ingestion/` | Downloads the raw data into `data/soccer_data.db` |
| `nwsl/` | dbt project that turns raw data into documented marts |
| `chatbot/` | Chat app that answers questions from the marts |
| `scripts/` | Checks used in CI |
| `tests/` | Python tests |

## Set up

Needs [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run python ingestion/ingest_all.py
cd nwsl
uv run dbt deps
uv run dbt build
```

## Run the chatbot

From the repo root:

```
uv run streamlit run chatbot/app.py
```

The app and data stay on your computer. Pick the model in the sidebar:

| Provider | What you need | Where questions and query results go |
|---|---|---|
| Claude | A Claude Code login, or `ANTHROPIC_API_KEY` | Anthropic |
| OpenAI | `OPENAI_API_KEY` | OpenAI |
| Grok | `XAI_API_KEY` | xAI |
| Ollama | Ollama running, with a model that supports tools | Nowhere; it runs locally |

OpenAI and Grok need an API key, which is separate from a ChatGPT or Grok
subscription. The Claude login is for your own use: anyone else running the app
needs their own login or key.

Ask for a chart in plain words ("plot goals against xG for every team in 2025").
It can draw bar, line, scatter and box and whisker charts, histograms and heatmaps. The SQL and data
behind each answer and chart are under "How I got this".

Chats are saved in `chats.db` in the repo root, on your computer only, and listed in
the sidebar. Git ignores the file. Delete it to clear all chats.

The chatbot learns the tables from the descriptions in
`nwsl/models/marts/_marts.yaml`, through the dbt manifest. After changing them,
run `uv run dbt build` from `nwsl/`.

## Test

```
uv run pytest tests
```
