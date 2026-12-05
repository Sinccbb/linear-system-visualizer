"""FastAPI backend serving the SysGebra UI and LTI computation API."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from sysgebra.engine.lti_analyzer import AnalysisConfig, analyze_system
from sysgebra.engine.parser import parse_lti_input
from sysgebra.export.ieee_export import render_ieee_figure_png

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"

app = FastAPI(title="SysGebra — Universal Linear System Workbench", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ParseRequest(BaseModel):
    equation: str


class AnalyzeRequest(BaseModel):
    equation: str
    params: Dict[str, float] = Field(default_factory=dict)
    y0: float = 0.0
    x0: float = 0.0
    t_max: float = 400.0
    num_points: int = 1000
    pulse_width: float = 100.0
    period: float = 400.0
    harmonics_n: int = 10
    omega_min: float = 1e-4
    omega_max: float = 100.0


class ExportRequest(AnalyzeRequest):
    mode: str = "time"
    dpi: int = 600
    x_log: bool = False


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(str(WEB_DIR / "index.html"))


@app.post("/api/parse")
async def api_parse(req: ParseRequest) -> JSONResponse:
    try:
        parsed = parse_lti_input(req.equation)
        return JSONResponse(
            {
                "ok": True,
                "input_type": parsed.input_type,
                "parameters": parsed.parameters,
                "is_proper": parsed.is_proper,
                "latex_ode": parsed.latex_ode,
                "latex_tf": parsed.latex_tf,
            }
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Parser error: {exc}") from exc


@app.post("/api/analyze")
async def api_analyze(req: AnalyzeRequest) -> JSONResponse:
    try:
        parsed = parse_lti_input(req.equation)
        cfg = AnalysisConfig(
            params=req.params,
            y0=req.y0,
            x0=req.x0,
            t_max=req.t_max,
            num_points=req.num_points,
            pulse_width=req.pulse_width,
            period=req.period,
            harmonics_n=req.harmonics_n,
            omega_min=req.omega_min,
            omega_max=req.omega_max,
        )
        result = analyze_system(parsed, cfg)
        return JSONResponse({"ok": True, **result})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analysis error: {exc}") from exc


@app.post("/api/export/png")
async def api_export_png(req: ExportRequest) -> Response:
    try:
        parsed = parse_lti_input(req.equation)
        cfg = AnalysisConfig(
            params=req.params,
            y0=req.y0,
            x0=req.x0,
            t_max=req.t_max,
            num_points=max(req.num_points, 1200),
            pulse_width=req.pulse_width,
            period=req.period,
            harmonics_n=req.harmonics_n,
            omega_min=req.omega_min,
            omega_max=req.omega_max,
        )
        result = analyze_system(parsed, cfg)
        png_bytes = render_ieee_figure_png(
            result,
            mode=req.mode,
            dpi=max(150, min(req.dpi, 1200)),
            x_log=req.x_log,
        )
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="sysgebra_{req.mode}_{req.dpi}dpi.png"'
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export error: {exc}") from exc
