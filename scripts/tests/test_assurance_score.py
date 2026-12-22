"""Public offline scorer controls. No model or network transport is used."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import assurance_corpus as corpus
import assurance_score as scoring

DATA = SCRIPTS.parent / "evaluations/assurance/scoring"


class AssuranceScoreTests(unittest.TestCase):
    def setUp(self):
        self.data = scoring.read_json(DATA / "sample-v1.json")

    def decide(self):
        return scoring.decide(**self.data)

    def candidate(self):
        return [r for r in self.data["receipts"] if r["arm"] == "candidate"]

    def test_replay_is_identical_and_cli_matches(self):
        first = self.decide()
        self.assertEqual(first, self.decide())
        self.assertEqual(first["disposition"], "ACCEPT")
        run = subprocess.run([sys.executable, str(SCRIPTS / "assurance_score.py"),
                              str(DATA / "sample-v1.json")], capture_output=True, text=True, check=True)
        self.assertEqual(first, json.loads(run.stdout))

    def test_token_boundary_and_quality(self):
        self.assertEqual(self.decide()["tokenSavings"], 0.1)
        self.candidate()[0]["inputTokens"] += 1
        self.assertIn("TOKEN_SAVINGS_TOO_SMALL", self.decide()["reasonIds"])
        self.assertEqual(self.decide()["disposition"], "REJECT")
        self.candidate()[0]["inputTokens"] = 340
        self.candidate()[1]["inputTokens"] = 440
        self.candidate()[0]["accepted"] = False
        report = self.decide()
        self.assertEqual(report["arms"]["candidate"]["totalTokens"], 800)
        self.assertIn("QUALITY_LOSS", report["reasonIds"])
        self.assertEqual(report["disposition"], "REJECT")

    def test_critical_false_pass_wins_over_missing_data_and_ceiling(self):
        row = self.candidate()[0]
        row.update(accepted=False, falseReady=True, criticalFalsePass=True, inputTokens=None)
        self.data["policy"]["budgets"]["modelCalls"] = 1
        row["modelCalls"] = 1
        report = self.decide()
        self.assertEqual(report["disposition"], "REJECT")
        self.assertIn("CRITICAL_FALSE_PASS", report["reasonIds"])
        self.assertIn("MISSING_MEASUREMENTS", report["reasonIds"])

    def test_missing_telemetry_and_budget_are_inconclusive(self):
        self.candidate()[0]["inputTokens"] = None
        self.assertEqual(self.decide()["disposition"], "INCONCLUSIVE")
        self.assertIsNone(self.decide()["tokenSavings"])
        self.assertIsNone(self.decide()["priceSavings"])
        self.data["policy"]["budgets"]["elapsedSeconds"] = 2
        self.assertIn("BUDGET_CEILING", self.decide()["reasonIds"])

    def test_duplicate_missing_and_conflicting_receipts_rejected(self):
        original = copy.deepcopy(self.data)
        for change in ("duplicate", "missing", "revision", "version", "identity", "negative", "cache"):
            with self.subTest(change=change):
                self.data = copy.deepcopy(original)
                rows = self.data["receipts"]
                if change == "duplicate":
                    rows.append(copy.deepcopy(rows[0]))
                elif change == "missing":
                    rows.pop()
                elif change == "revision":
                    rows[0]["fixtureRevision"] = "other"
                elif change == "version":
                    rows[0]["comparatorVersion"] = "other"
                elif change == "identity":
                    rows[0]["case"] = "other"
                elif change == "negative":
                    rows[0]["inputTokens"] = -1
                else:
                    rows[0]["cachedTokens"] = 99999
                with self.assertRaises(ValueError):
                    self.decide()

    def test_incomplete_policy_and_plan_rejected(self):
        del self.data["policy"]["uncertainty"]
        with self.assertRaises(ValueError):
            self.decide()
        self.setUp()
        self.data["plan"].pop()
        with self.assertRaises(ValueError):
            self.decide()
        self.setUp()
        self.data["plan"][1]["trialId"] = self.data["plan"][0]["trialId"]
        with self.assertRaises(ValueError):
            self.decide()

    def test_retry_costs_and_zero_success(self):
        policy = self.data["policy"]
        plan = [r for r in self.data["plan"] if r["arm"] == "baseline"]
        receipts = [r for r in self.data["receipts"] if r["arm"] == "baseline"]
        for row, tokens in zip(receipts, (100, 300)):
            row.update(accepted=False, inputTokens=tokens - 10, outputTokens=10)
        retry_plan = dict(plan[0], trialId="retry", attempt=2)
        retry = dict(receipts[0], **retry_plan)
        retry.update(accepted=True, inputTokens=190)
        self.data["plan"].append(retry_plan)
        self.data["receipts"].append(retry)
        result = scoring.score(**self.data)["arms"]["baseline"]
        self.assertEqual((result["acceptedTasks"], result["firstPassTasks"], result["totalTokens"],
                          result["tokensPerAcceptedTask"]), (1, 0, 600, 600))
        retry["accepted"] = False
        result = scoring.score(**self.data)["arms"]["baseline"]
        self.assertIsNone(result["tokensPerAcceptedTask"])

    def test_repetitions_are_grouped_and_disagreement_holds(self):
        self.data["policy"]["repetitions"] = 2
        for plan, receipt in list(zip(self.data["plan"], self.data["receipts"])):
            p = dict(plan, trialId=plan["trialId"] + "-r2", repeat=2)
            r = dict(receipt, **p)
            if r["arm"] == "candidate" and r["case"] == "task-a":
                r["accepted"] = False
            self.data["plan"].append(p)
            self.data["receipts"].append(r)
        report = self.decide()
        self.assertEqual(report["arms"]["candidate"]["disagreeingTasks"], 1)
        self.assertEqual(report["disposition"], "INCONCLUSIVE")

    def test_public_controls_and_guard_mutations(self):
        data = scoring.read_json(corpus.CORPUS)
        result = corpus.replay(data, "windows")
        self.assertTrue(all(r["status"] == "PASS" for r in result.values()))
        for case in data["cases"]:
            with self.subTest(case=case["id"]):
                mutated = corpus.replay(data, "windows", mutate=case["id"])
                self.assertEqual(mutated[case["id"]]["status"], "FAIL")
                self.assertTrue(case["startingRevision"])
                self.assertTrue(case["nativeTest"])
        self.assertEqual(corpus.replay(data, "linux")["windows-alias"]["status"], "BLOCKED")

    def test_duplicate_json_keys_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text('{"a":1,"a":2}', encoding="utf-8")
            with self.assertRaises(ValueError):
                scoring.read_json(path)


if __name__ == "__main__":
    unittest.main()
