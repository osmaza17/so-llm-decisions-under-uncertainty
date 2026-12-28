"""Build the first delivery: one zip named after the members, with one folder per problem.

    python Code/build_package.py

It refuses while a card is not finished, reviewed or checked. It uploads nothing.
"""
import re
import sys
import zipfile
from collections import Counter

import common
import freeze

MINIMUM = {"two_stage": 3, "chance_constraint": 2, "risk_averse": 2}
FORBIDDEN = r"two.stage|second.stage|first.stage|recourse|scenario|chance.constraint|stochastic|robust optimi|cvar|value.at.risk|multistage"
FILES = [*common.CARD_FILES, "results.json", "metadata.yaml"]


def missing():
    cards = common.problems()
    out = [f"{c.name}: {m}" for c in cards for m in freeze.card_problems(c)]
    metas = [common.metadata(c) for c in cards]
    classes, adapted = Counter(m["class"] for m in metas), sum(m["origin"] == "textbook_adapted" for m in metas)
    if len(cards) < 10:
        out.append(f"only {len(cards)} problems, and the brief asks for 10")
    out += [f"class {c}: {classes[c]}, and the minimum is {n}" for c, n in MINIMUM.items() if classes[c] < n]
    if len(cards) - sum(classes[c] for c in MINIMUM) < 3:
        out.append("fewer than 3 problems of free choice")
    if adapted > 3:
        out.append(f"{adapted} adapted textbook examples, and the maximum is 3")
    for c in cards:
        text = (c / "description.md").read_text(encoding="utf-8")
        words = len(text.split())
        out += [f"{c.name}: {words} words, and the brief asks for 150 to 500"] if not 150 <= words <= 500 else []
        for name in ("description.md", *common.DATA_FILES, "answer_keys.json"):  # all that the LLM sees
            found = re.findall(FORBIDDEN, (c / name).read_text(encoding="utf-8"), re.I) if (c / name).exists() else []
            out += [f"{c.name}: {name} says {sorted(set(found))}"] if found else []
    return out


def main():
    problems = missing()
    if problems:
        print(f"Package not built, {len(problems)} things are missing:\n" + "\n".join(problems))
        return 1
    name = "_".join(sorted(m.replace(" ", "-") for m in common.MEMBERS))
    target = common.ROOT / f"{name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for c in common.problems():
            for f in FILES:
                if (c / f).exists():
                    z.write(c / f, f"{name}/{c.name}/{f}")
    print(f"Package built: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
