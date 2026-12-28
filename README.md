# hevy-mcp

An MCP server that exposes the [Hevy](https://hevy.com) workout tracking API to Claude. Built with [FastMCP](https://github.com/jlowin/fastmcp).

Requires a [Hevy Pro](https://hevy.com/settings?developer) account to get an API key.

## Setup

```bash
uv sync
cp .env.example .env
# edit .env and add your HEVY_API_KEY
```

## Usage

```bash
uv run hevy-mcp
```

## Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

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

## Tools

26 tools covering the Hevy API. Two endpoints are deliberately omitted — image uploads are not exposed:

- `POST /v1/workouts/{workoutId}/images` (workout image upload)
- `PUT /v1/body_measurements/{date}/image` (progress picture upload)

| Resource | Tools |
| --- | --- |
| Workouts | list, count, get, events, create, update |
| Routines | list, get, create, update |
| Exercise Templates | list, get, create |
| Routine Folders | list, get, create |
| Exercise History | get |
| Pinned Notes | list, create, update, delete |
| Body Measurements | list, get, create, update |
| Users | get info |

## Development

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

To auto-fix:

```bash
uv run ruff check --fix .
uv run ruff format .
```
