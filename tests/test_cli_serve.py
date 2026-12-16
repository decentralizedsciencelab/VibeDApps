"""The `vibedapps serve` subcommand."""

import asyncio
import builtins
import sys

import pytest

from vibedapps import cli


def test_serve_subcommand_parses(monkeypatch):
    calls = {}

    async def fake_serve(host, port, llm_backend, llm_model):
        calls.update(host=host, port=port, llm_backend=llm_backend, llm_model=llm_model)

    monkeypatch.setattr(cli, "serve", fake_serve)
    monkeypatch.setattr(sys, "argv", ["vibedapps", "serve", "--port", "9999"])
    asyncio.run(cli.async_main())
    assert calls == {"host": "127.0.0.1", "port": 9999, "llm_backend": "openai", "llm_model": None}


def test_serve_without_web_extra_explains(monkeypatch, capsys):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "uvicorn" or name.startswith("uvicorn."):
            raise ImportError("No module named 'uvicorn'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(SystemExit) as exc:
        asyncio.run(cli.serve("127.0.0.1", 8000, "openai", None))
    assert exc.value.code == 1
    assert 'pip install "vibedapps[web]"' in capsys.readouterr().out
