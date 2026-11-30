# Open_Serdes

Open_Serdes is a Python behavioral simulator for NRZ, PAM4, PAM6, and PAM8 electrical links. It follows a differential voltage waveform from the transmitter to the slicer and tracks how CTLE, VGA, and ADC errors propagate through the receiver FFE.

## Try a link experiment

How much noise does a receiver equalizer add as a PCB trace gets longer? At 56 GBd PAM4, extending the example FR-4 trace from 10 cm to 20 cm raises the white-noise FFE penalty from 1.87 dB to 8.04 dB. Run the notebook to reproduce the sweep, then change the board or ADC resolution. The example extrapolates laminate properties from 10 GHz.

[Run in Google Colab](https://colab.research.google.com/github/dd-catalyst/Open_Serdes/blob/v0.3.0/examples/ffe_noise.ipynb) · [Read the notebook on GitHub](examples/ffe_noise.ipynb) · [Model assumptions](docs/model.md)

For a headless run, install the Python wheel from the GitHub release and write the result to JSON.

```sh
python -m pip install https://github.com/dd-catalyst/Open_Serdes/releases/download/v0.3.0/open_serdes-0.3.0-py3-none-any.whl
python -m open_serdes --modulation PAM4 --length-m 0.10 --json > result.json
```

The default run should yield approximately `13.76` for `nyquist_il_db` and `1.87` for `ffe_white_penalty_db`. The `noise` object gives each source's ADC and post-FFE RMS voltage. The [agent guide](AGENTS.md) lists the configuration, model entry points, and verification commands.

## Interactive simulator

![Interactive TX to DSP signal path with CTLE controls and a 56 GBd PAM8 simulation](docs/desktop-simulator.png)

Install the desktop extra and launch the GUI from the repository root. Desktop mode uses Tk and Matplotlib. On systems where Tk is packaged separately, install the Tk support for your Python interpreter.

```sh
python -m pip install -e ".[gui]"
python -m open_serdes --gui
```

Select a block in the **TX → Channel → CTLE → VGA → ADC → DSP** diagram to open its parameters. Drag a slider for a quick adjustment or type an exact value. Edits persist as you move between blocks. The diagram shows the current settings. Select **Run simulation** to update the plots. With the diagram focused, the left and right arrow keys select adjacent stages.

| Block | Controls |
|---|---|
| TX | Modulation, symbol rate, swing, bandwidth, record length, oversampling, and seed |
| Channel | Trace length, board preset, dielectric constant, loss tangent, and copper loss |
| CTLE | Zero, pole, bandwidth, and input-referred noise |
| VGA | Gain, bandwidth, and input-referred noise |
| ADC | Resolution, full scale, thermal noise, aperture jitter, and tracking bandwidth |
| DSP | RX FFE precursor and postcursor tap counts |

The analog eye at the ADC input includes CTLE and VGA noise. The post-FFE histogram also includes sampled ADC thermal noise, aperture jitter, quantization, and clipping. The other two plots compare noise at the ADC and FFE output and show the fitted FFE coefficients. Use the plot toolbar to zoom, pan, or save the figure.

## Command line

The core requires Python 3.9+ and NumPy. Install with `python -m pip install -e .` for command-line use.

```sh
python -m open_serdes
python -m open_serdes --modulation PAM6 --length-m 0.20
python -m open_serdes --modulation PAM8 --board low-loss --length-m 0.20
python -m open_serdes --config examples/112gbd.json --json
python -m open_serdes --config examples/112gbd.json --modulation PAM8 --gui
python -m unittest discover -s tests -v
```

Defaults are 56 GBd PAM4 (112 Gb/s raw), 0.6 Vpp differential TX swing, 10 cm of matched stripline, a 7-bit 1 Vpp ADC, and a 9-tap RX FFE. A 112 GBd configuration is included. JSON configurations can override fields of `Link`, `Receiver`, and `Board`. Explicit modulation and length options override the config. Use `--json` for input parameters, FFE coefficients, predicted and measured noise, ADC overload, and error counts.

All four modes use equiprobable, equally spaced levels at the specified peak-to-peak swing. SER counts incorrect slicer decisions. NRZ, PAM4, and PAM8 also report BER using 1-, 2-, and 3-bit reflected Gray labels. PAM6 models six independent symbol levels. Its payload BER depends on a binary-to-symbol mapper, so its bit count and BER fields are `null`. The symbol rate stays fixed when switching modulation.

## Default noise budget

The two voltage planes are the digitizer interface and the equalizer output. The FFE has a unit effective main cursor. Each penalty compares its output noise power with that of a single gain stage restoring the same cursor. The record below contains 32,768 symbols with random seed 7.

| Error source | ADC simulation RMS (mV) | Post-FFE simulation RMS (mV) | Post-FFE prediction RMS (mV) | Measured penalty (dB) |
|---|---:|---:|---:|---:|
| CTLE input-referred noise | 0.687 | 1.327 | 1.327 | 2.53 |
| VGA input-referred noise | 0.522 | 0.905 | 0.906 | 1.59 |
| ADC sampled thermal noise | 1.009 | 1.803 | 1.790 | 1.85 |
| ADC aperture jitter | 0.657 | 1.177 | 1.176 | 1.88 |
| ADC quantization | 2.253 | 4.026 | 4.036 | 1.86 |

Quantization is the largest individual contribution in this run. The ADC overload fraction is zero and residual ISI is 3.448 mV RMS. Total error comes directly from the combined waveform, which preserves correlations between quantization, clipping, and signal.

## Channel length sweep

![Insertion loss for two PCB materials and source-specific FFE noise penalties for FR-4 at 56 GBd PAM4](docs/channel-sweep.png)

Both materials use the same conductor loss coefficient. The right-hand plot shows the predicted equal-cursor penalty for each source. Run `python -m examples.channel_sweep` with Matplotlib installed to regenerate the figure.

The TX, receiver, and tap count stay fixed. The simulator recalculates the FFE coefficients for each length. Use `--length-m` to reproduce each pre-FEC result.

| FR-4 length | Loss at 28 GHz | FFE white-noise penalty | Decision signal-to-error power ratio | Bit errors / bits counted |
|---:|---:|---:|---:|---:|
| 5 cm | 6.88 dB | 0.29 dB | 37.42 dB | 0 / 65,536 |
| 10 cm | 13.76 dB | 1.87 dB | 31.55 dB | 0 / 65,536 |
| 20 cm | 27.53 dB | 8.04 dB | 16.26 dB | 31 / 65,536 |
| 30 cm | 41.29 dB | 13.22 dB | 7.74 dB | 6,977 / 65,536 |

The low-loss preset gives 2.53 dB of insertion loss at 28 GHz over 10 cm. These values assume the example conductor geometry loss. Material properties are anchored at 10 GHz and extrapolated to 28 GHz and 56 GHz. Zero observed errors describes only the simulated record.

## Python API

```python
from open_serdes import BOARDS, Link, Receiver, simulate

result = simulate(
    Link(modulation="PAM8", length_m=0.20, pre_taps=2, post_taps=8),
    Receiver(vga_gain_db=3, adc_bits=8),
    BOARDS["fr4"],
)
print(result["noise"]["vga"], result["observed_ser"])
```

The model covers matched through channels, a linear analog front end, ideal timing selection, and a finite-resolution ADC. Connector reflections, crosstalk, CDR, DFE, and FEC are outside the current model. See the [model and validation notes](docs/model.md) for equations, material data, and reference checks.
