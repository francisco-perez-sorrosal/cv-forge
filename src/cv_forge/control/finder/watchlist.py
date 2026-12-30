"""The boards a new control center starts with. The person changes the list.

Companies around San Francisco that build with or for language models and
publish their jobs on a public board.
"""

from __future__ import annotations

from cv_forge.control.finder.sources import Source, Vendor

_BOARDS = {
    Vendor.ASHBY: {
        "openai": "OpenAI",
        "cognition": "Cognition",
        "langchain": "LangChain",
        "harvey": "Harvey",
        "sierra": "Sierra",
        "decagon": "Decagon",
        "modal": "Modal",
        "e2b": "E2B",
        "baseten": "Baseten",
        "perplexity": "Perplexity",
        "replit": "Replit",
        "factory": "Factory",
        "Braintrust": "Braintrust",
        "llamaindex": "LlamaIndex",
        "warp": "Warp",
        "notion": "Notion",
        "reflectionai": "Reflection AI",
        "openrouter": "OpenRouter",
        "physicalintelligence": "Physical Intelligence",
        "crusoe": "Crusoe",
        "lambda": "Lambda",
        "anyscale": "Anyscale",
        "PrimeIntellect": "Prime Intellect",
        "letta": "Letta",
        "writer": "Writer",
        "thinkingmachines": "Thinking Machines",
        "cohere": "Cohere",
        "fireworks": "Fireworks AI",
        "distyl": "Distyl",
        "exa": "Exa",
        "mem0": "Mem0",
        "mercor": "Mercor",
        "pinecone": "Pinecone",
        "temporal": "Temporal",
        "clickhouse": "ClickHouse",
        "livekit": "LiveKit",
        "elevenlabs": "ElevenLabs",
        "cartesia": "Cartesia",
        "deepgram": "Deepgram",
        "vapi": "Vapi",
        "abridge": "Abridge",
        "ambiencehealthcare": "Ambience Healthcare",
    },
    Vendor.GREENHOUSE: {
        "anthropic": "Anthropic",
        "databricks": "Databricks",
        "scaleai": "Scale AI",
        "togetherai": "Together AI",
        "gleanwork": "Glean",
        "snorkelai": "Snorkel AI",
        "vercel": "Vercel",
        "imbue": "Imbue",
        "arizeai": "Arize AI",
        "sambanovasystems": "SambaNova",
        "cresta": "Cresta",
        "labelbox": "Labelbox",
        "assemblyai": "AssemblyAI",
    },
    Vendor.LEVER: {"zoox": "Zoox", "palantir": "Palantir"},
}

WATCHLIST = tuple(
    Source(vendor=vendor, token=token, company=company)
    for vendor, companies in _BOARDS.items()
    for token, company in companies.items()
)
