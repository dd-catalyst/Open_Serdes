# Model and validation

## Complex channel response

The presets model uniform, matched differential striplines with effective permittivity equal to laminate Dk. The FR-4 preset uses 370HR typical values at 10 GHz (Dk 3.92, Df 0.0250). The low-loss preset uses I-Tera MT40 (3.45, 0.0031). Glass construction and resin content affect both values. Both presets use an illustrative conductor loss of 2 dB/m at 1 GHz to isolate dielectric differences. Override these inputs to match a measured stackup, trace geometry, and copper roughness. [Isola 370HR properties and constructions](https://www.isola-group.com/pcb-laminates-prepreg/370hr-laminate-prepreg/) · [Isola I-Tera MT40 typical values](https://www.isola-group.com/wp-content/uploads/data-sheets/5212_tv_i-tera-mt40.pdf)

At positive frequency, define `L(f) = ln[(f_high + jf)/(f_low + jf)]` and `ε(f) = ε_inf + A L(f)`. The complex anchor `ε = Dk(1 − j Df)` at 10 GHz determines the two real coefficients. The assumed relaxation band extends from 1 MHz to 10 THz. Complex permittivity sets both dielectric attenuation and phase dispersion. [Djordjević et al., Wideband Frequency-Domain Characterization of FR-4](https://mtt.etf.bg.ac.rs/Mikrotalasna.Tehnika/Clanci/FR4_EMC_2001.pdf)

For length ℓ, `H = exp[−ℓ(γd + γc)]`, with `γd = j2πf√ε(f)/c` and `γc = (1+j) k √(f/1 GHz) ln(10)/20`. The conductor coefficient k is in dB/m. Insertion loss is `−20 log10 |H(baud/2)|`. Phase includes flight time. In the low-loss limit the dielectric amplitude attenuation is approximately `π f √Dk Df / c` Np/m. The model omits DC copper resistance, impedance discontinuities, and material anisotropy. The ideal preset provides lossless propagation. Zero length gives unity transmission.

## Modulation and sampling

For M = 2, 4, 6, or 8, level i is `Vpp × [i/(M−1) − 1/2]` for i from 0 to M−1. Independent symbols use equal probabilities. The slicer places thresholds at adjacent-level midpoints. The FFE uses the mean squared level as the symbol variance. For NRZ, PAM4, and PAM8, bit errors are the Hamming distance between the transmitted and detected reflected Gray labels, summed over all symbols. An IID PAM6 symbol has entropy log2(6) bits. An actual payload BER requires an encoder and decoder, so this uncoded model reports SER for PAM6.

A zero-order hold and single-pole transmitter filter precede the channel. The analog grid uses `osr` samples per unit interval (UI), with a default of eight. The ADC samples once per UI at the grid point maximizing the absolute single-symbol pulse. Signals and tap delays use circular alignment over a periodic steady-state record.

## Receiver error sources

| Source | Reference plane and units | Path to the ADC or conversion rule |
|---|---|---|
| CTLE noise | Differential input-referred, one-sided nV/√Hz | CTLE × VGA × ADC tracking filter |
| VGA noise | VGA input-referred, one-sided nV/√Hz | VGA × ADC tracking filter |
| ADC thermal noise | mV RMS per sample | Independent Gaussian samples at the ADC input |
| Aperture jitter | fs RMS per sample | Instantaneous signal slope times independent timing error, to first order |
| Quantization | Full range in Vpp and integer resolution N | Sample-by-sample mid-rise coding with step Δ = Vpp/2ᴺ |
| Clipping | Rails at ±Vpp/2 | Overload beyond the rails is recorded separately. Quantization error is relative to the limited voltage. |

The CTLE has one zero, two real poles, and unity DC gain. The VGA has adjustable voltage gain and its own pole. The ADC tracking filter has an independent pole. Default input-referred noise densities support architecture comparisons. Fitting gain-code-dependent noise from individual transconductors and feedback resistors requires circuit-level data.

For each analog source, the analytical budget integrates its one-sided power spectral density `e_n² |H_i(f)|²`. White noise before filtering has discrete-time RMS `e_n √(Fs/2)` at waveform sample rate Fs. The variance and symbol-spaced autocovariance include frequencies up to Fs/2, including contributions aliased into the ADC Nyquist band. The analytical quantization estimate Δ/√12 assumes uniform, decorrelated error. The waveform retains actual code values and their correlations. Aperture jitter uses the slope of the filtered signal and neglects second-order jitter interactions with the noise slope. [Analog Devices ADC dynamic specifications](https://www.analog.com/media/en/training-seminars/design-handbooks/Practical-Analog-Design-Techniques/Section4.pdf) · [Analog Devices MT-007](https://www.analog.com/media/en/training-seminars/tutorials/mt-007.pdf)

## FFE noise penalty

The sampled pulse and IID symbol variance determine the input signal covariance. The solver adds each noise covariance, solves the linear MMSE normal equations, and scales the weights to unit main-cursor response. The design uses the white quantization approximation. The waveform evaluation includes clipping. The output is `y[n] = Σ w[k] x[n−k]`. Negative offsets require buffering later input samples.

For an unequalized main cursor h₀, a one-tap reference gain of 1/h₀ restores the same cursor. The white-noise power ratio is `h₀² Σw²`. For colored source i the ratio is `h₀² (wᵀ Rᵢ w) / Rᵢ[0,0]`. Taking 10 log10 of each ratio gives the penalty in dB. A negative value indicates lower noise than the equal-cursor reference. The simulator also reports source waveform RMS, residual ISI, total error relative to the ideal symbols, and observed decision errors.

## Reference checks

| Item | Method and result |
|---|---|
| Reference insertion-loss normalization | At 28 GHz Nyquist, with 1 dB DC loss, a 20 dB target and conductor fraction 0.4, the reference function returns 1 dB at DC and 20 dB at Nyquist. The parameters describe a loss target independent of physical material or length. |
| Reference 7-bit ADC | A uniform 1 Vpp ramp produces 2.255274 mV standard deviation of quantization error, consistent with Δ/√12. Overload needs separate measurement. |
| Reference jitter limit | At 56 GHz and 70 fs RMS, the sine-wave expression −20 log10(2πfσt) gives 32.17 dB, consistent with the approximate 32 dB claim. A sampled PAM waveform has its own slope distribution. |
| Reference AFE and FFE budget | The reference injects front-end noise before the CTLE, adds sampled ADC noise, and normalizes the FFE metric for white noise and main-cursor gain. Open_Serdes additionally models separate CTLE and VGA noise covariances and propagates both waveforms. |

Tests cover the material anchor, lossless delay and cascaded length, quantizer boundaries, single-pole noise integration, equalizer alignment, and predicted versus sampled noise. For default FR-4 over 16,384 symbols, 8, 16, and 32 samples/UI give predicted CTLE noise of 0.68944, 0.68948, and 0.68948 mV RMS. This measures numerical convergence. Absolute accuracy of board loss and receiver noise requires hardware calibration.
