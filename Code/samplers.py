"""New realisations of the uncertain data, drawn as the text of each card describes them. They contain no model."""


def editions(data, rng):  # P05
    draw = lambda table: {c: max(0.0, rng.normal(v["mean"], v["standard_deviation"])) for c, v in table.items()}
    return {"water_litres": draw(data["water_litres"]), "food_portions": draw(data["food_portions"])}


def exam_days(data, rng):  # P10: a day that can happen according to the text
    exams = data["exams"]
    chosen = set(rng.permutation(list(exams))[:data["most_exams_above_usual"]])
    return {e: v["usual_students"] + (int(rng.choice([0, rng.integers(v["largest_extra"] + 1), v["largest_extra"]])) if e in chosen else 0)
            for e, v in exams.items()}


# P04 is not here: its text says that its 400 nights are the full picture, so the checker counts them all.
SAMPLERS = {"P05": editions, "P10": exam_days}
