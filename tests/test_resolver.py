import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from main import investigate, review
from resolver.agent import Action, Edit, Investigation, patch_for
from resolver.demo import Demo, scripted
from resolver.github import GitHub, allowed, parse_issue
from resolver.ranking import evaluate, examples, rank, tokens


class ResolverTests(unittest.TestCase):
    def test_demo_patch_and_review(self):
        with tempfile.TemporaryDirectory() as directory, patch("builtins.print"):
            root = Path(directory)
            self.assertEqual(investigate(root, Demo(), scripted), 0)
            run, = root.iterdir()
            case = json.loads((run / "case.json").read_text())
            self.assertIn("error", case["trace"][1])
            (root / "shop.py").write_text(Demo.files["shop.py"])
            subprocess.run(["git", "apply", str(run / "fix.patch")], check=True, cwd=root)
            # Execute only the fixed, fully local demo fixture.
            subprocess.run([sys.executable, "-c", "from shop import total; "
                            "assert total([100], .1) == 110 and total([20], 0) == 20"],
                           check=True, cwd=root)
            review(root, run.name, "accept")
            self.assertEqual(len(examples(root, Demo.name, 2)), 1)
            self.assertFalse(examples(root, Demo.name, 1))
            self.assertFalse(examples(root, "other/shop", 2))
            review(root, run.name, "reject")
            self.assertFalse(examples(root, Demo.name, 2))

    def test_feedback_changes_ranking(self):
        paths = ["checkout.md", "shop.py"]
        query = tokens("checkout tax rounds incorrectly")
        sample = {"tokens": list(tokens("checkout tax rounding")), "paths": ["shop.py"]}
        self.assertEqual(rank(paths, query, []), paths)
        self.assertEqual(rank(paths, query, [sample])[0], "shop.py")
        self.assertEqual(rank(paths, tokens("unrelated"), [sample]), paths)

    def test_scope(self):
        self.assertEqual(parse_issue("https://github.com/A/B/issues/12#abc"), ("a/b", 12))
        for url in ["https://evil.com/a/b/issues/1", "https://github.com/a/../issues/1",
                    "https://github.com/a/b/pull/1"]:
            with self.assertRaises(ValueError):
                parse_issue(url)
        for path in [".env", "src/.env.dev", "../x", "key.pem", "a\nb", ".git/config"]:
            self.assertFalse(allowed(path))

    def test_snapshot_reads_pinned_blob(self):
        repo = GitHub("https://github.com/a/b/issues/1", None)
        repo.get = Mock(side_effect=[
            {"title": "bug", "body": None, "comments": 0},
            {"default_branch": "main"}, {"sha": "abc", "commit": {"tree": {"sha": "tree"}}},
            {"tree": [{"mode": "100644", "path": "main.py", "sha": "file"},
                      {"mode": "120000", "path": "link", "sha": "link"}]},
            {"encoding": "base64", "content": "YWJj"},
        ])
        repo.snapshot()
        self.assertEqual(repo.files, {"main.py": "file"})
        self.assertEqual(repo.read("main.py"), "abc")
        repo.get.assert_called_with("/git/blobs/file")

    def test_invalid_or_unseen_edits(self):
        edit = Edit(path="p", before="b", after="c")
        for source in ["a\nb\n", "b\nb\n", "bad\n"]:
            with self.assertRaises(ValueError):
                patch_for([edit], {"p": source}, {"p": {0}})

    def test_line_endings(self):
        edit = Edit(path="p", before="b", after="c")
        for ending in ["\n", "\r\n", ""]:
            diff = patch_for([edit], {"p": "b" + ending}, {"p": {0}})
            self.assertIn("+c" + ending, diff)
            self.assertEqual(diff.count("No newline"), 0 if ending else 2)

    def test_budget_and_cache(self):
        repo = Demo()
        repo.read = Mock(wraps=repo.read)
        agent = Investigation(repo, repo.snapshot(), [])
        read = Action(action="read", path="shop.py").model_dump_json()
        decide = Mock(side_effect=["bad json", read, read])
        result, diff = agent.run(decide, budget=3)
        self.assertEqual(result.action, "abstain")
        self.assertEqual(diff, "")
        repo.read.assert_called_once()
        self.assertEqual(decide.call_count, 3)

    def test_unknown_path_never_fetched(self):
        agent = Investigation(Demo(), Demo().snapshot(), [])
        with self.assertRaises(ValueError):
            agent.observe(Action(action="read", path="../.env"))

    def test_evaluation_uses_recorded_rankings(self):
        with tempfile.TemporaryDirectory() as directory, patch("builtins.print") as output:
            root = Path(directory)
            run = root / "run"
            run.mkdir()
            case = dict(repo="a/b", number=1, review="accept", commit="abcdef",
                        baseline=["a", "b"], personalized=["b", "a"], paths=["b"])
            (run / "case.json").write_text(json.dumps(case))
            evaluate(root)
            output.assert_any_call("baseline Hit@1: 0/1 (0.0%)")
            output.assert_any_call("personalized Hit@1: 1/1 (100.0%)")

    def test_gemini_sdk_round_trip_without_network(self):
        from google.genai.types import HttpResponse
        from resolver.agent import Gemini

        model = Gemini("dummy", "test-model")
        repo = Demo()
        agent = Investigation(repo, repo.snapshot(), [])

        def respond(*args, **kwargs):
            text = scripted(agent.context)
            body = {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]},
                                    "finishReason": "STOP"}]}
            return HttpResponse(headers={}, body=json.dumps(body))

        with patch.object(model.client._api_client, "request", side_effect=respond) as request:
            result, diff = agent.run(model)
            self.assertEqual(request.call_count, 3)
            self.assertEqual(result.action, "finish")
            self.assertIn("+    subtotal", diff)

    def test_interactive_follow_up_and_review(self):
        import main

        def decide(context):
            if "follow_up" not in context:
                return scripted(context)
            self.assertEqual(context["steps"][0]["result"]["source"].splitlines()[0],
                             "def total(prices, tax):")
            if context["follow_up"] == "Why?":
                self.assertEqual(context["conversation"][0]["response"]["action"], "finish")
                return Action(action="answer", diagnosis="Tax only.").model_dump_json()
            self.assertEqual(context["conversation"][-1]["response"]["diagnosis"], "Tax only.")
            return scripted(context).replace("subtotal + subtotal * tax", "subtotal * (1 + tax)")

        messages = ["https://github.com/a/b/issues/1", "Why?", "Another fix",
                    "accept", "reset", "Why?", "exit"]
        with tempfile.TemporaryDirectory() as folder, patch("builtins.print") as output, \
                patch("builtins.input", side_effect=messages), patch.object(sys, "argv", ["main.py"]), \
                patch.object(main, "ROOT", Path(folder)), patch.object(main, "connect", return_value=(Demo(), decide)):
            self.assertEqual(main.main(), 0)
            output.assert_any_call("Tax only.")
            output.assert_any_call("Paste a GitHub issue URL first.")
            files = list(Path(folder).glob("*/case.json"))
            self.assertEqual(len(files), 2)
            accepted, = [f for f in files if json.loads(f.read_text()).get("review") == "accept"]
            self.assertIn("subtotal * (1 + tax)", accepted.with_name("fix.patch").read_text())

    def test_benchmark_scores_before_adding_reference(self):
        from benchmark import score

        memory = []
        row = dict(instance_id="sample", base_commit="abc", problem_statement="checkout tax",
                   patch="--- a/shop.py\n+++ b/shop.py\n")
        files = ["checkout.md", "shop.py"]
        first = score(row, files, memory)
        self.assertEqual((first["baseline"], first["feedback"]), (2, 2))
        second = score(dict(row, instance_id="another"), files, memory)
        self.assertEqual((second["baseline"], second["feedback"]), (2, 1))

    def test_retry_identifies_rejected_block(self):
        agent = Investigation(Demo(), Demo().snapshot(), [])
        agent.run(scripted, budget=2)
        retry = agent.context["steps"][-1]["result"]
        self.assertEqual(retry["rejected_blocks"][0]["before"], "    return subtotal * tax")

    def test_rejects_function_inserted_before_else(self):
        source = "if x:\n    pass\nelif y:\n    pass\nelse:\n    pass\n"
        edit = Edit(path="printer.py", before="elif y:\n    pass",
                    after="elif y:\n    pass\n\ndef printer():\n    pass")
        with self.assertRaisesRegex(ValueError, "Invalid Python"):
            patch_for([edit], {"printer.py": source}, {"printer.py": set(range(6))})
