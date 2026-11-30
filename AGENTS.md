# Working with Open_Serdes

Use the headless simulator for parameter sweeps, link comparisons, and source-resolved receiver noise budgets. From a checkout, install with `python -m pip install -e .`. A released wheel and a runnable notebook are linked in the [README](README.md).

## Run and interpret a case

```sh
python -m open_serdes --config examples/112gbd.json --modulation PAM8 --json
python -m unittest discover -s tests -v
```

The CLI writes one JSON object to stdout on success. Save the input and the returned `link`, `receiver`, and `board` sections alongside the software version to reproduce a run. The config format is illustrated in [the 112 GBd example](examples/112gbd.json).

- Use `nyquist_il_db` for positive channel insertion loss at half the symbol rate.
- Use `noise[source].decision_rms_mv` for measured source RMS after equalization. Use `predicted_penalty_db` where available to compare against an equal-cursor gain stage.
- Compare `bit_errors` with `bits_counted` and `symbol_errors` with `symbols_counted`. An observed zero is scoped to the simulated record. PAM6 provides SER and returns `null` for payload BER.
- Keep the seed, record length, symbol rate, and voltage swing fixed when isolating a parameter. See [model and validation notes](docs/model.md) for assumptions and units.

## Source map

| Question | Entry point |
|---|---|
| Which material parameters set channel loss? | [Board and channel presets](open_serdes/channel.py) |
| Where are noise sources filtered and FFE coefficients designed? | [Receiver model](open_serdes/receiver.py) |
| How are symbols generated, detected, and counted? | [Link simulation](open_serdes/simulation.py) |
| Which physical limits have regression tests? | [Model tests](tests/test_models.py) |
