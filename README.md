# ✈️ TripMate AI

**A multi-agent AI travel planner built with LangGraph, LangChain and the Model Context Protocol (MCP), with a supervisor, an input guardrail and human-in-the-loop approval.**

Describe a trip in plain English, for example *"Plan a 7 day Japan trip from India including flights, hotels and sightseeing under 2 lakhs"*. TripMate fetches live flight data, hotel results and weather, then drafts a day-by-day itinerary, pauses for your approval or feedback, and produces the final plan with a budget estimate.

![Python](https://img.shields.io/badge/Python-3.11-blue)
![LangGraph](https://img.shields.io/badge/LangGraph-multi--agent-green)
![MCP](https://img.shields.io/badge/MCP-stdio%20%7C%20streamable%20HTTP-purple)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Features

- **Supervisor routing:** runs only the specialist agents a request needs
- **Input guardrail:** an LLM check meant to stop unrelated or harmful requests
- **Human-in-the-loop:** the graph pauses on a draft using LangGraph `interrupt()` and resumes on approval or feedback
- **Specialist agents** for flights, hotels, weather, budget and itinerary
- **Three MCP integration styles in one project:** a custom MCP server, a remote streamable HTTP server, and a stdio server
- **Live data:** flights (AviationStack), hotels (Tavily), weather and forecast (OpenWeather)
- **Persistent conversation state** using a PostgreSQL checkpointer, so each chat thread is saved and resumable by `thread_id`
- **Graceful degradation:** if a live tool fails, the agent falls back to clearly labelled general advice instead of crashing
- **Simple web UI** served by FastAPI, plus a REST API
- **Docker support** for easy deployment

---

## Architecture

```mermaid
flowchart TD
    A([User request]) --> S["Supervisor<br/>guardrail + routing"]
    S -->|blocked| X([Refusal])
    S -->|selected agents only| P["Flight → Hotel → Weather → Budget"]
    P --> I["Itinerary agent<br/>draft"]
    I --> H{"Human approval<br/>interrupt"}
    H -->|approve or feedback| F["Final agent"]
    F --> G([Trip plan])
```

The selected agents run **sequentially** in a fixed order and share one typed state (`TravelState`). The itinerary agent always runs.

| Agent | What it does | Data source |
|---|---|---|
| `supervisor` | Checks the request, extracts trip constraints, picks agents | OpenAI |
| `flight_agent` | Parses the route, resolves IATA codes, fetches live flights | AviationStack REST API |
| `hotel_agent` | Searches for hotels | Tavily MCP |
| `weather_agent` | Current weather and short forecast for the destination | Custom Weather MCP → OpenWeather |
| `budget_agent` | Cost categories, risks, savings and feasibility | OpenAI |
| `itinerary_agent` | Writes the draft itinerary | OpenAI |
| `human_approval` | Pauses the graph for review | You |
| `final_agent` | Writes the final answer, applying any feedback | OpenAI |

---

## Guardrails and human-in-the-loop

**Input guardrail.** The supervisor first asks the LLM whether the request is travel related and safe. Blocked requests are routed to `guardrail_blocked`. If the check itself errors, the request is allowed (fail-open).

**Fallback routing.** If the supervisor's JSON can't be parsed, all specialist agents run.

**Approval flow.**

1. `POST /api/travel` returns the draft with `requires_approval: true`.
2. The paused state is saved in PostgreSQL under the `thread_id`.
3. `POST /api/travel/approve` resumes the graph. Approval polishes the draft; rejection requires feedback, which the final agent applies.

A revised plan is returned directly, without a second approval round.

---

## Tech stack

| Area | Technology |
|---|---|
| Language | Python 3.11 |
| Agent orchestration | LangGraph (`StateGraph`), LangChain |
| LLMs | OpenAI `gpt-4.1-mini` (supervisor, guardrail, budget and writing agents) via `langchain-openai`; Groq `openai/gpt-oss-120b` (destination extraction) via `langchain-groq` |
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

### 1. Clone the `main-mcp-guardrails-HITL` branch

```bash
git clone -b main-mcp-guardrails-HITL https://github.com/tusharbansal200/TripMate.git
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
| `POST` | `/api/travel` | Start a plan; pauses at approval |
| `POST` | `/api/travel/approve` | Approve or revise the draft |
| `GET` | `/health` | Health check |

**Request**

```bash
curl -X POST http://127.0.0.1:8000/api/travel \
  -H "Content-Type: application/json" \
  -d '{"message": "Plan a 5 day Dubai trip from Delhi under 1.5 lakhs", "thread_id": null}'
```

`thread_id` is optional. Omit it to start a new conversation, or pass a previous value to continue that thread.

**Response (paused for review, trimmed)**

```json
{
  "success": true,
  "thread_id": "user_3f9c...",
  "requires_approval": true,
  "approval_request": "Please review the generated draft itinerary...",
  "selected_agents": ["flight_agent", "hotel_agent", "budget_agent", "itinerary_agent"],
  "itinerary": "Day 1 ..."
}
```

**Approve or request changes**

```bash
curl -X POST http://127.0.0.1:8000/api/travel/approve \
  -H "Content-Type: application/json" \
  -d '{"thread_id": "user_3f9c...", "approved": false, "feedback": "Cheaper hotels"}'
```

Set `approved` to `true` to accept the draft. The final plan is returned in `answer`.

---

## How it works

1. The UI sends the request to `POST /api/travel`.
2. The supervisor applies the guardrail and selects agents.
3. Each selected agent updates the shared state. If the hotel or weather tool fails, a labelled fallback is used.
4. The graph pauses at human approval and shows the draft.
5. Your decision resumes the same thread, and the final agent returns the plan.

---

## Roadmap

- [ ] Real fare data through a flight pricing API (e.g. Amadeus)
- [ ] Run flight, hotel and weather agents in parallel
- [ ] Let an LLM agent choose MCP tools itself (ReAct-style) instead of fixed calls
- [ ] Add an output guardrail
- [ ] Loop back to approval after a revision
- [ ] Add automated tests and a `.env.example`
- [ ] Stream results to the UI as each agent finishes

---

## License

Released under the [MIT License](LICENSE).
