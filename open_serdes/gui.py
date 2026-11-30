"""Local desktop simulator. Tk and Matplotlib are only loaded in GUI mode."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import numpy as np

from . import BOARDS, simulate
from .architecture import SignalPath, STAGES
from .simulation import MODULATIONS


class SimulatorWindow:
    def __init__(self, root, link, receiver, board, preset):
        self.root = root
        self.link = link
        self.receiver = receiver
        self.board = board
        self.boards = dict(BOARDS)
        if board != BOARDS[preset]:
            preset = "Configured"
            self.boards[preset] = board
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.fields = {}
        self.sliders = {}
        self.pages = {}
        self.revision = 0
        self.future = None
        self.board_name = tk.StringVar(value=preset)
        self.modulation = tk.StringVar(value=link.modulation)
        self.status = tk.StringVar()
        self.metrics = tk.StringVar()

        root.title("Open_Serdes | Link simulator")
        root.geometry("1170x800")
        root.minsize(880, 680)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)
        header = tk.Frame(root, bg="#f5f8fa", padx=8, pady=5)
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(header, text="Signal path", font=("Segoe UI", 15, "bold"),
                 fg="#17374a", bg="#f5f8fa").pack(anchor="w", padx=8)
        self.diagram = SignalPath(header, self.show_stage, self.stage_summary)
        self.diagram.pack(fill="x")
        controls = ttk.Frame(root, padding=12)
        controls.grid(row=1, column=0, sticky="ns")
        self.heading = ttk.Label(controls, font=("Segoe UI", 14, "bold"))
        self.heading.pack(anchor="w", pady=(2, 8))
        editor = ttk.Frame(controls)
        editor.pack(fill="x")
        editor.columnconfigure(0, minsize=250)
        for stage in STAGES:
            page = ttk.Frame(editor)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[stage] = page
        self._select(self.pages["TX"], "Modulation", self.modulation, MODULATIONS)
        self._entries("TX", link, [
            ("baud_gbd", "Symbol rate (GBd)", (1, 224)), ("tx_vpp", "TX swing (Vpp)", (0.05, 2)),
            ("tx_bw_ghz", "TX bandwidth (GHz)", (1, 200)), ("symbols", "Symbols", None),
            ("osr", "Samples per UI", None), ("seed", "Random seed", None)])
        preset_box = self._select(self.pages["Channel"], "Material preset", self.board_name, self.boards)
        preset_box.bind("<<ComboboxSelected>>", self.load_board)
        self._entries("Channel", link, [("length_m", "Trace length (m)", (0, 1))])
        self._entries("Channel", board, [
            ("dk", "Relative permittivity", (1, 10)), ("df", "Loss tangent", (0, 0.06)),
            ("copper_db_per_m_at_1ghz", "Copper loss (dB/m at 1 GHz)", (0, 20))])
        self._entries("CTLE", receiver, [
            ("ctle_zero_ghz", "Zero (GHz)", (0.1, 80)), ("ctle_pole_ghz", "Pole (GHz)", (0.1, 150)),
            ("ctle_bw_ghz", "Bandwidth (GHz)", (1, 150)), ("ctle_nv_sqrt_hz", "Input noise (nV/√Hz)", (0, 20))])
        self._entries("VGA", receiver, [
            ("vga_gain_db", "Gain (dB)", (-20, 30)), ("vga_bw_ghz", "Bandwidth (GHz)", (1, 150)),
            ("vga_nv_sqrt_hz", "Input noise (nV/√Hz)", (0, 20))])
        self._entries("ADC", receiver, [
            ("adc_bits", "Resolution (bits)", (1, 16)), ("adc_vpp", "Full scale (Vpp)", (0.05, 3)),
            ("adc_thermal_mv", "Thermal noise (mV rms)", (0, 10)), ("adc_jitter_fs", "Aperture jitter (fs rms)", (0, 300)),
            ("adc_bw_ghz", "Tracking bandwidth (GHz)", (1, 150))])
        self._entries("DSP", link, [("pre_taps", "FFE precursor taps", (0, 16)),
                                    ("post_taps", "FFE postcursor taps", (0, 32))])
        self.show_stage("TX")
        for name in board.__dataclass_fields__:
            self.fields[name][0].trace_add("write", self._material_changed)
        for variable in [self.modulation, *(field[0] for field in self.fields.values())]:
            variable.trace_add("write", self._edited)
        self.run_button = ttk.Button(controls, text="Run simulation", command=self.run)
        self.run_button.pack(fill="x", pady=(14, 6))
        ttk.Label(controls, textvariable=self.status, wraplength=225).pack(anchor="w")

        results = ttk.Frame(root, padding=(0, 12, 12, 8))
        results.grid(row=1, column=1, sticky="nsew")
        results.columnconfigure(0, weight=1)
        results.rowconfigure(1, weight=1)
        ttk.Label(results, textvariable=self.metrics, justify="left").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.figure = Figure(figsize=(8, 5.8), dpi=96, constrained_layout=True)
        self.canvas = FigureCanvasTkAgg(self.figure, master=results)
        self.canvas.get_tk_widget().grid(row=1, column=0, sticky="nsew")
        toolbar = NavigationToolbar2Tk(self.canvas, results, pack_toolbar=False)
        toolbar.grid(row=2, column=0, sticky="ew")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after_idle(self.run)

    @staticmethod
    def _select(page, label, variable, choices):
        row = page.grid_size()[1]
        ttk.Label(page, text=label).grid(row=row, column=0, sticky="w", pady=4)
        box = ttk.Combobox(page, textvariable=variable, values=list(choices), state="readonly", width=11)
        box.grid(row=row, column=1, padx=(8, 0))
        return box

    def _entries(self, stage, config, fields):
        page = self.pages[stage]
        for name, label, bounds in fields:
            value = getattr(config, name)
            variable = tk.StringVar(value=str(value))
            row = page.grid_size()[1]
            ttk.Label(page, text=label).grid(row=row, column=0, sticky="w", pady=4)
            ttk.Entry(page, textvariable=variable, width=13).grid(row=row, column=1, padx=(8, 0))
            self.fields[name] = (variable, config.__dataclass_fields__[name].type, label)
            if bounds:
                self._slider(page, row + 1, name, bounds)

    def _slider(self, page, row, name, bounds):
        text, convert, _ = self.fields[name]
        position = tk.DoubleVar()
        low, high = bounds

        def sync(*_):
            try:
                value = convert(text.get())
            except ValueError:
                return
            if np.isfinite(value):
                position.set(min(high, max(low, value)))

        def drag(value):
            value = float(value)
            text.set(str(round(value)) if convert is int else f"{value:.4g}")

        scale = ttk.Scale(page, from_=low, to=high, variable=position, command=drag)
        scale.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self.sliders[name] = scale
        text.trace_add("write", sync)
        sync()

    def load_board(self, event=None):
        board = self.boards[self.board_name.get()]
        for name in board.__dataclass_fields__:
            self.fields[name][0].set(str(getattr(board, name)))

    def _material_changed(self, *_):
        try:
            material = tuple(float(self.fields[name][0].get()) for name in self.board.__dataclass_fields__)
        except ValueError:
            material = ()
        for label, board in self.boards.items():
            if material == tuple(getattr(board, name) for name in board.__dataclass_fields__):
                self.board_name.set(label)
                return
        self.board_name.set("Custom")

    def show_stage(self, stage):
        self.heading.configure(text=f"{stage} parameters")
        for name, page in self.pages.items():
            if name == stage:
                page.grid()
            else:
                page.grid_remove()

    def stage_summary(self, stage):
        def value(name):
            return self.fields[name][0].get() or "–"

        if stage == "TX":
            return f"{self.modulation.get()} · {value('baud_gbd')} GBd"
        if stage == "Channel":
            return f"{value('length_m')} m · Dk {value('dk')}"
        if stage == "CTLE":
            return f"Zero {value('ctle_zero_ghz')} GHz"
        if stage == "VGA":
            return f"Gain {value('vga_gain_db')} dB"
        if stage == "ADC":
            return f"{value('adc_bits')} bit · {value('adc_vpp')} Vpp"
        return f"FFE {value('pre_taps')} pre / {value('post_taps')} post"

    def _edited(self, *_):
        self.revision += 1
        self.diagram.redraw()
        if self.future is None:
            self.status.set("Parameters changed. Run to update the plots.")

    def run(self):
        if self.future is not None:
            return
        try:
            values = {}
            for name, (variable, convert, label) in self.fields.items():
                try:
                    values[name] = convert(variable.get())
                except ValueError:
                    raise ValueError(f"Enter a valid number for {label}.") from None
            link = replace(self.link, modulation=self.modulation.get(),
                           **{k: v for k, v in values.items() if hasattr(self.link, k)})
            receiver = replace(self.receiver, **{k: v for k, v in values.items() if hasattr(self.receiver, k)})
            board = replace(self.board, **{k: values[k] for k in self.board.__dataclass_fields__})
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.run_button.state(["disabled"])
        self.status.set("Simulating…")
        self.run_revision = self.revision
        self.future = self.executor.submit(simulate, link, receiver, board, include_plots=True)
        self.root.after(40, self._finish)

    def _finish(self):
        if not self.future.done():
            self.root.after(40, self._finish)
            return
        try:
            result = self.future.result()
            self.draw(result)
            if self.revision == self.run_revision:
                self.status.set(f"Completed {result['symbols_counted']:,} symbols.")
            else:
                self.status.set("Parameters changed. Run to update the plots.")
        except (ValueError, ArithmeticError, MemoryError, np.linalg.LinAlgError) as exc:
            self.status.set(f"Run failed. {exc}")
        finally:
            self.future = None
            self.run_button.state(["!disabled"])

    def draw(self, result):
        plots = result["plots"]
        self.figure.clear()
        (eye, hist), (budget, taps) = self.figure.subplots(2, 2)
        blue, teal = "#245781", "#197d75"
        eye.plot(plots["eye_time_ui"], np.asarray(plots["eye_voltage_v"]).T * 1000,
                 color=teal, alpha=0.12, linewidth=0.8)
        eye.axvline(0, color="#263448", linestyle=":", linewidth=1)
        eye.set(title="Analog eye at the ADC input", xlabel="Time from sample (UI)", ylabel="Voltage (mV)")
        edges = np.asarray(plots["decision_edges_v"]) * 1000
        hist.bar(edges[:-1], plots["decision_counts"], width=np.diff(edges), align="edge", color=blue)
        for threshold in plots["thresholds_v"]:
            hist.axvline(1000 * threshold, color="#9c4721", linewidth=0.9, linestyle=":")
        hist.set(title="FFE output and slicer thresholds", xlabel="Decision voltage (mV)", ylabel="Symbols")
        sources = ["ctle", "vga", "adc_thermal", "adc_aperture", "adc_quantization", "adc_clipping"]
        rows = [result["noise"][source] for source in sources]
        y = np.arange(len(rows))
        for offset, key, label, color in ((-0.19, "adc_rms_mv", "ADC", blue),
                                          (0.19, "decision_rms_mv", "After FFE", teal)):
            budget.barh(y + offset, [r[key] for r in rows], height=0.36, color=color, label=label)
        budget.set_yticks(y)
        budget.set_yticklabels(["CTLE", "VGA", "Thermal", "Aperture", "Quantization", "Clipping"])
        budget.invert_yaxis()
        budget.legend(frameon=False, fontsize=8)
        budget.set(title="Noise contribution", xlabel="RMS voltage (mV)")
        taps.bar(result["ffe_offsets_ui"], result["ffe_weights"], color=blue)
        taps.axhline(0, color="#263448", linewidth=0.8)
        taps.set(title="RX FFE coefficients", xlabel="Tap offset (UI)", ylabel="Weight (V/V)")
        for ax in self.figure.axes:
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.grid(axis="y", alpha=0.14)
            ax.set_axisbelow(True)
        link = result["link"]
        ber = "N/A (uncoded PAM6)" if result["observed_ber"] is None else f"{result['observed_ber']:.3g}"
        self.metrics.set(f"{link['modulation']}   ·   {link['baud_gbd']:g} GBd   ·   "
                         f"{result['nyquist_il_db']:.2f} dB loss at {result['nyquist_ghz']:g} GHz   ·   "
                         f"FFE white-noise penalty {result['ffe_white_penalty_db']:.2f} dB\n"
                         f"SER {result['observed_ser']:.3g}   ·   BER {ber}   ·   "
                         f"ADC clipping {result['adc_clip_fraction']:.2%}")
        self.canvas.draw_idle()

    def close(self):
        self.executor.shutdown(wait=False)
        self.root.destroy()


def launch(link, receiver, board, preset):
    root = tk.Tk()
    SimulatorWindow(root, link, receiver, board, preset)
    root.mainloop()
