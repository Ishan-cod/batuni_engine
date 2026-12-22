import os
import time
import base64
import binascii

from typing import Any

import httpx


# ==========================================
# JUDGE0 STATUS CODES
# ==========================================

STATUS_NAMES = {
    1: "In Queue",
    2: "Processing",
    3: "Accepted",
    4: "Wrong Answer",
    5: "Time Limit Exceeded",
    6: "Compilation Error",
    7: "Runtime Error (SIGSEGV)",
    8: "Runtime Error (SIGXFSZ)",
    9: "Runtime Error (SIGFPE)",
    10: "Runtime Error (SIGABRT)",
    11: "Runtime Error (NZEC)",
    12: "Runtime Error (Other)",
    13: "Internal Error",
    14: "Exec Format Error",
}


class Judge0Client:

    # ==========================================
    # INITIALIZATION
    # ==========================================

    def __init__(
        self,
        base_url: str,
        language_ids: dict[str, int],
        auth_token: str | None = None,
        poll_interval: float = 0.5,
        poll_timeout: float = 90.0,
    ):

        self.base_url = base_url.rstrip("/")

        self.language_ids = language_ids

        self.poll_interval = poll_interval

        self.poll_timeout = poll_timeout

        # Resolve authentication token.
        # Explicit constructor argument takes priority.
        self.auth_token = (
            auth_token
            or os.getenv("JUDGE0_AUTH_TOKEN")
        )

        if not self.auth_token:
            raise RuntimeError(
                "JUDGE0_AUTH_TOKEN is missing"
            )

        headers = {
            "Content-Type": "application/json",
            "X-Auth-Token": self.auth_token,
        }

        self.http = httpx.Client(
            headers=headers,
            timeout=30.0,
        )

    # ==========================================
    # LANGUAGE ID
    # ==========================================

    def language_id(self, language: str) -> int:

        language = language.lower().strip()

        if language not in self.language_ids:
            raise ValueError(
                f"Judge0 language ID not configured: {language}"
            )

        return self.language_ids[language]

    # ==========================================
    # BASE64 RESPONSE DECODING
    # ==========================================

    @staticmethod
    def decode_result_fields(result: dict[str, Any]) -> dict[str, Any]:
        fields = ("stdout", "stderr", "compile_output", "message")

        for field in fields:
            value = result.get(field)

            if not isinstance(value, str) or not value:
                continue

            try:
                decoded = base64.b64decode(value, validate=True)
                result[field] = decoded.decode("utf-8", errors="replace")
            except (binascii.Error, ValueError):
                # Some Judge0 responses may already contain plain text.
                result[field] = value

        return result

    # ==========================================
    # HTTP REQUEST
    # ==========================================

    def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> Any:

        response = self.http.request(
            method,
            f"{self.base_url}{endpoint}",
            **kwargs,
        )

        try:

            response.raise_for_status()

        except httpx.HTTPStatusError as exc:

            raise RuntimeError(
                f"Judge0 API error {response.status_code}: "
                f"{response.text[:1000]}"
            ) from exc

        try:

            return response.json()

        except ValueError as exc:

            raise RuntimeError(
                "Judge0 returned an invalid JSON response"
            ) from exc

    # ==========================================
    # EXECUTE TEST CASES
    # ==========================================

    def execute_testcases(
        self,
        source_code: str,
        language: str,
        testcases: list[dict[str, Any]],
        execution_limits: dict[str, Any],
    ) -> list[dict[str, Any]]:

        if not testcases:
            raise ValueError(
                "No test cases supplied"
            )

        lang_id = self.language_id(language)

        # --------------------------------------
        # CONVERT EXECUTION LIMITS
        # --------------------------------------

        # Question bank:
        # time_limit_ms -> milliseconds
        # memory_limit_mb -> MB
        #
        # Judge0:
        # cpu_time_limit -> seconds
        # memory_limit -> KB

        cpu_time_limit = (
            execution_limits.get(
                "time_limit_ms",
                2000,
            ) / 1000
        )

        memory_limit = (
            execution_limits.get(
                "memory_limit_mb",
                256,
            ) * 1000
        )

        # --------------------------------------
        # BUILD BATCH SUBMISSIONS
        # --------------------------------------

        submissions = []

        for testcase in testcases:

            submissions.append({

                "source_code": source_code,

                "language_id": lang_id,

                "stdin": testcase["input"],

                "expected_output": testcase["expected_output"],

                "cpu_time_limit": cpu_time_limit,

                "memory_limit": memory_limit,
            })

        # --------------------------------------
        # CREATE SUBMISSIONS
        # --------------------------------------

        created = self._request(
            "POST",
            "/submissions/batch",
            params={
                "base64_encoded": "false",
            },
            json={
                "submissions": submissions,
            },
        )

        if not isinstance(created, list):
            raise RuntimeError(
                f"Unexpected Judge0 batch response: {created}"
            )

        if len(created) != len(testcases):
            raise RuntimeError(
                "Judge0 returned an unexpected number "
                "of submissions"
            )

        tokens = []

        for item in created:

            if not isinstance(item, dict) or "token" not in item:
                raise RuntimeError(
                    f"Judge0 submission creation failed: {item}"
                )

            tokens.append(item["token"])

        # --------------------------------------
        # POLL SUBMISSION RESULTS
        # --------------------------------------

        deadline = time.monotonic() + self.poll_timeout

        results_by_token = {}

        while True:

            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "Judge0 execution timed out while "
                    "polling submissions"
                )

            payload = self._request(
                "GET",
                "/submissions/batch",
                params={
                    "tokens": ",".join(tokens),

                    # Request Base64-encoded textual fields.
                    # This prevents UTF-8 conversion failures.
                    "base64_encoded": "true",
                },
            )

            results = (
                payload.get("submissions", [])
                if isinstance(payload, dict)
                else payload
            )

            if not isinstance(results, list):
                raise RuntimeError(
                    f"Unexpected Judge0 polling response: {payload}"
                )

            # Store received results by token.
            for result in results:

                if result.get("token"):
                    results_by_token[result["token"]] = result

            # Identify pending submissions.
            pending = []

            for token in tokens:

                result = results_by_token.get(token)

                if result is None:
                    pending.append(token)
                    continue

                status = result.get("status", {})

                status_id = (
                    status.get("id")
                    if isinstance(status, dict)
                    else result.get("status_id")
                )

                if status_id in (1, 2):
                    pending.append(token)

                elif status_id is None:
                    raise RuntimeError(
                        f"Judge0 returned no status for token {token}"
                    )

            if not pending:
                break

            time.sleep(self.poll_interval)

        # --------------------------------------
        # BUILD FINAL RESULTS
        # --------------------------------------

        final_results = []

        # Preserve original testcase ordering.
        for token in tokens:

            result = results_by_token[token]

            # Decode stdout, stderr, compile_output and message.
            result = self.decode_result_fields(
                dict(result)
            )

            status = result.get("status", {})

            status_id = (
                status.get("id")
                if isinstance(status, dict)
                else result.get("status_id")
            )

            status_description = (
                status.get("description")
                if isinstance(status, dict)
                else None
            )

            final_results.append({

                "status_id": status_id,

                "status": (
                    status_description
                    or STATUS_NAMES.get(
                        status_id,
                        "Unknown"
                    )
                ),

                "passed": status_id == 3,

                "stdout": result.get("stdout"),

                "stderr": result.get("stderr"),

                "compile_output": result.get("compile_output"),

                "message": result.get("message"),

                "time": result.get("time"),

                "memory": result.get("memory"),
            })

        return final_results



    def run_program(
        self,
        source_code: str,
        language: str,
        stdin: str,
        execution_limits: dict[str, Any],
    ) -> dict[str, Any]:
        """Run a trusted program without comparing expected output."""

        if not source_code.strip():
            raise ValueError("Source code is empty")

        lang_id = self.language_id(language)

        cpu_time_limit = (
            execution_limits.get("time_limit_ms", 2000) / 1000
        )
        memory_limit = (
            execution_limits.get("memory_limit_mb", 256) * 1000
        )

        created = self._request(
            "POST",
            "/submissions",
            params={
                "base64_encoded": "false",
                "wait": "false",
            },
            json={
                "source_code": source_code,
                "language_id": lang_id,
                "stdin": stdin,
                "cpu_time_limit": cpu_time_limit,
                "memory_limit": memory_limit,
            },
        )

        token = created.get("token") if isinstance(created, dict) else None

        if not token:
            raise RuntimeError(
                f"Judge0 did not return a submission token: {created}"
            )

        deadline = time.monotonic() + self.poll_timeout

        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "Judge0 reference execution timed out"
                )

            result = self._request(
                "GET",
                f"/submissions/{token}",
                params={"base64_encoded": "true"},
            )

            if not isinstance(result, dict):
                raise RuntimeError(
                    f"Unexpected Judge0 submission response: {result}"
                )

            status = result.get("status") or {}

            status_id = (
                status.get("id")
                if isinstance(status, dict)
                else result.get("status_id")
            )

            if status_id not in (1, 2):
                result = self.decode_result_fields(dict(result))

                return {
                    "status_id": status_id,
                    "status": (
                        status.get("description")
                        if isinstance(status, dict)
                        else STATUS_NAMES.get(status_id, "Unknown")
                    ),
                    "stdout": result.get("stdout"),
                    "stderr": result.get("stderr"),
                    "compile_output": result.get("compile_output"),
                    "message": result.get("message"),
                    "time": result.get("time"),
                    "memory": result.get("memory"),
                }

            time.sleep(self.poll_interval)



    # ==========================================
    # CLOSE HTTP CLIENT
    # ==========================================

    def close(self):

        self.http.close()
