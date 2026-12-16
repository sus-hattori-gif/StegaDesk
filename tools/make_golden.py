"""Generate tests/golden/vectors.json from a given codebase root (the ORIGINAL bot)."""
import importlib.util, json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
spec = importlib.util.spec_from_file_location("golden_cases", pathlib.Path(__file__).parent.parent / "tests" / "golden_cases.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
import stegano; assert pathlib.Path(stegano.__file__).resolve().is_relative_to(root), stegano.__file__
out = pathlib.Path(__file__).parent.parent / "tests" / "golden" / "vectors.json"
out.write_text(json.dumps(mod.compute(), ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote", out, "from", stegano.__file__)
