"""Minimal stand-in for pytest (offline sandbox only). Supports: plain Test* classes,
unittest.TestCase, module-level test_ functions, pytest.raises(match=), autouse fixtures
without arguments. Used ONLY to establish a baseline of the original test-suite."""
import sys, types, re, importlib, inspect, unittest, traceback, pathlib, contextlib

shim = types.ModuleType("pytest")
class _Raises:
    def __init__(self, exc, match=None): self.exc, self.match = exc, match
    def __enter__(self): return self
    def __exit__(self, t, v, tb):
        if t is None: raise AssertionError(f"DID NOT RAISE {self.exc}")
        if not issubclass(t, self.exc): return False
        if self.match and not re.search(self.match, str(v)): raise AssertionError(f"'{self.match}' not in '{v}'")
        return True
shim.raises = lambda exc, match=None: _Raises(exc, match)
def fixture(*a, **k):
    if a and callable(a[0]): a[0]._fx = True; return a[0]
    def deco(f): f._fx = True; return f
    return deco
shim.fixture = fixture
sys.modules["pytest"] = shim

root = pathlib.Path(sys.argv[1]); sys.path.insert(0, str(root))
passed = failed = skipped = 0; failures = []
for f in sorted((root/"tests").glob("test_*.py")):
    mod = importlib.import_module(f"tests.{f.stem}")
    fixtures = [o for n,o in vars(mod).items() if getattr(o,"_fx",False)]
    for name, obj in list(vars(mod).items()):
        if inspect.isclass(obj) and issubclass(obj, unittest.TestCase):
            res = unittest.TextTestRunner(stream=open("/dev/null","w")).run(unittest.defaultTestLoader.loadTestsFromTestCase(obj))
            passed += res.testsRun - len(res.failures) - len(res.errors)
            for t, tb in res.failures + res.errors: failed += 1; failures.append((f"{f.stem}.{t.id()}", tb.splitlines()[-1]))
        elif inspect.isclass(obj) and name.startswith("Test"):
            for m in [m for m in dir(obj) if m.startswith("test")]:
                try:
                    for fx in fixtures: fx()
                    inst = obj()
                    getattr(inst, "setup_method", lambda *_: None)(getattr(inst, m))
                    getattr(inst, m)(); passed += 1
                except unittest.SkipTest:
                    skipped += 1
                except Exception as e:
                    failed += 1; failures.append((f"{f.stem}.{name}.{m}", f"{type(e).__name__}: {e}"))
        elif inspect.isfunction(obj) and name.startswith("test_"):
            try: obj(); passed += 1
            except Exception as e: failed += 1; failures.append((f"{f.stem}.{name}", f"{type(e).__name__}: {e}"))
print(f"passed={passed} failed={failed} skipped={skipped}")
for n, e in failures: print("FAIL", n, "-", e)
