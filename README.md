# cn-ecommerce-extractor

MCP server (stdio, zero dependencies, Python 3.8+) that extracts structured product data from **Chinese e-commerce product page HTML**.

## Tools

| Tool | Input | Output |
|---|---|---|
| `extract_product` | `html` (required), `url` (optional) | title, price (CNY), price_source, images, description, jsonld_types |
| `extract_jsonld` | `html` | all parsed JSON-LD blocks (Product / Offer / etc.) |

Price extraction prefers JSON-LD structured data and falls back to visible `¥` / `元` text. Works offline on saved HTML — no network calls, no API keys, no data leaves your machine.

## Install (any MCP client, stdio transport)

```json
{
  "mcpServers": {
    "cn-ecommerce-extractor": {
      "command": "python",
      "args": ["/absolute/path/to/server.py"]
    }
  }
}
```

Protocol version: `2024-11-05`. Standard library only.

## Test

```bash
python -m unittest test_server -v
```

## Honest boundaries

- Parses HTML you provide; does **not** fetch pages or bypass anti-bot protections.
- Price regex covers `¥199`, `￥199.00`, `199元` patterns; unusual formats may be missed (JSON-LD path is preferred).
- Not affiliated with any e-commerce platform.

## License

MIT

## Glama MCP Server Listing

[![cn-ecommerce-extractor MCP server](https://glama.ai/mcp/servers/Johnwcik/cn-ecommerce-extractor/badges/score.svg)](https://glama.ai/mcp/servers/Johnwcik/cn-ecommerce-extractor)

Browse tools, check the quality score, and test this server online with [MCP Inspector](https://glama.ai/mcp/inspector) before installing.
