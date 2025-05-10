"""
Load testing suite for TranslateLive using Locust.

Tests WebSocket connections, audio streaming, and translation pipeline under load.

Usage:
    locust -f tests/load/locustfile.py --host=http://localhost:8000

    # For 50 concurrent users:
    locust -f tests/load/locustfile.py --host=http://localhost:8000 \\
           --users 50 --spawn-rate 5 --run-time 5m
"""

import json
import random
import time
from locust import User, task, between, events
from websockets.sync.client import connect


class WebSocketUser(User):
    """
    Simulates a user connecting via WebSocket for real-time translation.
    """

    wait_time = between(1, 3)  # Wait 1-3 seconds between tasks

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.ws = None
        self.meeting_id = None
        self.user_id = None

    def on_start(self):
        """Called when a user starts - establish WebSocket connection."""
        # Generate IDs
        self.meeting_id = f"load_test_meeting_{random.randint(1, 10)}"
        self.user_id = f"user_{self.context()['user_id']}"

        # Build WebSocket URL
        ws_url = (
            f"ws://{self.host.replace('http://', '')}/ws/translate/{self.meeting_id}"
            f"?user_id={self.user_id}&source_lang=en&target_lang=es"
        )

        start_time = time.time()
        try:
            # Connect to WebSocket
            self.ws = connect(ws_url)

            # Record successful connection
            events.request.fire(
                request_type="WebSocket",
                name="connect",
                response_time=(time.time() - start_time) * 1000,
                response_length=0,
                exception=None,
                context=self.context(),
            )

            # Wait for welcome message
            welcome = self.ws.recv()
            events.request.fire(
                request_type="WebSocket",
                name="welcome_message",
                response_time=0,
                response_length=len(welcome),
                exception=None,
                context=self.context(),
            )

        except Exception as e:
            events.request.fire(
                request_type="WebSocket",
                name="connect",
                response_time=(time.time() - start_time) * 1000,
                response_length=0,
                exception=e,
                context=self.context(),
            )
            raise

    def on_stop(self):
        """Called when a user stops - close WebSocket connection."""
        if self.ws:
            try:
                self.ws.close()
            except:
                pass

    @task(weight=10)
    def send_audio_chunk(self):
        """Send a simulated audio chunk."""
        if not self.ws:
            return

        # Generate mock audio data (40ms chunk at 16kHz, 16-bit)
        # 16000 * 0.04 = 640 samples * 2 bytes = 1280 bytes
        audio_chunk = b"\x00" * 1280

        start_time = time.time()
        try:
            self.ws.send(audio_chunk)

            # Record request
            events.request.fire(
                request_type="WebSocket",
                name="send_audio",
                response_time=(time.time() - start_time) * 1000,
                response_length=len(audio_chunk),
                exception=None,
                context=self.context(),
            )

        except Exception as e:
            events.request.fire(
                request_type="WebSocket",
                name="send_audio",
                response_time=(time.time() - start_time) * 1000,
                response_length=0,
                exception=e,
                context=self.context(),
            )

    @task(weight=5)
    def receive_message(self):
        """Receive messages from server (heartbeats, translations)."""
        if not self.ws:
            return

        start_time = time.time()
        try:
            # Non-blocking receive with timeout
            self.ws.settimeout(0.1)
            message = self.ws.recv()

            # Record response
            events.request.fire(
                request_type="WebSocket",
                name="receive_message",
                response_time=(time.time() - start_time) * 1000,
                response_length=len(message) if isinstance(message, (bytes, str)) else 0,
                exception=None,
                context=self.context(),
            )

        except TimeoutError:
            # No message available, not an error
            pass
        except Exception as e:
            events.request.fire(
                request_type="WebSocket",
                name="receive_message",
                response_time=(time.time() - start_time) * 1000,
                response_length=0,
                exception=e,
                context=self.context(),
            )


class HTTPUser(User):
    """
    Simulates HTTP-only users hitting health/status endpoints.
    """

    wait_time = between(5, 15)

    @task
    def health_check(self):
        """Hit the health check endpoint."""
        with self.client.get("/health/live", catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Got status code {response.status_code}")

    @task
    def readiness_check(self):
        """Hit the readiness check endpoint."""
        with self.client.get("/health/ready", catch_response=True) as response:
            if response.status_code in [200, 503]:
                response.success()
            else:
                response.failure(f"Got unexpected status code {response.status_code}")

    @task
    def full_health_status(self):
        """Get full health status."""
        with self.client.get("/health", catch_response=True) as response:
            if response.status_code in [200, 503]:
                try:
                    data = response.json()
                    if "status" in data:
                        response.success()
                    else:
                        response.failure("Missing 'status' field")
                except:
                    response.failure("Invalid JSON response")
            else:
                response.failure(f"Got status code {response.status_code}")


# Event handlers for custom statistics
@events.init.add_listener
def on_locust_init(environment, **kwargs):
    """Initialize custom statistics."""
    print("="*60)
    print("TranslateLive Load Testing Suite")
    print("="*60)
    print(f"Target: {environment.host}")
    print(f"Users: {environment.runner.target_user_count if hasattr(environment.runner, 'target_user_count') else 'N/A'}")
    print("="*60)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Print summary when test stops."""
    print("\n" + "="*60)
    print("Load Test Complete")
    print("="*60)

    stats = environment.stats
    print(f"Total Requests: {stats.total.num_requests}")
    print(f"Total Failures: {stats.total.num_failures}")
    print(f"Average Response Time: {stats.total.avg_response_time:.2f}ms")
    print(f"Min Response Time: {stats.total.min_response_time:.2f}ms")
    print(f"Max Response Time: {stats.total.max_response_time:.2f}ms")
    print(f"Requests/sec: {stats.total.total_rps:.2f}")
    print("="*60)


# Custom load shape for gradual ramp-up
from locust import LoadTestShape


class StagesLoadShape(LoadTestShape):
    """
    Load test with multiple stages:
    1. Ramp up to 10 users over 1 minute
    2. Hold at 10 users for 2 minutes
    3. Ramp up to 50 users over 2 minutes
    4. Hold at 50 users for 5 minutes
    5. Ramp down to 0
    """

    stages = [
        {"duration": 60, "users": 10, "spawn_rate": 1},    # Stage 1
        {"duration": 180, "users": 10, "spawn_rate": 1},   # Stage 2
        {"duration": 300, "users": 50, "spawn_rate": 5},   # Stage 3
        {"duration": 600, "users": 50, "spawn_rate": 5},   # Stage 4
        {"duration": 660, "users": 0, "spawn_rate": 10},   # Stage 5
    ]

    def tick(self):
        """Return user count and spawn rate for current time."""
        run_time = self.get_run_time()

        for stage in self.stages:
            if run_time < stage["duration"]:
                return (stage["users"], stage["spawn_rate"])

        return None
