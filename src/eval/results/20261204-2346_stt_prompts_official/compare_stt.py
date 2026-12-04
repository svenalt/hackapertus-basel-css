"""Part B of PR #19: transcribe the 10 official audio questions with main's and the PR's vocabulary prompt."""
import importlib.util, json, sys, time
from pathlib import Path
REPO = Path(sys.argv[1]); OUT = Path(sys.argv[2])
sys.path[:0] = [str(REPO / "src/stt"), str(REPO / "src/eval")]
import whisper_stt, metrics
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
prompts = {"main": load("pm", OUT / "stt_prompts_main.py"), "pr": load("pp", OUT / "stt_prompts_pr.py")}
cases = [c for c in json.loads((REPO / "src/eval/test_cases.json").read_text())["cases"] if c.get("audio")]
rows = []
for c in cases:
    for variant, mod in prompts.items():
        t = time.perf_counter()
        r = whisper_stt.transcribe(str(REPO / "data" / c["audio"]), language=c["language"], prompt=mod.for_language(c["language"]))
        text = r["text"]
        rows.append({"case": c["id"], "variant": variant, "wer": metrics.wer(c["reference_text"], text),
                     "key": metrics.key_item_recall(c.get("key_items", []), text), "text": text, "s": round(time.perf_counter() - t, 1)})
        print(json.dumps(rows[-1], ensure_ascii=False), flush=True)
(OUT / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
for v in prompts:
    rs = [r for r in rows if r["variant"] == v]
    print(v, "mean WER", round(sum(r["wer"] for r in rs) / len(rs), 3), "key items", round(sum(r["key"] for r in rs) / len(rs), 3))
