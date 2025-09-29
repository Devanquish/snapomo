"""Command-line interface for Snapomo."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import List, Optional

import typer

from .config import ConfigError, SnapomoConfig, Viewport, device_to_viewport, load_config
from .logging_utils import setup_logging
from .orchestrator import run_orchestration
from .exporter import RunExporter
from .utils import current_run_date

app = typer.Typer(help="Запись сайтов в десктопном режиме")


def _resolve_viewport(override: Optional[str], config: SnapomoConfig) -> Viewport:
    if override:
        return Viewport.from_string(override)
    return device_to_viewport(config.device)


@app.command("record-now")
def record_now(
    config_path: Path = typer.Option(..., "--config", exists=True, readable=True),
    out_dir: Path = typer.Option(Path("out"), "--out"),
    workers: int = typer.Option(1, min=1, help="Количество параллельных браузерных процессов"),
    only: List[str] = typer.Option(None, "--only", help="Список слагов для выборочного запуска"),
    viewport: Optional[str] = typer.Option(None, "--viewport", help="Переопределить размер окна браузера"),
    with_watermark: bool = typer.Option(False, "--with-watermark", help="Добавить водяной знак на видео"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Только проверить пайплайн без запуска браузера"),
    headless: bool = typer.Option(True, "--headless/--no-headless", help="Запускать браузер без интерфейса (headless)"),
    manual_captcha: bool = typer.Option(False, "--manual-captcha", help="Ожидать ручного решения капчи"),
    verbose: bool = typer.Option(False, "--verbose", help="Включить подробное логирование"),
    log_file: Optional[Path] = typer.Option(None, "--log-file", help="Файл для вывода журнала оркестратора"),
    error_threshold: float = typer.Option(0.3, "--error-threshold", min=0.0, max=1.0, help="Завершить с ошибкой, если доля падений выше порога"),
) -> None:
    logger = setup_logging(verbose=verbose, log_file=log_file)
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        typer.secho(f"Configuration error: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=2) from exc

    viewport_obj = _resolve_viewport(viewport, config)
    out_dir.mkdir(parents=True, exist_ok=True)

    report = asyncio.run(
        run_orchestration(
            config=config,
            out_dir=out_dir,
            only=only or None,
            viewport=viewport_obj,
            workers=workers,
            dry_run=dry_run,
            with_watermark=with_watermark,
            error_threshold=error_threshold,
            headless=headless,
            manual_captcha=manual_captcha,
        )
    )

    exporter = RunExporter(out_dir)
    exporter.write_run_report(report)
    exporter.write_site_manifests(report)
    exporter.flush_site_logs(report)

    exit_code = report.exit_code
    logger.info(
        "Run finished in %.2fs (%s/%s success). Error rate %.2f%%",
        (report.ended_at - report.started_at).total_seconds(),
        report.succeeded,
        report.total_sites,
        report.error_rate * 100,
    )
    raise typer.Exit(code=exit_code)


@app.command("validate-config")
def validate_config(config_path: Path = typer.Argument(..., exists=True, readable=True)) -> None:
    try:
        config = load_config(config_path)
    except ConfigError as exc:
        typer.secho(f"Configuration error: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=2) from exc
    typer.secho(f"Configuration OK: {len(config.sites)} site(s)", fg=typer.colors.GREEN)


if __name__ == "__main__":  # pragma: no cover
    app()
