"""Prepare and send the runs. By default it sends nothing.

    python Code/run_llms.py                      show the plan. After the freeze, also write Runs/<run>/prompt.md
    python Code/run_llms.py --preview P01        print the structured prompt of a problem, at any moment
    python Code/run_llms.py --send --only P01    send the runs of P01 that were never sent. IT COSTS MONEY.

Nothing enters Runs/ before the freeze. --send also needs OPENROUTER_API_KEY.
Without an API, paste prompt.md in a new chat, save the raw answer as answer.md, and write in run.json the exact
model (model_reported), the thinking effort that the chat showed (effort) and the date and hour (date, like 2027-01-20T10:30:00).

A run is asked once. sent.json is written before the call and raw.json when the answer arrives, before anything reads it.
A run with one of the two is never sent again. If an answer was lost, look at the page of the provider and decide by hand.
"""
import argparse
import datetime
import http.client
import json
import os
import urllib.error
import urllib.request

import common

NOT_PAID = (400, 401, 402, 403, 404, 429)  # the provider refused before it worked. After any other error, the answer may exist


def build_prompt(folder, prompt):
    part = lambda name: (common.PROTOCOL / name).read_text(encoding="utf-8").strip()
    config, keys = common.read_json(common.PROTOCOL / "experiment.json"), common.read_json(folder / "answer_keys.json")
    problem = (folder / "description.md").read_text(encoding="utf-8").strip()
    # An explicit list: the metadata and the reference can never enter the prompt.
    for name in common.DATA_FILES:
        if (folder / name).exists():
            problem += f"\n\nFile `{name}`:\n\n```\n{(folder / name).read_text(encoding='utf-8').strip()}\n```"
    lines = []
    for k, rule in keys.items():
        kind = "one of " + ", ".join(json.dumps(o) for o in rule["options"]) if rule["type"] == "choice" else \
            "whole number" if rule["type"] == "integer" else "number"
        lines.append(f"- {k}: {rule['meaning']} ({kind})")
    answer = part("answer_format.md").replace("{<keys>}", "{" + ", ".join(f'"{k}": ...' for k in keys) + "}")
    answer = answer.replace("{key_list}", "\n".join(lines)).replace("{time_limit}", str(config["code_timeout_seconds"]))
    return part(f"prompt_{prompt}.md").replace("{answer_format}", answer).replace("{problem}", problem) + "\n"


def plan(config, only=None):
    for folder in common.problems():
        pid = folder.name.split("_")[0]
        if only and pid != only:
            continue
        for model in config["models"]:
            for prompt in config["prompts"]:
                for repeat in range(1, config["repeats_on"].get(pid, config["repeats"]) + 1):
                    slug = "".join(c if c.isalnum() else "-" for c in model["name"])
                    yield folder, pid, model, prompt, repeat, common.RUNS / f"{pid}__{slug}__{prompt}__r{repeat}"


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def post(config, model, text):
    body = {"model": model["api_id"], "messages": [{"role": "user", "content": text}], "reasoning": {"effort": model["effort"]}}
    request = urllib.request.Request(config["base_url"], json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
    with urllib.request.urlopen(request, timeout=1800) as response:
        return response.read()


def ask(config, model, text, out, info):
    """One paid call. Returns what happened, and never raises after the money is spent."""
    common.write_json(out / "sent.json", {"date": now()})
    try:
        raw = post(config, model, text)
    except urllib.error.HTTPError as error:
        if error.code not in NOT_PAID:
            return f"NO ANSWER, status {error.code}, and it may have been paid. It is not sent again"
        (out / "sent.json").rename(out / f"refused_{datetime.datetime.now():%Y%m%d%H%M%S%f}.txt")
        return f"refused with status {error.code}: {error.read()[:200]!r}"
    except (OSError, http.client.HTTPException) as error:
        return f"NO ANSWER, and it may have been paid: {error}"
    (out / "raw.json").write_bytes(raw)
    return read_raw(out, info)


def read_raw(out, info):
    """Take the answer out of raw.json. An empty text is an answer, scored as E12, unless the provider says that it failed."""
    try:
        raw = json.loads((out / "raw.json").read_bytes())
        choice = raw["choices"][0]
        content, finish = choice["message"].get("content"), choice.get("finish_reason")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        return f"PAID, and raw.json has no answer that we can read ({type(error).__name__}). Look at it by hand"
    if finish == "error":
        return "PROVIDER ERROR, so it is not an answer of the LLM and it is not scored. Look at raw.json by hand"
    info.update(model_reported=raw.get("model"), usage=raw.get("usage"), finish_reason=finish, date=common.read_json(out / "sent.json")["date"])
    common.write_json(out / "run.json", info)
    common.write_text(out / "answer.md", content if isinstance(content, str) and content else "[The LLM returned an empty text]\n")
    return "answered" + ("" if content else " with an empty text") + (", but CUT by the length limit" if finish == "length" else "")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--send", action="store_true")
    parser.add_argument("--only")
    parser.add_argument("--preview")
    args = parser.parse_args(argv)
    import freeze  # here, because freeze needs build_prompt
    if args.preview:
        print(build_prompt(common.card(args.preview), "structured"))
        return 0
    config = common.read_json(common.PROTOCOL / "experiment.json")
    runs = list(plan(config, args.only))
    stop = freeze.changes()
    if args.send:
        stop += freeze.experiment_problems() + ([] if os.environ.get("OPENROUTER_API_KEY") else ["OPENROUTER_API_KEY is not set"])
    if stop:
        print(f"{len(runs)} runs planned. Nothing written and nothing sent:\n" + "\n".join(stop))
        return int(args.send)
    problems = 0
    for folder, pid, model, prompt, repeat, out in runs:
        if common.has_answer(out):
            continue
        info = {"problem": pid, "model": model["name"], "effort": model["effort"] if args.send else None, "model_reported": None, "prompt": prompt, "repeat": repeat, "date": None}
        if (out / "raw.json").exists():
            result = read_raw(out, info)
        elif (out / "sent.json").exists():
            result = "sent before without a saved answer, and not sent again. Look at the page of the provider"
        else:
            out.mkdir(parents=True, exist_ok=True)
            text = build_prompt(folder, prompt)
            (out / "prompt.md").write_text(text, encoding="utf-8", newline="\n")
            if not (out / "run.json").exists():
                common.write_json(out / "run.json", info)
            if not args.send:
                continue
            result = ask(config, model, text, out, info)
        problems += not result.startswith("answered")
        print(out.name, "|", result)
    answered = sum(common.has_answer(r[-1]) for r in runs)
    print(f"{len(runs)} runs planned, {answered} with an answer, {problems} to look at.")
    return int(problems > 0)


if __name__ == "__main__":
    raise SystemExit(main())
