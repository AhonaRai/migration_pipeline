import os
import httpx
import pybreaker

ANALYSIS_SERVICE_URL = os.getenv("ANALYSIS_SERVICE_URL", "http://analysis-service:8002")

# Circuit breaker: opens after 3 consecutive failures, retries after 30 seconds
analysis_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=30,
    name="analysis_service_breaker"
)


@analysis_breaker
def call_analysis_service(object_id: int, object_name: str, source_code: str) -> dict:
    response = httpx.post(
        f"{ANALYSIS_SERVICE_URL}/analyze",
        json={
            "object_id": object_id,
            "object_name": object_name,
            "source_code": source_code
        },
        timeout=10.0
    )
    response.raise_for_status()
    return response.json()


def analyze_with_fallback(object_id: int, object_name: str, source_code: str) -> dict:
    try:
        result = call_analysis_service(object_id, object_name, source_code)
        result["fallback"] = False
        return result
    except pybreaker.CircuitBreakerError:
        return {
            "findings": [],
            "severity": "UNKNOWN",
            "s4hana_compatible": None,
            "findings_count": 0,
            "fallback": True,
            "message": "Analysis service unavailable — circuit breaker OPEN. Manual review required."
        }
    except Exception as e:
        return {
            "findings": [],
            "severity": "UNKNOWN",
            "s4hana_compatible": None,
            "findings_count": 0,
            "fallback": True,
            "message": f"Analysis service error: {str(e)}"
        }


def get_breaker_state() -> dict:
    return {
        "state": str(analysis_breaker.current_state),
        "fail_count": analysis_breaker.fail_counter,
        "fail_max": analysis_breaker.fail_max,
        "reset_timeout": analysis_breaker.reset_timeout
    }
