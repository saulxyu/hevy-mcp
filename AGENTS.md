# AGENTS.md

This file provides guidance to AI coding agents when working with code in this repository.

## What this is

A Python MCP server that wraps the [Hevy workout tracking API](https://api.hevyapp.com/docs/) using the [FastMCP](https://github.com/jlowin/fastmcp) framework. It runs over stdio for use with MCP clients such as Claude Desktop.

## Setup

```bash
uv sync
cp .env.example .env   # add your HEVY_API_KEY
```

Get an API key from <https://hevy.com/settings?developer> (requires Hevy Pro).

## Running

```bash
# Run directly
uv run python server.py

# Or via the installed script
uv run hevy-mcp
```

## MCP client config

Add to your MCP client's configuration. For Claude Desktop on macOS, the file is `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "hevy": {
      "command": "uv",
      "args": ["run", "--project", "/absolute/path/to/hevy-mcp", "hevy-mcp"],
      "env": {
        "HEVY_API_KEY": "your-api-key-here"
      }
    }
  }
}
```

## Architecture

```text
server.py    — FastMCP app; all 26 tool definitions (one per API endpoint)
client.py    — Thin httpx wrapper; shared Client singleton, API key read on first use
models.py    — Pydantic models for nested request bodies (sets/exercises/pinned notes)
```

**`client.py`** exposes four functions (`get`, `post`, `put`, `delete`) that share a lazily created `httpx.Client` singleton. The `api-key` header is injected from `HEVY_API_KEY` on first use (later env changes require a restart). Non-2xx responses raise `RuntimeError` with status, method, path, and response body via `_raise_for_status`.

**`models.py`** defines `WorkoutSet`, `WorkoutExercise`, `RoutineSet`, `RoutineExercise`, `RepRange`, and `ExerciseNoteInput` (pinned notes). FastMCP uses these Pydantic models to generate proper JSON schemas for tools that accept nested exercise/set arrays.

**`server.py`** registers tools grouped by resource:

- **Workouts** (6): list, count, get, events, create, update
- **Routines** (4): list, get, create, update
- **Exercise Templates** (3): list, get, create
- **Routine Folders** (3): list, get, create
- **Exercise History** (1): get
- **Pinned Notes** (4): list, create, update, delete
- **Body Measurements** (4): list, get, create, update
- **Users** (1): get info

## Key API details

- Authentication: `api-key` request header (UUID)
- Base URL: `https://api.hevyapp.com`
- All paginated endpoints use `page` (1-based) and `pageSize` query params
- Workout/routine bodies wrap their payload under a `"workout"` / `"routine"` key; body measurements POST/PUT directly without a wrapper key
- `PUT /v1/body_measurements/{date}` overwrites all fields — omitted fields become null
- `PUT /v1/workouts/{id}` and `PUT /v1/routines/{id}` are full-overwrite too: omitted or null fields are cleared, including nested exercise/set fields (verified for workouts). To preserve a field on update, read it first (e.g. `get_workout`) and pass it back
- Routine-level `notes` are write-only: accepted on routine POST/PUT but never returned by any GET endpoint
- Workout POST/PUT responses wrap the workout in a list (`"workout": [...]`); GET returns a single object
- `POST /v1/body_measurements` returns 409 if an entry already exists for that date
- Set `rpe` values are constrained to: 6, 7, 7.5, 8, 8.5, 9, 9.5, 10

## Commit messages

Write commit messages as a single one-sentence summary of the change.
