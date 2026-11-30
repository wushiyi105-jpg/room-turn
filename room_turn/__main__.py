"""CLI 入口：python -m room_turn web / demo。"""
import json

import typer
import uvicorn

from room_turn.adapters.db import init_db
from room_turn.domain.handover import build_report, export_markdown, seed_state

app = typer.Typer(help="Room Turn：退房到入住的客房清洁验收")


@app.command()
def web(host: str = "127.0.0.1", port: int = 8000) -> None:
    """启动 Web 工作台。"""
    init_db()
    uvicorn.run("room_turn.iface.web:app", host=host, port=port, reload=False)


@app.command()
def demo(json_out: bool = typer.Option(False, "--json")) -> None:
    """用内置样例日跑一次，输出交房单。"""
    report = build_report(seed_state("2026-11-30"))
    if json_out:
        typer.echo(json.dumps(report, ensure_ascii=False, indent=2))
        return
    typer.echo(export_markdown(report))


if __name__ == "__main__":
    app()
