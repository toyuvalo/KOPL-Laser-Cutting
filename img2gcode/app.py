#!/usr/bin/env python3
"""
img2gcode - Web UI for converting images to laser engraving G-code.
Run: python3 app.py
Open: http://127.0.0.1:5000
"""

import os
import json
from pathlib import Path

from flask import (Flask, render_template, request, send_file,
                   jsonify, redirect, url_for)

from converter import convert

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB

ALLOWED_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tiff', '.svg'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/convert', methods=['POST'])
def convert_image():
    if 'image' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['image']
    if not file.filename:
        return jsonify({'error': 'No file selected'}), 400

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        return jsonify({'error': f'Unsupported format: {ext}'}), 400

    # Save upload
    upload_path = os.path.join(app.config['UPLOAD_FOLDER'], 'input' + ext)
    file.save(upload_path)

    # Parse settings from form
    settings = {
        'height_mm': float(request.form.get('height_mm', 20)),
        'width_mm': None,
        'outline_power': int(request.form.get('outline_power', 250)),
        'outline_feed': int(request.form.get('outline_feed', 400)),
        'fill_power': int(request.form.get('fill_power', 180)),
        'fill_feed': int(request.form.get('fill_feed', 500)),
        'fill_spacing': float(request.form.get('fill_spacing', 0.5)),
        'fill_angle': int(request.form.get('fill_angle', 45)),
        'crosshatch': request.form.get('crosshatch', 'on') == 'on',
        'do_fill': request.form.get('do_fill', 'on') == 'on',
        'threshold': int(request.form.get('threshold', 128)),
        'invert': request.form.get('invert', 'off') == 'on',
    }

    width_mm = request.form.get('width_mm', '').strip()
    if width_mm:
        settings['width_mm'] = float(width_mm)

    try:
        gcode, svg_content, info = convert(upload_path, settings)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    # Save outputs
    gcode_path = os.path.join(app.config['UPLOAD_FOLDER'], 'output.gcode')
    svg_path = os.path.join(app.config['UPLOAD_FOLDER'], 'output.svg')

    with open(gcode_path, 'w') as f:
        f.write(gcode)
    with open(svg_path, 'w') as f:
        f.write(svg_content)

    return jsonify({
        'success': True,
        'info': info,
        'settings': settings,
        'svg': svg_content,
        'gcode_preview': gcode[:5000],
    })


@app.route('/download/gcode')
def download_gcode():
    path = os.path.join(app.config['UPLOAD_FOLDER'], 'output.gcode')
    if not os.path.exists(path):
        return 'No G-code generated yet', 404
    return send_file(path, as_attachment=True, download_name='laser_output.gcode')


@app.route('/download/svg')
def download_svg():
    path = os.path.join(app.config['UPLOAD_FOLDER'], 'output.svg')
    if not os.path.exists(path):
        return 'No SVG generated yet', 404
    return send_file(path, as_attachment=True, download_name='traced_output.svg')


if __name__ == '__main__':
    print("img2gcode running at http://127.0.0.1:5000")
    app.run(debug=True, host='127.0.0.1', port=5000)
