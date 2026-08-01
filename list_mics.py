# -*- coding: utf-8 -*-
"""Lista y elige el microfono / host API de Windows. Guarda en config.json."""

from mic_audio import interactive_select_mic, print_mic_table, load_config, list_hostapis

if __name__ == "__main__":
    import sys
    if "--list" in sys.argv or "-l" in sys.argv:
        cfg = load_config()
        print("Hosts:", ", ".join(list_hostapis()))
        print_mic_table(cfg.get("mic", {}).get("hostapi") or "auto")
    else:
        interactive_select_mic(save=True)
