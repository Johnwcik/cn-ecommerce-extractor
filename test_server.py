# -*- coding: utf-8 -*-
"""Tests for cn-ecommerce-extractor. Run: python -m unittest test_server -v"""
import json
import unittest

import server

FIXTURE = u"""<!DOCTYPE html>
<html><head>
<title>示例商品 - 演示商城</title>
<meta property="og:title" content="示例商品 旗舰版">
<meta property="og:image" content="https://example.com/main.jpg">
<meta property="og:description" content="这是一个虚构的演示商品。">
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Product","name":"示例商品 旗舰版",
 "offers":{"@type":"Offer","price":"199.00","priceCurrency":"CNY"}}
</script>
<style>.x{color:red}</style>
</head><body>
<h1>示例商品 旗舰版</h1>
<div class="price">促销价 ¥189.00</div>
<img src="https://example.com/detail1.jpg">
<img data-src="https://example.com/detail2.jpg">
<img src="data:image/png;base64,AAAA">
</body></html>"""


class TestExtract(unittest.TestCase):
    def test_title_prefers_og(self):
        r = server.extract_product(FIXTURE, url="https://example.com/item/1")
        self.assertEqual(r["title"], u"示例商品 旗舰版")
        self.assertEqual(r["url"], "https://example.com/item/1")

    def test_price_prefers_jsonld(self):
        r = server.extract_product(FIXTURE)
        self.assertEqual(r["price"], 199.0)
        self.assertEqual(r["price_source"], "json-ld")
        self.assertEqual(r["currency"], "CNY")

    def test_price_text_fallback(self):
        html = u"<html><head><title>无结构数据商品</title></head><body>售价 ￥59.9 元</body></html>"
        r = server.extract_product(html)
        self.assertEqual(r["price"], 59.9)
        self.assertEqual(r["price_source"], "page-text")

    def test_images_dedupe_and_filter(self):
        r = server.extract_product(FIXTURE)
        self.assertIn("https://example.com/main.jpg", r["images"])
        self.assertIn("https://example.com/detail2.jpg", r["images"])
        self.assertFalse(any(i.startswith("data:") for i in r["images"]))
        self.assertEqual(len(r["images"]), len(set(r["images"])))

    def test_jsonld_blocks(self):
        r = server.extract_jsonld(FIXTURE)
        self.assertEqual(len(r["blocks"]), 1)
        self.assertEqual(r["blocks"][0]["@type"], "Product")

    def test_empty_html_raises(self):
        with self.assertRaises(ValueError):
            server.extract_product("")


class TestProtocol(unittest.TestCase):
    def test_initialize(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(resp["result"]["protocolVersion"], server.PROTOCOL_VERSION)
        self.assertEqual(resp["id"], 1)

    def test_tools_list(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(names, ["extract_product", "extract_jsonld"])

    def test_tools_call(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                      "params": {"name": "extract_product",
                                                 "arguments": {"html": FIXTURE}}})
        data = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(data["price"], 199.0)

    def test_notification_no_response(self):
        self.assertIsNone(server.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_unknown_method(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 4, "method": "no/such"})
        self.assertEqual(resp["error"]["code"], -32601)

    def test_unknown_tool(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                      "params": {"name": "nope", "arguments": {}}})
        self.assertEqual(resp["error"]["code"], -32602)

    def test_tool_error_is_error_flag(self):
        resp = server.handle_message({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                      "params": {"name": "extract_product",
                                                 "arguments": {"html": ""}}})
        self.assertTrue(resp["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
