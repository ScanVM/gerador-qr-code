import os
import csv
import zipfile
import tempfile
import json
import re
import unicodedata
from functools import lru_cache
from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageColor

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "output")
LAYOUT_CONFIG_PATH = os.path.join(BASE_DIR, "config", "layout.concierge_vip.json")
TEMPLATE_CACHE = {"key": None, "image": None}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)


class PlateConfigurationError(Exception):
    """Raised when required template settings/assets are invalid."""


def resolve_project_path(path):
    """Resolve relative project paths using repository root."""
    if os.path.isabs(path):
        return path
    return os.path.join(BASE_DIR, path)


def sanitize_filename(value):
    """Convert arbitrary names to filesystem-safe base names."""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", normalized).strip("._")
    return cleaned or "placa"


def normalize_title(value):
    """Normalize spacing and enforce uppercase title formatting."""
    cleaned = value.replace("_", " ")
    return " ".join(cleaned.strip().upper().split())


def format_display_title(value, config):
    """Apply dynamic title rules: numeric values become CAMAROTE XX."""
    normalized = normalize_title(value)
    if not normalized:
        return normalized

    prefix = normalize_title(str(config.get("title_prefix", "CAMAROTE")))
    padding = int(config.get("title_numeric_padding", 2))

    if normalized.isdigit():
        number = int(normalized)
        if padding > 0:
            return f"{prefix} {number:0{padding}d}"
        return f"{prefix} {number}"

    if normalized.startswith(prefix):
        return normalized

    return normalized


def build_unique_output_filename(base_name):
    """Ensure output filenames remain unique inside output directory."""
    safe_base = sanitize_filename(base_name)
    filename = f"{safe_base}.png"
    suffix = 2
    while os.path.exists(os.path.join(OUTPUT_FOLDER, filename)):
        filename = f"{safe_base}_{suffix}.png"
        suffix += 1
    return filename


def measure_text(draw, text, font, letter_spacing):
    """Measure width/height with explicit letter spacing."""
    if not text:
        return 0, 0, 0
    bbox = draw.textbbox((0, 0), text, font=font)
    width = (bbox[2] - bbox[0]) + max(len(text) - 1, 0) * letter_spacing
    height = bbox[3] - bbox[1]
    top = bbox[1]
    return width, height, top


def draw_text_with_letter_spacing(draw, text, x, y, font, color, letter_spacing):
    """Draw text character by character to support tracking."""
    cursor_x = x
    for index, char in enumerate(text):
        draw.text((cursor_x, y), char, font=font, fill=color)
        cursor_x += draw.textlength(char, font=font)
        if index < len(text) - 1:
            cursor_x += letter_spacing


def fit_title_into_box(draw, text, config):
    """Fit uppercase title into configured box, truncating with ellipsis when needed."""
    font_path = config["title_font_path"]
    letter_spacing = float(config.get("title_letter_spacing", 0))
    max_size = int(config["title_size_max"])
    min_size = int(config["title_size_min"])
    box_width = int(round(config["title_box_w"] * config["canvas_width"]))
    box_height = int(round(config["title_box_h"] * config["canvas_height"]))

    candidate = text
    while candidate:
        for font_size in range(max_size, min_size - 1, -1):
            font = load_font(font_path, font_size)
            width, height, top = measure_text(draw, candidate, font, letter_spacing)
            if width <= box_width and height <= box_height:
                return candidate, font, width, height, top

        stripped = candidate.rstrip(". ")
        if len(stripped) <= 1:
            break
        trimmed = stripped[:-1].rstrip()
        candidate = f"{trimmed}..." if trimmed else "..."

    fallback_font = load_font(font_path, min_size)
    fallback = "..."
    width, height, top = measure_text(draw, fallback, fallback_font, letter_spacing)
    return fallback, fallback_font, width, height, top


def load_layout_config():
    """Read and validate plate layout configuration."""
    if not os.path.exists(LAYOUT_CONFIG_PATH):
        raise PlateConfigurationError(
            f"Arquivo de configuracao nao encontrado: {os.path.relpath(LAYOUT_CONFIG_PATH, BASE_DIR)}"
        )

    with open(LAYOUT_CONFIG_PATH, "r", encoding="utf-8") as config_file:
        config = json.load(config_file)

    required_common = [
        "template_path",
        "canvas_width",
        "canvas_height",
        "dpi",
        "template_source_type",
        "qr_box_x",
        "qr_box_y",
        "qr_box_size",
        "title_box_x",
        "title_box_y",
        "title_box_w",
        "title_box_h",
        "title_font_path",
        "title_color",
        "title_size_max",
        "title_size_min",
        "title_letter_spacing",
        "title_prefix",
        "title_numeric_padding",
    ]
    source_type = str(config.get("template_source_type", "")).lower()
    if source_type not in {"image", "pdf"}:
        raise PlateConfigurationError("template_source_type deve ser 'image' ou 'pdf'.")

    source_required = ["template_pdf_path", "template_page_index"] if source_type == "pdf" else []
    missing = [key for key in required_common + source_required if key not in config]
    if missing:
        raise PlateConfigurationError(
            f"Configuracao incompleta em config/layout.concierge_vip.json. Campos ausentes: {', '.join(missing)}"
        )
    if int(config["title_size_min"]) > int(config["title_size_max"]):
        raise PlateConfigurationError("title_size_min nao pode ser maior que title_size_max.")
    if int(config["title_numeric_padding"]) < 0:
        raise PlateConfigurationError("title_numeric_padding nao pode ser negativo.")

    return config


def render_pdf_template(config):
    """Render plate template directly from PDF to preserve exact design fidelity."""
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise PlateConfigurationError(
            "Biblioteca pypdfium2 nao instalada. Execute: pip install -r requirements.txt "
            "(se falhar no Python 3.13, use Python 3.12)."
        ) from exc

    pdf_path = resolve_project_path(config["template_pdf_path"])
    if not os.path.exists(pdf_path):
        raise PlateConfigurationError(
            f"PDF da placa nao encontrado: {os.path.relpath(pdf_path, BASE_DIR)}"
        )

    page_index = int(config["template_page_index"])
    dpi = int(config["dpi"])
    scale = dpi / 72.0

    pdf = None
    page = None
    bitmap = None
    try:
        pdf = pdfium.PdfDocument(pdf_path)
        page_count = len(pdf)
        if page_index < 0 or page_index >= page_count:
            raise PlateConfigurationError(
                f"template_page_index invalido ({page_index}). PDF possui {page_count} pagina(s)."
            )

        page = pdf[page_index]
        try:
            bitmap = page.render(scale=scale, rotation=0, maybe_draw_annots=True)
        except TypeError:
            bitmap = page.render(scale=scale, rotation=0)

        if hasattr(bitmap, "to_pil"):
            image = bitmap.to_pil()
        elif isinstance(bitmap, Image.Image):
            image = bitmap
        else:
            raise PlateConfigurationError("Nao foi possivel converter renderizacao do PDF para imagem.")
        image = image.copy()
    except PlateConfigurationError:
        raise
    except Exception as exc:
        raise PlateConfigurationError(f"Nao foi possivel renderizar PDF da placa: {exc}") from exc
    finally:
        if hasattr(bitmap, "close"):
            bitmap.close()
        if hasattr(page, "close"):
            page.close()
        if hasattr(pdf, "close"):
            pdf.close()

    image = image.convert("RGB")
    expected_size = (int(config["canvas_width"]), int(config["canvas_height"]))
    if image.size != expected_size:
        width_delta = abs(image.size[0] - expected_size[0])
        height_delta = abs(image.size[1] - expected_size[1])
        if width_delta <= 2 and height_delta <= 2:
            image = image.resize(expected_size, resample=Image.Resampling.LANCZOS)
        else:
            raise PlateConfigurationError(
                f"Render do PDF retornou tamanho inesperado {image.size[0]}x{image.size[1]} "
                f"(esperado {expected_size[0]}x{expected_size[1]})."
            )

    return image


def load_template_from_image(config):
    """Load static template image when template_source_type=image."""
    template_path = resolve_project_path(config["template_path"])
    if not os.path.exists(template_path):
        raise PlateConfigurationError(
            f"Template nao encontrado: {os.path.relpath(template_path, BASE_DIR)}"
        )
    with Image.open(template_path) as source:
        image = source.convert("RGB")
    expected_size = (int(config["canvas_width"]), int(config["canvas_height"]))
    if image.size != expected_size:
        raise PlateConfigurationError(
            f"Tamanho do template invalido. Esperado {expected_size[0]}x{expected_size[1]}, "
            f"recebido {image.size[0]}x{image.size[1]}."
        )
    return image


def build_template_cache_key(config):
    """Build cache key from config and source mtimes."""
    config_mtime = os.path.getmtime(LAYOUT_CONFIG_PATH)
    source_type = str(config.get("template_source_type", "image")).lower()
    common = (
        source_type,
        config_mtime,
        int(config["canvas_width"]),
        int(config["canvas_height"]),
        int(config["dpi"]),
    )

    if source_type == "pdf":
        pdf_path = resolve_project_path(config["template_pdf_path"])
        if not os.path.exists(pdf_path):
            raise PlateConfigurationError(
                f"PDF da placa nao encontrado: {os.path.relpath(pdf_path, BASE_DIR)}"
            )
        return common + (pdf_path, os.path.getmtime(pdf_path), int(config["template_page_index"]))

    template_path = resolve_project_path(config["template_path"])
    if not os.path.exists(template_path):
        raise PlateConfigurationError(
            f"Template nao encontrado: {os.path.relpath(template_path, BASE_DIR)}"
        )
    return common + (template_path, os.path.getmtime(template_path))


def load_template_image():
    """Load cached plate template and re-render when config/source changes."""
    config = load_layout_config()
    cache_key = build_template_cache_key(config)
    cached_image = TEMPLATE_CACHE.get("image")
    cached_key = TEMPLATE_CACHE.get("key")
    if cached_image is not None and cached_key == cache_key:
        return cached_image

    source_type = str(config.get("template_source_type", "image")).lower()
    if source_type == "pdf":
        image = render_pdf_template(config)
    else:
        image = load_template_from_image(config)

    TEMPLATE_CACHE["key"] = cache_key
    TEMPLATE_CACHE["image"] = image
    return image


@lru_cache(maxsize=128)
def load_font(font_path, font_size):
    """Load and cache TTF fonts used in composition."""
    absolute_font_path = resolve_project_path(font_path)
    if not os.path.exists(absolute_font_path):
        raise PlateConfigurationError(
            f"Fonte nao encontrada: {os.path.relpath(absolute_font_path, BASE_DIR)}"
        )
    return ImageFont.truetype(absolute_font_path, size=int(font_size))


def clear_output_folder():
    """Remove all files from output folder"""
    for filename in os.listdir(OUTPUT_FOLDER):
        file_path = os.path.join(OUTPUT_FOLDER, filename)
        if os.path.isfile(file_path):
            os.remove(file_path)


def create_qr_image(data, target_size):
    """Generate and resize QR image preserving sharp module edges."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return image.resize((target_size, target_size), resample=Image.Resampling.NEAREST)


def generate_plate(link, nome, config=None):
    """Compose final plate image: template + centered QR + title."""
    if config is None:
        config = load_layout_config()
    template = load_template_image()
    plate = template.copy()

    canvas_width = int(config["canvas_width"])
    canvas_height = int(config["canvas_height"])
    dpi = int(config["dpi"])

    qr_size = int(round(config["qr_box_size"] * canvas_width))
    qr_x = int(round(config["qr_box_x"] * canvas_width))
    qr_y = int(round(config["qr_box_y"] * canvas_height))
    qr_image = create_qr_image(link, qr_size)
    plate.paste(qr_image, (qr_x, qr_y))

    title = format_display_title(nome, config)
    if title:
        draw = ImageDraw.Draw(plate)
        title_text, title_font, text_width, text_height, text_top = fit_title_into_box(draw, title, config)
        title_color = ImageColor.getrgb(config["title_color"])
        letter_spacing = float(config.get("title_letter_spacing", 0))

        box_x = int(round(config["title_box_x"] * canvas_width))
        box_y = int(round(config["title_box_y"] * canvas_height))
        box_w = int(round(config["title_box_w"] * canvas_width))
        box_h = int(round(config["title_box_h"] * canvas_height))

        text_x = box_x + (box_w - text_width) / 2
        text_y = box_y + (box_h - text_height) / 2 - text_top
        draw_text_with_letter_spacing(
            draw,
            title_text,
            text_x,
            text_y,
            title_font,
            title_color,
            letter_spacing,
        )

    output_filename = build_unique_output_filename(nome)
    output_path = os.path.join(OUTPUT_FOLDER, output_filename)
    plate.save(output_path, format="PNG", dpi=(dpi, dpi))
    return output_filename


@app.route('/')
def index():
    """Render the main page"""
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_csv():
    """Process uploaded CSV and generate plate images."""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400

    file = request.files['file']

    if file.filename == '':
        return jsonify({'error': 'Nenhum arquivo selecionado'}), 400

    if not file.filename.endswith('.csv'):
        return jsonify({'error': 'Apenas arquivos CSV são aceitos'}), 400

    clear_output_folder()

    filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
    file.save(filepath)

    generated_files = []
    discarded_rows = 0

    try:
        config = load_layout_config()
        load_template_image()

        with open(filepath, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            if not reader.fieldnames or 'nome' not in reader.fieldnames or 'link' not in reader.fieldnames:
                return jsonify({'error': 'CSV deve conter colunas "nome" e "link"'}), 400

            for row in reader:
                nome = (row.get('nome') or '').strip()
                link = (row.get('link') or '').strip()

                if nome and link:
                    qr_filename = generate_plate(link, nome, config=config)
                    generated_files.append({
                        'nome': nome,
                        'link': link,
                        'filename': qr_filename
                    })
                else:
                    discarded_rows += 1
    except PlateConfigurationError as e:
        return jsonify({'error': f'Erro de configuracao da placa: {str(e)}'}), 500
    except Exception as e:
        return jsonify({'error': f'Erro ao processar CSV: {str(e)}'}), 500
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

    return jsonify({
        'success': True,
        'files': generated_files,
        'count': len(generated_files),
        'discarded_rows': discarded_rows
    })


@app.route('/download/<filename>')
def download_file(filename):
    """Download a specific generated plate."""
    return send_from_directory(OUTPUT_FOLDER, filename, as_attachment=True)


@app.route('/output/<filename>')
def serve_output(filename):
    """Serve generated plate images for display."""
    return send_from_directory(OUTPUT_FOLDER, filename)


@app.route('/download-all')
def download_all():
    """Download all generated plates as a ZIP file."""
    files = os.listdir(OUTPUT_FOLDER)

    if not files:
        return jsonify({'error': 'Nenhuma placa para baixar'}), 400

    temp_zip = tempfile.NamedTemporaryFile(delete=False, suffix='.zip')
    temp_zip.close()

    with zipfile.ZipFile(temp_zip.name, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for filename in files:
            filepath = os.path.join(OUTPUT_FOLDER, filename)
            zipf.write(filepath, filename)

    return send_file(
        temp_zip.name,
        mimetype='application/zip',
        as_attachment=True,
        download_name='placas_qrcode.zip'
    )


@app.route('/delete/<filename>', methods=['DELETE'])
def delete_file(filename):
    """Delete a specific plate image."""
    filepath = os.path.join(OUTPUT_FOLDER, filename)
    if os.path.exists(filepath):
        os.remove(filepath)
        return jsonify({'success': True})
    return jsonify({'error': 'Arquivo não encontrado'}), 404


@app.route('/delete-all', methods=['DELETE'])
def delete_all():
    """Delete all generated plate images."""
    clear_output_folder()
    return jsonify({'success': True})


if __name__ == '__main__':
    app.run(debug=True, port=5000)
