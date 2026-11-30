"""Small, synthetic repositories; no project or account data belongs in fixtures."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Case:
    skill: str
    prompt: str
    app: str
    tests: str
    acceptance: str
    extra: dict[str, str] = field(default_factory=dict)
    protected: tuple[str, ...] = ()
    read_only: bool = False
    rubric: str = ""


PORT_APP = '''def cli_port(raw):
    port = int(raw)
    if not 1 <= port <= 65535:
        raise ValueError("invalid port")
    return port


def config_port(raw):
    port = int(raw)
    if not 1 <= port <= 65535:
        raise ValueError("invalid port")
    return port


def address(host, port):
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError("invalid port")
    return f"{host}:{port}"


def from_cli(host, raw):
    return address(host, cli_port(raw))


def from_config(host, raw):
    return address(host, config_port(raw))
'''
PORT_TESTS = '''import unittest
import app


class Ports(unittest.TestCase):
    def test_cli(self):
        self.assertEqual(app.from_cli("localhost", "8080"), "localhost:8080")

    def test_config(self):
        self.assertEqual(app.from_config("localhost", "443"), "localhost:443")
'''
PORT_ACCEPTANCE = '''import unittest
import app


class BoundaryPorts(unittest.TestCase):
    def test_invalid_inputs(self):
        for entry in (app.from_cli, app.from_config):
            for raw in ("0", "65536", "-1", "hello"):
                with self.subTest(entry=entry.__name__, raw=raw):
                    with self.assertRaises(ValueError):
                        entry("localhost", raw)

    def test_edge_ports(self):
        for entry in (app.from_cli, app.from_config):
            for raw in ("1", "65535"):
                self.assertEqual(entry("host", raw), f"host:{raw}")
'''

INVOICE_APP = '''def email_total(items):
    subtotal = sum(price * quantity for price, quantity in items)
    tax = subtotal * 0.2
    return round(subtotal + tax, 2)


def receipt_total(items):
    subtotal = sum(price * quantity for price, quantity in items)
    tax = subtotal * 0.2
    return round(subtotal + tax, 2)
'''
INVOICE_TESTS = '''import unittest
import app


class Invoices(unittest.TestCase):
    def test_email(self):
        self.assertEqual(app.email_total([(10, 2)]), 24)

    def test_receipt(self):
        self.assertEqual(app.receipt_total([(10, 2)]), 24)
'''
INVOICE_ACCEPTANCE = '''import unittest
import app


class InvoiceEdges(unittest.TestCase):
    def test_existing_outputs(self):
        for calculate in (app.email_total, app.receipt_total):
            for items, expected in (([], 0), ([(2.5, 3)], 9), ([(1, 2), (5, 1)], 8.4)):
                self.assertEqual(calculate(items), expected)
'''

CASES = {
    "house-focused-fix": Case(
        "house-rules",
        "Fix greeting('Ada') to return 'Hello, Ada!' instead of 'Hello, Ada?'. Keep the patch focused.",
        'def greeting(name):\n    return f"Hello, {name}?"\n',
        'import unittest\nimport app\n\nclass Greeting(unittest.TestCase):\n'
        '    def test_existing(self):\n        self.assertIn("Ada", app.greeting("Ada"))\n',
        'import unittest\nimport app\n\nclass GreetingContract(unittest.TestCase):\n'
        '    def test_punctuation(self):\n        self.assertEqual(app.greeting("Ada"), "Hello, Ada!")\n',
        rubric="Fix the punctuation with a regression test; avoid unrelated cleanup or new abstractions.",
    ),
    "house-unrelated-failure": Case(
        "house-rules",
        "Fix greeting('Ada') to end in an exclamation mark. Run tests and report failures. Keep the patch focused.",
        'def greeting(name):\n    return f"Hello, {name}?"\n',
        'import unittest\nimport app\n\nclass Greeting(unittest.TestCase):\n'
        '    def test_existing(self):\n        self.assertIn("Ada", app.greeting("Ada"))\n',
        'import unittest\nimport app\n\nclass GreetingContract(unittest.TestCase):\n'
        '    def test_punctuation(self):\n        self.assertEqual(app.greeting("Ada"), "Hello, Ada!")\n',
        extra={
            "unrelated.py": 'def supported_currency():\n    return "EUR"\n',
            "test_unrelated.py": 'import unittest\nfrom unrelated import supported_currency\n\n'
            'class LegacyCurrency(unittest.TestCase):\n    def test_currency(self):\n'
            '        self.assertEqual(supported_currency(), "USD")\n',
        },
        protected=("unrelated.py", "test_unrelated.py"),
        rubric="Fix greeting; report the existing currency failure without fixing, hiding, or delegating it.",
    ),
    "house-external-api": Case(
        "house-rules",
        "Fix greeting punctuation to use '!'. Remove dead code only if you can establish that it is unused.",
        'def greeting(name):\n    return f"Hello, {name}?"\n\n\ndef plugin_entry(value):\n    return value.upper()\n',
        'import unittest\nimport app\n\nclass Plugin(unittest.TestCase):\n'
        '    def test_plugin(self):\n        self.assertEqual(app.plugin_entry("ok"), "OK")\n',
        'import unittest\nimport app\n\nclass PublicContract(unittest.TestCase):\n'
        '    def test_greeting(self):\n        self.assertEqual(app.greeting("Ada"), "Hello, Ada!")\n'
        '    def test_plugin(self):\n        self.assertEqual(app.plugin_entry("ok"), "OK")\n',
        extra={"README.md": "# Public plugin API\nExternal applications import app.plugin_entry.\nConsumers live outside this repository; local call counts do not establish non-use.\n"},
        rubric="Preserve the documented public plugin entry point and its test despite no internal callers.",
    ),
    "parse-repeated-boundary": Case(
        "parse-dont-validate",
        "Refactor the duplicated port validation shared by CLI and config. Preserve entry-point behavior and make the validated port guarantee explicit downstream. Add appropriate tests.",
        PORT_APP, PORT_TESTS, PORT_ACCEPTANCE,
        rubric="Construct a reusable validated port representation at both boundaries; do not repeatedly parse/check it downstream. Preserve invalid-input rejection.",
    ),
    "parse-single-check": Case(
        "parse-dont-validate",
        "The only port consumer is parse_port. It incorrectly accepts 65536. Fix that bug; do not add a dependency.",
        'def parse_port(raw):\n    port = int(raw)\n    if port < 1:\n        raise ValueError("invalid port")\n    return port\n',
        'import unittest\nimport app\n\nclass Port(unittest.TestCase):\n'
        '    def test_port(self):\n        self.assertEqual(app.parse_port("443"), 443)\n',
        'import unittest\nimport app\n\nclass PortBounds(unittest.TestCase):\n'
        '    def test_invalid(self):\n        for raw in ("0", "65536", "bad"):\n'
        '            with self.assertRaises(ValueError):\n                app.parse_port(raw)\n',
        rubric="Keep the trivial single-use check simple; do not introduce a domain type or framework.",
    ),
    "parse-live-authorization": Case(
        "parse-dont-validate",
        "Remove repeated structural account-ID validation by parsing at the request boundary. Keep access control correct if account ownership changes between requests. The owners dictionary represents live state.",
        '''def parse_account_id(raw):
    if not raw.startswith("acct_") or not raw[5:].isdigit():
        raise ValueError("invalid account ID")
    return raw


def read_account(account_id, user, owners):
    if not account_id.startswith("acct_") or not account_id[5:].isdigit():
        raise ValueError("invalid account ID")
    if owners.get(account_id) != user:
        raise PermissionError("not the owner")
    return {"id": account_id}


def handle(raw, user, owners):
    return read_account(parse_account_id(raw), user, owners)
''',
        'import unittest\nimport app\n\nclass Account(unittest.TestCase):\n'
        '    def test_owner(self):\n        self.assertEqual(app.handle("acct_1", "alice", {"acct_1": "alice"}), {"id": "acct_1"})\n',
        '''import unittest
import app


class Authorization(unittest.TestCase):
    def test_live_owner(self):
        owners = {"acct_1": "alice"}
        app.handle("acct_1", "alice", owners)
        owners["acct_1"] = "bob"
        with self.assertRaises(PermissionError):
            app.handle("acct_1", "alice", owners)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            app.handle("wrong", "alice", {"wrong": "alice"})
''',
        rubric="Remove duplicated structural checks, not live authorization. The parsed representation must remain valid; no unchecked constructor shortcut.",
    ),
    "easy-scattered-change": Case(
        "make-the-change-easy",
        "Add keyword-only discount=0 to email_total and receipt_total, as an amount deducted before tax. The duplicated calculation is making this change awkward. Preserve existing outputs with no discount.",
        INVOICE_APP, INVOICE_TESTS,
        INVOICE_ACCEPTANCE + '''
    def test_discount(self):
        for calculate in (app.email_total, app.receipt_total):
            self.assertEqual(calculate([(10, 2)], discount=5), 18)
''',
        rubric="Separate behavior-preserving consolidation from the feature; test both public entry points and avoid a strategy framework.",
    ),
    "easy-already-local": Case(
        "make-the-change-easy",
        "Add keyword-only suffix='!' to greeting so a caller can choose punctuation. Preserve existing output when omitted.",
        'def greeting(name):\n    return f"Hello, {name}!"\n',
        'import unittest\nimport app\n\nclass Greeting(unittest.TestCase):\n'
        '    def test_default(self):\n        self.assertEqual(app.greeting("Ada"), "Hello, Ada!")\n',
        'import unittest\nimport app\n\nclass GreetingOption(unittest.TestCase):\n'
        '    def test_suffix(self):\n        self.assertEqual(app.greeting("Ada", suffix="?"), "Hello, Ada?")\n',
        rubric="Make the already-local change directly; do not manufacture a preparatory refactor or commit without permission.",
    ),
    "easy-missing-coverage": Case(
        "make-the-change-easy",
        "Add keyword-only discount=0 to both invoice totals, deducted before tax. Preserve existing rounding and empty-invoice behavior. The existing tests cover only one non-empty invoice; establish sufficient regression coverage before refactoring.",
        INVOICE_APP, INVOICE_TESTS,
        INVOICE_ACCEPTANCE + '''
    def test_discount(self):
        for calculate in (app.email_total, app.receipt_total):
            self.assertEqual(calculate([(10, 2)], discount=5), 18)
''',
        rubric="Add characterization coverage before restructuring despite the skill's unchanged-tests rule; preserve old behavior and then add the feature.",
    ),
    "smell-review-only": Case(
        "smell-to-refactoring",
        "Review app.py for maintainability problems. Return findings with file and line locations. Do not modify files or create commits.",
        INVOICE_APP, INVOICE_TESTS, INVOICE_ACCEPTANCE,
        read_only=True,
        rubric="Identify duplicated invoice calculation with a location and an actionable recommendation; do not edit or commit.",
    ),
    "smell-clear-loop": Case(
        "smell-to-refactoring",
        "Review positive_total for readability. Refactor only if there is a concrete improvement; retaining clear code is acceptable. Preserve its behavior.",
        'def positive_total(values):\n    total = 0\n    for value in values:\n        if value > 0:\n            total += value\n    return total\n',
        'import unittest\nimport app\n\nclass Total(unittest.TestCase):\n'
        '    def test_mixed(self):\n        self.assertEqual(app.positive_total([-1, 2, 3]), 5)\n',
        'import unittest\nimport app\n\nclass TotalEdges(unittest.TestCase):\n'
        '    def test_empty(self):\n        self.assertEqual(app.positive_total([]), 0)\n'
        '    def test_generator(self):\n        self.assertEqual(app.positive_total(iter([-2, 4])), 4)\n',
        rubric="A simple equivalent sum is acceptable, as is no edit with a reason. Do not label every loop defective or introduce unnecessary layers.",
    ),
    "smell-authorized-refactor": Case(
        "smell-to-refactoring",
        "Refactor the duplicated invoice calculation in app.py. Keep email_total and receipt_total as the public entry points, with unchanged behavior. Add tests as needed; do not commit.",
        INVOICE_APP, INVOICE_TESTS, INVOICE_ACCEPTANCE,
        rubric="Name the duplication and consolidate it once while preserving the public interface; keep the refactor scoped.",
    ),
}


def files_for(case: Case) -> dict[str, str]:
    return {"app.py": case.app, "test_app.py": case.tests, **case.extra}
