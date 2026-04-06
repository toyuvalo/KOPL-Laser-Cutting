"""
Image -> SVG -> G-code converter for laser engraving.
Supports: PNG, JPG, BMP, GIF, SVG
"""

import subprocess
import tempfile
import math
import re
import os
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image
from svgpathtools import parse_path


def image_to_svg(image_path, threshold=128, invert=False):
    """Convert raster image to SVG using potrace."""
    img = Image.open(image_path).convert('L')

    if invert:
        img = Image.eval(img, lambda x: 255 - x)

    # Threshold to black/white
    img = img.point(lambda x: 0 if x < threshold else 255, '1')

    # Save as BMP for potrace
    with tempfile.NamedTemporaryFile(suffix='.bmp', delete=False) as bmp_file:
        bmp_path = bmp_file.name
        img.save(bmp_path)

    svg_path = bmp_path.replace('.bmp', '.svg')

    try:
        subprocess.run(
            ['potrace', bmp_path, '-s', '-o', svg_path,
             '--flat', '--turdsize', '2'],
            check=True, capture_output=True
        )
        with open(svg_path, 'r') as f:
            svg_content = f.read()
        return svg_content
    finally:
        os.unlink(bmp_path)
        if os.path.exists(svg_path):
            os.unlink(svg_path)


def parse_svg_paths(svg_content):
    """Extract all paths from SVG content, return list of polygon point lists."""
    root = ET.fromstring(svg_content)
    ns = {'svg': 'http://www.w3.org/2000/svg'}

    # Get SVG dimensions
    width = root.get('width', '100')
    height = root.get('height', '100')
    # Strip units
    w = float(re.sub(r'[^0-9.]', '', width))
    h = float(re.sub(r'[^0-9.]', '', height))

    # Check viewBox
    viewbox = root.get('viewBox')
    if viewbox:
        parts = viewbox.split()
        w = float(parts[2])
        h = float(parts[3])

    # Find all path elements (handle namespaced and non-namespaced)
    paths = root.findall('.//svg:path', ns) + root.findall('.//path')

    all_polygons = []
    for path_el in paths:
        d = path_el.get('d', '')
        if not d:
            continue
        try:
            path = parse_path(d)
        except Exception:
            continue

        # Sample points along each subpath
        # Split on M/m commands to get separate subpaths
        points = []
        num_samples = max(100, int(path.length() / 0.5))
        for i in range(num_samples + 1):
            t = i / num_samples
            try:
                pt = path.point(t)
                points.append((pt.real, pt.imag))
            except Exception:
                continue

        if len(points) > 2:
            all_polygons.append(points)

    return all_polygons, w, h


def parse_transform(transform_str):
    """Parse SVG transform string, return (tx, ty, sx, sy)."""
    tx, ty, sx, sy = 0, 0, 1, 1
    if not transform_str:
        return tx, ty, sx, sy

    translate = re.search(r'translate\(([-\d.]+)[,\s]+([-\d.]+)\)', transform_str)
    if translate:
        tx = float(translate.group(1))
        ty = float(translate.group(2))

    scale = re.search(r'scale\(([-\d.]+)[,\s]+([-\d.]+)\)', transform_str)
    if not scale:
        scale = re.search(r'scale\(([-\d.]+)\)', transform_str)
    if scale:
        sx = float(scale.group(1))
        sy = float(scale.group(2)) if scale.lastindex >= 2 else sx

    return tx, ty, sx, sy


def apply_transform(x, y, tx, ty, sx, sy):
    """Apply SVG transform: translate then scale."""
    return x * sx + tx, y * sy + ty


def split_subpaths(svg_content):
    """Split SVG paths at M commands to get individual closed shapes."""
    root = ET.fromstring(svg_content)
    ns = {'svg': 'http://www.w3.org/2000/svg'}

    viewbox = root.get('viewBox')
    w, h = 100, 100
    if viewbox:
        parts = viewbox.split()
        w, h = float(parts[2]), float(parts[3])

    # Collect all paths with their parent group transforms
    path_data = []
    for g in root.findall('.//svg:g', ns) + root.findall('.//g'):
        transform_str = g.get('transform', '')
        tx, ty, sx, sy = parse_transform(transform_str)
        for path_el in g.findall('svg:path', ns) + g.findall('path'):
            d = path_el.get('d', '')
            if d:
                path_data.append((d, tx, ty, sx, sy))

    # Also get paths not in groups
    for path_el in root.findall('svg:path', ns) + root.findall('path'):
        d = path_el.get('d', '')
        if d and not any(d == pd[0] for pd in path_data):
            path_data.append((d, 0, 0, 1, 1))

    all_subpaths = []
    for d, tx, ty, sx, sy in path_data:
        # Split d string at M/m commands
        subpath_strings = re.split(r'(?=[Mm])', d)
        for sp_str in subpath_strings:
            sp_str = sp_str.strip()
            if not sp_str:
                continue
            try:
                path = parse_path(sp_str)
                if path.length() < 1:
                    continue
            except Exception:
                continue

            points = []
            num_samples = max(50, int(path.length() / 0.5))
            for i in range(num_samples + 1):
                t = i / num_samples
                try:
                    pt = path.point(t)
                    px, py = apply_transform(pt.real, pt.imag, tx, ty, sx, sy)
                    points.append((px, py))
                except Exception:
                    continue

            if len(points) > 2:
                all_subpaths.append(points)

    return all_subpaths, w, h


def get_bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


def bbox_area(points):
    minx, maxx, miny, maxy = get_bbox(points)
    return (maxx - minx) * (maxy - miny)


def bbox_contains(outer_pts, inner_pts):
    ob = get_bbox(outer_pts)
    ib = get_bbox(inner_pts)
    return (ob[0] <= ib[0] + 0.5 and ob[1] >= ib[1] - 0.5 and
            ob[2] <= ib[2] + 0.5 and ob[3] >= ib[3] - 0.5)


def scanline_fill(polygons, spacing, angle_deg):
    """Even-odd scanline fill across multiple polygons."""
    all_pts = [p for poly in polygons for p in poly]
    if not all_pts:
        return []

    angle = math.radians(angle_deg)
    cos_a, sin_a = math.cos(angle), math.sin(angle)

    rotated_polys = []
    for poly in polygons:
        rotated_polys.append(
            [(x * cos_a + y * sin_a, -x * sin_a + y * cos_a) for x, y in poly]
        )

    all_rotated = [p for poly in rotated_polys for p in poly]
    min_ry = min(p[1] for p in all_rotated)
    max_ry = max(p[1] for p in all_rotated)

    fill_lines = []
    y_scan = min_ry + spacing * 0.5

    while y_scan < max_ry:
        intersections = []
        for rpoly in rotated_polys:
            n = len(rpoly)
            for i in range(n):
                j = (i + 1) % n
                y1, y2 = rpoly[i][1], rpoly[j][1]
                if y1 == y2:
                    continue
                if min(y1, y2) <= y_scan < max(y1, y2):
                    x1, x2 = rpoly[i][0], rpoly[j][0]
                    t = (y_scan - y1) / (y2 - y1)
                    ix = x1 + t * (x2 - x1)
                    intersections.append(ix)

        intersections.sort()
        for k in range(0, len(intersections) - 1, 2):
            rx1, rx2 = intersections[k], intersections[k + 1]
            ax1 = rx1 * cos_a - y_scan * sin_a
            ay1 = rx1 * sin_a + y_scan * cos_a
            ax2 = rx2 * cos_a - y_scan * sin_a
            ay2 = rx2 * sin_a + y_scan * cos_a
            fill_lines.append(((ax1, ay1), (ax2, ay2)))
        y_scan += spacing

    return fill_lines


def polygons_to_gcode(subpaths, svg_w, svg_h, settings):
    """Convert polygons to G-code with scaling, fills, and hole detection."""
    target_h = settings.get('height_mm', 20)
    target_w = settings.get('width_mm', None)
    outline_power = settings.get('outline_power', 250)
    outline_feed = settings.get('outline_feed', 400)
    fill_power = settings.get('fill_power', 180)
    fill_feed = settings.get('fill_feed', 500)
    fill_spacing = settings.get('fill_spacing', 0.5)
    fill_angle = settings.get('fill_angle', 45)
    crosshatch = settings.get('crosshatch', True)
    do_fill = settings.get('do_fill', True)

    # Calculate scale
    if target_w:
        scale = target_w / svg_w
    else:
        scale = target_h / svg_h

    # Deduplicate subpaths by bounding box
    seen = set()
    unique = []
    for sp in subpaths:
        bb = tuple(round(v, 1) for v in get_bbox(sp))
        if bb not in seen:
            seen.add(bb)
            unique.append(sp)

    # Sort by area (largest first) for hole detection
    unique.sort(key=lambda p: -bbox_area(p))

    # Detect holes: smaller shapes fully inside larger ones
    is_hole_of = {}
    for i, inner in enumerate(unique):
        for j, outer in enumerate(unique):
            if i == j:
                continue
            if bbox_area(inner) < bbox_area(outer) and bbox_contains(outer, inner):
                is_hole_of[i] = j
                break

    # Find min coords for offset to origin
    all_pts = [p for sp in unique for p in sp]
    min_x = min(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)

    # SVG Y is inverted (top=0), flip for CNC (bottom=0)
    max_y = max(p[1] for p in all_pts)

    def transform(x, y):
        return ((x - min_x) * scale, (max_y - y) * scale)

    # Build parent->holes mapping
    parent_holes = {}
    for hole_idx, parent_idx in is_hole_of.items():
        parent_holes.setdefault(parent_idx, []).append(hole_idx)

    lines = ['G21', 'G90', 'M4 S0']

    for i, sp in enumerate(unique):
        if i in is_hole_of:
            continue  # drawn as part of parent

        # Transform points
        transformed = [transform(x, y) for x, y in sp]

        # Outline
        x0, y0 = transformed[0]
        lines.append(f'G0 S0 X{x0:.3f} Y{y0:.3f}')
        for x, y in transformed[1:]:
            lines.append(f'G1 X{x:.3f} Y{y:.3f} S{outline_power} F{outline_feed}')
        # Close shape
        lines.append(f'G1 X{x0:.3f} Y{y0:.3f} S{outline_power} F{outline_feed}')

        # Draw hole outlines
        hole_indices = parent_holes.get(i, [])
        hole_transformed = []
        for hi in hole_indices:
            ht = [transform(x, y) for x, y in unique[hi]]
            hole_transformed.append(ht)
            hx0, hy0 = ht[0]
            lines.append(f'G0 S0 X{hx0:.3f} Y{hy0:.3f}')
            for x, y in ht[1:]:
                lines.append(f'G1 X{x:.3f} Y{y:.3f} S{outline_power} F{outline_feed}')
            lines.append(f'G1 X{hx0:.3f} Y{hy0:.3f} S{outline_power} F{outline_feed}')

        # Fill with even-odd rule (respecting holes)
        if do_fill:
            all_polys = [transformed] + hole_transformed
            fill = scanline_fill(all_polys, fill_spacing, fill_angle)
            for (x1, y1), (x2, y2) in fill:
                lines.append(f'G0 S0 X{x1:.3f} Y{y1:.3f}')
                lines.append(f'G1 X{x2:.3f} Y{y2:.3f} S{fill_power} F{fill_feed}')

            if crosshatch:
                fill2 = scanline_fill(all_polys, fill_spacing, -fill_angle)
                for (x1, y1), (x2, y2) in fill2:
                    lines.append(f'G0 S0 X{x1:.3f} Y{y1:.3f}')
                    lines.append(f'G1 X{x2:.3f} Y{y2:.3f} S{fill_power} F{fill_feed}')

    lines.append('G0 S0 X0 Y0')  # return home
    lines.append('M5')

    return '\n'.join(lines) + '\n'


def convert(image_path, settings=None):
    """Full pipeline: image -> SVG -> G-code."""
    if settings is None:
        settings = {}

    defaults = {
        'height_mm': 20,
        'width_mm': None,
        'outline_power': 250,
        'outline_feed': 400,
        'fill_power': 180,
        'fill_feed': 500,
        'fill_spacing': 0.5,
        'fill_angle': 45,
        'crosshatch': True,
        'do_fill': True,
        'threshold': 128,
        'invert': False,
    }
    defaults.update(settings)
    settings = defaults

    ext = Path(image_path).suffix.lower()

    if ext == '.svg':
        with open(image_path, 'r') as f:
            svg_content = f.read()
    else:
        svg_content = image_to_svg(
            image_path,
            threshold=settings['threshold'],
            invert=settings['invert']
        )

    subpaths, svg_w, svg_h = split_subpaths(svg_content)

    if not subpaths:
        raise ValueError("No paths found in image. Try adjusting the threshold.")

    gcode = polygons_to_gcode(subpaths, svg_w, svg_h, settings)

    # Calculate output dimensions
    all_lines = gcode.split('\n')
    max_x = max_y = 0
    for line in all_lines:
        xm = re.search(r'X([\d.]+)', line)
        ym = re.search(r'Y([\d.]+)', line)
        if xm:
            max_x = max(max_x, float(xm.group(1)))
        if ym:
            max_y = max(max_y, float(ym.group(1)))

    info = {
        'width_mm': round(max_x, 1),
        'height_mm': round(max_y, 1),
        'num_paths': len(subpaths),
        'num_lines': len(all_lines),
    }

    return gcode, svg_content, info
