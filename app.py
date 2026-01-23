import os
import csv
import zipfile
import tempfile
import shutil
from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
import qrcode

app = Flask(__name__)

UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'output'

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)


def clear_output_folder():
    """Remove all files from output folder"""
    for filename in os.listdir(OUTPUT_FOLDER):
        file_path = os.path.join(OUTPUT_FOLDER, filename)
        if os.path.isfile(file_path):
            os.remove(file_path)


def generate_qr_code(data, filename):
    """Generate a QR code image and save it"""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    filepath = os.path.join(OUTPUT_FOLDER, f"{filename}.png")
    img.save(filepath)
    return f"{filename}.png"


@app.route('/')
def index():
    """Render the main page"""
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_csv():
    """Process uploaded CSV and generate QR codes"""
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

    try:
        with open(filepath, 'r', encoding='utf-8') as csvfile:
            reader = csv.DictReader(csvfile)

            if 'nome' not in reader.fieldnames or 'link' not in reader.fieldnames:
                return jsonify({'error': 'CSV deve conter colunas "nome" e "link"'}), 400

            for row in reader:
                nome = row['nome'].strip()
                link = row['link'].strip()

                if nome and link:
                    qr_filename = generate_qr_code(link, nome)
                    generated_files.append({
                        'nome': nome,
                        'link': link,
                        'filename': qr_filename
                    })
    except Exception as e:
        return jsonify({'error': f'Erro ao processar CSV: {str(e)}'}), 500
    finally:
        if os.path.exists(filepath):
            os.remove(filepath)

    return jsonify({
        'success': True,
        'files': generated_files,
        'count': len(generated_files)
    })


@app.route('/download/<filename>')
def download_file(filename):
    """Download a specific QR code"""
    return send_from_directory(OUTPUT_FOLDER, filename, as_attachment=True)


@app.route('/output/<filename>')
def serve_output(filename):
    """Serve QR code images for display"""
    return send_from_directory(OUTPUT_FOLDER, filename)


@app.route('/download-all')
def download_all():
    """Download all QR codes as a ZIP file"""
    files = os.listdir(OUTPUT_FOLDER)

    if not files:
        return jsonify({'error': 'Nenhum QR code para baixar'}), 400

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
        download_name='qrcodes.zip'
    )


@app.route('/delete/<filename>', methods=['DELETE'])
def delete_file(filename):
    """Delete a specific QR code"""
    filepath = os.path.join(OUTPUT_FOLDER, filename)
    if os.path.exists(filepath):
        os.remove(filepath)
        return jsonify({'success': True})
    return jsonify({'error': 'Arquivo não encontrado'}), 404


@app.route('/delete-all', methods=['DELETE'])
def delete_all():
    """Delete all QR codes"""
    clear_output_folder()
    return jsonify({'success': True})


if __name__ == '__main__':
    app.run(debug=True, port=5000)
