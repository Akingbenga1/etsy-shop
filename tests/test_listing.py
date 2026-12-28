"""Offline tests for listing request validation."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "etsy-shop" / "scripts"))

from create_listing import load_request


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_request(self, **overrides):
        image = self.base / "product.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
        payload = {
            "title": "Product",
            "description": "A handmade product.",
            "price": 12.5,
            "quantity": 1,
            "who_made": "i_did",
            "when_made": "made_to_order",
            "taxonomy_id": 123,
            "activate": False,
            "images": [{"path": str(image), "source": "uploaded"}],
        }
        payload.update(overrides)
        path = self.base / "request.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_accepts_uploaded_or_generated_images(self):
        uploaded = load_request(self.write_request())
        self.assertEqual(uploaded["resolved_images"][0]["source"], "uploaded")
        generated = load_request(self.write_request(images=[{
            "path": str(self.base / "product.png"),
            "source": "generated",
        }]))
        self.assertEqual(generated["resolved_images"][0]["source"], "generated")

    def test_rejects_missing_images_and_invalid_source(self):
        with self.assertRaises(ValueError):
            load_request(self.write_request(images=[]))
        with self.assertRaises(ValueError):
            load_request(self.write_request(images=[{
                "path": str(self.base / "product.png"),
                "source": "competitor",
            }]))


if __name__ == "__main__":
    unittest.main()
