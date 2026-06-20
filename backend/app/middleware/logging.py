"""请求日志中间件。"""

import time
import logging

logger = logging.getLogger("study_lamp")


async def log_requests(request, call_next):
    """记录请求日志，包括请求方法、路径、响应状态码和耗时。"""
    start = time.time()
    response = await call_next(request)
    duration = (time.time() - start) * 1000
    logger.info(f"{request.method} {request.url.path} → {response.status_code} ({duration:.0f}ms)")
    return response