# Parorbium dividuus pedes (O4dp)

Bert Chan's [catalog and license](../../../python/src/heaton_life/lenia/data/)
provide row 22, counting headings from zero. See the
[specification](../../../spec/lenia-catalog.md) for the codec and stable ID.
Keep this independent fixture out of the Heaton-Life vector generator.

To reproduce it, use the unmodified [Board and Automaton classes](https://github.com/Chakazul/Lenia/blob/adfc542939266de7f4bb7ebb552e8499701ee107/Python/LeniaNDKC.py#L75-L504)
on NumPy CPU with two dimensions, one channel, one kernel and size 256 × 256.
Decode the original row with `Board.from_data`. The 54 rows of 79 decoded
bytes form `crop.u8` in row-major order. Copy the parsed parameters to a
blank board, call `board.add(part)` with centered placement and construct
`Automaton(board)`. Keep the catalog radius, hard clipping and continuous
values. Disable noise, display scaling and transformations.

Save the complete field before the first update and after 1 and 10 calls
to `calc_once()` as headerless row-major little-endian float64. Compare the
start exactly and use the absolute tolerance in `params.json` for updates.
At generation 1 the mass is about 440.22194 and 1,187 cells exceed 0.05.
