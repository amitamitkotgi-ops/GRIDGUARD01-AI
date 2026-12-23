"""
simulator/sensor_simulator.py
==============================
WHAT:  Continuous telemetry simulator that mimics an ESP32 sending sensor
       data to the FastAPI backend every ~5 seconds.

WHY:   Physical ESP32 hardware is not required during software development.
       This simulator generates realistic readings for all six scenarios so
       the entire backend + AI pipeline can be exercised without hardware.

HOW:   Run from the project root (backend must be running first):
           python -m simulator.sensor_simulator

       Or use the batch script:
           scripts\\run_simulator.bat

       The simulator:
         1. Generates a reading using the selected scenario.
         2. POSTs it to POST /api/telemetry.
         3. Logs the response.
         4. Sleeps ~5 seconds.
         5. Repeats until CTRL+C.

CONFIGURATION (via environment variables or .env):
       SIMULATOR_API_URL  — backend base URL (default: http://localhost:8000)
       SIMULATOR_SCENARIO — scenario name (default: NORMAL)
                            Valid values: NORMAL, HIGH_CURRENT, HIGH_TEMPERATURE,
                                          VOLTAGE_DROP, POWER_SPIKE, EQUIPMENT_DEGRADATION
       SIMULATOR_DEVICE_ID    — device identifier (default: ESP32_001)
       SIMULATOR_EQUIPMENT_ID — equipment identifier (default: MOTOR_001)
       SIMULATOR_INTERVAL     — seconds between readings (default: 5)
"""

from __future__ import annotations

import os
import random
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

# Load .env if it exists (project root)
load_dotenv()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from simulator.scenarios import ALL_SCENARIOS, ScenarioParams
from backend.utils.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------
API_URL        = os.getenv("SIMULATOR_API_URL", "http://localhost:8000")
SCENARIO_NAME  = os.getenv("SIMULATOR_SCENARIO", "NORMAL").upper()
DEVICE_ID      = os.getenv("SIMULATOR_DEVICE_ID", "ESP32_001")
EQUIPMENT_ID   = os.getenv("SIMULATOR_EQUIPMENT_ID", "MOTOR_001")
INTERVAL       = float(os.getenv("SIMULATOR_INTERVAL", "5"))
_SEED_ENV      = os.getenv("SIMULATOR_SEED")
DEFAULT_SEED   = int(_SEED_ENV) if _SEED_ENV not in (None, "") else None

TELEMETRY_ENDPOINT = f"{API_URL}/api/telemetry"


@dataclass
class SimulatorConfig:
    """Validated configuration for a deterministic SimulatorEngine."""

    scenario: str = "NORMAL"
    seed: Optional[int] = None
    equipment_id: str = "MOTOR_001"
    device_id: str = "ESP32_001"
    interval_seconds: float = 5.0
    voltage_baseline: Optional[float] = None
    current_baseline: Optional[float] = None
    temperature_baseline: Optional[float] = None
    noise_scale: float = 1.0
    start_time: Optional[datetime] = None

    def __post_init__(self) -> None:
        self.scenario = self.scenario.strip().upper()
        if self.scenario not in ALL_SCENARIOS:
            raise ValueError(f"Unknown scenario {self.scenario!r}. Valid: {list(ALL_SCENARIOS.keys())}")
        if not (0.5 <= self.interval_seconds <= 3600.0):
            raise ValueError("interval_seconds must be between 0.5 and 3600.0.")
        if not (0.0 <= self.noise_scale <= 10.0):
            raise ValueError("noise_scale must be between 0.0 and 10.0.")
        if self.voltage_baseline is not None and not (0.0 <= self.voltage_baseline <= 1000.0):
            raise ValueError("voltage_baseline must be between 0.0 and 1000.0 V.")
        if self.current_baseline is not None and not (0.0 <= self.current_baseline <= 1000.0):
            raise ValueError("current_baseline must be between 0.0 and 1000.0 A.")
        if self.temperature_baseline is not None and not (-50.0 <= self.temperature_baseline <= 250.0):
            raise ValueError("temperature_baseline must be between -50.0 and 250.0 °C.")


# ---------------------------------------------------------------------------
# Reading generator
# ---------------------------------------------------------------------------
def generate_reading(
    scenario: ScenarioParams,
    cumulative_energy_wh: float,
    interval_seconds: float,
    step: int,
    rng: Optional[random.Random] = None,
    device_id: str = DEVICE_ID,
    equipment_id: str = EQUIPMENT_ID,
    voltage_baseline: Optional[float] = None,
    current_baseline: Optional[float] = None,
    temperature_baseline: Optional[float] = None,
    noise_scale: float = 1.0,
    timestamp: Optional[datetime] = None,
) -> tuple[dict[str, Any], float]:
    """Generate one realistic telemetry reading for a given scenario.

    Uses an explicit `random.Random` instance when provided so global random
    state is never mutated and seeded runs are 100% deterministic.
    """
    rand = rng if rng is not None else random

    base_v = voltage_baseline if voltage_baseline is not None else scenario.voltage_mean
    base_i = current_baseline if current_baseline is not None else scenario.current_mean
    base_t = temperature_baseline if temperature_baseline is not None else scenario.temperature_mean

    # Apply any drift (used by EQUIPMENT_DEGRADATION)
    current_mean = base_i + (scenario.current_drift_per_step * step)
    temp_mean    = base_t + (scenario.temperature_drift_per_step * step)

    # Cap drifted values at physical limits
    current_mean = min(current_mean, 20.0)
    temp_mean    = min(temp_mean, 150.0)

    # Add Gaussian noise — more natural than uniform random
    voltage_v     = round(rand.gauss(base_v,       (scenario.voltage_noise * noise_scale) / 2), 3)
    current_a     = round(rand.gauss(current_mean, (scenario.current_noise * noise_scale) / 2), 3)
    temperature_c = round(rand.gauss(temp_mean,    (scenario.temperature_noise * noise_scale) / 2), 3)

    # Clamp to physical limits — values cannot go negative
    voltage_v     = max(0.0, voltage_v)
    current_a     = max(0.0, current_a)
    temperature_c = max(-20.0, temperature_c)

    # P = V × I
    power_w = round(voltage_v * current_a, 4)

    # Accumulate energy:  E += P × (t / 3600)
    energy_increment_wh = round(power_w * (interval_seconds / 3600.0), 6)
    new_energy_wh = round(cumulative_energy_wh + energy_increment_wh, 6)

    ts = timestamp if timestamp is not None else datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    return {
        "timestamp":     ts.isoformat(),
        "device_id":     device_id,
        "equipment_id":  equipment_id,
        "source":        "simulator",
        "voltage_v":     voltage_v,
        "current_a":     current_a,
        "power_w":       power_w,
        "temperature_c": temperature_c,
        "energy_wh":     new_energy_wh,
        "status":        scenario.label,
    }, new_energy_wh


class SimulatorEngine:
    """Stateful, deterministic-capable simulator instance with isolated RNG."""

    def __init__(self, config: Optional[SimulatorConfig] = None) -> None:
        self.config = config or SimulatorConfig()
        self.session_id = f"sim-{uuid.uuid4().hex[:8]}"
        self.step = 0
        self.sample_count = 0
        self.cumulative_energy_wh = 0.0
        self._rng = random.Random(self.config.seed)

    def reset(self, new_config: Optional[SimulatorConfig] = None) -> None:
        """Reset step, energy accumulator, and re-seed the isolated RNG."""
        if new_config is not None:
            self.config = new_config
        self.step = 0
        self.sample_count = 0
        self.cumulative_energy_wh = 0.0
        self._rng = random.Random(self.config.seed)

    def next_reading(self, timestamp: Optional[datetime] = None) -> dict[str, Any]:
        """Generate the next telemetry reading and advance internal state."""
        scenario = ALL_SCENARIOS[self.config.scenario]
        ts = timestamp
        if ts is None and self.config.start_time is not None:
            ts = self.config.start_time + timedelta(
                seconds=self.step * self.config.interval_seconds
            )

        reading, new_energy = generate_reading(
            scenario=scenario,
            cumulative_energy_wh=self.cumulative_energy_wh,
            interval_seconds=self.config.interval_seconds,
            step=self.step,
            rng=self._rng,
            device_id=self.config.device_id,
            equipment_id=self.config.equipment_id,
            voltage_baseline=self.config.voltage_baseline,
            current_baseline=self.config.current_baseline,
            temperature_baseline=self.config.temperature_baseline,
            noise_scale=self.config.noise_scale,
            timestamp=ts,
        )
        self.cumulative_energy_wh = new_energy
        self.step += 1
        self.sample_count += 1
        return reading


# ---------------------------------------------------------------------------
# Simulator main loop
# ---------------------------------------------------------------------------
def run(scenario_name: str = SCENARIO_NAME) -> None:
    """Run the simulator continuously.

    Args:
        scenario_name: Which scenario to simulate (default: env var).

    Exits cleanly on CTRL+C.
    """
    # Validate scenario
    if scenario_name not in ALL_SCENARIOS:
        logger.error(
            "Unknown scenario %r. Valid options: %s",
            scenario_name,
            ", ".join(ALL_SCENARIOS.keys()),
        )
        sys.exit(1)

    scenario = ALL_SCENARIOS[scenario_name]

    logger.info("=" * 60)
    logger.info("  GridGuard AI — Telemetry Simulator")
    logger.info("  Scenario  : %s", scenario.name)
    logger.info("  Target    : %s", TELEMETRY_ENDPOINT)
    logger.info("  Device    : %s", DEVICE_ID)
    logger.info("  Equipment : %s", EQUIPMENT_ID)
    logger.info("  Interval  : %.1f seconds", INTERVAL)
    logger.info("  Press CTRL+C to stop.")
    logger.info("=" * 60)

    # Wait briefly for the backend to be ready (useful when both are started together)
    logger.info("Waiting 2 seconds for backend to be ready...")
    time.sleep(2)

    cumulative_energy_wh = 0.0
    step = 0

    with httpx.Client(timeout=10.0) as client:
        while True:
            try:
                reading, cumulative_energy_wh = generate_reading(
                    scenario=scenario,
                    cumulative_energy_wh=cumulative_energy_wh,
                    interval_seconds=INTERVAL,
                    step=step,
                )

                response = client.post(TELEMETRY_ENDPOINT, json=reading, headers={"X-API-Key": os.environ["OPERATOR_KEY"]})

                if response.status_code == 201:
                    data = response.json()
                    logger.info(
                        "Sent #%d | id=%-4d V=%5.2fV  A=%5.3fA  W=%6.3fW  T=%5.1fC  E=%8.4fWh  alerts=%d",
                        step + 1,
                        data.get("telemetry_id", 0),
                        reading["voltage_v"],
                        reading["current_a"],
                        reading["power_w"],
                        reading["temperature_c"],
                        reading["energy_wh"],
                        data.get("alerts_generated", 0),
                    )
                else:
                    logger.warning(
                        "Backend returned %d: %s",
                        response.status_code,
                        response.text[:200],
                    )

                step += 1

            except httpx.ConnectError:
                logger.error(
                    "Cannot connect to backend at %s. "
                    "Is the backend running? Retrying in %ds...",
                    TELEMETRY_ENDPOINT,
                    int(INTERVAL),
                )
            except httpx.TimeoutException:
                logger.warning("Request timed out. Backend may be overloaded. Retrying...")
            except Exception as exc:
                logger.error("Unexpected simulator error: %s", exc)

            # Sleep until next reading
            # Use the configured interval with a tiny random jitter (±0.5s)
            jitter = random.uniform(-0.5, 0.5)
            sleep_time = max(1.0, INTERVAL + jitter)
            time.sleep(sleep_time)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    # Allow passing scenario as a command-line argument:
    #   python -m simulator.sensor_simulator HIGH_CURRENT
    scenario_arg = sys.argv[1].upper() if len(sys.argv) > 1 else SCENARIO_NAME
    try:
        run(scenario_arg)
    except KeyboardInterrupt:
        logger.info("Simulator stopped by user.")
