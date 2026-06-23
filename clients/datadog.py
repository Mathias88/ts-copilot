from typing import Protocol

from mocks.datadog_apm import ERROR_RATE_RESPONSE, PERCENTILES_TOTAL_RESPONSE, THROUGHPUT_RESPONSE


class DatadogClient(Protocol):
    def get_latency_percentiles(self, endpoint: str) -> dict: ...
    def get_error_rate(self, endpoint: str) -> dict: ...
    def get_throughput(self, service: str) -> dict: ...


class MockDatadogClient:
    """Devuelve datos pre-grabados del incidente simulado en mocks/datadog_apm.py."""

    def get_latency_percentiles(self, endpoint: str) -> dict:
        return PERCENTILES_TOTAL_RESPONSE

    def get_error_rate(self, endpoint: str) -> dict:
        return ERROR_RATE_RESPONSE

    def get_throughput(self, service: str) -> dict:
        return THROUGHPUT_RESPONSE
