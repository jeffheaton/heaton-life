"""Generate new evidence only in the working directory. See spec/lenia-validation.md."""

from pathlib import Path

from heaton_life.lenia import LeniaCatalog, LeniaSearch, LeniaSearchRecipe
from heaton_life.lenia.optimization import LeniaSearchOptions
from heaton_life.lenia.validation import validate_candidate

world = LeniaCatalog.builtin().get("chan-d6475252fc81b1c0").create_world((64, 64))
recipe = LeniaSearchRecipe(
    world,
    size=1,
    horizon=16,
    warmup=4,
    validation_seeds=(17, 731),
    options=LeniaSearchOptions(weights=(3, 1, 1)),
)
search = LeniaSearch(recipe).run()
report = validate_candidate(search.results[0], horizons=(32, 128))
Path("orbium.csv").write_text(report.to_csv(), encoding="utf-8", newline="")

