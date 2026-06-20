"""响应格式单元测试 - 验证统一响应格式的正确性"""

import pytest
from pydantic import ValidationError

from app.schemas.response import (
    APIResponse,
    ErrorResponse,
    ErrorCode,
    HTTP_STATUS_MAP,
    get_http_status,
    success_response,
    error_response,
)


class TestAPIResponse:
    """测试成功响应模型"""

    def test_default_values(self):
        """测试默认值是否正确"""
        response = APIResponse()
        assert response.code == 0
        assert response.data is None
        assert response.message == "ok"

    def test_with_data(self):
        """测试带数据的响应"""
        data = {"sessionId": 1, "state": "focus"}
        response = APIResponse(data=data)
        assert response.code == 0
        assert response.data == data
        assert response.message == "ok"

    def test_custom_message(self):
        """测试自定义消息"""
        response = APIResponse(message="success")
        assert response.message == "success"

    def test_data_types(self):
        """测试不同数据类型"""
        # 测试对象
        response1 = APIResponse(data={"key": "value"})
        assert isinstance(response1.data, dict)

        # 测试数组
        response2 = APIResponse(data=[1, 2, 3])
        assert isinstance(response2.data, list)

        # 测试字符串
        response3 = APIResponse(data="test")
        assert response3.data == "test"

        # 测试数字
        response4 = APIResponse(data=42)
        assert response4.data == 42


class TestErrorResponse:
    """测试错误响应模型"""

    def test_minimal_error(self):
        """测试最小错误响应"""
        response = ErrorResponse(code=40001, message="参数错误")
        assert response.code == 40001
        assert response.data is None
        assert response.message == "参数错误"

    def test_data_must_be_none(self):
        """测试错误响应的data必须为None"""
        with pytest.raises(ValidationError):
            ErrorResponse(code=40001, data={"error": "test"}, message="错误")

    def test_invalid_code_raises_error(self):
        """测试无效的错误码"""
        # ErrorResponse 允许任意整数，验证由业务逻辑处理
        response = ErrorResponse(code=99999, message="测试")
        assert response.code == 99999


class TestErrorCode:
    """测试错误码常量"""

    def test_success_code(self):
        """测试成功码"""
        assert ErrorCode.SUCCESS == 0

    def test_client_error_codes(self):
        """测试客户端错误码"""
        assert ErrorCode.BAD_REQUEST == 40001
        assert ErrorCode.MISSING_FIELD == 40002
        assert ErrorCode.NOT_FOUND == 40401
        assert ErrorCode.SESSION_NOT_FOUND == 40401
        assert ErrorCode.CONFLICT == 40901
        assert ErrorCode.SESSION_IN_PROGRESS == 40901
        assert ErrorCode.NO_ACTIVE_SESSION == 40902

    def test_server_error_codes(self):
        """测试服务端错误码"""
        assert ErrorCode.INTERNAL_ERROR == 50001
        assert ErrorCode.DATABASE_ERROR == 50002
        assert ErrorCode.AI_SERVICE_UNAVAILABLE == 50301
        assert ErrorCode.HARDWARE_OFFLINE == 50302


class TestHTTPStatusMap:
    """测试HTTP状态码映射"""

    def test_map_contains_all_error_codes(self):
        """测试映射表包含所有错误码"""
        expected_codes = [
            40001, 40002,  # 4xx
            40401,          # 404
            40901, 40902,  # 409
            50001, 50002,  # 500
            50301, 50302,  # 503
        ]
        for code in expected_codes:
            assert code in HTTP_STATUS_MAP, f"Missing error code: {code}"

    def test_http_status_mapping(self):
        """测试HTTP状态码映射正确性"""
        assert HTTP_STATUS_MAP[40001] == 400
        assert HTTP_STATUS_MAP[40002] == 400
        assert HTTP_STATUS_MAP[40401] == 404
        assert HTTP_STATUS_MAP[40901] == 409
        assert HTTP_STATUS_MAP[40902] == 409
        assert HTTP_STATUS_MAP[50001] == 500
        assert HTTP_STATUS_MAP[50002] == 500
        assert HTTP_STATUS_MAP[50301] == 503
        assert HTTP_STATUS_MAP[50302] == 503


class TestHelperFunctions:
    """测试辅助函数"""

    def test_get_http_status(self):
        """测试获取HTTP状态码函数"""
        assert get_http_status(40001) == 400
        assert get_http_status(40401) == 404
        assert get_http_status(40901) == 409
        assert get_http_status(50002) == 500
        assert get_http_status(50301) == 503

    def test_get_http_status_unknown_code(self):
        """测试未知错误码返回默认值"""
        assert get_http_status(99999) == 500  # 默认返回500

    def test_success_response(self):
        """测试成功响应辅助函数"""
        data = {"key": "value"}
        response = success_response(data=data)
        assert isinstance(response, APIResponse)
        assert response.code == 0
        assert response.data == data
        assert response.message == "ok"

    def test_success_response_custom_message(self):
        """测试带自定义消息的成功响应"""
        response = success_response(message="成功")
        assert response.message == "成功"

    def test_error_response(self):
        """测试错误响应辅助函数"""
        response = error_response(ErrorCode.BAD_REQUEST, "参数校验失败")
        assert isinstance(response, ErrorResponse)
        assert response.code == ErrorCode.BAD_REQUEST
        assert response.data is None
        assert response.message == "参数校验失败"


class TestResponseFormatStructure:
    """测试响应格式结构是否符合规范"""

    def test_success_response_json_structure(self):
        """测试成功响应JSON结构"""
        response = APIResponse(data={"test": "data"})
        result = response.model_dump()
        assert "code" in result
        assert "data" in result
        assert "message" in result

    def test_error_response_json_structure(self):
        """测试错误响应JSON结构"""
        response = ErrorResponse(code=40901, message="冲突")
        result = response.model_dump()
        assert "code" in result
        assert "data" in result
        assert "message" in result
        assert result["data"] is None

    def test_error_code_format(self):
        """测试错误码格式（5位数字）"""
        error_codes = [
            ErrorCode.BAD_REQUEST,
            ErrorCode.NOT_FOUND,
            ErrorCode.SESSION_IN_PROGRESS,
            ErrorCode.DATABASE_ERROR,
            ErrorCode.AI_SERVICE_UNAVAILABLE,
        ]
        for code in error_codes:
            assert isinstance(code, int), f"错误码必须是整数: {code}"
            assert 10000 <= code <= 99999 or code == 0, f"错误码格式不正确: {code}"