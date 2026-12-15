# Pokémon MCP Server

OAuth-protected MCP server that gives AI assistants access to Pokémon data: stats, evolution chains, moves, items and more.

The server wraps the public [PokéAPI](https://pokeapi.co/) in [Model Context Protocol](https://modelcontextprotocol.io/) tools and serves them over streamable HTTP. Every request needs a valid OAuth access token issued by [Scalekit](https://www.scalekit.com/).

**Live endpoint:** `https://pokemon-mcp-server-0ovv.onrender.com/pokeapi/mcp/` 

## Tools

| Tool | What it returns |
|---|---|
| `get_pokemon` | A compact summary of a Pokémon: types, base stats and total, abilities (including hidden ones), height and weight, description, generation, legendary or mythical status, capture rate, egg groups, varieties and artwork. It combines `/pokemon` and `/pokemon-species` and leaves out the long move list. |
| `get_evolution_chain` | A Pokémon's full evolution chain: the base species and each evolution step with its trigger and conditions, for example `pikachu → raichu` with `use-item: thunder-stone`. |
| `get_pokemon_encounters` | Where a Pokémon can be found in the wild, with game versions, encounter methods, levels and chances. |
| `get_resource` | Any PokéAPI resource by id or name, as the raw API response. It covers moves, items, berries, types, abilities, natures, locations, regions, contests, games, machines and more (50+ resource types). |
| `list_resources` | A paginated list of a resource type's entries, used to look up valid names or ids before calling `get_resource`. |

Name inputs are normalized, so `Mr. Mime`, `Farfetch'd` and `Master Ball` work as well as `mr-mime`, `farfetchd` and `master-ball`. The server caches responses in memory, so repeat lookups don't call PokéAPI again.

## Connecting a client

The server uses OAuth 2.1 discovery as the MCP specification describes. An MCP client that supports OAuth finds the authorization server on its own and opens a browser sign-in the first time it connects.

**Claude Code**

```bash
claude mcp add --transport http pokemon-mcp https://pokemon-mcp-server-0ovv.onrender.com/pokeapi/mcp/
```

Then run `/mcp` in Claude Code, select the server and choose **Authenticate**.

For other clients, such as Claude Desktop, Cursor or VS Code, add the same URL as a remote HTTP MCP server.

> The live endpoint runs on Render's free tier and spins down after 15 minutes without traffic. The first request after that can take about a minute; if the connection times out, retry it.

## How authentication works

1. The client sends a request to `/pokeapi/mcp/` without a token and gets back `401 Unauthorized`. The `WWW-Authenticate` header points to the protected-resource metadata.
2. The client reads `/.well-known/oauth-protected-resource/pokeapi/mcp`, which names the Scalekit authorization server and the `pokeapi:read` scope.
3. The client registers itself with Scalekit, signs the user in through the browser and receives an access token.
4. On every request, `AuthMiddleware` validates the bearer token's issuer and audience with the Scalekit SDK. A `tools/call` request also needs the `pokeapi:read` scope. The middleware then looks up the user's Scalekit profile and caches it for 10 minutes.

## Running locally

**Requirements:**
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- A Scalekit account with an MCP server (resource) set up for this server

**Steps:**

1. Install the dependencies:

   ```bash
   git clone https://github.com/babyshank09/Pokemon_MCP_Server.git
   cd Pokemon_MCP_Server
   uv sync
   ```

2. Copy `.env.example` to `.env` and fill in the values (see [Configuration](#configuration)).

3. Start the server from the project root:

   ```bash
   uv run python -m src.pokemon_mcp_server.pokeapi_mcp_server
   ```

   The server listens on port `10000`, or on `PORT` if you set it. It serves:

   | Path | Purpose |
   |---|---|
   | `/pokeapi/mcp/` | MCP endpoint (requires a token) |
   | `/.well-known/oauth-protected-resource/pokeapi/mcp` | OAuth protected-resource metadata |
   | `/health` | Health check |

4. Point your client at `http://localhost:10000/pokeapi/mcp/`. The Scalekit resource and the metadata variables must use the same URL.

## Configuration

All settings come from environment variables, which are loaded from `.env` when one is present.

| Variable | Description |
|---|---|
| `PORT` | Port to listen on. Default: `10000`. |
| `SCALEKIT_ENVIRONMENT_URL` | Your Scalekit environment URL. |
| `SCALEKIT_CLIENT_ID` | Scalekit API client ID. |
| `SCALEKIT_CLIENT_SECRET` | Scalekit API client secret. |
| `SCALEKIT_POKEAPI_METADATA_JSON_RESPONSE` | The protected-resource metadata JSON on one line, as Scalekit shows it for the MCP server. The server returns it at the `.well-known` path and takes the token issuer from its `authorization_servers` list. |
| `SCALEKIT_POKEAPI_RESOURCE_NAME` | The resource's name in Scalekit. |
| `SCALEKIT_POKEAPI_AUDIENCE_NAME` | Expected token audience. Must match the resource identifier in Scalekit. |
| `SCALEKIT_POKEAPI_RESOURCE_METADATA_URL` | Full URL of the `.well-known/oauth-protected-resource/pokeapi/mcp` endpoint, sent to clients in the `WWW-Authenticate` header. |

An example metadata value:

```json
{"authorization_servers":["https://<your-env>.scalekit.com/resources/<resource-id>"],"bearer_methods_supported":["header"],"resource":"https://<your-host>/pokeapi/mcp/","scopes_supported":["pokeapi:read"]}
```

The `resource` value must match the URL clients connect to, because clients reject tokens issued for a different resource.

## Deploying to Render

1. Create a new **Web Service** from this repository.
2. Set the start command to:

   ```bash
   uv run python -m src.pokemon_mcp_server.pokeapi_mcp_server
   ```

3. Add the environment variables from [Configuration](#configuration), using your Render URL, for example `https://<service>.onrender.com/pokeapi/mcp/`. Update the Scalekit resource to the same URL.
4. Optionally, set the health check path to `/health`.

The MCP SDK rejects requests whose `Host` header isn't `localhost`, as protection against DNS rebinding. The server also allows the hostname that Render provides in `RENDER_EXTERNAL_HOSTNAME`, so no extra setup is needed on Render. On another host, add your domain to `allowed_hosts` in `pokeapi_mcp_server.py`.

## Project structure

```
src/pokemon_mcp_server/
├── pokeapi_mcp.py         # MCP server and the five PokéAPI tools
├── pokeapi_mcp_server.py  # FastAPI app: health check, OAuth metadata, MCP mount, host allowlist
├── auth.py                # Bearer-token validation with Scalekit, scope checks, user profile cache
└── config.py              # Settings loaded from environment variables
```

## License

[MIT](LICENSE)
