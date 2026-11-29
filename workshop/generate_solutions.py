#!/usr/bin/env python3
"""Regenerate workshop/solutions/ from mongodb_groceries_agent/agent.py.

The solutions are the cumulative states of the same file, so writing them by
hand means four copies of every fix. They are derived from the finished agent
instead, and CI re-runs this with --check to catch anyone editing a solution
directly.

agent.py is laid out in the order the Instruqt track builds it, so each earlier
stage is agent.py with the later parts removed:

    04-cart-tools       starter preamble + agent.py
    03-filtered-search  04 without the carts collection, the two cart tools,
                        and every line about carts in the prompt and tool list
    02-vector-search    03 without the category pre-filter
    01-bare-agent       starter preamble + an agent with no tools

    python3 workshop/generate_solutions.py            # write
    python3 workshop/generate_solutions.py --check    # fail if stale
"""

import argparse
import ast
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
AGENT = REPO / "mongodb_groceries_agent" / "agent.py"
STARTER = REPO / "workshop" / "starter" / "agent.py"
SOLUTIONS = REPO / "workshop" / "solutions"

# agent.py up to and including this line is replaced by the starter's preamble,
# which adds the passkey exchange.
CONNECTION_LINE = 'CONNECTION_STRING = os.environ.get("CONNECTION_STRING")\n'
STARTER_TODO = "# You will build the agent here"

# Top-level names that challenge 05 adds.
CART_DEFINITIONS = {
    "CARTS_COLLECTION_NAME",
    "carts_collection",
    "add_to_cart",
    "calculate_cart_total",
}
# Top-level assignments whose cart lines challenge 05 adds.
CART_LINES_IN = {"instruction", "root_agent"}

CATEGORY_NOTE = " Pass a category to restrict the search to one section of the store."

BARE_AGENT = '''# An agent with no tools at all. It cannot reach the inventory, so watch what it
# does when you ask it for a product.
root_agent = Agent(
    model="gemini-3.5-flash",
    name="grocery_shopping_agent",
    description="Helps shoppers find groceries.",
    instruction="",
    tools=[
        # e.g. product search or add-to-cart
    ],
)
'''


def preamble() -> str:
    """The starter agent.py, minus the line telling attendees where to start."""
    starter = STARTER.read_text()
    if STARTER_TODO not in starter or CONNECTION_LINE not in starter:
        raise SystemExit(f"{STARTER} no longer has the lines this script keys on.")
    return starter.split(STARTER_TODO)[0].rstrip("\n") + "\n"


def body(source: str) -> str:
    """Everything in agent.py after the connection string is read."""
    if CONNECTION_LINE not in source:
        raise SystemExit(f"{AGENT.name} no longer reads CONNECTION_STRING the usual way.")
    return source.split(CONNECTION_LINE, 1)[1]


def node_names(node: ast.stmt) -> set[str]:
    if isinstance(node, ast.FunctionDef):
        return {node.name}
    if isinstance(node, ast.Assign):
        return {t.id for t in node.targets if isinstance(t, ast.Name)}
    return set()


def without_carts(source: str) -> str:
    """Strip everything challenge 05 adds."""
    lines = source.splitlines(keepends=True)
    drop = set()
    for node in ast.parse(source).body:
        names = node_names(node)
        span = range(node.lineno - 1, node.end_lineno)
        if names & CART_DEFINITIONS:
            drop.update(span)
        elif names & CART_LINES_IN:
            drop.update(i for i in span if "cart" in lines[i].lower())

    stripped = "".join(line for i, line in enumerate(lines) if i not in drop)
    # Removing a function leaves its surrounding blank lines behind.
    return re.sub(r"\n{4,}", "\n\n\n", stripped)


def without_category(source: str) -> str:
    """Strip the category pre-filter that challenge 04 adds."""
    stripped = source.replace(
        'def find_similar_products(query: str, category: str = "") -> dict:',
        "def find_similar_products(query: str) -> dict:",
    )
    stripped = re.sub(
        r"\n        category: Optional\..*?search the whole store\.\n",
        "\n",
        stripped,
        flags=re.S,
    )
    stripped = re.sub(
        r"\n    # Pre-filtering runs.*?\n\n",
        "\n",
        stripped,
        flags=re.S,
    )
    stripped = stripped.replace(CATEGORY_NOTE, "")

    tree = ast.parse(stripped)
    find = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "find_similar_products"
    )
    # Only the function: the prompt legitimately says "product or category".
    if "category" in ast.get_source_segment(stripped, find) or CATEGORY_NOTE in stripped:
        raise SystemExit(
            "Could not strip the category pre-filter. The markers this script "
            "keys on in find_similar_products or the prompt have changed."
        )
    return stripped


def build() -> dict[str, str]:
    source = AGENT.read_text()
    head = preamble()

    filtered = without_carts(source)
    if "cart" in body(filtered).lower():
        raise SystemExit(
            "Could not strip the cart tools. Something about carts in agent.py "
            "is outside the definitions and lines this script removes."
        )
    vector = without_category(filtered)

    return {
        "01-bare-agent.py": head + "\n" + BARE_AGENT,
        "02-vector-search.py": head + body(vector),
        "03-filtered-search.py": head + body(filtered),
        "04-cart-tools.py": head + body(source),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if any solution is out of date instead of writing",
    )
    args = parser.parse_args()

    stale = []
    for name, content in build().items():
        ast.parse(content)  # never ship a solution that does not parse
        path = SOLUTIONS / name
        if args.check:
            if not path.exists() or path.read_text() != content:
                stale.append(name)
        else:
            path.write_text(content)
            print(f"wrote {path.relative_to(REPO)}")

    if stale:
        print(
            "These solutions are out of date: "
            + ", ".join(stale)
            + "\nRun: python3 workshop/generate_solutions.py",
            file=sys.stderr,
        )
        return 1

    if args.check:
        print("All solutions are up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
