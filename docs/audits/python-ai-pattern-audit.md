# Python code audit against 10 AI-code warning patterns

Audited September 5, 2026 (America/Chicago). Repository snapshot: `5b9c23b648425ab67ef699826a15da43f3c0e608`.

**41 distinct findings/observations** across **94 Python files** (10,262 physical lines): 60 library/playground modules, 31 test files, and 3 tools. All project-owned Python files in these directories were read, including exports and entry points. C# code was excluded. Local specs and Python project metadata were consulted to establish intended behavior. No implementation or vector changes were made.

The most consequential findings are the hot-edit/reset failure across 10 playground families, incorrect 3D boid headings, and incomplete PNG format validation. The existing suite remains green: **353 passed in 4.90 seconds**; Ruff passed; mypy reported no issues in 60 source files.

These categories are review prompts, **not a method of attributing code to AI**. The report does not estimate authorship. Much of this code has strong evidence of deliberate engineering: upstream MergeLife vectors, independent known-answer RNG and pow10 checks, spec-pinned numerical operation order, and behavioral tests.

## Counting and confidence

- A count means one distinct issue or optional observation, not one line, invocation, affected class, or test parameterization. Repeated manifestations of the same defect are grouped and every implementation location is listed. For example, the 10 affected hot-edit families count as one issue, and two redundant protocol declarations count as two observations.
- Each item has one primary category. Related test/documentation gaps are separate artifacts, with cross-references; the same implementation defect is not counted again under several categories.
- **High / Medium** indicate behavioral defects; **High risk** indicates a concrete unsafe lifecycle path whose failure condition was not reproduced. **Documentation**, **Test gap**, **Maintenance**, and **Style** are not equivalent to runtime bugs. Style findings are optional and low impact.
- “Top 3” means the first three items in each category, ranked by practical review value. Their exact current source excerpts follow their explanations. Categories with fewer than three findings show all available examples.
- Categories 6 and 7 include specific missing validation/coverage, consistent with the earlier warning about polished code and untested assumptions. There was no heavy mocking or literal algorithm-copying test oracle to report. Category 4 contains minor duplicate parsing, not a blanket criticism of defensive programming.
- Zero means no defensible example identified in this review. This is a complete file-coverage audit, not a proof that every possible input or platform behavior is correct. Optional backend matrices, native GUI shutdown stress, installation across every declared dependency version, and C# parity were not tested.

## Counts

| # | Category | Distinct count |
|---|---|---:|
| 1 | Plausible APIs that do not exist | 0 |
| 2 | Comments that merely narrate the code | 0 |
| 3 | Unnecessary architecture | 1 |
| 4 | Defensive checks without a reason | 2 |
| 5 | Errors hidden behind apparent success | 3 |
| 6 | Polished structure with missing substance | 9 |
| 7 | Tests that repeat the implementation’s assumptions | 5 |
| 8 | Mismatch with the surrounding repository | 3 |
| 9 | Contradictions between code and explanation | 9 |
| 10 | Local correctness without system understanding | 9 |
| | **Total** | **41** |

## 1. Plausible APIs that do not exist

**Total count: 0.**

No nonexistent method, invented option, or mismatched call signature was found in the installed environment. Imports, source inspection, mypy, and the tests support that finding; they do not establish compatibility with every historical dependency version.

No code examples to include.

## 2. Comments that merely narrate the code

**Total count: 0.**

No excessive cluster of comments that merely narrates trivial statements was found. Short labels and procedural numerical comments generally clarify state layouts, draw order, boundary behavior, or cross-language arithmetic requirements. Verbosity alone was not counted. Inaccurate comments are reported under category 9.

No code examples to include.

## 3. Unnecessary architecture

**Total count: 1.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 03-01 | One factory adds no behavior | Style | [python/src/heaton_life/ca/mergelife_gallery.py:33–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L33) |

### 03-01 — One factory adds no behavior — top 3 example

**Style.** `_featured` forwards exactly the same three arguments to `FeaturedRule`. It adds no validation, defaults, naming translation, or alternate construction. All 15 catalog entries go through it. This is a small, optional simplification, not evidence that the registry or dataclass design is overengineered.

**Suggested action:** Construct FeaturedRule directly unless the helper gains a concrete responsibility.

**Locations:** [python/src/heaton_life/ca/mergelife_gallery.py:33–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L33).

[python/src/heaton_life/ca/mergelife_gallery.py:33–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L33)

```python
def _featured(rule: str, name: str, description: str) -> FeaturedRule:
    return FeaturedRule(rule, name, description)
```

## 4. Defensive checks without a reason

**Total count: 2.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 04-01 | LifeLike parses the same rule twice during construction | Style | [python/src/heaton_life/ca/lifelike.py:61–72](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py#L61) |
| 04-02 | MergeLife parses the same rule twice during construction | Style | [python/src/heaton_life/ca/mergelife.py:190–197](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L190) |

### 04-01 — LifeLike parses the same rule twice during construction — top 3 example

**Style.** `canonical_rule(rule)` parses and validates the input, and the constructor immediately parses the canonical result again to build the lookup table. This is redundant validation at the same construction boundary, not a runtime defect.

**Suggested action:** Optionally reuse the parsed birth/survival sets while retaining validation in the public helpers.

**Locations:** [python/src/heaton_life/ca/lifelike.py:61–72](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py#L61); [python/src/heaton_life/ca/rulestring.py:33–36](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/rulestring.py#L33).

[python/src/heaton_life/ca/lifelike.py:61–72](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py#L61)

```python
            rule=canonical_rule(rule),
            width=width,
            height=height,
            init=init_name,
            density=density,
            seed=seed,
            boundary=boundary,
        )
        birth, survive = parse_rule(self.params.rule)
        self._lut = np.zeros((2, 9), dtype=np.uint8)
        self._lut[0, sorted(birth)] = 1
        self._lut[1, sorted(survive)] = 1
```

[python/src/heaton_life/ca/rulestring.py:33–36](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/rulestring.py#L33)

```python
def canonical_rule(rule: str) -> str:
    """Normalize to sorted uppercase form, e.g. 'b3 / s32' -> 'B3/S23'."""
    birth, survive = parse_rule(rule)
    return f"B{''.join(map(str, sorted(birth)))}/S{''.join(map(str, sorted(survive)))}"
```

### 04-02 — MergeLife parses the same rule twice during construction — top 3 example

**Style.** The constructor calls `canonical_rule`, which calls `parse_rule`; it then calls `compile_rule`, which calls `parse_rule` again. This repeats validation of an already validated value. The effect is minor constructor overhead.

**Suggested action:** Optionally share parsed octets inside construction; keep the public parse/compile validation contract.

**Locations:** [python/src/heaton_life/ca/mergelife.py:190–197](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L190); [python/src/heaton_life/ca/mergelife.py:66–70](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L66); [python/src/heaton_life/ca/mergelife.py:81–87](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L81).

[python/src/heaton_life/ca/mergelife.py:190–197](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L190)

```python
            rule=canonical_rule(rule),
            width=width,
            height=height,
            init=init_name,
            seed=seed,
        )
        self._rule = compile_rule(self.params.rule)
        self._generation = 0
```

[python/src/heaton_life/ca/mergelife.py:66–70](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L66)

```python
def canonical_rule(rule: str) -> str:
    """Normalize to the canonical lowercase dashed form."""
    parse_rule(rule)
    text = rule.strip().lower().replace("-", "")
    return "-".join(text[i * 4 : i * 4 + 4] for i in range(8))
```

## 5. Errors hidden behind apparent success

**Total count: 3.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 05-01 | Painting silently discards operation failures | Medium | [python/src/heaton_life/playground/engine.py:143–150](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L143) |
| 05-02 | Unknown Elementary boundary silently selects dead boundaries | Medium | [python/src/heaton_life/ca/elementary.py:111–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py#L111) |
| 05-03 | Cyclic compatibility succeeds without the state-count information it needs | Medium | [python/src/heaton_life/init/patterns.py:109–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/patterns.py#L109) |

### 05-01 — Painting silently discards operation failures — top 3 example

**Medium.** `paint` catches every ValueError or IndexError from a family callback and returns without emitting the engine’s error signal. An injected callback raising ValueError("paint failed") produced zero error notifications. Ignoring an out-of-grid click can be reasonable, but this catch also hides unrelated callback failures.

**Suggested action:** Handle expected out-of-bounds input explicitly; report other paint failures through the error signal.

**Locations:** [python/src/heaton_life/playground/engine.py:143–150](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L143).

[python/src/heaton_life/playground/engine.py:143–150](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L143)

```python
            replacement = family.paint(self._sim, x, y, button)
        except (IndexError, ValueError):
            return
        if replacement is not None:
            self._sim = replacement
            self._params = replacement.params  # type: ignore[attr-defined]
            self.params_updated.emit(self._params)
        self._publish(force=True)
```

### 05-02 — Unknown Elementary boundary silently selects dead boundaries — top 3 example

**Medium.** The public constructor accepts arbitrary strings, and step treats everything except "torus" as "dead". An instance constructed with boundary="typo" advanced identically to boundary="dead". The caller receives a plausible simulation with unintended boundary conditions.

**Suggested action:** Reject unknown boundary values at construction, consistently with the other boundary-aware families.

**Locations:** [python/src/heaton_life/ca/elementary.py:111–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py#L111); [python/src/heaton_life/ca/elementary.py:46–50](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py#L46).

[python/src/heaton_life/ca/elementary.py:111–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py#L111)

```python
            if p.boundary == "torus":
                left = np.roll(tape, 1)
                right = np.roll(tape, -1)
            else:  # dead
                left = np.zeros_like(tape)
                left[1:] = tape[:-1]
                right = np.zeros_like(tape)
                right[:-1] = tape[1:]
            index = (left << 2) | (tape << 1) | right
            self._tape = self._table[index]
```

[python/src/heaton_life/ca/elementary.py:46–50](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py#L46)

```python
        boundary: str = "torus",
    ) -> None:
        if not 0 <= rule <= 255:
            raise ValueError(f"rule must be 0..255, got {rule}")
        width, height = size
```

### 05-03 — Cyclic compatibility succeeds without the state-count information it needs — top 3 example

**Medium.** `compatible("cyclic", "cyclic", np.array([[255]], dtype=np.uint8))` returns None, the documented success result, because target_states defaults to None and the range check is skipped. The API cannot establish compatibility without the destination state count.

**Suggested action:** Require target_states for cyclic targets or return an explicit rejection when it is missing.

**Locations:** [python/src/heaton_life/init/patterns.py:109–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/patterns.py#L109).

[python/src/heaton_life/init/patterns.py:109–120](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/patterns.py#L109)

```python
def compatible(pattern_family: str, target_family: str, pattern: CellArray,
               target_states: int | None = None) -> str | None:
    """Spec compatibility check: the rejection reason, or None when stampable.

    Patterns are family-bound (a glider cannot enter Wireworld); cyclic
    additionally requires every cell below the target's state count.
    """
    if pattern_family != target_family:
        return f"{pattern_family!r} patterns cannot be stamped into {target_family!r}"
    if target_family == "cyclic" and target_states is not None:
        top = int(pattern.max(initial=0))
        if top >= target_states:
```

## 6. Polished structure with missing substance

**Total count: 9.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 06-01 | Lazy render failures bypass the engine’s error boundary | High | [python/src/heaton_life/playground/engine.py:56–67](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L56) |
| 06-02 | Non-finite viewport centers pass validation and produce false interior results | Medium | [python/src/heaton_life/core/viewport.py:40–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/viewport.py#L40) |
| 06-03 | Boids accepts contradictory minimum and maximum speeds | Medium | [python/src/heaton_life/boids/reynolds.py:300–305](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L300) |
| 06-04 | Cyclic does not enforce its numeric parameter domain | Medium | [python/src/heaton_life/ca/cyclic.py:61–64](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/cyclic.py#L61) |
| 06-05 | Newton accepts a nonpositive iteration budget | Medium | [python/src/heaton_life/fractal/newton.py:28–35](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/newton.py#L28) |
| 06-06 | Escape radius is not validated for the smoothing formula | Medium | [python/src/heaton_life/fractal/escape_fields.py:44–48](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/escape_fields.py#L44) |
| 06-07 | Animation accepts zero FPS and fails later during export | Medium | [python/src/heaton_life/render/animate.py:21–26](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/animate.py#L21) |
| 06-08 | PNG snapshot UI does not handle filesystem failures | Medium | [python/src/heaton_life/playground/app.py:224–240](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L224) |
| 06-09 | Negative step counts change bookkeeping without valid evolution | Medium | [python/src/heaton_life/ca/lifelike.py:109–116](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py#L109) |

### 06-01 — Lazy render failures bypass the engine’s error boundary — top 3 example

**High.** Engine methods catch construction errors but publish outside the try block. Fractal construction is lazy, so the operation likely to fail runs later in frame(). Loading a small Mandelbrot with center_re="sNaN" raised ValueError from load and emitted no error signal. The same pattern affects parameter changes, reset, stepping, and colormap refresh. This is a confirmed exception escape; the exact application response to an uncaught Qt callback was not exercised.

**Suggested action:** Include build/step/render/publish in a deliberate error-handling boundary and avoid committing replacement parameters before the operation succeeds.

**Locations:** [python/src/heaton_life/playground/engine.py:56–67](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L56); [python/src/heaton_life/playground/engine.py:69–88](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L69); [python/src/heaton_life/playground/engine.py:90–102](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L90); [python/src/heaton_life/playground/engine.py:104–114](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L104); [python/src/heaton_life/playground/engine.py:121–125](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L121); [python/src/heaton_life/playground/engine.py:131–134](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L131); [python/src/heaton_life/playground/engine.py:171–178](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L171); [python/src/heaton_life/playground/engine.py:202–206](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L202).

[python/src/heaton_life/playground/engine.py:56–67](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L56)

```python
    def load(self, family_key: str, params: Params, cmap: str) -> None:
        family = FAMILIES[family_key]
        try:
            sim = family.build(params)
        except (ValueError, TypeError) as exc:
            self.error.emit(str(exc))
            return
        self._family, self._params, self._sim = family, params, sim
        self._lut = get_colormap(cmap)
        self._pending = 0
        self._reset_stats()
        self._publish(force=True)
```

[python/src/heaton_life/playground/engine.py:69–88](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L69)

```python
    def set_params(self, params: Params) -> None:
        """Hot-apply if only hot fields changed (state survives); otherwise rebuild."""
        family, old = self._family, self._params
        if family is None or self._sim is None or old is None:
            return
        changed = {
            f.name
            for f in dataclasses.fields(params)
            if getattr(params, f.name) != getattr(old, f.name)
        }
        try:
            if changed <= family.hot_fields:
                self._sim = family.hot_apply(self._sim, params)
            else:
                self._sim = family.build(params)
        except (ValueError, TypeError) as exc:
            self.error.emit(str(exc))
            return
        self._params = params
        self._publish(force=True)
```

### 06-02 — Non-finite viewport centers pass validation and produce false interior results — top 3 example

**Medium.** Decimal accepts "NaN" and "Infinity"; neither the public Viewport normalizer nor the playground validator checks finiteness. A Mandelbrot render at center_re="NaN" returned all -1 escape counts, indistinguishable from an interior viewport, rather than rejecting the center. Signaling NaN additionally exposes 06-01.

**Suggested action:** Require finite Decimal centers in the shared validation path and reuse that validation in the playground.

**Locations:** [python/src/heaton_life/core/viewport.py:40–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/viewport.py#L40); [python/src/heaton_life/playground/registry.py:578–587](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L578).

[python/src/heaton_life/core/viewport.py:40–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/viewport.py#L40)

```python
        decimal.Decimal(value)
    except decimal.InvalidOperation:
        raise ValueError(f"Viewport.{field_name} is not a valid decimal string: {value!r}") from None
    return value
```

[python/src/heaton_life/playground/registry.py:578–587](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L578)

```python
def _validate_fractal(params: Params) -> tuple[str, str] | None:
    import decimal

    for field in ("center_re", "center_im"):
        try:
            decimal.Decimal(getattr(params, field))
        except decimal.InvalidOperation:
            return (field, f"{field} must be a decimal number string")
    return None

```

### 06-03 — Boids accepts contradictory minimum and maximum speeds — top 3 example

**Medium.** Independent form ranges permit min_speed=5 and max_speed=1. The constructor has no relational check. After one step a two-boid reproduction had speeds approximately 1.6667, violating both requested bounds. The clamp computes both decisions from the old speed, which is particularly wrong for contradictory bounds.

**Suggested action:** Reject min_speed > max_speed in the public API and give the form a field-level validation message.

**Locations:** [python/src/heaton_life/boids/reynolds.py:300–305](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L300); [python/src/heaton_life/boids/reynolds.py:59–61](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L59); [python/src/heaton_life/playground/registry.py:529–563](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L529).

[python/src/heaton_life/boids/reynolds.py:300–305](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L300)

```python
    speed = np.sqrt((new_vel**2).sum(axis=1, keepdims=True))
    fast = speed > p.max_speed
    new_vel = np.where(fast, new_vel / np.where(fast, speed, 1.0) * p.max_speed, new_vel)
    slow = (speed > 0.0) & (speed < p.min_speed)
    new_vel = np.where(slow, new_vel / np.where(slow, speed, 1.0) * p.min_speed, new_vel)

```

[python/src/heaton_life/boids/reynolds.py:59–61](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L59)

```python
    min_speed: float = dataclasses.field(
        default=1.0, metadata={"min": 0.0, "max": 5.0, "step": 0.25}
    )
```

### 06-04 — Cyclic does not enforce its numeric parameter domain

**Medium.** The constructor validates the neighborhood name but not states, threshold, or reach. The spec explicitly limits them to 2–24, 1–48, and 1–3. Cyclic(0, size=(8,8)) constructed and stepped to a zero grid under suppressed NumPy warnings. Out-of-domain reach can also exceed the capacity of the uint8 neighbor counter. The UI metadata does not validate library calls.

**Suggested action:** Validate the numeric domain in construction/from_params; do not rely on form metadata.

**Locations:** [python/src/heaton_life/ca/cyclic.py:61–64](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/cyclic.py#L61); [python/src/heaton_life/ca/cyclic.py:123–127](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/cyclic.py#L123).

### 06-05 — Newton accepts a nonpositive iteration budget

**Medium.** Newton(max_iter=0) succeeds and returns all -1 counts, including for points that should converge. Negative values behave similarly. The escape-time field constructor already rejects max_iter < 1, so Newton’s omission is inconsistent.

**Suggested action:** Reject nonpositive iteration budgets in Newton.__init__.

**Locations:** [python/src/heaton_life/fractal/newton.py:28–35](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/newton.py#L28).

### 06-06 — Escape radius is not validated for the smoothing formula

**Medium.** The shared escape-field constructor checks max_iter but accepts escape_radius=1. The smoothing formula divides by log(radius); a count of 1 and final z=2 produced -inf at radius 1. Rendering can turn these invalid smooth values into a finite black frame, so checking only frame finiteness misses the error.

**Suggested action:** Require a finite escape radius greater than 1, or explicitly define and implement a different smoothing policy for other radii.

**Locations:** [python/src/heaton_life/fractal/escape_fields.py:44–48](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/escape_fields.py#L44); [python/src/heaton_life/fractal/engine.py:94–101](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/engine.py#L94).

### 06-07 — Animation accepts zero FPS and fails later during export

**Medium.** Animation accepts fps=0 without validation. Calling its HTML representation then raises ZeroDivisionError in GIF duration calculation. Negative FPS also maps to an unrelated positive minimum duration instead of being rejected.

**Suggested action:** Validate positive FPS when constructing an Animation so all export paths share the check.

**Locations:** [python/src/heaton_life/render/animate.py:21–26](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/animate.py#L21); [python/src/heaton_life/render/animate.py:36–37](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/animate.py#L36).

### 06-08 — PNG snapshot UI does not handle filesystem failures

**Medium.** save_png returns a boolean only for the no-frame case; disk errors propagate from PIL. _snapshot_dialog warns only when that boolean is false. A save to a nonexistent directory raised FileNotFoundError. Permission or full-disk failures therefore bypass the user-facing error path.

**Suggested action:** Catch expected image-write/OSError failures in the dialog and display the actual failure without reporting success.

**Locations:** [python/src/heaton_life/playground/app.py:224–240](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L224).

### 06-09 — Negative step counts change bookkeeping without valid evolution

**Medium.** Eight step implementations add n to generation without rejecting negative values. For the seven non-fractal implementations listed, range(n) performs no iterations but generation decreases. LifeLike.step(-1) left state unchanged and set generation to -1. FractalSim additionally moves its viewport backward. Elementary uses per-iteration increments and does not share the negative-generation effect.

**Suggested action:** Define and validate n >= 0 consistently at the public stepping boundary.

**Locations:** [python/src/heaton_life/ca/lifelike.py:109–116](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py#L109); [python/src/heaton_life/ca/cyclic.py:118–125](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/cyclic.py#L118); [python/src/heaton_life/ca/wireworld.py:119–126](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/wireworld.py#L119); [python/src/heaton_life/ca/mergelife.py:231–238](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py#L231); [python/src/heaton_life/lenia/base.py:66–73](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/base.py#L66); [python/src/heaton_life/rd/gray_scott.py:139–146](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/rd/gray_scott.py#L139); [python/src/heaton_life/boids/reynolds.py:196–203](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L196); [python/src/heaton_life/playground/fractal_sim.py:132–139](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L132).

## 7. Tests that repeat the implementation’s assumptions

**Total count: 5.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 07-01 | All full-window tests bypass production threading | Test gap | [python/tests/test_playground_smoke.py:28–31](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L28) |
| 07-02 | Hot-edit test proves immediate grid equality only | Test gap | [python/tests/test_playground_smoke.py:50–59](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L50) |
| 07-03 | Gallery-order test pins only selected positions | Test gap | [python/tests/test_mergelife_gallery.py:18–26](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_mergelife_gallery.py#L18) |
| 07-04 | Objective conformance summary bypasses the public score_genome reduction | Test gap | [python/tests/test_evolve_vectors.py:49–52](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_evolve_vectors.py#L49) |
| 07-05 | A test named for cyclic wraparound never exercises wraparound | Test gap | [python/tests/test_cyclic.py:30–39](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_cyclic.py#L30) |

### 07-01 — All full-window tests bypass production threading — top 3 example

**Test gap.** The shared window fixture explicitly constructs MainWindow(threaded=False), and no Python test constructs it with threading enabled. This gives useful deterministic synchronous coverage but cannot catch worker-thread shutdown, queued feedback, or backpressure ordering problems. It is an assumption-limited integration suite, not a claim that synchronous testing is itself bad.

**Suggested action:** Keep the fast synchronous tests and add a bounded real-thread lifecycle/queued-signal test.

**Locations:** [python/tests/test_playground_smoke.py:28–31](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L28); [python/src/heaton_life/playground/app.py:64–69](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L64).

[python/tests/test_playground_smoke.py:28–31](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L28)

```python
def window(app: QApplication) -> MainWindow:
    win = MainWindow(threaded=False)
    yield win
    win.close()
```

[python/src/heaton_life/playground/app.py:64–69](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L64)

```python
        if threaded:
            self._thread = QThread(self)
            self._engine.moveToThread(self._thread)
            self._thread.started.connect(self._engine.start)
            self._thread.start()
        else:
```

### 07-02 — Hot-edit test proves immediate grid equality only — top 3 example

**Test gap.** The test starts at generation zero, changes one LifeLike rule, and checks the immediate array. It never steps or resets afterward, so it passes despite the reset failure confirmed for all 10 non-fractal families in 10-01. It also cannot detect loss of prior generation/history.

**Suggested action:** Exercise an already-stepped simulation through hot edit, another step, and reset for every registered hot-edit family.

**Locations:** [python/tests/test_playground_smoke.py:50–59](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L50).

[python/tests/test_playground_smoke.py:50–59](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py#L50)

```python
def test_hot_param_change_preserves_state(window: MainWindow) -> None:
    engine = window._engine
    assert engine._sim is not None
    before = np.asarray(engine._sim.state).copy()
    values = {**window._form.values(), "rule": "B36/S23"}  # type: ignore[union-attr]
    window._on_params_edited(values)
    assert engine._sim is not None
    assert engine._sim.params.rule == "B36/S23"  # type: ignore[attr-defined]
    assert np.array_equal(np.asarray(engine._sim.state), before), "hot apply must keep the grid"

```

### 07-03 — Gallery-order test pins only selected positions — top 3 example

**Test gap.** The catalog and tests describe order as part of the cross-implementation contract, but test_gallery_matches_the_spec_table only checks the size, first name/rule, second name, and last name. Swapping two middle entries satisfies every catalog test; none compares the full ordered rule list.

**Suggested action:** Pin the complete ordered list of canonical rules against an independent expected list.

**Locations:** [python/tests/test_mergelife_gallery.py:18–26](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_mergelife_gallery.py#L18).

[python/tests/test_mergelife_gallery.py:18–26](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_mergelife_gallery.py#L18)

```python
def test_gallery_matches_the_spec_table() -> None:
    """Size and the two anchored positions the spec calls out."""
    assert len(MERGELIFE_GALLERY) == GALLERY_SIZE
    # Entry 1 is the paper's rule and the family default; entry 2 is the
    # engineered sibling that must sit beside its parent.
    assert MERGELIFE_GALLERY[0].name == "Red World (paper)"
    assert MERGELIFE_GALLERY[0].rule == "e542-5f79-9341-f31e-6c6b-7f08-8773-7068"
    assert MERGELIFE_GALLERY[1].name == "Cobalt Reef"
    assert MERGELIFE_GALLERY[-1].name == "Mood Ring"
```

### 07-04 — Objective conformance summary bypasses the public score_genome reduction

**Test gap.** The objective-vector test computes runs itself and checks np.array([runs[:,5].max(), runs[:,0].sum()]) against the stored score. It does not call score_genome for that expected summary. Existing public-wrapper tests use broad bounds/ranking/determinism rather than a pinned multi-cycle reduction, so a wrapper regression could pass the objective conformance path.

**Suggested action:** Also compare the public score_genome result to the stored multi-cycle summary using the vector’s exact inputs.

**Locations:** [python/tests/test_evolve_vectors.py:49–52](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_evolve_vectors.py#L49); [python/src/heaton_life/evolve/objective.py:227–246](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L227).

### 07-05 — A test named for cyclic wraparound never exercises wraparound

**Test gap.** test_wraps_from_last_state_to_zero advances the center from 2 to 3, then asserts that it stays 3 because no successor-zero neighbor exists. It never tests 3 -> 0. Golden vectors provide broader coverage, but the targeted unit test does not establish the behavior its name advertises.

**Suggested action:** Add a last-state center surrounded by enough zero neighbors and assert its transition to zero.

**Locations:** [python/tests/test_cyclic.py:30–39](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_cyclic.py#L30).

## 8. Mismatch with the surrounding repository

**Total count: 3.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 08-01 | Fractal animation duplicates the existing Field protocol | Style | [python/src/heaton_life/fractal/animate.py:14–17](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/animate.py#L14) |
| 08-02 | Playground fractal adapter defines a third equivalent render protocol | Style | [python/src/heaton_life/playground/fractal_sim.py:25–28](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L25) |
| 08-03 | Playground maintains a partial duplicate of the MergeLife gallery | Maintenance | [python/src/heaton_life/playground/registry.py:702–711](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L702) |

### 08-01 — Fractal animation duplicates the existing Field protocol — top 3 example

**Style.** _Renderable has the same render(size, viewport) -> float64 array contract already defined as core.protocols.Field. This creates a second name and maintenance site for the same interface.

**Suggested action:** Use the shared Field protocol.

**Locations:** [python/src/heaton_life/fractal/animate.py:14–17](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/animate.py#L14); [python/src/heaton_life/core/protocols.py:36–41](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L36).

[python/src/heaton_life/fractal/animate.py:14–17](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/animate.py#L14)

```python
class _Renderable(Protocol):
    def render(
        self, size: tuple[int, int], viewport: Viewport
    ) -> NDArray[np.float64]: ...
```

[python/src/heaton_life/core/protocols.py:36–41](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L36)

```python
class Field(Protocol):
    """A rendered field over the complex plane: fractals. No time evolution."""

    def render(self, size: tuple[int, int], viewport: Viewport) -> NDArray[np.float64]:
        """Render at (width, height) pixels; returns a 2-D float array for colormapping."""
        ...
```

### 08-02 — Playground fractal adapter defines a third equivalent render protocol — top 3 example

**Style.** _RenderField duplicates the same Field.render signature. Counting this separately from 08-01 is intentional: it is a second independently declared redundant interface.

**Suggested action:** Use Field; if optional render_and_counts capability needs typing, model that distinct capability separately.

**Locations:** [python/src/heaton_life/playground/fractal_sim.py:25–28](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L25); [python/src/heaton_life/core/protocols.py:36–41](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L36).

[python/src/heaton_life/playground/fractal_sim.py:25–28](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L25)

```python
class _RenderField(Protocol):
    def render(
        self, size: tuple[int, int], viewport: Viewport
    ) -> NDArray[np.float64]: ...
```

[python/src/heaton_life/core/protocols.py:36–41](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L36)

```python
class Field(Protocol):
    """A rendered field over the complex plane: fractals. No time evolution."""

    def render(self, size: tuple[int, int], viewport: Viewport) -> NDArray[np.float64]:
        """Render at (width, height) pixels; returns a 2-D float array for colormapping."""
        ...
```

### 08-03 — Playground maintains a partial duplicate of the MergeLife gallery — top 3 example

**Maintenance.** The public MERGELIFE_GALLERY has 15 named entries, but the playground registry hardcodes four rules and repeats raw hex strings as labels for three of them. Thus 11 catalog entries and most presentation names do not flow into this UI. The existing shared catalog can supply the preset mapping.

**Suggested action:** Build the playground’s MergeLife presets from MERGELIFE_GALLERY, or explicitly document why this UI offers a different curated subset.

**Locations:** [python/src/heaton_life/playground/registry.py:702–711](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L702); [python/src/heaton_life/ca/mergelife_gallery.py:37–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L37).

[python/src/heaton_life/playground/registry.py:702–711](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L702)

```python
            "Red World (paper)": {"rule": "e542-5f79-9341-f31e-6c6b-7f08-8773-7068"},
            "1c48-9004-8831-41be-2804-8f50-9901-db18": {
                "rule": "1c48-9004-8831-41be-2804-8f50-9901-db18"
            },
            "7e18-62ac-5c42-109e-45a1-9ff2-b7d8-64a1": {
                "rule": "7e18-62ac-5c42-109e-45a1-9ff2-b7d8-64a1"
            },
            "2152-9b71-abb7-162a-45ff-dd03-fe15-957e": {
                "rule": "2152-9b71-abb7-162a-45ff-dd03-fe15-957e"
            },
```

[python/src/heaton_life/ca/mergelife_gallery.py:37–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L37)

```python
MERGELIFE_GALLERY: tuple[FeaturedRule, ...] = (
    _featured(
        "e542-5f79-9341-f31e-6c6b-7f08-8773-7068",
        "Red World (paper)",
        "The 2017 paper's rule: blue-green colonies adrift on a churning red sea.",
    ),
    _featured(
```

## 9. Contradictions between code and explanation

**Total count: 9.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 09-01 | Backpressure promises a cap that forced publications bypass | Medium | [python/src/heaton_life/playground/engine.py:1–5](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L1) |
| 09-02 | Objective module describes a midpoint peak that the preserved formula does not implement | Documentation | [python/src/heaton_life/evolve/objective.py:14–18](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L14) |
| 09-03 | Fractal adapter module says step is a no-op, but it performs autozoom | Documentation | [python/src/heaton_life/playground/fractal_sim.py:1–7](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L1) |
| 09-04 | Wireworld helper claims a perimeter period that its own test disproves | Documentation | [python/src/heaton_life/ca/wireworld.py:43–46](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/wireworld.py#L43) |
| 09-05 | Seeding module’s universal draw-count claim excludes its own single strategy | Documentation | [python/src/heaton_life/init/seeding.py:1–6](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/seeding.py#L1) |
| 09-06 | pow10 comment incorrectly says in-domain inputs cannot be subnormal | Documentation | [python/src/heaton_life/core/pow10.py:40–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/pow10.py#L40) |
| 09-07 | Gallery description confuses hex digits with octets | Documentation | [python/src/heaton_life/ca/mergelife_gallery.py:3–7](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L3) |
| 09-08 | pow10 test documentation claims a missing F=256 recomputation | Documentation | [python/tests/test_pow10.py:1–4](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_pow10.py#L1) |
| 09-09 | Shared frame documentation overstates the unit-range guarantee | Documentation | [python/src/heaton_life/core/protocols.py:3–5](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L3) |

### 09-01 — Backpressure promises a cap that forced publications bypass — top 3 example

**Medium.** The module says at most two unacknowledged frames are in flight. _publish checks the cap only when force=False; load, edits, reset, single step, colormap changes, and painting use force=True. Loading once and taking five single steps without acknowledgments yielded pending=6. Normal timer publication is capped; the unconditional claim is false.

**Suggested action:** Coalesce forced updates or enforce a genuine cap; if exceptions are intentional, document the weaker guarantee.

**Locations:** [python/src/heaton_life/playground/engine.py:1–5](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L1); [python/src/heaton_life/playground/engine.py:197–206](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L197).

[python/src/heaton_life/playground/engine.py:1–5](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L1)

```python
"""Simulation engine. Lives on a worker QThread; the GUI talks to it via queued signals.

Backpressure: at most two unacknowledged frames are in flight; if the GUI falls behind,
the engine keeps stepping but skips emitting until the canvas acks (`frame_shown`).
"""
```

[python/src/heaton_life/playground/engine.py:197–206](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L197)

```python
    def _publish(self, force: bool = False) -> None:
        if self._sim is None:
            return
        if not force and self._pending >= MAX_PENDING:
            return
        rgb = apply_colormap(self._sim.frame(), self._lut)
        self._pending += 1
        self.frame_ready.emit(rgb, self.generation)
        overlay_fn = getattr(self._sim, "overlay", None)
        self.overlay_ready.emit(overlay_fn() if callable(overlay_fn) else None)
```

### 09-02 — Objective module describes a midpoint peak that the preserved formula does not implement — top 3 example

**Documentation.** The module says the contribution rises to weight at the interval midpoint. _score_stats deliberately uses (max-min)/2, exactly as documented in spec/evolve.md, rather than min+(max-min)/2. For min=10, max=20, weight=10, actual=15, the implementation yields -10, not 10. The implementation’s local comment correctly explains this compatibility quirk.

**Suggested action:** Correct the module description. Preserve the spec-pinned arithmetic.

**Locations:** [python/src/heaton_life/evolve/objective.py:14–18](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L14); [python/src/heaton_life/evolve/objective.py:215–224](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L215).

[python/src/heaton_life/evolve/objective.py:14–18](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L14)

```python
Each objective rule scores one statistic against [min, max]: inside the range the
contribution rises to `weight` at the midpoint; outside it is the flat penalty
`min_weight` / `max_weight`. The reference tracks statistics on the *merged*
(grayscale) lattice of the previous two generations; this port reproduces that
bookkeeping exactly, including its one-generation lag.
```

[python/src/heaton_life/evolve/objective.py:215–224](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py#L215)

```python
        ideal = span / 2
        if actual < rule.min:
            adjust = rule.min_weight
        elif actual > rule.max:
            adjust = rule.max_weight
        else:
            adjust = ((span / 2) - abs(actual - ideal)) / (span / 2)
            adjust *= rule.weight
        score += adjust
    return score
```

### 09-03 — Fractal adapter module says step is a no-op, but it performs autozoom — top 3 example

**Documentation.** The file-level description says step() is a no-op. The class documentation and current implementation instead change center/zoom and generation. This is stale documentation, not a missing implementation.

**Suggested action:** Update the module description to match autozoom behavior.

**Locations:** [python/src/heaton_life/playground/fractal_sim.py:1–7](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L1); [python/src/heaton_life/playground/fractal_sim.py:132–140](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L132).

[python/src/heaton_life/playground/fractal_sim.py:1–7](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L1)

```python
"""Playground adapter: fractal Fields exposed through the Simulation protocol.

A fractal doesn't step — step() is a no-op and frame() lazily renders the current
params (viewport lives in the params so the auto-generated form edits it). Click
and wheel zoom arrive through the paint path and return a *new* sim, which the
engine swaps in and reports back so the form stays in sync.
"""
```

[python/src/heaton_life/playground/fractal_sim.py:132–140](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L132)

```python
    def step(self, n: int = 1) -> None:
        self._generation += n
        p: Any = self.params
        old_zoom = float(p.zoom_log10)
        if old_zoom >= self.zoom_max:
            return
        new_zoom = min(old_zoom + AUTOZOOM_ZOOM_PER_STEP * n, self.zoom_max)
        target = self._find_target()
        if target is None:  # nothing non-black to chase: hold center, keep zooming
```

### 09-04 — Wireworld helper claims a perimeter period that its own test disproves

**Documentation.** clock_loop documents period = perimeter. Moore-neighborhood corner cutting changes that period; a 16x16 grid with default margin has perimeter 44 and a measured attractor period of 40. test_clock_loop_is_periodic already comments on the corner-cutting behavior.

**Suggested action:** Remove the exact perimeter claim or describe the actual attractor behavior.

**Locations:** [python/src/heaton_life/ca/wireworld.py:43–46](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/wireworld.py#L43); [python/tests/test_wireworld.py:40–44](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_wireworld.py#L40).

### 09-05 — Seeding module’s universal draw-count claim excludes its own single strategy

**Documentation.** The module says every strategy consumes width*height PCG32 draws. single() consumes none and its own docstring says so. The algorithm is correct; the universal wording is not.

**Suggested action:** Limit the module-level claim to the randomized soup/blob strategies.

**Locations:** [python/src/heaton_life/init/seeding.py:1–6](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/seeding.py#L1); [python/src/heaton_life/init/seeding.py:46–51](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/seeding.py#L46).

### 09-06 — pow10 comment incorrectly says in-domain inputs cannot be subnormal

**Documentation.** The decomposition comment says "|x| <= 300 never is" subnormal. For example 5e-324 is a finite subnormal input inside that domain. The branch correctly handles subnormal inputs; only the explanation is wrong. The normal-result guarantee concerns 10**x, not x.

**Suggested action:** Correct the comment; retain the subnormal decomposition branch.

**Locations:** [python/src/heaton_life/core/pow10.py:40–43](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/pow10.py#L40).

### 09-07 — Gallery description confuses hex digits with octets

**Documentation.** The module calls a MergeLife rule "32 raw octets". Its 32 hex digits encode 16 octets, arranged as eight two-byte subrules. This misstates the format size.

**Suggested action:** Say 32 hex digits or 16 octets.

**Locations:** [python/src/heaton_life/ca/mergelife_gallery.py:3–7](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py#L3).

### 09-08 — pow10 test documentation claims a missing F=256 recomputation

**Documentation.** The test module says an F=256 recomputation guards the algorithm. The complete 58-line module contains known-answer, integer-power, domain, and mpmath-sweep tests; no F=256 recomputation exists elsewhere in the Python tests.

**Suggested action:** Remove the unsupported coverage claim or add the independently implemented check if useful.

**Locations:** [python/tests/test_pow10.py:1–4](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_pow10.py#L1).

### 09-09 — Shared frame documentation overstates the unit-range guarantee

**Documentation.** core.protocols says float frames are always in [0,1]. FlowLenia inherits LeniaBase.frame, which returns raw mass; a normal 64x64 default Flow run reached a frame maximum of 2.171674 after 100 steps. spec/render.md defines Lenia frames as state and the colormap clips them, so this is a shared-documentation mismatch, not grounds to alter mass-conserving state.

**Suggested action:** Document raw nonnegative Flow mass and render-layer clipping, or deliberately specify a distinct frame transform before changing implementation.

**Locations:** [python/src/heaton_life/core/protocols.py:3–5](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py#L3); [python/src/heaton_life/lenia/base.py:102–103](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/base.py#L102); [python/src/heaton_life/lenia/flow.py:108–108](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/flow.py#L108).

## 10. Local correctness without system understanding

**Total count: 9.**

| ID | Finding | Classification | Primary location |
|---|---|---|---|
| 10-01 | Hot edits replace replay parameters with array-init parameters | High | [python/src/heaton_life/playground/engine.py:186–191](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L186) |
| 10-02 | 3D boid overlay reads z and vx as velocity components | High | [python/src/heaton_life/playground/canvas.py:98–105](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/canvas.py#L98) |
| 10-03 | PNG decoder checks PIL mode but not the required file format or bit depth | High | [python/src/heaton_life/init/png_io.py:24–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/png_io.py#L24) |
| 10-04 | Fractal evolution depends on rendering and timer batching | Medium | [python/src/heaton_life/playground/fractal_sim.py:132–156](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L132) |
| 10-05 | FractalSim.reset does not restore its initial viewport | Medium | [python/src/heaton_life/playground/fractal_sim.py:178–180](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L178) |
| 10-06 | Window close proceeds even when the worker has not stopped | High risk | [python/src/heaton_life/playground/app.py:264–270](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L264) |
| 10-07 | Evolver can exceed its advertised evaluation limit | Medium | [python/src/heaton_life/evolve/ga.py:135–150](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/ga.py#L135) |
| 10-08 | Default presets retain old values instead of restoring defaults | Medium | [python/src/heaton_life/playground/app.py:190–203](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L190) |
| 10-09 | Mutable cached reference orbits can contaminate later deterministic renders | Medium | [python/src/heaton_life/core/bignum.py:28–39](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/bignum.py#L28) |

### 10-01 — Hot edits replace replay parameters with array-init parameters — top 3 example

**High.** All 10 non-fractal hot_apply callbacks construct a new simulation from the current array. Construction resets generation to zero and changes sim.params.init to "array". On the next step, _sync_params_from_sim overwrites the engine’s replay params with those internal construction params. Reset subsequently rebuilds via from_params, which rejects init="array". Reproduced for every family listed below. Elementary also discards its diagram history. LifeLike, Elementary, and Cyclic callbacks omit some original seeding settings, so the feedback can overwrite those too. The immediate grid-copy operation is locally reasonable; the parameter/replay protocol makes it wrong.

**Suggested action:** Provide a supported hot-update API preserving generation, history, and replay configuration, and restrict automatic parameter feedback to simulations intentionally evolving those parameters.

**Locations:** [python/src/heaton_life/playground/engine.py:186–191](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L186); [python/src/heaton_life/playground/registry.py:101–112](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L101); [python/src/heaton_life/playground/registry.py:157–162](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L157); [python/src/heaton_life/playground/registry.py:198–203](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L198); [python/src/heaton_life/playground/registry.py:247–252](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L247); [python/src/heaton_life/playground/registry.py:289–294](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L289); [python/src/heaton_life/playground/registry.py:319–324](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L319); [python/src/heaton_life/playground/registry.py:400–405](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L400); [python/src/heaton_life/playground/registry.py:410–415](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L410); [python/src/heaton_life/playground/registry.py:420–425](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L420); [python/src/heaton_life/playground/registry.py:497–502](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L497); [python/src/heaton_life/playground/engine.py:104–114](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L104).

[python/src/heaton_life/playground/registry.py:101–112](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py#L101)

```python
def _hot_lifelike(sim: Simulation, params: Params) -> Simulation:
    assert isinstance(params, LifeLikeParams)
    boundary: Boundary = "dead" if params.boundary == "dead" else "torus"
    return LifeLike(
        params.rule,
        size=(params.width, params.height),
        init=np.asarray(sim.state, dtype=np.uint8),
        boundary=boundary,
    )


def _validate_lifelike(params: Params) -> tuple[str, str] | None:
```

[python/src/heaton_life/playground/engine.py:186–191](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L186)

```python
    def _sync_params_from_sim(self) -> None:
        """Sims that advance their own params (fractal autozoom) get echoed to the form."""
        sim_params = getattr(self._sim, "params", None)
        if sim_params is not None and sim_params != self._params:
            self._params = sim_params
            self.params_updated.emit(sim_params)
```

[python/src/heaton_life/playground/engine.py:104–114](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L104)

```python
    def reset(self) -> None:
        """Rebuild from current params — same seed, same run (determinism on display)."""
        if self._family is None or self._params is None:
            return
        try:
            self._sim = self._family.build(self._params)
        except (ValueError, TypeError) as exc:
            self.error.emit(str(exc))
            return
        self._reset_stats()
        self._publish(force=True)
```

### 10-02 — 3D boid overlay reads z and vx as velocity components — top 3 example

**High.** Canvas computes atan2(points[:,3], points[:,2]) for every overlay. In 3D the layout is [x,y,z,vx,vy,vz], and the payload includes dimensions=3. A boid [10,10,40,0,1,0] should point at 90 degrees in the x/y projection, but the canvas computes 0 degrees. The core 3D simulation and raster frame tests do not exercise this UI path.

**Suggested action:** Use the payload dimension to index vx and vy: columns d and d+1.

**Locations:** [python/src/heaton_life/playground/canvas.py:98–105](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/canvas.py#L98); [python/src/heaton_life/boids/reynolds.py:248–254](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L248).

[python/src/heaton_life/playground/canvas.py:98–105](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/canvas.py#L98)

```python
        heading = np.arctan2(points[:, 3], points[:, 2])
        size = max(2.2 * sx, 3.0)
        nose_x = cx + np.cos(heading) * size
        nose_y = cy + np.sin(heading) * size
        left_x = cx + np.cos(heading + 2.5) * size * 0.7
        left_y = cy + np.sin(heading + 2.5) * size * 0.7
        right_x = cx + np.cos(heading - 2.5) * size * 0.7
        right_y = cy + np.sin(heading - 2.5) * size * 0.7
```

[python/src/heaton_life/boids/reynolds.py:248–254](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py#L248)

```python
    def overlay(self) -> dict[str, object]:
        """Raw point cloud for vector rendering (playground triangles)."""
        return {
            "points": self._state.copy(),
            "world": (self.params.width, self.params.height),
            "dimensions": self.params.dimensions,
        }
```

### 10-03 — PNG decoder checks PIL mode but not the required file format or bit depth — top 3 example

**High.** PIL mode RGB is insufficient to enforce spec/png-io.md. The public PNG decoder accepted an RGB JPEG. It also accepted a handcrafted valid 16-bit RGB PNG and reduced samples 0x1234/0x5678/0x9abc to [18,86,154], silently losing low bytes. The spec requires non-PNG and 16-bit input rejection. These are two manifestations of one incomplete format-validation boundary.

**Suggested action:** Validate PNG identity and original IHDR bit depth/color type before relying on PIL’s decoded mode; add independent rejection fixtures.

**Locations:** [python/src/heaton_life/init/png_io.py:24–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/png_io.py#L24).

[python/src/heaton_life/init/png_io.py:24–34](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/png_io.py#L24)

```python
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            if image.mode not in ("RGB", "RGBA"):
                raise ValueError(
                    f"unsupported PNG mode {image.mode!r}: need 8-bit RGB or RGBA"
                )
            rgb = np.asarray(image)[:, :, :3]
    except (UnidentifiedImageError, OSError, SyntaxError) as error:
        raise ValueError(f"not a PNG: {error}") from error
    height, width = rgb.shape[0], rgb.shape[1]
    if width % scale or height % scale:
```

### 10-04 — Fractal evolution depends on rendering and timer batching

**Medium.** step() chooses its target from _counts, populated only by frame(). Identical initial params followed by frame(); step() versus step() gave different centers. step(2) also differs from two step/frame cycles: the batch applies one drift while separate steps retarget and drift twice. SimEngine deliberately skips publication under backpressure, so GUI delivery and speed batching influence the navigation trajectory. This affects playground autozoom, not the core static fractal conformance vectors.

**Suggested action:** Make each logical autozoom step derive its required target independently of presentation, or explicitly define autozoom as a frame-driven navigation feature outside the Simulation stepping contract.

**Locations:** [python/src/heaton_life/playground/fractal_sim.py:132–156](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L132); [python/src/heaton_life/playground/fractal_sim.py:190–199](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L190); [python/src/heaton_life/playground/engine.py:174–178](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L174); [python/src/heaton_life/playground/engine.py:200–202](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L200).

### 10-05 — FractalSim.reset does not restore its initial viewport

**Medium.** After frame(); step(); reset(), generation is zero but params still contain the evolved center and zoom; _counts also survives. The adapter presents the same reset interface as the replayable simulations but does not restore initial configuration. The main window rebuilds on Reset, so this finding specifically concerns direct use of the adapter’s reset method.

**Suggested action:** Store the initial parameters and restore them, clearing frame and targeting caches, or document and expose a separate cache-reset operation.

**Locations:** [python/src/heaton_life/playground/fractal_sim.py:178–180](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L178); [python/src/heaton_life/playground/fractal_sim.py:124–130](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py#L124).

### 10-06 — Window close proceeds even when the worker has not stopped

**High risk.** closeEvent asks the worker to stop, calls quit(), waits only 2000 ms, ignores the wait result, and then permits closing. A long step/render can still be running because queued shutdown cannot execute until the current operation returns. This is a code-confirmed lifecycle risk, not a reproduced native crash; long-render shutdown was not stress-tested.

**Suggested action:** Coordinate completion/cancellation and defer destruction until the worker has actually finished; handle timeout explicitly.

**Locations:** [python/src/heaton_life/playground/app.py:264–270](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L264); [python/src/heaton_life/playground/engine.py:50–52](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py#L50).

### 10-07 — Evolver can exceed its advertised evaluation limit

**Medium.** The run loop checks max_evals before crossover, then admits both children without rechecking the budget. A real run with population_size=2, crossover_rate=1, eval_cycles=1, max_steps=2, size=(8,8), seed=0 and run(3) finished with evals=4. This can be costly at production scoring sizes.

**Suggested action:** Enforce remaining evaluation capacity inside the child-admission loop; coordinate any change with the spec and existing vector contract.

**Locations:** [python/src/heaton_life/evolve/ga.py:135–150](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/ga.py#L135).

### 10-08 — Default presets retain old values instead of restoring defaults

**Medium.** _on_preset writes only overrides into the existing form, then merges defaults with all current form values. Current values win, making empty presets (Home, Standard, Flocking, etc.) effectively reseed/re-render the old settings. Setting Classic Lenia mu to 0.8 and selecting Standard soup left mu=0.8 rather than the default 0.15. The registry test constructs defaults|overrides and therefore tests different semantics from the UI.

**Suggested action:** Construct preset params from defaults plus overrides, then update the whole form from those params, or clearly define a separate partial-preset concept.

**Locations:** [python/src/heaton_life/playground/app.py:190–203](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py#L190); [python/tests/test_playground_model.py:25–30](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_model.py#L25).

### 10-09 — Mutable cached reference orbits can contaminate later deterministic renders

**Medium.** reference_orbit is LRU-cached and returns the same writable ndarray to callers. Mutating a returned orbit sample changed the next result for identical arguments to 123+0j. Escape-field rendering consumes this cache too. Internal consumers currently read it, so corruption requires a caller to modify the array, but the helper neither protects nor documents immutable ownership.

**Suggested action:** Return a protected read-only orbit or separate cached internal storage from caller-owned arrays.

**Locations:** [python/src/heaton_life/core/bignum.py:28–39](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/bignum.py#L28); [python/src/heaton_life/core/bignum.py:47–49](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/bignum.py#L47); [python/src/heaton_life/fractal/escape_fields.py:115–121](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/escape_fields.py#L115).

## Verification and interpretation

Commands ran from the Python directory, using its existing virtual environment:

```text
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q
353 passed in 4.90s

.venv/bin/ruff check src tests tools
All checks passed!

.venv/bin/mypy
Success: no issues found in 60 source files
```

Targeted probes called the real Python implementations, with small inputs and offscreen Qt. The paint-error probe replaced only its local engine callback to demonstrate exception handling. The 3D-heading probe evaluated the exact canvas expression against a known six-column state; it did not perform a screenshot comparison. PNG probes used an actual JPEG and an independently constructed 16-bit PNG. The mutable-orbit probe restored its modified sample afterward. No vector generator was executed.

The [reproduction script](python-ai-pattern-audit-probes.py) and [captured output](python-ai-pattern-audit-results.txt) are included beside this report. Run the script from this checkout using:

```bash
cd /Users/jeff/projects/heaton-life/python
QT_QPA_PLATFORM=offscreen .venv/bin/python ../docs/audits/python-ai-pattern-audit-probes.py
```

The probes demonstrate observations rather than serving as permanent regression tests; some access private state to make engine behavior visible. The raw output contains `radius_one_render_finite: True`: that is not a clean bill of health. The later `escape_radius_one_smooth: [-inf]` shows why the rendered frame’s finiteness conceals invalid intermediate values.

No existing algorithm compatibility quirk was classified as an implementation defect just because it looks unusual. In particular, preserve the objective scoring offset, NumPy operation ordering, PCG32 draw streams, and integer pow10 implementation when addressing documentation. Any intended library behavior change should follow the repository’s spec/vector parity protocol; this audit deliberately made no changes to those contracts.

## Reviewed-file inventory

The following inventory records every reviewed Python file and its SHA-256 prefix at audit time, excluding the audit artifacts themselves.

| File | Lines | SHA-256 prefix |
|---|---:|---|

| [python/src/heaton_life/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/__init__.py) | 31 | `fdf23ebe025c77ad` |
| [python/src/heaton_life/boids/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/__init__.py) | 5 | `d2441c94462288b6` |
| [python/src/heaton_life/boids/reynolds.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/boids/reynolds.py) | 319 | `ae1af22961040078` |
| [python/src/heaton_life/ca/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/__init__.py) | 32 | `7f33cfb2659bf617` |
| [python/src/heaton_life/ca/cyclic.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/cyclic.py) | 150 | `78fc602f932f2f8a` |
| [python/src/heaton_life/ca/elementary.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/elementary.py) | 138 | `3f489cad0648b79d` |
| [python/src/heaton_life/ca/lifelike.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/lifelike.py) | 135 | `184cc4836a7c6362` |
| [python/src/heaton_life/ca/mergelife.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife.py) | 297 | `cfa43b3e738eeaa3` |
| [python/src/heaton_life/ca/mergelife_gallery.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/mergelife_gallery.py) | 113 | `305d34aec49fc2ed` |
| [python/src/heaton_life/ca/rulestring.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/rulestring.py) | 36 | `e123e05aa2c455b0` |
| [python/src/heaton_life/ca/wireworld.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/ca/wireworld.py) | 152 | `e9efb7f6f7d710c8` |
| [python/src/heaton_life/conformance.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/conformance.py) | 225 | `ab17bbf2a131aeb9` |
| [python/src/heaton_life/core/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/__init__.py) | 17 | `2e17aeee6c1c0ab4` |
| [python/src/heaton_life/core/bignum.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/bignum.py) | 112 | `ccbaf4d7da2a6e51` |
| [python/src/heaton_life/core/fftconv.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/fftconv.py) | 24 | `aefff87137cc67d9` |
| [python/src/heaton_life/core/neighbors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/neighbors.py) | 30 | `17e4eb2110df276b` |
| [python/src/heaton_life/core/params.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/params.py) | 53 | `22badb0b2848301c` |
| [python/src/heaton_life/core/pow10.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/pow10.py) | 83 | `8bcd31e0847edd78` |
| [python/src/heaton_life/core/protocols.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/protocols.py) | 41 | `83e8a089eb178262` |
| [python/src/heaton_life/core/rng.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/rng.py) | 39 | `15c735504282f843` |
| [python/src/heaton_life/core/stencil.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/stencil.py) | 27 | `c462f85d2bc4c9de` |
| [python/src/heaton_life/core/viewport.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/core/viewport.py) | 79 | `03e9b287c64fcc05` |
| [python/src/heaton_life/evolve/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/__init__.py) | 25 | `57f6df29fac4d662` |
| [python/src/heaton_life/evolve/ga.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/ga.py) | 151 | `2735e0b405d6d298` |
| [python/src/heaton_life/evolve/objective.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/evolve/objective.py) | 246 | `1389a83ba5a0d13b` |
| [python/src/heaton_life/fractal/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/__init__.py) | 27 | `67a357e84e4a0f05` |
| [python/src/heaton_life/fractal/animate.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/animate.py) | 39 | `82c9f3b80ae53cfc` |
| [python/src/heaton_life/fractal/engine.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/engine.py) | 122 | `af5643bf8e7bf86c` |
| [python/src/heaton_life/fractal/escape_fields.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/escape_fields.py) | 187 | `0f72a9d18821d571` |
| [python/src/heaton_life/fractal/newton.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/newton.py) | 103 | `43c3ef82afdcb049` |
| [python/src/heaton_life/fractal/perturbation.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/fractal/perturbation.py) | 124 | `66620cef185b7c2d` |
| [python/src/heaton_life/init/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/__init__.py) | 27 | `c87d1a831ad8b8fe` |
| [python/src/heaton_life/init/builtins.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/builtins.py) | 81 | `1825549093ecdf05` |
| [python/src/heaton_life/init/patterns.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/patterns.py) | 122 | `f18430aef3ab4486` |
| [python/src/heaton_life/init/png_io.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/png_io.py) | 48 | `eeead0b30c87001c` |
| [python/src/heaton_life/init/rle.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/rle.py) | 148 | `69e9716d2eab00ca` |
| [python/src/heaton_life/init/seeding.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/init/seeding.py) | 51 | `e1b1489e5058eb68` |
| [python/src/heaton_life/lenia/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/__init__.py) | 16 | `6d9394708d1185eb` |
| [python/src/heaton_life/lenia/asymptotic.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/asymptotic.py) | 63 | `12ac7ec0f7a8d882` |
| [python/src/heaton_life/lenia/base.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/base.py) | 141 | `39ff931ffdcae506` |
| [python/src/heaton_life/lenia/classic.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/classic.py) | 59 | `eaefa97c6828354e` |
| [python/src/heaton_life/lenia/flow.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/flow.py) | 131 | `a92131a0b3facf85` |
| [python/src/heaton_life/lenia/kernels.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/lenia/kernels.py) | 37 | `15ad97ab3f696645` |
| [python/src/heaton_life/playground/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/__init__.py) | 20 | `9114165ec02976bc` |
| [python/src/heaton_life/playground/__main__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/__main__.py) | 4 | `fbb1042f2756b8ba` |
| [python/src/heaton_life/playground/app.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/app.py) | 278 | `450a5e14532355c5` |
| [python/src/heaton_life/playground/canvas.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/canvas.py) | 175 | `25bc2089ec372cf8` |
| [python/src/heaton_life/playground/engine.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/engine.py) | 206 | `9a5654521a687e32` |
| [python/src/heaton_life/playground/fractal_sim.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/fractal_sim.py) | 246 | `8f770a053e1021ca` |
| [python/src/heaton_life/playground/model.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/model.py) | 68 | `13c621432cb95d99` |
| [python/src/heaton_life/playground/param_form.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/param_form.py) | 155 | `92310a35d293ed27` |
| [python/src/heaton_life/playground/registry.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/registry.py) | 715 | `88280cbccd67ca91` |
| [python/src/heaton_life/playground/transport.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/playground/transport.py) | 118 | `78d24249dc97e4ed` |
| [python/src/heaton_life/rd/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/rd/__init__.py) | 5 | `ee0713c85be006d4` |
| [python/src/heaton_life/rd/gray_scott.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/rd/gray_scott.py) | 184 | `76e236d82eaea4f0` |
| [python/src/heaton_life/render/__init__.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/__init__.py) | 7 | `7a7c0679e567ca40` |
| [python/src/heaton_life/render/animate.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/animate.py) | 101 | `428882f1ea08827c` |
| [python/src/heaton_life/render/colormap.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/colormap.py) | 65 | `89c7ea9dbcae5645` |
| [python/src/heaton_life/render/image.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/render/image.py) | 22 | `c4effbbb5dbe593d` |
| [python/src/heaton_life/version.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/src/heaton_life/version.py) | 5 | `3c7604acaffcfa53` |
| [python/tests/test_boids.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_boids.py) | 262 | `8d1fbec23158850e` |
| [python/tests/test_builtin_patterns.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_builtin_patterns.py) | 124 | `0e741c757fe55d3f` |
| [python/tests/test_clear_rect.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_clear_rect.py) | 99 | `ab34b7327f2f7308` |
| [python/tests/test_cyclic.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_cyclic.py) | 71 | `503b6d7bb9aba3ec` |
| [python/tests/test_elementary.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_elementary.py) | 62 | `53b1c0d7c46ef7e7` |
| [python/tests/test_evolve.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_evolve.py) | 118 | `1d9fdc02735d7f6b` |
| [python/tests/test_evolve_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_evolve_vectors.py) | 85 | `516df0647de2c6f1` |
| [python/tests/test_fractal.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_fractal.py) | 152 | `857e9c13bd10e274` |
| [python/tests/test_fractal_sim.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_fractal_sim.py) | 70 | `9f05183ab68b5b40` |
| [python/tests/test_fractal_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_fractal_vectors.py) | 82 | `0e2b98bd8d7aee1e` |
| [python/tests/test_grayscott.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_grayscott.py) | 65 | `eedcd2514229d863` |
| [python/tests/test_lenia.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_lenia.py) | 94 | `006ddc481b18864e` |
| [python/tests/test_lifelike.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_lifelike.py) | 98 | `aed8a7ace1af75ce` |
| [python/tests/test_mergelife.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_mergelife.py) | 158 | `f4e28c37c02d6440` |
| [python/tests/test_mergelife_gallery.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_mergelife_gallery.py) | 70 | `03c2101e54afb2c2` |
| [python/tests/test_params.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_params.py) | 26 | `68655dc03d8e0fad` |
| [python/tests/test_pattern_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_pattern_vectors.py) | 59 | `49f7703f49e38d5b` |
| [python/tests/test_patterns.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_patterns.py) | 110 | `47c53759d5203f8a` |
| [python/tests/test_playground_model.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_model.py) | 38 | `470583c4b7830624` |
| [python/tests/test_playground_smoke.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_playground_smoke.py) | 261 | `62e37df0257cea09` |
| [python/tests/test_png_io.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_png_io.py) | 32 | `62316f1f20402aa4` |
| [python/tests/test_png_io_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_png_io_vectors.py) | 30 | `e3293f8f0b2a75ef` |
| [python/tests/test_pow10.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_pow10.py) | 58 | `be3506eef4b69eb8` |
| [python/tests/test_render.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_render.py) | 69 | `5a7e6f1774886df0` |
| [python/tests/test_render_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_render_vectors.py) | 109 | `24b0ade13b2badcf` |
| [python/tests/test_rle.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_rle.py) | 50 | `3ee393638d746261` |
| [python/tests/test_rng.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_rng.py) | 39 | `81f0fbffeec3cad3` |
| [python/tests/test_rulestring.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_rulestring.py) | 33 | `63982673381855e3` |
| [python/tests/test_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_vectors.py) | 57 | `07db20f1f66e2274` |
| [python/tests/test_viewport.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_viewport.py) | 59 | `73ad43b916d91ed9` |
| [python/tests/test_wireworld.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tests/test_wireworld.py) | 61 | `28b02f599a487382` |
| [python/tools/gen_gallery.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tools/gen_gallery.py) | 113 | `81d27ebcf95888a6` |
| [python/tools/gen_vectors.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tools/gen_vectors.py) | 902 | `fbaa0b7262158012` |
| [python/tools/score_rules.py](https://github.com/jeffheaton/heaton-life/blob/5b9c23b648425ab67ef699826a15da43f3c0e608/python/tools/score_rules.py) | 86 | `497832e1a6e6e792` |
