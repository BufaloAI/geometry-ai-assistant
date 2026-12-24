import xml.etree.ElementTree as ET

from geometry.primitives import Angle, Circle, Point, Segment
from render.svg import render, render_svg


def test_svg_renderer_produces_valid_deterministic_xml_with_stable_ids() -> None:
    points = {
        "A": Point("A", 0.0, 0.0),
        "B": Point("B", 1.0, 0.0),
        "C": Point("C", 1.0, 1.0),
    }
    segments = {
        "AB": Segment(points["A"], points["B"]),
        "BC": Segment(points["B"], points["C"]),
        "AC": Segment(points["A"], points["C"]),
    }
    circles = {"O": Circle(Point("O", 0.5, 0.5), 0.5)}
    angles = {"ABC": Angle(points["A"], points["B"], points["C"])}

    first = render_svg(
        points=points,
        segments=segments,
        circles=circles,
        angles=angles,
    )
    second = render_svg(
        points=points,
        segments=segments,
        circles=circles,
        angles=angles,
    )

    root = ET.fromstring(first)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "viewBox" in root.attrib
    assert first == second
    assert 'id="pt-A"' in first
    assert 'id="seg-AB"' in first
    assert 'id="circle-O"' in first
    assert 'id="label-C"' in first
    assert render(points=points, segments=segments) == render_svg(
        points=points, segments=segments
    )


def test_svg_renderer_draw_ops_emit_stable_mark_elements() -> None:
    points = {
        "A": Point("A", 0.0, 0.0),
        "B": Point("B", 1.0, 0.0),
        "C": Point("C", 1.0, 1.0),
        "D": Point("D", 0.0, 1.0),
    }
    segments = {
        "AB": Segment(points["A"], points["B"]),
        "CD": Segment(points["C"], points["D"]),
    }
    draw_ops = [
        {"op": "mark_parallel", "objs": ["AB", "CD"]},
        {"op": "mark_equal_len", "objs": ["AB", "CD"]},
        {"op": "mark_equal_angle", "objs": ["ABC", "BCD"]},
        {"op": "mark_right", "objs": ["BA", "BC"]},
        {"op": "highlight", "objs": ["A", "AB"]},
        {"op": "add_line", "objs": ["A", "C"]},
        {"op": "add_point", "objs": ["D"]},
    ]

    output = render_svg(
        points=points,
        segments=segments,
        angles={
            "ABC": Angle(points["A"], points["B"], points["C"]),
            "BCD": Angle(points["B"], points["C"], points["D"]),
        },
        draw_ops=draw_ops,
    )

    ET.fromstring(output)
    for marker in (
        "mark-parallel-",
        "mark-equal_len-",
        "mark-equal_angle-",
        "mark-right-",
        "mark-highlight-",
        "mark-add_line-",
        "mark-add_point-",
    ):
        assert marker in output


def test_svg_point_labels_scale_to_a_readable_viewport_size() -> None:
    for scale in (1.0, 100.0):
        output = render_svg(
            points={
                "A": Point("A", 0.0, 0.0),
                "B": Point("B", scale, scale),
            }
        )
        root = ET.fromstring(output)
        view_span = float(root.attrib["viewBox"].split()[2])
        label = root.find(".//{http://www.w3.org/2000/svg}text")
        assert label is not None
        font_size = float(label.attrib["font-size"])
        rendered_size = font_size / view_span * int(root.attrib["width"])
        assert 12 <= rendered_size <= 28


def test_svg_scene_metadata_draws_polygons_filters_circles_and_hides_helpers() -> None:
    points = {
        "A": Point("A", 0.0, 0.0),
        "B": Point("B", 1.0, 0.0),
        "C": Point("C", 0.0, 1.0),
        "R": Point("R", 0.5, 0.5),
    }
    output = render_svg(
        points=points,
        circles={"circle-1": Circle(points["A"], 1.0), "circle-2": Circle(points["B"], 2.0)},
        circle_names=["circle-1"],
        polygons=[["A", "B", "C"]],
        hidden_points=["R"],
        label_offsets={"A": [0.1, -0.1]},
    )

    root = ET.fromstring(output)
    assert root.find(".//{http://www.w3.org/2000/svg}polygon") is not None
    assert root.find(".//{http://www.w3.org/2000/svg}circle[@id='circle-circle-1']") is not None
    assert root.find(".//{http://www.w3.org/2000/svg}circle[@id='circle-circle-2']") is None
    assert root.find(".//{http://www.w3.org/2000/svg}circle[@id='pt-R']") is None
    assert root.find(".//{http://www.w3.org/2000/svg}text[@id='label-R']") is None
    assert root.find(".//{http://www.w3.org/2000/svg}text[@id='label-A']").attrib["x"] != "0"
