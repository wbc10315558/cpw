"""统一的 API 异常类型。

所有业务异常都带 ``status_code`` 与 ``detail``，由 :mod:`app.main` 中的异常处理器
统一转换为 ``{"detail": "..."}``，满足契约“错误体统一为 {"detail": "..."}”的要求。
"""

from __future__ import annotations


class ApiError(Exception):
    """业务异常基类：携带 HTTP 状态码与面向调用方的中文说明。"""

    status_code: int = 500

    def __init__(self, detail: str, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(ApiError):
    """未知 dt / 网格 / 街道 / 区 → 404。"""

    status_code = 404


class UnprocessableError(ApiError):
    """非法 metric / direction / scope / slot 组合等 → 422。"""

    status_code = 422


class DBUnavailableError(ApiError):
    """MySQL 连接或查询失败 → 503（不泄露密码等敏感信息）。"""

    status_code = 503


class DataUnavailableError(ApiError):
    """服务表缺少必需的数据/指标键（如 ads_data_quality 缺键）→ 503。"""

    status_code = 503
