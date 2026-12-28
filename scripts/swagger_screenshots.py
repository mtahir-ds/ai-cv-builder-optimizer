"""Execute real requests in Swagger UI and save screenshots. Server must be running.

Run: python -m scripts.swagger_screenshots http://127.0.0.1:8000
"""

import re
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
JD = "Backend Developer. Required: Python, FastAPI, SQL. You will design APIs, write tests and review code."


def main() -> None:
    with sync_playwright() as p:
        page = p.chromium.launch().new_page(viewport={"width": 1200, "height": 900})
        page.set_default_timeout(120_000)

        def run(method: str, path: str, name: str, fill: dict) -> str:
            """Open one endpoint, fill it, execute, screenshot, and return the response body."""
            page.goto(f"{BASE}/docs")
            block = page.locator(f".opblock-{method}").filter(
                has=page.locator(f'.opblock-summary-path[data-path="{path}"]'))
            block.locator(".opblock-summary-control").click()
            block.get_by_role("button", name="Try it out").click()
            for label, value in fill.items():
                if label == "body":
                    block.locator("textarea").first.fill(value)
                else:
                    row = block.locator("tr").filter(has_text=label)   # path params and form fields
                    row.locator('input[type="text"], textarea').first.fill(value)
            if method == "post" and path == "/api/sessions":
                # leave the optional file fields out of the request
                for box in block.locator('input[type="checkbox"]').all():
                    box.uncheck()
            block.get_by_role("button", name="Execute").click()
            body = block.locator(".live-responses-table .microlight").first
            body.wait_for()
            block.screenshot(path=f"docs/evidence/{name}.png")
            return body.inner_text()

        reply = run("post", "/api/sessions", "swagger-1-create-session-201", {"job_description": JD})
        session = re.search(r'"session_id":\s*"([^"]+)"', reply).group(1)
        run("post", "/api/sessions/{session_id}/generate", "swagger-2-generate-too-early-409",
            {"session_id": session, "body": "{}"})
        run("post", "/api/sessions/{session_id}/answers", "swagger-3-finish-interview-200",
            {"session_id": session, "body": '{"finish": true}'})
        run("delete", "/api/sessions/{session_id}", "swagger-4-delete-204", {"session_id": session})
    print("done")


if __name__ == "__main__":
    main()
