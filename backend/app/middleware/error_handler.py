"""全局异常处理器。"""

import logging
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger("study_lamp")


async def global_error_handler(request: Request, exc: Exception):
    """统一处理所有异常，返回标准化的错误响应。"""
    if isinstance(exc, HTTPException):
        # If detail is already a structured error dict, use it directly
        if isinstance(exc.detail, dict) and "code" in exc.detail:
            return JSONResponse(
                status_code=exc.status_code,
                content=exc.detail,
            )
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.status_code * 100, "data": None, "message": str(exc.detail)},
        )

    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=500,
        content={"code": 50001, "data": None, "message": "服务器内部错误"}
    )