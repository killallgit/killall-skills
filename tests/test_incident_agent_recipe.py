"""Offline correctness-SLI formula checks; no Prometheus engine is exercised."""
from pathlib import Path
import re
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1] / "agent-definitions"


def bodies():
    name = "engineering-incident-response-commander"
    return [
        (ROOT / host / f"{name}.md").read_text().split("---", 2)[2].strip()
        for host in ("claude", "pi")
    ] + [tomllib.loads((ROOT / "codex" / f"{name}.toml").read_text())["developer_instructions"].strip()]


def correctness():
    return re.search(r"  correctness:\n(.*?)\nslos:", bodies()[0], re.S)[1]


class IncidentRecipeTests(unittest.TestCase):
    def test_bodies_match(self):
        claude, pi, codex = bodies()
        self.assertEqual(claude, pi)
        self.assertEqual(claude, codex)

    def test_matching_population_window_and_target(self):
        block = correctness()
        rates = re.findall(r'sum\(rate\((\w+)\{service="checkout-api"\}\[(\w+)\]\)\)', block)
        self.assertEqual(rates, [("business_logic_errors_total", "30d"), ("requests_total", "30d")])
        self.assertRegex(bodies()[0], r"- sli: correctness\n    target: 99.99%\n    window: 30d")
        self.assertIn("at most once per request", block)
        self.assertIn("initialized to zero", block)
        self.assertIn("undefined", block)
        self.assertIn("not 100%", block)

    def test_good_event_fraction_and_zero_traffic(self):
        expression = re.search(r"    metric: \|\n(.*?)\n    good_event:", correctness(), re.S)[1]
        # Replace only the recipe's aggregate rates with fixture values. Apply
        # the documented PromQL non-bool comparison as a denominator filter,
        # then evaluate the remaining repo-owned arithmetic, not rate() itself.
        def evaluate(errors, requests):
            values = {"business_logic_errors_total": errors, "requests_total": requests}
            formula = re.sub(
                r'sum\(rate\((\w+)\{service="checkout-api"\}\[30d\]\)\)',
                lambda match: str(values[match[1]]), expression,
            ).strip()
            guard = re.search(r"\(([0-9.]+) > 0\)", formula)
            self.assertIsNotNone(guard, formula)
            if float(guard[1]) == 0:
                return None  # Empty denominator vector, not a perfect score.
            formula = formula.replace(guard[0], guard[1])
            self.assertRegex(formula, r"^[\s0-9.+*/()\-]+$")
            return eval(f"({formula})", {"__builtins__": {}}, {})

        for errors, requests, expected in [(0, 100, 1), (1, 100, .99), (100, 100, 0), (.01, 100, .9999)]:
            with self.subTest(errors=errors, requests=requests):
                self.assertAlmostEqual(evaluate(errors, requests), expected)
        self.assertIsNone(evaluate(0, 0))


if __name__ == "__main__":
    unittest.main()
