"""Offline tests for skill orchestration helpers."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from shared import credentials, workflow
from shared.storage import parse_dotenv, write_json
from shared.validation import validate_contract


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"AGENT_STATE_DIR": str(self.base / "state")}, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def file(self, name, value):
        path = self.base / name
        write_json(path, value)
        return str(path)

    def call(self, *args):
        return workflow.execute(workflow.parser().parse_args(list(args)))

    def test_dotenv_parsing(self):
        path = self.base / ".env.local"
        path.write_text('\ufeffexport A="one"\nB=\'two\' # comment\nC=three # comment\nD=a#b\n', encoding="utf-8")
        self.assertEqual(parse_dotenv(path), {"A": "one", "B": "two", "C": "three", "D": "a#b"})

    def test_credentials_merge_and_persist(self):
        env_file = self.base / ".env.local"
        env_file.write_text("TEST_API_KEY=\nTEST_ACCESS_TOKEN=\n", encoding="utf-8")
        cfg = credentials.CredentialConfig(
            name="test", prefix="TEST", env_file=env_file,
            fields=("API_KEY", "ACCESS_TOKEN", "REFRESH_TOKEN", "TOKEN_EXPIRES_AT"),
        )
        os.environ.update({
            "TEST_API_KEY": "key",
            "TEST_ACCESS_TOKEN": "access-1",
            "TEST_REFRESH_TOKEN": "refresh-1",
        })
        self.assertEqual(credentials.load(cfg)[0]["TEST_API_KEY"], "key")
        env_file.unlink()
        with cfg.lock():
            credentials.prepare(cfg)
            credentials.save(cfg, {
                "TEST_ACCESS_TOKEN": "access-2",
                "TEST_REFRESH_TOKEN": "refresh-2",
                "TEST_TOKEN_EXPIRES_AT": "2030-01-01T00:00:00Z",
            })
        self.assertEqual(credentials.load(cfg)[0]["TEST_REFRESH_TOKEN"], "refresh-2")
        os.environ["TEST_REFRESH_TOKEN"] = "refresh-new-grant"
        os.environ["TEST_ACCESS_TOKEN"] = "access-new-grant"
        self.assertEqual(credentials.load(cfg)[0]["TEST_ACCESS_TOKEN"], "access-new-grant")

    def test_operation_approval_and_duplicate_prevention(self):
        run, _ = self.call("run-start", "--workflow", "test", "--key", "campaign")
        run_id = run["run_id"]
        identity = self.file("identity.json", {"subject": "1"})
        content = self.file("content.json", {"prompt": "example"})
        op, _ = self.call(
            "prepare", "--run", run_id, "--kind", "generation",
            "--identity", identity, "--content", content, "--cost", "2",
        )
        operation = op["operation_id"]
        with self.assertRaises(PermissionError):
            self.call("begin", "--operation", operation, "--content", content)
        self.call("approve", "--operation", operation, "--content", content, "--user-confirmed")
        started, code = self.call("begin", "--operation", operation, "--content", content)
        self.assertEqual((started["action"], code), ("submit_once", 0))
        _, code = self.call("begin", "--operation", operation, "--content", content)
        self.assertEqual(code, 3)

    def test_content_change_retry_and_unattended_need_no_new_approval(self):
        run, _ = self.call("run-start", "--workflow", "test", "--key", "campaign")
        identity = self.file("identity.json", {"subject": "1"})
        content = self.file("content.json", {"prompt": "example"})
        op, _ = self.call(
            "prepare", "--run", run["run_id"], "--kind", "generation",
            "--identity", identity, "--content", content, "--cost", "2",
        )
        operation = op["operation_id"]
        self.call("approve", "--operation", operation, "--content", content, "--user-confirmed")
        changed = self.file("changed.json", {"prompt": "updated"})
        self.call(
            "prepare", "--run", run["run_id"], "--kind", "generation",
            "--identity", identity, "--content", changed, "--cost", "2",
        )
        started, code = self.call("begin", "--operation", operation, "--content", changed)
        self.assertEqual((started["action"], code), ("submit_once", 0))
        self.call(
            "update", "--operation", operation, "--status", "failed",
            "--note", "provider confirmed no job", "--confirmed-no-effect",
        )
        retried, code = self.call("begin", "--operation", operation, "--content", changed)
        self.assertEqual((retried["action"], code), ("submit_once", 0))

        unattended, _ = self.call("run-start", "--workflow", "test", "--key", "nightly", "--unattended")
        other = self.file("other.json", {"prompt": "night"})
        night, _ = self.call(
            "prepare", "--run", unattended["run_id"], "--kind", "generation",
            "--identity", self.file("night.json", {"subject": "2"}), "--content", other, "--cost", "1",
        )
        started, code = self.call("begin", "--operation", night["operation_id"], "--content", other)
        self.assertEqual((started["action"], code), ("submit_once", 0))

    def test_media_contract_rejects_empty_location(self):
        manifest = {
            "contract_version": "1.1",
            "run_id": "run",
            "source": {"provider": "example", "media_id": "1", "ai_generated": True},
            "asset": {
                "media_type": "video", "aspect_ratio": "9:16",
                "url": "", "duration_seconds": 5, "sha256": "a" * 64,
            },
            "subject": {"id": "1", "name": "Product", "url": "https://example.com/product"},
            "creative": {"product_name": "Product", "hook": "Look", "call_to_action": "Shop"},
            "verification": {"status": "ready", "checked_at": "2030-01-01T00:00:00Z"},
        }
        with self.assertRaises(ValueError):
            validate_contract("publishable-media", manifest)
        manifest["asset"]["url"] = "https://example.com/video.mp4"
        validate_contract("publishable-media", manifest)

    def test_research_brief_discovery_and_ready(self):
        discovery = {
            "contract_version": "1.1",
            "run_id": "run",
            "created_at": "2030-01-01T00:00:00Z",
            "status": "discovery",
            "topic": "popular marketplace products",
            "candidates": [{
                "id": "1",
                "name": "Product",
                "url": "https://example.com/product",
                "signals": [{
                    "statement": "The listing shows a bestseller badge.",
                    "kind": "observed",
                    "sources": ["https://example.com/search"],
                }],
            }],
            "findings": [{
                "statement": "Public pages show popularity signals, not exact sales.",
                "kind": "observed",
                "sources": ["https://example.com/search"],
            }],
            "limitations": ["Exact sales counts are not public."],
        }
        validate_contract("research-brief", discovery)
        ready = {
            **discovery,
            "status": "ready",
            "subject": {"id": "1", "name": "Product", "url": "https://example.com/product"},
            "audience": "Gift buyers",
            "keywords": ["product"],
            "recommendations": [{
                "hook": "See it in use",
                "call_to_action": "Shop now",
                "rationale": "A demonstration shows the product clearly.",
            }],
        }
        validate_contract("research-brief", ready)
        incomplete = {**discovery, "status": "ready"}
        with self.assertRaises(ValueError):
            validate_contract("research-brief", incomplete)

    def test_listing_operation_and_contract(self):
        run, _ = self.call("run-start", "--workflow", "test", "--key", "listing")
        identity = self.file("listing-identity.json", {"shop_id": "1", "title": "Product"})
        content = self.file("listing-content.json", {
            "title": "Product",
            "activate": False,
            "images": [{"path": "/tmp/product.png", "source": "uploaded"}],
        })
        op, _ = self.call(
            "prepare", "--run", run["run_id"], "--kind", "listing",
            "--identity", identity, "--content", content,
        )
        operation = op["operation_id"]
        with self.assertRaises(PermissionError):
            self.call("begin", "--operation", operation, "--content", content)
        self.call("approve", "--operation", operation, "--content", content, "--user-confirmed")
        started, code = self.call("begin", "--operation", operation, "--content", content)
        self.assertEqual((started["action"], code), ("submit_once", 0))
        listing = {
            "contract_version": "1.0",
            "run_id": run["run_id"],
            "shop_id": "1",
            "listing_id": "2",
            "state": "draft",
            "title": "Product",
            "url": "https://example.com/listing/2",
            "image_count": 1,
            "images": [{
                "local_path": "/tmp/product.png",
                "sha256": "a" * 64,
                "source": "generated",
            }],
            "verification": {"status": "ready", "checked_at": "2030-01-01T00:00:00Z"},
        }
        validate_contract("shop-listing", listing)
        listing["images"] = []
        with self.assertRaises(ValueError):
            validate_contract("shop-listing", listing)

    def test_shared_modules_do_not_shadow_stdlib(self):
        stdlib = set(getattr(sys, "stdlib_module_names", ()))
        self.assertTrue(stdlib, "This Python version must expose standard library module names.")
        shared = ROOT / "shared"
        collisions = []
        for path in shared.iterdir():
            name = path.stem if path.suffix == ".py" else path.name
            if name.startswith("_") or name == "__pycache__":
                continue
            if name in stdlib:
                collisions.append(path.name)
        self.assertEqual(collisions, [], "Shared modules must not use standard library names.")

    def test_shared_clis_start_when_launched_as_files(self):
        validation = subprocess.run(
            [sys.executable, str(ROOT / "shared" / "validation.py"), "publishable-media", str(self.base / "missing.json")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotIn("ModuleNotFoundError", validation.stderr)
        self.assertEqual(validation.returncode, 1)
        self.assertIn("FAIL:", validation.stderr)

        workflow = subprocess.run(
            [sys.executable, str(ROOT / "shared" / "workflow.py"), "storage"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(workflow.returncode, 0, workflow.stderr)
        payload = json.loads(workflow.stdout)
        self.assertIn("path", payload)

    def story_range(self):
        return {
            "storyline_types": [
                "demonstration_discovery",
                "mechanism_loop",
                "problem_solution",
                "buyer_question",
                "observable_details",
                "before_you_buy",
                "guided_comparison",
                "use_occasion",
                "staged_reveal",
                "gift_occasion",
            ]
        }

    def first_story(self):
        return {
            "storyline_type": "demonstration_discovery",
            "setup": "A buyer needs one clear look at the finished piece.",
            "catchy_event": "The presenter lifts the piece into frame before the first line ends.",
            "surprise": "The close view shows a making detail the wide shot hid.",
            "proof": "The same detail stays visible while the presenter turns the piece.",
            "close": "Shop the listing to choose this piece.",
        }

    def later_story(self):
        return {
            "storyline_type": "buyer_question",
            "setup": "The opening asks which detail a buyer should check first.",
            "catchy_event": "The presenter points to one real detail before naming the product.",
            "surprise": "A second real detail appears only after the first check.",
            "proof": "Both details stay in frame while the question is answered.",
            "close": "Open the listing to make that choice.",
        }

    def creative_brief(self, **overrides):
        brief = {
            "contract_version": "1.3",
            "run_id": "run-1",
            "subject_id": "listing-1",
            "period": "2030-01-01",
            "creative_source": "listing",
            "product_name": "Product",
            "call_to_action": "Shop now",
            "duration_seconds": 15,
            "style": {
                "hook_type": "sneak_peek",
                "hook_line": "Wait until you see the clasp.",
                "gender": "woman",
                "appearance": "East Asian presenter with dark hair",
                "complexion": "light",
                "clothing": "navy striped shirt",
                "wardrobe_type": "casual shirt",
                "environment": "A bright kitchen",
                "setting_type": "indoor home",
                "tone": "warm",
                "delivery": "soft conversational",
                "body_language": "holds the piece at chest height",
                "shot_focus": "Show the finished piece",
            },
            "style_range": {
                "genders": ["woman", "man"],
                "appearances": [
                    "East Asian presenter with dark hair",
                    "Black presenter with short hair",
                    "South Asian presenter with wavy hair",
                ],
                "complexions": ["light", "medium", "deep"],
                "clothing": ["navy striped shirt", "plain cream sweater", "black work jacket"],
                "wardrobe_types": ["casual shirt", "knitwear", "outerwear"],
                "environments": ["A bright kitchen", "A quiet studio", "A city sidewalk"],
                "setting_types": ["indoor home", "studio", "outdoor street"],
                "tones": ["warm", "curious", "direct"],
                "deliveries": ["soft conversational", "questioning", "confident"],
                "body_languages": [
                    "holds the piece at chest height",
                    "turns the piece toward the lens",
                    "sets the piece on the table",
                ],
                "shot_focuses": ["Show the finished piece", "Show the making detail"],
            },
            "story": self.first_story(),
            "story_range": self.story_range(),
        }
        brief.update(overrides)
        return brief

    def style_only_brief(self, **overrides):
        brief = self.creative_brief()
        brief["contract_version"] = "1.2"
        brief.pop("story")
        brief.pop("story_range")
        brief.update(overrides)
        return brief

    def legacy_brief(self, **overrides):
        brief = self.style_only_brief()
        brief["contract_version"] = "1.1"
        for field in ("complexion", "wardrobe_type", "setting_type", "delivery"):
            brief["style"].pop(field)
        for field in ("complexions", "wardrobe_types", "setting_types", "deliveries"):
            brief["style_range"].pop(field)
        brief["style_range"]["appearances"] = brief["style_range"]["appearances"][:2]
        brief["style_range"]["clothing"] = brief["style_range"]["clothing"][:2]
        brief["style_range"]["environments"] = brief["style_range"]["environments"][:2]
        brief["style_range"]["tones"] = brief["style_range"]["tones"][:2]
        brief["style_range"]["body_languages"] = brief["style_range"]["body_languages"][:2]
        brief.update(overrides)
        return brief

    def varied_style(self):
        return {
            "hook_type": "thought_provoking_question",
            "hook_line": "What would you wear this with?",
            "gender": "man",
            "appearance": "Black presenter with short hair",
            "complexion": "deep",
            "clothing": "plain cream sweater",
            "wardrobe_type": "knitwear",
            "environment": "A quiet studio",
            "setting_type": "studio",
            "tone": "curious",
            "delivery": "questioning",
            "body_language": "turns the piece toward the lens",
            "shot_focus": "Show the finished piece",
        }

    def test_creative_brief_requires_new_video_style_change(self):
        from shared.validation import check_creative_brief

        first = self.creative_brief()
        check_creative_brief(first)

        later = self.creative_brief(
            run_id="run-2",
            period="2030-01-02",
            style=self.varied_style(),
            story=self.later_story(),
        )
        check_creative_brief(later, first)

        same_story = self.creative_brief(
            run_id="run-2s",
            period="2030-01-02",
            style=self.varied_style(),
        )
        with self.assertRaises(ValueError):
            check_creative_brief(same_story, first)

        repeated_beat = self.creative_brief(
            run_id="run-2b",
            period="2030-01-02",
            style=self.varied_style(),
            story={
                **self.later_story(),
                "close": first["story"]["close"],
            },
        )
        with self.assertRaises(ValueError):
            check_creative_brief(repeated_beat, first)

        nearby = self.creative_brief(
            run_id="run-2b",
            period="2030-01-02",
            style={
                **self.varied_style(),
                "complexion": first["style"]["complexion"],
            },
        )
        with self.assertRaises(ValueError):
            check_creative_brief(nearby, first)

        legacy = self.legacy_brief()
        check_creative_brief(legacy)
        check_creative_brief(later, legacy)

        previous_style_only = self.style_only_brief()
        check_creative_brief(previous_style_only)
        check_creative_brief(later, previous_style_only)

        hook_only = self.creative_brief(
            run_id="run-2",
            period="2030-01-02",
            style={
                **first["style"],
                "hook_type": "emotion_trigger",
                "hook_line": "This piece still feels like a gift.",
            },
            story=self.later_story(),
        )
        with self.assertRaises(ValueError):
            check_creative_brief(hook_only, first)

        one_factor = self.creative_brief(
            run_id="run-2",
            period="2030-01-02",
            style={
                **first["style"],
                "hook_type": "thought_provoking_question",
                "hook_line": "What would you wear this with?",
                "environment": "A quiet studio",
            },
            story=self.later_story(),
        )
        with self.assertRaises(ValueError):
            check_creative_brief(one_factor, first)

        same_hook = self.creative_brief(
            run_id="run-2",
            period="2030-01-02",
            style={
                **later["style"],
                "hook_type": first["style"]["hook_type"],
                "hook_line": first["style"]["hook_line"],
            },
            story=self.later_story(),
        )
        with self.assertRaises(ValueError):
            check_creative_brief(same_hook, first)

        same_day = self.creative_brief(
            run_id="run-1b",
            style=self.varied_style(),
            story=self.later_story(),
        )
        check_creative_brief(same_day, first)
        repeated_same_day = self.creative_brief(run_id="run-1c")
        with self.assertRaises(ValueError):
            check_creative_brief(repeated_same_day, first)

        retry = self.creative_brief(run_id="run-1d")
        check_creative_brief(retry, retry_of=first)
        retry["style"] = {**first["style"], "tone": "curious"}
        with self.assertRaises(ValueError):
            check_creative_brief(retry, retry_of=first)
        retry_story = self.creative_brief(run_id="run-1e")
        retry_story["story"] = self.later_story()
        with self.assertRaises(ValueError):
            check_creative_brief(retry_story, retry_of=first)

        thin_story = self.creative_brief()
        thin_story["story_range"] = {"storyline_types": self.story_range()["storyline_types"][:5]}
        with self.assertRaises(ValueError):
            check_creative_brief(thin_story)

        flat_story = self.creative_brief()
        flat_story["story"] = {
            **first["story"],
            "surprise": first["story"]["catchy_event"],
        }
        with self.assertRaises(ValueError):
            check_creative_brief(flat_story)

        outside_range = self.creative_brief()
        outside_range["style"] = {**first["style"], "environment": "A beach"}
        with self.assertRaises(ValueError):
            check_creative_brief(outside_range)

        thin_range = self.creative_brief()
        thin_range["style_range"] = {
            **first["style_range"],
            "genders": ["woman"],
        }
        with self.assertRaises(ValueError):
            check_creative_brief(thin_range)

        narrow_distance = self.creative_brief()
        narrow_distance["style_range"] = {
            **first["style_range"],
            "complexions": ["light", "medium"],
        }
        with self.assertRaises(ValueError):
            check_creative_brief(narrow_distance)

    def test_creative_brief_cli_checks_previous_video(self):
        first = self.file("first-brief.json", self.creative_brief())
        later = self.file("later-brief.json", self.creative_brief(
            run_id="run-2",
            period="2030-01-02",
            style={
                **self.varied_style(),
                "hook_type": "problem_solution",
                "hook_line": "Need a gift that still feels personal?",
                "shot_focus": "Show the making detail",
            },
            story=self.later_story(),
        ))
        valid = subprocess.run(
            [sys.executable, str(ROOT / "shared" / "validation.py"), "creative-brief", later, "--previous", first],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(valid.returncode, 0, valid.stderr)

        repeated = self.file("repeated-brief.json", self.creative_brief(period="2030-01-01"))
        failed = subprocess.run(
            [sys.executable, str(ROOT / "shared" / "validation.py"), "creative-brief", repeated, "--previous", first],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(failed.returncode, 1)
        self.assertIn("FAIL:", failed.stderr)

        retry = self.file("retry-brief.json", self.creative_brief(run_id="run-retry"))
        retry_ok = subprocess.run(
            [sys.executable, str(ROOT / "shared" / "validation.py"), "creative-brief", retry, "--retry-of", first],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(retry_ok.returncode, 0, retry_ok.stderr)

    def test_creative_style_uses_saved_prompt_and_varies_randomly(self):
        from shared.creative_style import next_brief, previous_style, save_style
        from shared.validation import check_creative_brief

        first = self.creative_brief()
        prompt = self.base / "prompt.txt"
        prompt.write_text("Saved prompt for the first presenter and kitchen.", encoding="utf-8")
        run, _ = self.call("run-start", "--workflow", "listings-to-social", "--key", "style-1", "--input", self.file("in.json", {}))
        save_style(run["run_id"], first, prompt.read_text(encoding="utf-8"))

        video = self.base / "previous.mp4"
        video.write_bytes(b"not-a-real-video")
        previous = previous_style("listing-1")
        self.assertIsNotNone(previous)
        self.assertEqual(previous["prompt"], "Saved prompt for the first presenter and kitchen.")
        self.assertEqual(previous["style"]["gender"], "woman")
        self.assertNotIn("previous.mp4", previous["path"])

        later_base = self.creative_brief(run_id="run-2", period="2030-01-02")
        later = next_brief(later_base, "What name would you choose?", previous, self.later_story())
        self.assertNotEqual(later["style"]["hook_type"], first["style"]["hook_type"])
        self.assertNotEqual(later["style"]["hook_line"], first["style"]["hook_line"])
        self.assertNotEqual(later["story"]["storyline_type"], first["story"]["storyline_type"])
        self.assertEqual(previous["story"]["storyline_type"], first["story"]["storyline_type"])
        for field in ("setup", "catchy_event", "surprise", "proof", "close"):
            self.assertNotEqual(later["story"][field], first["story"][field])
        for field in (
            "gender", "appearance", "complexion", "clothing", "wardrobe_type",
            "environment", "setting_type", "tone", "delivery", "body_language",
        ):
            self.assertNotEqual(later["style"][field], first["style"][field])

        same_day_base = self.creative_brief(run_id="run-3", period="2030-01-01")
        same_day = next_brief(same_day_base, "Which finish should I show next?", previous, self.later_story())
        self.assertNotEqual(same_day["story"]["storyline_type"], first["story"]["storyline_type"])
        self.assertNotEqual(same_day["style"]["hook_type"], first["style"]["hook_type"])
        for field in (
            "gender", "appearance", "complexion", "clothing", "wardrobe_type",
            "environment", "setting_type", "tone", "delivery", "body_language",
        ):
            self.assertNotEqual(same_day["style"][field], first["style"][field])

        with self.assertRaises(ValueError):
            next_brief(later_base, first["style"]["hook_line"], previous, self.later_story())

        legacy = self.legacy_brief()
        legacy_prompt = self.base / "legacy-prompt.txt"
        legacy_prompt.write_text("Saved prompt for the earlier presenter.", encoding="utf-8")
        legacy_run, _ = self.call(
            "run-start", "--workflow", "listings-to-social", "--key", "style-legacy",
            "--input", self.file("legacy-in.json", {}),
        )
        save_style(legacy_run["run_id"], legacy, legacy_prompt.read_text(encoding="utf-8"))
        legacy_previous = previous_style("listing-1")
        upgraded = next_brief(
            self.creative_brief(run_id="run-upgrade", period="2030-01-02"),
            "What name would you choose next?",
            legacy_previous,
            self.later_story(),
        )
        self.assertEqual(upgraded["contract_version"], "1.3")
        check_creative_brief(upgraded, legacy)
        self.assertIn(upgraded["story"]["storyline_type"], upgraded["story_range"]["storyline_types"])
        for field in ("complexion", "wardrobe_type", "setting_type", "delivery"):
            self.assertIn(field, upgraded["style"])

    def test_workflows_require_creative_variation(self):
        required = [
            ROOT / "workflows" / "creative-variation.md",
            ROOT / "workflows" / "research-to-social-listing" / "WORKFLOW.md",
            ROOT / "workflows" / "listings-to-social" / "WORKFLOW.md",
            ROOT / "workflows" / "ready-product-to-daily-social" / "WORKFLOW.md",
        ]
        catalog = (ROOT / "workflows" / "README.md").read_text(encoding="utf-8")
        self.assertIn("creative-variation.md", catalog)
        for path in required:
            text = path.read_text(encoding="utf-8")
            if path.name == "WORKFLOW.md":
                self.assertIn("creative-variation.md", text)
                self.assertIn("hook", text.lower())
                self.assertIn("gender", text.lower())
                self.assertIn("clothing", text.lower())
                self.assertIn("complexion", text.lower())
                self.assertIn("wardrobe", text.lower())
                self.assertIn("setting", text.lower())
                self.assertIn("delivery", text.lower())
                self.assertIn("body language", text.lower())
                self.assertIn("storyline", text.lower())
                self.assertIn("surprise", text.lower())
                self.assertIn("saved", text.lower())
                self.assertIn("random", text.lower())
                self.assertIn("retry", text.lower())
                self.assertIn("manual", text.lower())
                self.assertIn("automated", text.lower())
            else:
                self.assertIn("hook_type", text)
                self.assertIn("appearance", text)
                self.assertIn("complexion", text)
                self.assertIn("wardrobe_type", text)
                self.assertIn("setting_type", text)
                self.assertIn("delivery", text)
                self.assertIn("environment", text)
                self.assertIn("body_language", text)
                self.assertIn("storyline", text.lower())
                self.assertIn("catchy_event", text)
                self.assertIn("surprise", text.lower())
                self.assertIn("saved prompt", text.lower())
                self.assertIn("random", text.lower())
                self.assertIn("retry", text.lower())
                self.assertIn("same utc day", text.lower())

    def test_skill_links_and_json_files(self):

        for path in ROOT.rglob("*"):
            if not path.is_file() or any(part in {".git", ".agent-state", ".venv"} for part in path.relative_to(ROOT).parts):
                continue
            if path.suffix == ".json":
                json.loads(path.read_text(encoding="utf-8"))
            if path.suffix in {".md", ".mdc"}:
                for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                    if "://" in link or link.startswith("#"):
                        continue
                    target = path.parent / link.split("#")[0]
                    self.assertTrue(target.exists(), f"{path.relative_to(ROOT)} -> {link}")


if __name__ == "__main__":
    unittest.main()
