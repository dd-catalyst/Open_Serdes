import argparse
from dataclasses import replace
import json
from pathlib import Path

from . import BOARDS, Link, Receiver, simulate
from .simulation import MODULATIONS


def main():
    parser = argparse.ArgumentParser(description="Open_Serdes behavioral link simulator")
    parser.add_argument("--board", choices=BOARDS, default="fr4")
    parser.add_argument("--length-m", type=float, help="override channel length (metres)")
    parser.add_argument("--config", type=Path, help="JSON object with link, receiver and/or board overrides")
    parser.add_argument("--modulation", choices=MODULATIONS, help="override the modulation in the config")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="write full machine-readable results to stdout")
    output.add_argument("--gui", action="store_true", help="open the interactive desktop simulator")
    args = parser.parse_args()
    try:
        cfg = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
        if not isinstance(cfg, dict) or set(cfg) - {"link", "receiver", "board"}:
            raise ValueError("expected config sections link, receiver and/or board")
        link = Link(**cfg.get("link", {}))
        if args.length_m is not None:
            link = replace(link, length_m=args.length_m)
        if args.modulation is not None:
            link = replace(link, modulation=args.modulation)
        receiver = Receiver(**cfg.get("receiver", {}))
        board = replace(BOARDS[args.board], **cfg.get("board", {}))
        if args.gui:
            try:
                from .gui import launch
            except ImportError as exc:
                parser.error(f"Desktop mode requires Tk and Matplotlib. Install open-serdes[gui]. {exc}")
            launch(link, receiver, board, args.board)
            return
        result = simulate(link, receiver, board)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    print(f"{link.modulation}  {link.baud_gbd:g} GBd  {args.board}  {link.length_m:g} m")
    print(f"Channel IL at {result['nyquist_ghz']:g} GHz = {result['nyquist_il_db']:.2f} dB")
    print(f"FFE white-noise penalty = {result['ffe_white_penalty_db']:.2f} dB")
    print("Source             ADC mV rms    FFE mV rms    FFE predicted mV    penalty dB")
    for name, row in result["noise"].items():
        predicted = row.get("predicted_decision_rms_mv")
        penalty = row["measured_penalty_db"]
        print(f"{name:17} {row['adc_rms_mv']:10.3f} {row['decision_rms_mv']:13.3f}"
              f" {format(predicted, '.3f') if predicted is not None else '-':>19}"
              f" {format(penalty, '.2f') if penalty is not None else '-':>13}")
    print(f"ADC clipping = {result['adc_clip_fraction']:.3%}, residual ISI = {result['residual_isi_rms_mv']:.3f} mV rms")
    print(f"Observed symbol errors = {result['symbol_errors']} / {result['symbols_counted']} (SER {result['observed_ser']:.3g})")
    if result["observed_ber"] is None:
        print("Payload BER unavailable for uncoded PAM6")
    else:
        print(f"Observed bit errors = {result['bit_errors']} / {result['bits_counted']} (BER {result['observed_ber']:.3g})")


if __name__ == "__main__":
    main()
