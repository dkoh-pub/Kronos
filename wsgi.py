"""
WSGI entrypoint for the Kronos Web UI container (served by gunicorn).

It imports the unmodified Flask ``app`` from ``webui/app.py`` and applies a few
container-friendly overrides:

  * data dir   -> ``$KRONOS_DATA_DIR``   (default ``/data``, a mounted volume)
  * results    -> ``$KRONOS_RESULTS_DIR`` (default ``/data/results``, persisted)
  * on first boot, seeds a bundled sample CSV into an empty data dir so the UI
    dropdown is populated out of the box.

``webui/app.py`` only calls ``app.run(debug=True, host=0.0.0.0)`` under a
``__main__`` guard, so importing it here is safe and the Werkzeug debugger is
never enabled — gunicorn serves ``application`` instead.
"""
import os
import sys
import json
import shutil
import datetime

sys.path.insert(0, "/app")          # makes ``model`` importable
sys.path.insert(0, "/app/webui")    # makes ``app`` importable

import app as kr  # webui/app.py

DATA_DIR = os.environ.get("KRONOS_DATA_DIR", "/data")
RESULTS_DIR = os.environ.get("KRONOS_RESULTS_DIR", "/data/results")
SAMPLE_DIR = os.environ.get("KRONOS_SAMPLE_DIR", "/app/sample-data")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)


def load_data_files():
    """Scan the mounted DATA_DIR for selectable OHLCV files."""
    files = []
    if os.path.isdir(DATA_DIR):
        for f in sorted(os.listdir(DATA_DIR)):
            if f.endswith((".csv", ".feather")):
                p = os.path.join(DATA_DIR, f)
                sz = os.path.getsize(p)
                size = f"{sz / 1024:.1f} KB" if sz < 1024 * 1024 else f"{sz / (1024 * 1024):.1f} MB"
                files.append({"name": f, "path": p, "size": size})
    return files


def save_prediction_results(file_path, prediction_type, prediction_results,
                            actual_data, input_data, prediction_params):
    """Persist each run to RESULTS_DIR; never raise."""
    try:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        fp = os.path.join(RESULTS_DIR, f"prediction_{ts}.json")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": datetime.datetime.now().isoformat(),
                "source_file": file_path,
                "prediction_type": prediction_type,
                "params": prediction_params,
                "prediction_results": prediction_results,
                "actual_data": actual_data,
            }, f, indent=2, ensure_ascii=False, default=str)
        return fp
    except Exception as e:  # pragma: no cover
        print(f"[wsgi] save failed (ignored): {e}")
        return None


def _seed_sample_data():
    """Copy bundled sample CSV(s) into an empty data dir so the demo works at once."""
    if load_data_files():
        return
    if not os.path.isdir(SAMPLE_DIR):
        return
    for f in os.listdir(SAMPLE_DIR):
        src = os.path.join(SAMPLE_DIR, f)
        dst = os.path.join(DATA_DIR, f)
        if os.path.isfile(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
                print(f"[wsgi] seeded sample data -> {dst}")
            except Exception as e:  # pragma: no cover
                print(f"[wsgi] sample seed failed (ignored): {e}")


kr.load_data_files = load_data_files
kr.save_prediction_results = save_prediction_results
_seed_sample_data()

# gunicorn looks for ``application``
application = kr.app
