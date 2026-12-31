from collections.abc import Generator
import json
from pathlib import Path
import threading
import time

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    sync_playwright,
)
import pytest
import uvicorn

from web_harness.app import create_app


_ROOT = Path(__file__).parents[1]
_PROBLEMS = _ROOT / "problems"


@pytest.fixture(scope="module")
def browser_page() -> Generator[tuple[Page, list[str]], None, None]:
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(_PROBLEMS),
            host="127.0.0.1",
            port=0,
            log_level="critical",
            access_log=False,
        )
    )
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    if not server.started:
        server.should_exit = True
        server_thread.join(timeout=5)
        raise RuntimeError("browser-test web server did not start")

    playwright: Playwright | None = None
    browser: Browser | None = None
    context: BrowserContext | None = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            has_touch=True,
        )
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: errors.append(message.text)
            if message.type == "error"
            else None,
        )
        page.goto(f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}")
        page.locator("#figure svg").wait_for()
        yield page, errors
    finally:
        if context is not None:
            context.close()
        if browser is not None:
            browser.close()
        if playwright is not None:
            playwright.stop()
        server.should_exit = True
        server_thread.join(timeout=5)
        assert not server_thread.is_alive()


def _select_problem(page: Page, problem_id: str, name: str) -> None:
    page.locator("#problem-select").select_option(problem_id)
    page.wait_for_function(
        "(expected) => document.querySelector('#problem-title').textContent === expected",
        arg=name,
    )
    page.locator("#figure svg").wait_for()


def test_every_problem_loads_its_declared_scene_without_console_errors(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    page.set_viewport_size({"width": 1280, "height": 900})
    for problem_path in sorted(_PROBLEMS.glob("*.json")):
        problem = json.loads(problem_path.read_text(encoding="utf-8"))
        _select_problem(page, problem["id"], problem["name"])
        assert page.locator("#figure polygon").count() == len(
            problem["display"]["polygons"]
        )
        if problem["display"]["circles"]:
            for circle_name in problem["display"]["circles"]:
                assert page.locator(f"#circle-{circle_name}").count() == 1
        for hidden_name in problem["display"]["hidden_points"]:
            assert page.locator(f"#pt-{hidden_name}").count() == 0
            assert page.locator(f"#label-{hidden_name}").count() == 0
        label_boxes = page.locator("#points text").evaluate_all(
            "(labels) => labels.map((label) => { const box = label.getBoundingClientRect(); " +
            "return {left: box.left, right: box.right, top: box.top, bottom: box.bottom}; })"
        )
        for index, first in enumerate(label_boxes):
            for second in label_boxes[index + 1 :]:
                overlap_x = min(first["right"], second["right"]) - max(
                    first["left"],
                    second["left"],
                )
                overlap_y = min(first["bottom"], second["bottom"]) - max(
                    first["top"],
                    second["top"],
                )
                assert overlap_x <= 0 or overlap_y <= 0, problem_path.name
    assert not errors


def test_point_and_circle_drags_recheck_claims_and_unique_controls_work(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    page.set_viewport_size({"width": 1280, "height": 900})

    _select_problem(page, "centroid_midpoint_collinear", "Centroid lies on a median")
    page.locator(".step").first.click()
    assert "is-dimmed" in (page.locator("#pt-B").get_attribute("class") or "")
    assert "is-dimmed" not in (page.locator("#pt-A").get_attribute("class") or "")
    page.locator("#figure").click(position={"x": 8, "y": 8})
    assert page.locator("#figure .is-dimmed").count() == 0
    assert page.locator(".step.is-selected").count() == 0
    page.locator(".step").first.click()
    point = page.locator("#pt-A")
    before = point.get_attribute("cx")
    box = point.bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(
        box["x"] + box["width"] / 2 + 40,
        box["y"] + box["height"] / 2 + 22,
        steps=5,
    )
    page.mouse.up()
    page.wait_for_function(
        "(before) => document.querySelector('#pt-A')?.getAttribute('cx') !== before",
        arg=before,
    )
    assert "Goal VERIFIED" in page.locator("#goal-status").inner_text()

    _select_problem(
        page,
        "inscribed_angle_same_chord",
        "Inscribed angles on the same chord",
    )
    circle_point = page.locator("#pt-E")
    circle_before = circle_point.get_attribute("cx")
    circle_box = circle_point.bounding_box()
    assert circle_box is not None
    page.mouse.move(
        circle_box["x"] + circle_box["width"] / 2,
        circle_box["y"] + circle_box["height"] / 2,
    )
    page.mouse.down()
    page.mouse.move(
        circle_box["x"] + circle_box["width"] / 2 + 30,
        circle_box["y"] + circle_box["height"] / 2 + 25,
        steps=4,
    )
    page.mouse.up()
    page.wait_for_function(
        "(before) => document.querySelector('#pt-E')?.getAttribute('cx') !== before",
        arg=circle_before,
    )
    assert page.locator("#circle-D").count() == 1
    assert "Goal VERIFIED" in page.locator("#goal-status").inner_text()

    _select_problem(
        page,
        "right_triangle_incenter",
        "Incenter distance in a 3-4-5 right triangle",
    )
    figure = page.locator("#figure svg")
    original_transform = figure.get_attribute("style") or ""
    figure_box = figure.bounding_box()
    assert figure_box is not None
    page.mouse.move(
        figure_box["x"] + figure_box["width"] / 2,
        figure_box["y"] + figure_box["height"] / 2,
    )
    page.mouse.down()
    page.mouse.move(
        figure_box["x"] + figure_box["width"] / 2 + 25,
        figure_box["y"] + figure_box["height"] / 2 + 18,
        steps=3,
    )
    page.mouse.up()
    assert (figure.get_attribute("style") or "") != original_transform
    page.locator("#rotate-figure").evaluate(
        "(input) => { input.value = '45'; input.dispatchEvent(new Event('input', {bubbles: true})); }"
    )
    assert "rotate(45deg)" in (figure.get_attribute("style") or "")

    page.locator("#rotate-figure").evaluate(
        "(input) => { input.value = '0'; input.dispatchEvent(new Event('input', {bubbles: true})); }"
    )
    page.reload()
    _select_problem(
        page,
        "right_triangle_incenter",
        "Incenter distance in a 3-4-5 right triangle",
    )
    figure = page.locator("#figure svg")
    figure_box = figure.bounding_box()
    assert figure_box is not None
    touch_x = figure_box["x"] + 70
    touch_y = figure_box["y"] + 70
    cdp = page.context.new_cdp_session(page)
    cdp.send(
        "Input.dispatchTouchEvent",
        {
            "type": "touchStart",
            "touchPoints": [
                {"x": touch_x, "y": touch_y, "id": 1},
                {"x": touch_x + 70, "y": touch_y, "id": 2},
            ],
        },
    )
    cdp.send(
        "Input.dispatchTouchEvent",
        {
            "type": "touchMove",
            "touchPoints": [
                {"x": touch_x + 35, "y": touch_y - 35, "id": 1},
                {"x": touch_x + 35, "y": touch_y + 35, "id": 2},
            ],
        },
    )
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    assert "rotate(90deg)" in (figure.get_attribute("style") or "")

    parameter_input = page.get_by_role("spinbutton", name="length_is(A, B, 4)")
    parameter_input.fill("5")
    parameter_input.press("Tab")
    page.get_by_role("spinbutton", name="length_is(A, B, 5)").wait_for()
    page.wait_for_function(
        "() => document.querySelector('#pt-B')?.getAttribute('cx') !== '4'"
    )
    assert "Goal BROKEN" in page.locator("#goal-status").inner_text()

    assert not errors


def test_phone_layout_and_review_screenshots(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    _select_problem(page, "centroid_midpoint_collinear", "Centroid lies on a median")
    screenshot_dir = _ROOT / "docs" / "screens"
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page.screenshot(
        path=str(screenshot_dir / "centroid-midpoint-collinear.png"),
        full_page=True,
    )

    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(100)
    assert page.evaluate(
        "() => document.documentElement.scrollWidth <= window.innerWidth"
    )
    page.screenshot(
        path=str(screenshot_dir / "centroid-midpoint-collinear-mobile.png"),
        full_page=True,
    )
    assert not errors


def test_chat_requires_confirmation_and_renders_model_text_without_html(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    page.locator("#chat-description").fill(
        "Show that a midpoint divides a segment into equal halves."
    )
    page.locator("#chat-parse").click()
    page.locator("#chat-spec:not([hidden])").wait_for()
    assert page.locator("#chat-goal").input_value() == "eq_len(A, M, M, B)"

    page.locator("#chat-solve").click()
    page.wait_for_function(
        "() => document.querySelector('#solve-output').textContent.includes('Confirm the edited problem spec')"
    )

    injected_text = '<img src=x onerror="window.chatXss=1">'

    def inject_model_text(route) -> None:
        response = route.fetch()
        result = response.json()
        result["status"] = "goal_not_verified"
        result["final_steps"][-1]["why"] = injected_text
        result["figure"]["steps"][-1]["why"] = injected_text
        result["figure"]["steps"][-1]["status"] = "broken"
        route.fulfill(response=response, json=result)

    page.route("**/api/chat/solve", inject_model_text)
    page.locator("#chat-confirmed").check()
    page.locator("#chat-solve").click()
    page.wait_for_function(
        "() => document.querySelector('#solve-output').textContent.includes('UNSOLVED (goal_not_verified; mock)')"
    )

    assert injected_text in page.locator("#steps").inner_text()
    assert page.locator("#steps img").count() == 0
    assert page.evaluate("window.chatXss") is None
    assert "1 verified partial step(s) are shown below." in page.locator(
        "#solve-output"
    ).inner_text()
    page.unroute("**/api/chat/solve", inject_model_text)
    assert not errors


def test_general_math_page_marks_model_output_unverified_and_renders_text(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    injection = '<img src=x onerror="window.generalMathXss=1">'
    captured_question: list[str] = []
    captured_profiles: list[str] = []

    def mock_general_math(route) -> None:
        captured_question.append(route.request.post_data_json["question"])
        captured_profiles.append(route.request.post_data_json["profile"])
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "answer": injection,
                    "status": "unverified",
                    "profile": "open",
                    "model": "Qwen3-4B-Q8_0",
                }
            ),
        )

    page.route("**/api/general-math/solve", mock_general_math)
    page.locator("#general-math-tab").click()
    page.locator("#general-math-page").wait_for(state="visible")
    assert "UNVERIFIED" in page.locator("#general-math-page").inner_text()
    assert "Qwen3-4B-Q8_0" in page.locator(
        "#general-math-model-status"
    ).inner_text()
    assert page.locator("#general-math-model option[value=grpo]").count() == 1
    page.locator("#general-math-question").fill("Solve 2x + 3 = 11.")
    page.locator("#general-math-submit").click()
    page.wait_for_function(
        "(expected) => document.querySelector('#general-math-answer').textContent === expected",
        arg=injection,
    )

    assert captured_question == ["Solve 2x + 3 = 11."]
    assert captured_profiles == ["open"]
    assert "Qwen3-4B-Q8_0" in page.locator(
        "#general-math-active-model"
    ).inner_text()
    assert page.locator("#general-math-answer img").count() == 0
    assert page.evaluate("window.generalMathXss") is None
    page.locator("#geometry-tab").click()
    page.locator("#geometry-page").wait_for(state="visible")
    assert page.locator("#figure svg").count() == 1
    assert not errors


def test_turkish_interface_translates_and_persists_language(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    page.locator("#geometry-tab").click()
    page.locator("#language-select").select_option("en")
    page.locator("#language-select").select_option("tr")

    assert page.locator("html").get_attribute("lang") == "tr"
    assert page.locator("#geometry-tab").inner_text() == "Geometri sohbeti"
    assert page.locator("#chat-heading").inner_text() == "Geometri sorusu sorun"
    page.locator("#problem-select").select_option("thales_right_angle")
    assert page.locator("#problem-select option:checked").inner_text() == (
        "Yarım çemberde çevre açı"
    )
    page.wait_for_function(
        "() => document.querySelector('#problem-title').textContent === 'Yarım çemberde çevre açı'"
    )
    assert "AE çapını gören çevre açı diktir." in page.locator(
        "#steps"
    ).inner_text()
    page.locator("#general-math-tab").click()
    assert page.locator("#general-math-heading").inner_text() == "Genel matematik"
    assert "DOĞRULANMADI" in page.locator(
        "#general-math-page"
    ).inner_text()
    assert "GRPO" in page.locator(
        "#general-math-model option[value=grpo]"
    ).inner_text()
    assert page.locator("#general-math-model-status").inner_text()

    page.reload()
    page.locator("#figure svg").wait_for()
    assert page.locator("html").get_attribute("lang") == "tr"
    assert page.locator("#geometry-tab").inner_text() == "Geometri sohbeti"
    page.locator("#language-select").select_option("en")
    assert page.locator("html").get_attribute("lang") == "en"
    assert not errors


def test_grpo_profile_stays_disabled_until_explicitly_enabled(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    grpo_enabled = [False]

    def mock_config(route) -> None:
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "product_name": "BufaloAI Turkish Mathematics Expert",
                    "default_general_math_profile": "open",
                    "general_math_profiles": [
                        {
                            "id": "open",
                            "model": "Qwen3-4B-Q8_0",
                            "configured": True,
                            "enabled": True,
                        },
                        {
                            "id": "grpo",
                            "model": "training-checkpoint",
                            "configured": True,
                            "enabled": grpo_enabled[0],
                        },
                    ],
                }
            ),
        )

    page.route("**/api/config", mock_config)
    page.reload()
    page.locator("#figure svg").wait_for()
    grpo_option = page.locator("#general-math-model option[value=grpo]")
    assert grpo_option.evaluate("(option) => option.disabled"), grpo_option.inner_text()
    assert "disabled while training" in grpo_option.inner_text()

    page.locator("#language-select").select_option("tr")
    assert "eğitim sırasında devre dışı" in grpo_option.inner_text()
    grpo_enabled[0] = True
    page.unroute("**/api/config", mock_config)
    page.route("**/api/config", mock_config)
    page.reload()
    page.locator("#figure svg").wait_for()
    grpo_option = page.locator("#general-math-model option[value=grpo]")
    assert not grpo_option.evaluate("(option) => option.disabled")
    submitted_profiles: list[str] = []

    def mock_grpo_solve(route) -> None:
        submitted_profiles.append(route.request.post_data_json["profile"])
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "answer": "Mock GRPO response",
                    "status": "unverified",
                    "profile": "grpo",
                    "model": "training-checkpoint",
                }
            ),
        )

    page.route("**/api/general-math/solve", mock_grpo_solve)
    page.locator("#general-math-tab").click()
    page.locator("#general-math-model").select_option("grpo")
    page.locator("#general-math-question").fill("Solve x = 2.")
    page.locator("#general-math-submit").click()
    page.wait_for_function(
        "() => document.querySelector('#general-math-active-model').textContent.includes('training-checkpoint')"
    )
    assert submitted_profiles == ["grpo"]
    page.locator("#language-select").select_option("en")
    assert not errors


def test_image_ocr_transcript_flows_through_parse_and_confirmation(
    browser_page: tuple[Page, list[str]],
) -> None:
    page, errors = browser_page
    page.locator("#geometry-tab").click()
    page.locator("#language-select").select_option("en")
    transcription = (
        "ABC üçgeninde AB = 4, AC = 3. A açısı dik. "
        "D iç merkez; DB uzunluğunu bulun."
    )
    ocr_requests: list[str] = []
    parsed_descriptions: list[str] = []

    def mock_ocr(route) -> None:
        ocr_requests.append(route.request.headers.get("content-type", ""))
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"transcription": transcription}),
        )

    def capture_parse_request(route) -> None:
        parsed_descriptions.append(route.request.post_data_json["description"])
        route.continue_()

    page.route("**/api/chat/ocr", mock_ocr)
    page.route("**/api/chat/parse", capture_parse_request)
    page.locator("#chat-description").fill("Find DB.")
    page.locator("#chat-image").set_input_files(
        {
            "name": "problem.png",
            "mimeType": "image/png",
            "buffer": b"\x89PNG\r\n\x1a\nexample",
        }
    )
    page.locator("#chat-parse").click()
    page.locator("#chat-spec:not([hidden])").wait_for()

    assert ocr_requests == ["image/png"]
    assert len(parsed_descriptions) == 1
    assert "Find DB." in parsed_descriptions[0]
    assert transcription in parsed_descriptions[0]
    assert "fixed sample spec" in page.locator("#chat-notice").inner_text()
    assert page.locator("#chat-ocr-result").is_visible()
    assert page.locator("#chat-ocr-text").input_value() == transcription
    assert page.locator("#chat-confirmed").is_checked() is False
    corrected_transcription = transcription + " Cevap DB uzunluğu."
    page.locator("#chat-ocr-text").fill(corrected_transcription)
    page.locator("#chat-parse").click()
    page.wait_for_function(
        "() => document.querySelector('#chat-spec').hidden === false"
    )
    assert ocr_requests == ["image/png"]
    assert len(parsed_descriptions) == 2
    assert corrected_transcription in parsed_descriptions[1]
    assert page.locator("#chat-confirmed").is_checked() is False
    page.locator("#chat-confirmed").check()
    page.locator("#chat-goal").fill(page.locator("#chat-goal").input_value())
    assert page.locator("#chat-confirmed").is_checked() is False
    page.locator("#chat-solve").click()
    page.wait_for_function(
        "() => document.querySelector('#solve-output').textContent.includes('Confirm the edited problem spec')"
    )
    page.locator("#chat-confirmed").check()
    page.locator("#chat-solve").click()
    page.wait_for_function(
        "() => document.querySelector('#solve-output').textContent.includes('SOLVED (mock; 1 attempt)')"
    )
    assert "Goal VERIFIED" in page.locator("#goal-status").inner_text()
    page.unroute("**/api/chat/ocr", mock_ocr)
    page.unroute("**/api/chat/parse", capture_parse_request)
    assert not errors
