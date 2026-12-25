import importlib
import sys


def _import_app(monkeypatch):
    monkeypatch.setenv('FLASK_SECRET_KEY', 'test-secret')
    sys.modules.pop('app', None)
    return importlib.import_module('app')


def test_flask_run_host_defaut_local_only(monkeypatch):
    monkeypatch.delenv('FLASK_RUN_HOST', raising=False)
    app_module = _import_app(monkeypatch)

    assert app_module._get_flask_run_host() == '127.0.0.1'


def test_flask_run_host_surcharge_env_loopback_explicite(monkeypatch):
    monkeypatch.setenv('FLASK_RUN_HOST', ' localhost ')
    app_module = _import_app(monkeypatch)

    assert app_module._get_flask_run_host() == 'localhost'


def test_flask_run_host_refuse_exposition_reseau(monkeypatch):
    monkeypatch.setenv('FLASK_RUN_HOST', '0.0.0.0')
    app_module = _import_app(monkeypatch)

    try:
        app_module._get_flask_run_host()
    except RuntimeError as exc:
        assert "doit rester local" in str(exc)
    else:
        raise AssertionError("FLASK_RUN_HOST=0.0.0.0 doit etre refuse")
