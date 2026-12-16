"""Validate the supplied expression with promtool when it is already installed."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("promtool") is None, reason="optional promtool is not installed"),
]
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("errors,requests,expected", [
    (0, 100, 1), (1, 100, .99), (100, 100, 0), (0, 0, None),
])
def test_correctness_sli_in_prometheus_engine(tmp_path, errors, requests, expected):
    body = (ROOT / "agent-definitions/claude/engineering-incident-response-commander.md").read_text()
    correctness = body.split("  correctness:", 1)[1]
    expression = re.search(r"    metric: \|\n(.*?)\n    good_event:", correctness, re.S)[1]
    expression = "\n".join(line.strip() for line in expression.splitlines())
    samples = [] if expected is None else [{"labels": "{}", "value": expected}]
    fixture = {
        "rule_files": [], "evaluation_interval": "1d",
        "tests": [{"interval": "1d", "input_series": [
            {"series": 'business_logic_errors_total{service="checkout-api"}',
             "values": f"0+{errors}x31"},
            {"series": 'requests_total{service="checkout-api"}',
             "values": f"0+{requests}x31"},
        ], "promql_expr_test": [{"expr": expression, "eval_time": "30d", "exp_samples": samples}]}],
    }
    path = tmp_path / "correctness.yml"
    path.write_text(yaml.safe_dump(fixture))
    subprocess.run(["promtool", "test", "rules", str(path)], check=True,
                   capture_output=True, text=True, timeout=30)
