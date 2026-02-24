import json
from pathlib import Path

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "layout.concierge_vip.json"


class TemplateBuildError(Exception):
    """Raised when template rendering setup is invalid."""


def load_layout_config():
    if not CONFIG_PATH.exists():
        raise TemplateBuildError(f"Arquivo de configuracao nao encontrado: {CONFIG_PATH}")
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def resolve_path(path_value):
    path = Path(path_value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def render_pdf_page(pdf_path, page_index, dpi):
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise TemplateBuildError(
            "Biblioteca pypdfium2 nao instalada. Execute: pip install -r requirements.txt "
            "(se falhar no Python 3.13, use Python 3.12)."
        ) from exc

    pdf = None
    page = None
    bitmap = None
    try:
        pdf = pdfium.PdfDocument(str(pdf_path))
        page_count = len(pdf)
        if page_index < 0 or page_index >= page_count:
            raise TemplateBuildError(
                f"template_page_index invalido ({page_index}). PDF possui {page_count} pagina(s)."
            )

        page = pdf[page_index]
        scale = dpi / 72.0
        try:
            bitmap = page.render(scale=scale, rotation=0, maybe_draw_annots=True)
        except TypeError:
            bitmap = page.render(scale=scale, rotation=0)

        if hasattr(bitmap, "to_pil"):
            image = bitmap.to_pil()
        elif isinstance(bitmap, Image.Image):
            image = bitmap
        else:
            raise TemplateBuildError("Falha ao converter render do PDF para imagem.")
        image = image.copy()
    finally:
        if hasattr(bitmap, "close"):
            bitmap.close()
        if hasattr(page, "close"):
            page.close()
        if hasattr(pdf, "close"):
            pdf.close()

    return image.convert("RGB")


def main():
    config = load_layout_config()
    source_type = str(config.get("template_source_type", "image")).lower()
    if source_type != "pdf":
        raise TemplateBuildError(
            "Este script agora espera template_source_type='pdf' no layout.concierge_vip.json."
        )

    pdf_path = resolve_path(config["template_pdf_path"])
    if not pdf_path.exists():
        raise TemplateBuildError(f"PDF da placa nao encontrado: {pdf_path}")

    output_path = resolve_path(config["template_path"])
    output_path.parent.mkdir(parents=True, exist_ok=True)

    dpi = int(config["dpi"])
    page_index = int(config.get("template_page_index", 0))
    image = render_pdf_page(pdf_path, page_index, dpi)

    expected_size = (int(config["canvas_width"]), int(config["canvas_height"]))
    if image.size != expected_size:
        width_delta = abs(image.size[0] - expected_size[0])
        height_delta = abs(image.size[1] - expected_size[1])
        if width_delta <= 2 and height_delta <= 2:
            image = image.resize(expected_size, resample=Image.Resampling.LANCZOS)
        else:
            raise TemplateBuildError(
                f"Render retornou tamanho inesperado {image.size[0]}x{image.size[1]} "
                f"(esperado {expected_size[0]}x{expected_size[1]})."
            )

    image.save(output_path, format="PNG", dpi=(dpi, dpi))
    print(f"Template base salvo em: {output_path}")


if __name__ == "__main__":
    try:
        main()
    except TemplateBuildError as exc:
        print(f"Erro: {exc}")
        raise SystemExit(1)
