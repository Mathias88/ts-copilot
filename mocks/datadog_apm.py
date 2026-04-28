"""
Mock de respuesta de la API de Datadog APM v2.
Endpoint: POST /api/v2/spans/analytics/aggregate

Simula el endpoint GET /orders con latencia anómala de ~4.8s desde las 13:20 UTC.

Duraciones en nanosegundos (1s = 1_000_000_000 ns).
Ventana: 2026-04-23T13:00:00Z → 2026-04-23T14:00:00Z  (60 buckets de 1 minuto)
Los valores de `computes` para type=timeseries son listas ordenadas por bucket;
los timestamps se derivan de filter.from + interval.
"""

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
_FILTER = {
    "from": "2026-04-23T13:00:00Z",
    "to": "2026-04-23T14:00:00Z",
    "query": 'service:paperclip-api resource_name:"GET /orders" env:production',
}

# Request body de referencia que generaría las respuestas de este mock.
REQUEST_BODY: dict = {
    "data": {
        "attributes": {
            "compute": [
                {
                    "aggregation": "avg",
                    "metric": "@duration",
                    "type": "timeseries",
                    "interval": "1m",
                },
                {"aggregation": "count", "type": "timeseries", "interval": "1m"},
            ],
            "filter": _FILTER,
        },
        "type": "aggregate_request",
    }
}

_NORMAL_NS = 180_000_000  # 180 ms  (baseline)
_SPIKE_NS = 4_800_000_000  # 4.8 s   (peak del incidente)


def _latency_series() -> list[int]:
    """60 valores de duración avg en ns: baseline → degradado gradual → spike sostenido."""
    baseline = [
        _NORMAL_NS,
        195_000_000,
        172_000_000,
        188_000_000,
        201_000_000,
        179_000_000,
        193_000_000,
        184_000_000,
        177_000_000,
        190_000_000,
        185_000_000,
        210_000_000,
        230_000_000,
    ]
    rampup = [
        310_000_000,
        680_000_000,
        1_420_000_000,
        2_350_000_000,
        3_700_000_000,
        4_510_000_000,
        4_780_000_000,
    ]
    spike = [
        _SPIKE_NS,
        4_820_000_000,
        4_795_000_000,
        4_810_000_000,
        4_830_000_000,
        4_800_000_000,
        4_760_000_000,
        4_815_000_000,
        4_800_000_000,
        4_790_000_000,
        4_820_000_000,
        4_805_000_000,
        4_810_000_000,
        4_800_000_000,
        4_795_000_000,
        4_800_000_000,
        4_810_000_000,
        4_800_000_000,
        4_780_000_000,
        4_800_000_000,
        4_820_000_000,
        4_800_000_000,
        4_810_000_000,
        4_800_000_000,
        4_790_000_000,
        4_800_000_000,
        4_810_000_000,
        4_800_000_000,
        4_820_000_000,
        4_800_000_000,
        4_810_000_000,
        4_800_000_000,
        4_800_000_000,
        4_810_000_000,
        4_795_000_000,
        4_800_000_000,
        4_820_000_000,
        4_800_000_000,
        4_810_000_000,
        4_800_000_000,
    ]
    return baseline + rampup + spike  # 60 buckets


def _hits_series() -> list[int]:
    """Requests/min: ~42 en baseline, baja a 12 durante el spike (timeouts de clientes)."""
    return (
        [42] * 13  # baseline (min 0–12)
        + [38, 35, 30, 20]  # degradado (min 13–16)
        + [12] * 43  # spike sostenido (min 17–59)
    )


def _error_rate_series() -> list[float]:
    """Error rate: 1% normal → 24% durante el spike."""
    return [0.01] * 13 + [0.03, 0.05, 0.10, 0.15] + [0.24] * 43


# ---------------------------------------------------------------------------
# Respuesta 1: throughput por minuto
# Simula Obtiene el volumen de requests por minuto para un servicio.
# ---------------------------------------------------------------------------
THROUGHPUT_RESPONSE: dict = {
    "data": [
        {
            "attributes": {
                "by": {
                    "resource_name": "GET /orders",
                    "service": "paperclip-api",
                    "env": "production",
                },
                "computes": {
                    "c0": _hits_series(),  # requests/min
                },
            },
            "id": "paperclip-api|GET /orders|production",
            "type": "bucket",
        }
    ],
    "meta": {
        "elapsed": 38,
        "request_id": "VGhyb3VnaHB1dHxwYXBlcmNsaXAtYXBpfEdFVCAvb3JkZXJz",
        "status": "done",
    },
}

# ---------------------------------------------------------------------------
# Respuesta 2: totales de percentiles en la ventana completa
# Claves descriptivas para que el LLM pueda interpretar los valores sin ambigüedad.
# Duraciones en nanosegundos (dividir por 1_000_000 para obtener ms, por 1_000_000_000 para s).
# ---------------------------------------------------------------------------
PERCENTILES_TOTAL_RESPONSE: dict = {
    "data": [
        {
            "attributes": {
                "by": {
                    "resource_name": "GET /orders",
                    "service": "paperclip-api",
                    "env": "production",
                },
                "computes": {
                    "p75_ns": 4_780_000_000,   # 4.78 s
                    "p90_ns": 5_100_000_000,   # 5.10 s
                    "p95_ns": 5_380_000_000,   # 5.38 s
                    "p99_ns": 6_200_000_000,   # 6.20 s
                    "max_ns": 9_210_000_000,   # 9.21 s
                },
            },
            "id": "paperclip-api|GET /orders|production",
            "type": "bucket",
        }
    ],
    "meta": {
        "elapsed": 54,
        "request_id": "UGVyY2VudGlsZXN8cGFwZXJjbGlwLWFwaXxHRVQgL29yZGVycw",
        "status": "done",
    },
}

# ---------------------------------------------------------------------------
# Respuesta 3: error rate timeseries
# Simula compute=[{avg, @error.rate, timeseries, 1m}]
# ---------------------------------------------------------------------------
ERROR_RATE_RESPONSE: dict = {
    "data": [
        {
            "attributes": {
                "by": {
                    "resource_name": "GET /orders",
                    "service": "paperclip-api",
                    "env": "production",
                },
                "computes": {
                    "c0": _error_rate_series(),  # avg error rate (0–1)
                },
            },
            "id": "paperclip-api|GET /orders|production",
            "type": "bucket",
        }
    ],
    "meta": {
        "elapsed": 41,
        "request_id": "RXJyb3JSYXRlfHBhcGVyY2xpcC1hcGl8R0VUIC9vcmRlcnM",
        "status": "done",
    },
}
