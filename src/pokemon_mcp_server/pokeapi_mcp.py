import logging
import unicodedata
from typing import Annotated, Any, Literal

import httpx
from pydantic import Field

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

BASE_URL = "https://pokeapi.co/api/v2"

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = MCPServer(
    "pokeapi",
    instructions=(
        "Tools for the PokéAPI (Pokémon data). For a Pokémon's types, stats, abilities and "
        "description use get_pokemon; for how it evolves use get_evolution_chain. For anything "
        "else (moves, items, berries, types, abilities, natures, locations, contests, games, ...) "
        "use get_resource, and list_resources to discover valid names or ids."
    ),
)


Resource = Literal[
    # Berries
    "berry", "berry-firmness", "berry-flavor",
    # Contests
    "contest-type", "contest-effect", "super-contest-effect",
    # Currencies
    "currency",
    # Encounters
    "encounter-method", "encounter-condition", "encounter-condition-value",
    # Evolution
    "evolution-chain", "evolution-trigger", "evolution-variable",
    # Games
    "generation", "pokedex", "version", "version-group",
    # Items ("item-price" is in the docs but the live API returns 400 Invalid endpoint)
    "item", "item-attribute", "item-category", "item-fling-effect", "item-pocket",
    # Locations
    "location", "location-area", "pal-park-area", "region",
    # Machines
    "machine",
    # Moves
    "move", "move-ailment", "move-battle-style", "move-category",
    "move-damage-class", "move-learn-method", "move-target",
    # Pokémon
    "ability", "characteristic", "egg-group", "gender", "growth-rate", "nature",
    "pokeathlon-stat", "pokemon", "pokemon-color", "pokemon-form", "pokemon-habitat",
    "pokemon-shape", "pokemon-species", "stat", "type",
    # Utility
    "language",
]

# These endpoints accept a numeric id only, never a name.
ID_ONLY = {"contest-effect", "super-contest-effect", "evolution-chain", "machine", "characteristic"}

IdOrName = Annotated[
    str,
    Field(min_length=1, description="Numeric id (e.g. '25') or name (e.g. 'pikachu', 'Mr. Mime', 'master-ball')."),
]


_cache: dict[str, Any] = {}


class NotFoundError(ToolError):
    """PokéAPI answered 404 for the requested path."""


def _normalize(id_or_name: str) -> str:
    """'Mr. Mime' -> 'mr-mime', "Farfetch'd" -> 'farfetchd', 'Master Ball' -> 'master-ball',
    'Nidoran♀' -> 'nidoran-f', 'Flabébé' -> 'flabebe', '025' -> '25'."""
    value = id_or_name.strip().lower()
    if value.isdigit():
        return str(int(value))  # the API rejects leading zeros
    value = value.replace("♀", "-f").replace("♂", "-m")
    # Strip accents: the API only uses ASCII names.
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    for ch in ".':":
        value = value.replace(ch, "")
    return "-".join(value.split())


async def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    """GET a PokéAPI path (e.g. 'pokemon/pikachu') or full URL, with caching."""
    url = path if path.startswith("http") else f"{BASE_URL}/{path.strip('/')}/"
    cache_key = url + (str(sorted(params.items())) if params else "")
    if cache_key in _cache:
        return _cache[cache_key]

    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        try:
            response = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise ToolError(f"Could not reach PokéAPI: {exc}") from exc

    if response.status_code == 404:
        raise NotFoundError(
            f"Not found: {url}. Check the spelling, or call list_resources to see valid names/ids."
        )
    if response.status_code != 200:
        raise ToolError(f"PokéAPI error {response.status_code}: {response.text[:300]}")

    data = response.json()
    _cache[cache_key] = data
    return data


def _id_from_url(url: str) -> int:
    """'https://pokeapi.co/api/v2/evolution-chain/10/' -> 10"""
    return int(url.rstrip("/").rsplit("/", 1)[-1])


def _english(entries: list[dict[str, Any]], field: str) -> str | None:
    """Pick the English text out of a list of localized entries."""
    for entry in entries:
        if entry.get("language", {}).get("name") == "en":
            return " ".join(entry[field].split())  # collapse \n and \f in flavor text
    return None




@mcp.tool()
async def get_resource(resource: Resource, id_or_name: IdOrName) -> dict[str, Any]:
    """Get any PokéAPI resource by id or name, returned as the raw API response.

    Works for every endpoint, e.g. move/thunderbolt, item/master-ball, berry/cheri,
    type/fire, ability/overgrow, nature/adamant, contest-type/cool, region/kanto.
    contest-effect, super-contest-effect, evolution-chain, machine and characteristic
    accept a numeric id only. For a Pokémon, prefer get_pokemon: the raw 'pokemon'
    response is very large because it lists every move.
    """
    key = _normalize(id_or_name)
    if resource in ID_ONLY and not key.isdigit():
        raise ToolError(f"'{resource}' only accepts a numeric id, not a name.")
    return await _get(f"{resource}/{key}")


@mcp.tool()
async def list_resources(
    resource: Resource,
    limit: Annotated[int, Field(ge=1, le=2000, description="Page size (API default: 20).")] = 20,
    offset: Annotated[int, Field(ge=0, description="Number of entries to skip.")] = 0,
) -> dict[str, Any]:
    """List the available entries of a resource type (paginated).

    Use this to discover valid names or ids before calling get_resource.
    Returns {"count", "next", "previous", "results": [{"id", "name"?, "url"}]}.
    """
    data = await _get(resource, {"limit": limit, "offset": offset})
    # Add the numeric id to every entry: id-only resources have no name.
    results = [{"id": _id_from_url(r["url"]), **r} for r in data["results"]]
    return {**data, "results": results}


@mcp.tool()
async def get_pokemon_encounters(id_or_name: IdOrName) -> list[dict[str, Any]]:
    """Get the location areas where a Pokémon can be encountered in the wild,
    with the game versions, methods, levels and chances."""
    p = await _get_pokemon_record(id_or_name)
    return await _get(f"pokemon/{p['id']}/encounters")


async def _get_pokemon_record(id_or_name: str) -> dict[str, Any]:
    """Fetch /pokemon, falling back to the species' default form.

    Some species have no Pokémon of the same name (e.g. 'giratina' is
    'giratina-altered', 'deoxys' is 'deoxys-normal').
    """
    key = _normalize(id_or_name)
    try:
        return await _get(f"pokemon/{key}")
    except NotFoundError:
        species = await _get(f"pokemon-species/{key}")
        default = next(v for v in species["varieties"] if v["is_default"])
        return await _get(default["pokemon"]["url"])




@mcp.tool()
async def get_pokemon(id_or_name: IdOrName) -> dict[str, Any]:
    """Get a compact summary of a Pokémon: types, base stats, abilities, size,
    description, generation, legendary status and artwork.

    Combines /pokemon and /pokemon-species and drops the huge move list
    (use get_resource('pokemon', ...) if you need the raw data with moves).
    """
    p = await _get_pokemon_record(id_or_name)
    s = await _get(p["species"]["url"])

    return {
        "id": p["id"],
        "name": p["name"],
        "species": s["name"],
        "genus": _english(s["genera"], "genus"),
        "description": _english(s["flavor_text_entries"], "flavor_text"),
        "types": [t["type"]["name"] for t in sorted(p["types"], key=lambda t: t["slot"])],
        "abilities": [
            {"name": a["ability"]["name"], "hidden": a["is_hidden"]} for a in p["abilities"]
        ],
        "base_stats": {st["stat"]["name"]: st["base_stat"] for st in p["stats"]},
        "base_stat_total": sum(st["base_stat"] for st in p["stats"]),
        "height_m": p["height"] / 10,   # API gives decimetres
        "weight_kg": p["weight"] / 10,  # API gives hectograms
        "base_experience": p["base_experience"],
        "generation": s["generation"]["name"],
        "is_legendary": s["is_legendary"],
        "is_mythical": s["is_mythical"],
        "capture_rate": s["capture_rate"],
        "egg_groups": [g["name"] for g in s["egg_groups"]],
        "evolution_chain_id": _id_from_url(s["evolution_chain"]["url"]) if s["evolution_chain"] else None,
        "varieties": [v["pokemon"]["name"] for v in s["varieties"]],
        "move_count": len(p["moves"]),
        "artwork": p["sprites"]["other"]["official-artwork"]["front_default"],
        "sprite": p["sprites"]["front_default"],
    }


def _evolution_conditions(details: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only the conditions that are actually set (most fields are null/false)."""
    out = []
    for d in details:
        cond: dict[str, Any] = {}
        for k, v in d.items():
            # Not `v in (None, False, ...)`: 0 == False in Python, which would drop real
            # zero values such as relative_physical_stats=0 (Tyrogue -> Hitmontop).
            if v is None or v is False or v == "" or v == []:
                continue
            # Nested resources like {"name": "thunder-stone", "url": ...} -> "thunder-stone"
            cond[k] = v["name"] if isinstance(v, dict) and "name" in v else v
        out.append(cond)
    return out


@mcp.tool()
async def get_evolution_chain(pokemon: IdOrName) -> dict[str, Any]:
    """Get the full evolution chain of a Pokémon, looked up by its name or id.

    Returns the base species and every evolution step with its trigger and
    conditions, e.g. {"from": "pikachu", "to": "raichu", "conditions":
    [{"trigger": "use-item", "item": "thunder-stone"}]}.
    """
    try:
        species = await _get(f"pokemon-species/{_normalize(pokemon)}")
    except NotFoundError:
        # A form name such as 'giratina-origin' is a Pokémon, not a species.
        p = await _get(f"pokemon/{_normalize(pokemon)}")
        species = await _get(p["species"]["url"])
    if not species.get("evolution_chain"):
        raise ToolError(f"{species['name']} has no evolution chain.")
    chain = await _get(species["evolution_chain"]["url"])

    steps: list[dict[str, Any]] = []

    def walk(node: dict[str, Any]) -> None:
        for child in node["evolves_to"]:
            steps.append({
                "from": node["species"]["name"],
                "to": child["species"]["name"],
                "conditions": _evolution_conditions(child["evolution_details"]),
            })
            walk(child)

    walk(chain["chain"])
    return {
        "chain_id": chain["id"],
        "base": chain["chain"]["species"]["name"],
        "steps": steps,
    }


if __name__ == "__main__":
    mcp.run("streamable-http", host="localhost", port=10000)
