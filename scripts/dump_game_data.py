import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import game_data

# Base config without DB overrides. Runtime raid_event is injected by the Worker.
cfg = game_data.get_client_game_config(overrides={})
cfg["raid_event"] = None
out = Path(__file__).resolve().parent.parent / "src" / "game" / "data" / "config.json"
out.write_text(json.dumps(cfg, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(out, out.stat().st_size)
