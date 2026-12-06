#!/usr/bin/env python3
"""cn-ecommerce-extractor: MCP server that extracts structured product data
from Chinese e-commerce product page HTML. Standard library only, no deps.

Tools:
  extract_product(html, url="")  -> title/price/images/description JSON
  extract_jsonld(html)           -> parsed JSON-LD blocks (Product/Offer etc.)

Protocol: MCP stdio (newline-delimited JSON-RPC 2.0), protocol 2024-11-05.
Run: python server.py  (connect via any MCP client's stdio transport)
"""
import json
import re
import sys
from html.parser import HTMLParser

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "cn-ecommerce-extractor", "version": "1.0.0"}

PRICE_RE = re.compile(r"[¥￥]\s*(\d+(?:\.\d{1,2})?)|(\d+(?:\.\d{1,2})?)\s*元")


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.title_parts = []
        self.h1_parts = []
        self.images = []
        self.text_parts = []
        self.jsonld_blocks = []
        self._in_title = False
        self._in_h1 = False
        self._in_jsonld = False
        self._jsonld_buf = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key and a.get("content"):
                self.meta[key.lower()] = a["content"]
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self._in_h1 = True
        elif tag == "img":
            src = a.get("src") or a.get("data-src")
            if src:
                self.images.append(src)
        elif tag == "script":
            if (a.get("type") or "").lower() == "application/ld+json":
                self._in_jsonld = True
                self._jsonld_buf = []
            self._skip += 1
        elif tag == "style":
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "h1":
            self._in_h1 = False
        elif tag in ("script", "style") and self._skip:
            self._skip -= 1
            if tag == "script" and self._in_jsonld:
                self._in_jsonld = False
                self.jsonld_blocks.append("".join(self._jsonld_buf))

    def handle_data(self, data):
        if self._in_jsonld:
            self._jsonld_buf.append(data)
            return
        if self._skip:
            return
        if self._in_title:
            self.title_parts.append(data)
        if self._in_h1:
            self.h1_parts.append(data)
        self.text_parts.append(data)


def _parse_jsonld(blocks):
    out = []
    for raw in blocks:
        try:
            obj = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, list):
            out.extend(obj)
        else:
            out.append(obj)
    return out


def _price_from_jsonld(items):
    for it in items:
        if not isinstance(it, dict):
            continue
        offers = it.get("offers")
        candidates = offers if isinstance(offers, list) else [offers]
        for off in candidates:
            if isinstance(off, dict) and off.get("price") is not None:
                try:
                    return float(off["price"]), "json-ld"
                except (ValueError, TypeError):
                    pass
    return None, None


def _price_from_text(text):
    m = PRICE_RE.search(text)
    if m:
        val = m.group(1) or m.group(2)
        try:
            return float(val), "page-text"
        except ValueError:
            pass
    return None, None


def extract_product(html, url=""):
    """Extract structured product info from a product page's HTML."""
    if not isinstance(html, str) or not html.strip():
        raise ValueError("html must be a non-empty string")
    p = _PageParser()
    p.feed(html)
    ld = _parse_jsonld(p.jsonld_blocks)
    title = (p.meta.get("og:title") or "".join(p.title_parts).strip()
             or "".join(p.h1_parts).strip() or None)
    price, source = _price_from_jsonld(ld)
    if price is None:
        price, source = _price_from_text(" ".join(p.text_parts))
    images = []
    og_img = p.meta.get("og:image")
    if og_img:
        images.append(og_img)
    for src in p.images:
        if src not in images and not src.startswith("data:"):
            images.append(src)
    description = p.meta.get("og:description") or p.meta.get("description")
    return {
        "url": url or None,
        "title": title,
        "price": price,
        "currency": "CNY" if price is not None else None,
        "price_source": source,
        "images": images[:20],
        "description": description,
        "jsonld_types": [it.get("@type") for it in ld if isinstance(it, dict)],
    }


def extract_jsonld(html):
    """Return all parsed JSON-LD objects found in the page."""
    if not isinstance(html, str) or not html.strip():
        raise ValueError("html must be a non-empty string")
    p = _PageParser()
    p.feed(html)
    return {"blocks": _parse_jsonld(p.jsonld_blocks)}


TOOLS = [
    {
        "name": "extract_product",
        "description": "Extract title, price (CNY), images and description from a Chinese e-commerce product page HTML. Price prefers JSON-LD structured data, falls back to visible ¥/元 text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Full product page HTML"},
                "url": {"type": "string", "description": "Optional source URL for reference"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "extract_jsonld",
        "description": "Parse and return all JSON-LD structured data blocks (Product, Offer, etc.) from a page HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {"html": {"type": "string"}},
            "required": ["html"],
        },
    },
]

_DISPATCH = {"extract_product": extract_product, "extract_jsonld": extract_jsonld}


def handle_message(msg):
    """Pure JSON-RPC handler. Returns response dict, or None for notifications."""
    if not isinstance(msg, dict) or "method" not in msg:
        return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    method = msg["method"]
    has_id = "id" in msg
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION,
                  "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = _DISPATCH.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": msg.get("id"),
                    "error": {"code": -32602, "message": "Unknown tool: %s" % name}}
        try:
            data = fn(**args)
            result = {"content": [{"type": "text",
                                   "text": json.dumps(data, ensure_ascii=False)}]}
        except Exception as exc:  # tool-level error per MCP convention
            result = {"content": [{"type": "text", "text": "Error: %s" % exc}],
                      "isError": True}
    else:
        if not has_id:
            return None
        return {"jsonrpc": "2.0", "id": msg.get("id"),
                "error": {"code": -32601, "message": "Method not found: %s" % method}}
    return {"jsonrpc": "2.0", "id": msg.get("id"), "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            resp = {"jsonrpc": "2.0", "id": None,
                    "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
