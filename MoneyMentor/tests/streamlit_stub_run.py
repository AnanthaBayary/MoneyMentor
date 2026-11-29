"""Run app/dashboard.py with a fake streamlit module to catch NameErrors / data errors (NOT a UI test)."""
import sys, types, runpy
from unittest.mock import MagicMock
calls = []
class CM(MagicMock):
    def __enter__(self): return self
    def __exit__(self, *a): return False
st = types.ModuleType("streamlit")
def passthrough(dec_arg=None, **kw):
    return (lambda f: f) if dec_arg is None or not callable(dec_arg) else dec_arg
st.cache_data = types.SimpleNamespace(__call__=None)
class CacheData:
    def __call__(self, *a, **k):
        if a and callable(a[0]): return a[0]
        return lambda f: f
    def clear(self): pass
st.cache_data = CacheData()
def mk(name):
    def f(*a, **k):
        calls.append(name); return CM()
    return f
for n in ["set_page_config","title","caption","error","warning","info","success","subheader","markdown","write","dataframe","metric","pyplot","line_chart","bar_chart","stop","rerun"]:
    setattr(st, n, mk(n))
st.sidebar = CM()
st.sidebar.button = lambda *a, **k: False
st.sidebar.selectbox = lambda label, opts, **k: opts[0] if len(sys.argv) < 2 else opts[int(sys.argv[1])]
st.sidebar.markdown = lambda *a, **k: None
st.tabs = lambda names: [CM() for _ in names]
st.selectbox = lambda label, opts, **k: opts[0]
st.columns = lambda n, **kwargs: [CM() for _ in range(n if isinstance(n, int) else len(n))]
st.multiselect = lambda label, opts, default=None: default
def _radio(label, opts, **k):
    forced = dict(x.split("=", 1) for x in os.environ.get("MM_RADIO", "").split(";") if "=" in x)
    if k.get("key") in forced:
        return forced[k["key"]]
    return opts[k.get("index", 0)]
st.radio = _radio
st.slider = lambda label, lo, hi, val=None: val if val is not None else lo
st.expander = lambda *a, **k: CM()
class SessionState(dict):
    __getattr__ = dict.get
    def __setattr__(self, k, v): self[k] = v
st.session_state = SessionState()
st.download_button = lambda *a, **k: False
st.column_config = types.SimpleNamespace(NumberColumn=lambda *a, **k: None, TextColumn=lambda *a, **k: None)
st.sidebar.checkbox = lambda *a, **k: False
st.sidebar.expander = lambda *a, **k: CM()
st.sidebar.write = lambda *a, **k: None
st.write = lambda *a, **k: None
comp = types.ModuleType("streamlit.components"); v1 = types.ModuleType("streamlit.components.v1"); v1.html = lambda *a, **k: None
st.components = comp; comp.v1 = v1
sys.modules["streamlit.components"] = comp; sys.modules["streamlit.components.v1"] = v1
sys.modules["streamlit"] = st
import os; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "dashboard.py"), run_name="__main__")
print("dashboard script executed; streamlit calls:", len(calls), "| pyplot calls:", calls.count("pyplot"), "| dataframe calls:", calls.count("dataframe"))
