# ✈️ TripMate AI

**A multi-agent AI travel planner built with LangGraph, LangChain and the Model Context Protocol (MCP).**

Describe a trip in plain English, for example *"Plan a 7 day Japan trip from India including flights, hotels and sightseeing under 2 lakhs"*. TripMate fetches live flight data, hotel results and weather, then turns them into a complete day-by-day itinerary with a budget estimate.

![Python](https://img.shields.io/badge/Python-3.11-blue)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-green)
![MCP](https://img.shields.io/badge/MCP-stdio%20%7C%20streamable%20HTTP-purple)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Features

- **Multi-agent workflow** with separate agents for flights, hotels, weather, itinerary and the final response
- **Three MCP integration styles in one project:** a custom MCP server, a remote streamable HTTP server, and a stdio server
- **Live data:** flights (AviationStack), hotels (Tavily), weather and forecast (OpenWeather)
- **Persistent conversation state** using a PostgreSQL checkpointer, so each chat thread is saved and resumable by `thread_id`
- **Graceful degradation:** if a live tool fails, the agent falls back to clearly labelled general advice instead of crashing
- **Simple web UI** served by FastAPI, plus a REST API
- **Docker support** for easy deployment

---

## Architecture

```mermaid
flowchart LR
    U[User / Web UI] -->|POST /api/travel| API[FastAPI]
    API --> G

    subgraph G[LangGraph workflow]
        direction LR
        F[Flight agent] --> H[Hotel agent] --> W[Weather agent] --> I[Itinerary agent] --> FN[Final agent]
    end

    F -.->|REST tool| AV[(AviationStack API)]
    H -.->|MCP: streamable HTTP| TV[(Tavily MCP server)]
    W -.->|MCP: stdio, custom server| WS[custom_weather_mcp_server.py]
    WS --> OW[(OpenWeather API)]

    I --> LLM[(OpenAI gpt-4.1-mini)]
    FN --> LLM
    G <-->|checkpoints| PG[(PostgreSQL)]
```

The agents run **sequentially** and share one typed state (`TravelState`) containing `messages`, `user_query`, `flight_results`, `hotel_results`, `weather_results`, `itinerary` and `llm_calls`.

| Step | Agent | What it does | Data source |
|---|---|---|---|
| 1 | `flight_agent` | Parses the route from the query, resolves airports to IATA codes, fetches live flights | AviationStack REST API |
| 2 | `hotel_agent` | Searches for hotels for the destination | Tavily MCP (streamable HTTP) |
| 3 | `weather_agent` | Extracts the destination city, gets current weather and a short forecast | Custom Weather MCP (stdio) → OpenWeather |
| 4 | `itinerary_agent` | Combines everything into a practical, budget-aware itinerary | LLM |
| 5 | `final_agent` | Formats the final answer: summary, flights, hotels, weather, day-by-day plan, budget, recommendations | LLM |

---

## Tech stack

| Area | Technology |
|---|---|
| Language | Python 3.11 |
| Agent orchestration | LangGraph (`StateGraph`), LangChain |
| LLMs | OpenAI `gpt-4.1-mini` (planning and writing agents) via `langchain-openai`; Groq `openai/gpt-oss-120b` (destination extraction) via `langchain-groq` |
| MCP | `mcp` (FastMCP) and `langchain-mcp-adapters` (`MultiServerMCPClient`) |
| State persistence | PostgreSQL with `langgraph-checkpoint-postgres` (`PostgresSaver`), `psycopg` |
| Backend | FastAPI, Uvicorn, Pydantic, Jinja2 |
| Frontend | HTML, CSS, vanilla JavaScript (thread ID kept in `localStorage`) |
| Data helpers | `airportsdata`, `pycountry` for resolving cities and countries to IATA codes |
| Deployment | Docker (`python:3.11-slim`) |

---

## MCP integration

TripMate demonstrates all three common ways of connecting tools through MCP. All servers are configured in one `MultiServerMCPClient` in [`mcp_client.py`](mcp_client.py), and each server's tools are loaded individually so one failing server cannot break the others.

| MCP server | Type | Transport | Used for |
|---|---|---|---|
| **Weather** (`custom_weather_mcp_server.py`) | Custom server built with FastMCP | `stdio` (launched as a subprocess) | Current weather and forecast |
| **Tavily** (`https://mcp.tavily.com/mcp/`) | Remote hosted server | `streamable_http` | Web search for hotels |
| **AviationStack** (`aviationstack-mcp`) | Third-party server run with `uvx` | `stdio` | Airports and airlines lookup (configured in the client; see the note below) |

---

## Tools and APIs

| Tool / function | Where | What it does | External API |
|---|---|---|---|
| `search_flights(query)` | `tools/flight_tool.py` | Parses routes like *"from X to Y"*, resolves cities and countries to IATA codes, returns live flight status, terminals, gates and delays | [AviationStack](https://aviationstack.com/) |
| `tavily_search` | Tavily MCP server | Searches the web for hotels and accommodation | [Tavily](https://tavily.com/) |
| `get_current_weather(city)` | Custom Weather MCP server | Temperature, feels-like, humidity, condition and wind speed (metric) | [OpenWeather](https://openweathermap.org/api) `/weather` |
| `get_forecast(city)` | Custom Weather MCP server | Next five 3-hour forecast entries (temperature and condition) | [OpenWeather](https://openweathermap.org/api) `/forecast` |
| `extract_destination(query)` | `mcp_client.py` | Uses an LLM to pull the destination city or country out of the request | Groq |

### What each API is used for

| API | Purpose |
|---|---|
| **OpenAI** | Writes the itinerary and the final response |
| **Groq** | Fast destination extraction for the weather lookup |
| **AviationStack** | Live flight data: airlines, flight numbers, status, terminals, gates, delays |
| **Tavily** | Hotel and accommodation search |
| **OpenWeather** | Current weather and short-term forecast for the destination |
| **PostgreSQL** | Stores LangGraph checkpoints per conversation thread |

> **Limitation:** AviationStack provides live flight *status* data, not ticket prices. The final answer says so, and fare figures are estimates. A fare API such as Amadeus would be a natural next step.

---

## Project structure

```
TripMate/
├── app.py                        # FastAPI app: routes, request model, static files
├── backend.py                    # LangGraph state, agents, graph, Postgres checkpointer
├── mcp_client.py                 # MultiServerMCPClient config + MCP helper functions
├── custom_weather_mcp_server.py  # Custom FastMCP server (OpenWeather tools)
├── tools/
│   ├── flight_tool.py            # AviationStack flight search + route/IATA parsing
│   └── tavily_tool.py            # Direct Tavily client (alternative to the MCP route)
├── templates/index.html          # Web UI
├── static/                       # style.css, script.js
├── test.py                       # Quick end-to-end run of the agent
├── requirements.txt
├── Dockerfile
└── LICENSE
```

---

## Getting started

### Prerequisites

- Python 3.11
- A PostgreSQL database (a free hosted instance such as Render, Neon or Supabase works)
- API keys for OpenAI, Groq, Tavily, AviationStack and OpenWeather
- [`uv`](https://docs.astral.sh/uv/) (provides `uvx`), only if you enable the AviationStack MCP server

### 1. Clone the `main-mcp` branch

```bash
git clone -b main-mcp https://github.com/tusharbansal200/TripMate.git
cd TripMate
```

### 2. Create a virtual environment and install dependencies

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=your_openai_key
GROQ_API_KEY=your_groq_key
TAVILY_API_KEY=your_tavily_key
AVIATIONSTACK_API_KEY=your_aviationstack_key
OPENWEATHER_API_KEY=your_openweather_key
DATABASE_URL=postgresql://user:password@host:5432/dbname

# Optional: default departure airport when the query names only a destination
DEFAULT_ORIGIN_IATA=DEL
```

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | Yes | Main LLM for planning and writing |
| `GROQ_API_KEY` | Yes | Destination extraction |
| `TAVILY_API_KEY` | Yes | Hotel search through the Tavily MCP server |
| `AVIATIONSTACK_API_KEY` | Yes | Live flight data |
| `OPENWEATHER_API_KEY` | Yes | Weather and forecast |
| `DATABASE_URL` | Yes | PostgreSQL URL; `sslmode=require` is added automatically if missing |
| `DEFAULT_ORIGIN_IATA` | No | Default origin airport (code default is `DAC`) |

### 4. Run the app

```bash
uvicorn app:app --reload
```

Open <http://127.0.0.1:8000>. The LangGraph checkpoint tables are created automatically on first start.

### Run with Docker

```bash
docker build -t tripmate .
docker run -p 8000:8000 --env-file .env tripmate
```

---

## API reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Web UI |
| `POST` | `/api/travel` | Run the multi-agent planner |
| `GET` | `/health` | Health check |

**Request**

```bash
curl -X POST http://127.0.0.1:8000/api/travel \
  -H "Content-Type: application/json" \
  -d '{"message": "Plan a 5 day Dubai trip from Delhi under 1.5 lakhs", "thread_id": null}'
```

`thread_id` is optional. Omit it to start a new conversation, or pass a previous value to continue that thread.

**Response**

```json
{
  "success": true,
  "thread_id": "user_3f9c...",
  "answer": "## Trip Summary ...",
  "flight_results": "Live flights from DEL to DXB ...",
  "hotel_results": "...",
  "itinerary": "Day 1 ...",
  "llm_calls": 4
}
```

---

## How it works

1. The UI sends the request to `POST /api/travel` with an optional `thread_id`.
2. `run_travel_agent()` invokes the compiled LangGraph graph with that thread's checkpoint config.
3. Each agent updates the shared `TravelState`; MCP tools are loaded on demand, one server at a time.
4. If a live tool fails, the agent returns a clearly labelled fallback so the rest of the plan still completes.
5. The final agent writes a formatted answer, and the API returns it together with the raw flight, hotel and itinerary sections.

---

## Roadmap

- [ ] Real fare data through a flight pricing API (e.g. Amadeus)
- [ ] Run flight, hotel and weather agents in parallel
- [ ] Let an LLM agent choose MCP tools itself (ReAct-style) instead of fixed calls
- [ ] Add automated tests and a `.env.example`
- [ ] Stream results to the UI as each agent finishes

---

## License

Released under the [MIT License](LICENSE).
