"""统一响应格式定义 - 所有API端点共用。

参考文档：docs/后端开发方案.md 第2节
"""
from typing import Generic, TypeVar, Optional
from pydantic import BaseModel


T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """成功响应模型 - 所有正常返回都使用此格式。"""
    code: int = 0
    data: Optional[T] = None
    message: str = "ok"


class ErrorResponse(BaseModel):
    """错误响应模型 - 所有异常返回都使用此格式。"""
    code: int
    data: None = None
    message: str


class PaginationResponse(BaseModel, Generic[T]):
    """分页响应模型 - 当数据量超过50条时使用。"""
    code: int = 0
    data: Optional[dict] = None
    message: str = "ok"

    @classmethod
    def from_items(cls, items: list, total: int, page: int, page_size: int):
        """便捷构造分页响应。"""
        return cls(
            code=0,
            data={
                "items": items,
                "total": total,
                "page": page,
                "pageSize": page_size
            },
            message="ok"
        )


# 错误码常量
class ErrorCode:
    """业务错误码定义 - 前3位为HTTP状态码，后2位为具体错误编号。"""
    SUCCESS = 0
    
    # 4xx 客户端错误
    BAD_REQUEST = 40001
    MISSING_FIELD = 40002
    
    NOT_FOUND = 40401
    SESSION_NOT_FOUND = 40401
    
    CONFLICT = 40901
    SESSION_IN_PROGRESS = 40901
    NO_ACTIVE_SESSION = 40902
    
    # 5xx 服务器错误
    INTERNAL_ERROR = 50001
    DATABASE_ERROR = 50002
    
    # 503 服务不可用
    AI_SERVICE_UNAVAILABLE = 50301
    HARDWARE_OFFLINE = 50302


# HTTP状态码映射
HTTP_STATUS_MAP = {
    40001: 400,
    40002: 400,
    40401: 404,
    40901: 409,
    40902: 409,
    50001: 500,
    50002: 500,
    50301: 503,
    50302: 503,
}


def get_http_status(error_code: int) -> int:
    """根据业务错误码获取对应的HTTP状态码。"""
    return HTTP_STATUS_MAP.get(error_code, 500)


def success_response(data=None, message: str = "ok") -> APIResponse:
    """便捷创建成功响应。"""
    return APIResponse(code=0, data=data, message=message)


def error_response(error_code: int, message: str) -> ErrorResponse:
    """便捷创建错误响应。"""
    return ErrorResponse(code=error_code, message=message)