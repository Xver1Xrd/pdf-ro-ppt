from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import fitz  # PyMuPDF


class ConversionError(RuntimeError):
    pass


@dataclass
class RenderedPage:
    image_path: Path
    width_pt: float
    height_pt: float


def convert_pdf_to_ppt(pdf_path: str | Path, output_ppt_path: str | Path, dpi: int = 200) -> Path:
    pdf_path = Path(pdf_path).resolve()
    output_ppt_path = Path(output_ppt_path).resolve()
    output_ppt_path.parent.mkdir(parents=True, exist_ok=True)

    if pdf_path.suffix.lower() != ".pdf":
        raise ConversionError("Файл должен быть в формате PDF.")

    with tempfile.TemporaryDirectory(prefix="pdf2ppt_") as tmp:
        tmp_dir = Path(tmp)
        images_dir = tmp_dir / "pages"
        images_dir.mkdir(parents=True, exist_ok=True)

        pages = _render_pdf_pages(pdf_path, images_dir, dpi=dpi)
        if not pages:
            raise ConversionError("PDF пустой или не удалось прочитать страницы.")

        errors: list[str] = []

        # 1) Windows + Microsoft PowerPoint: прямой экспорт в legacy .ppt
        try:
            _build_ppt_via_powerpoint_com(pages, output_ppt_path)
            return output_ppt_path
        except Exception as exc:
            errors.append(f"PowerPoint COM: {exc}")

        # 2) Кроссплатформенный fallback: строим .pptx и конвертируем через LibreOffice в .ppt
        try:
            pptx_path = tmp_dir / f"{pdf_path.stem}.pptx"
            _build_pptx_from_images(pages, pptx_path)
            _convert_pptx_to_ppt_via_libreoffice(pptx_path, output_ppt_path)
            return output_ppt_path
        except Exception as exc:
            errors.append(f"LibreOffice fallback: {exc}")

        message = (
            "Не удалось сделать .ppt. Нужен один из вариантов:\n"
            "1) Microsoft PowerPoint (Windows) для COM-экспорта\n"
            "2) LibreOffice (`soffice`) для конвертации .pptx -> .ppt\n\n"
            "Подробности: " + " | ".join(errors)
        )
        raise ConversionError(message)


def _render_pdf_pages(pdf_path: Path, images_dir: Path, dpi: int) -> list[RenderedPage]:
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)
    rendered: list[RenderedPage] = []

    with fitz.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            image_path = images_dir / f"page_{idx:04d}.png"
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            pix.save(str(image_path))
            rendered.append(RenderedPage(image_path=image_path, width_pt=float(rect.width), height_pt=float(rect.height)))

    return rendered


def _fit_within_box(
    content_width: float,
    content_height: float,
    box_width: float,
    box_height: float,
) -> tuple[float, float, float, float]:
    if content_width <= 0 or content_height <= 0:
        raise ConversionError("Некорректный размер страницы PDF.")

    scale = min(box_width / content_width, box_height / content_height)
    width = content_width * scale
    height = content_height * scale
    left = (box_width - width) / 2
    top = (box_height - height) / 2
    return left, top, width, height


def _build_ppt_via_powerpoint_com(pages: Iterable[RenderedPage], output_ppt_path: Path) -> None:
    if sys.platform != "win32":
        raise ConversionError("COM-экспорт доступен только на Windows.")

    pages = list(pages)
    if not pages:
        raise ConversionError("Нет страниц для экспорта.")

    try:
        import pythoncom
        import win32com.client
    except Exception as exc:  # pragma: no cover
        raise ConversionError(f"pywin32 недоступен: {exc}") from exc

    pp_layout_blank = 12
    pp_save_as_presentation = 1  # legacy .ppt

    pythoncom.CoInitialize()
    app = None
    presentation = None
    try:
        app = win32com.client.DispatchEx("PowerPoint.Application")
        app.Visible = 0
        presentation = app.Presentations.Add()

        slide_width = float(pages[0].width_pt)
        slide_height = float(pages[0].height_pt)
        presentation.PageSetup.SlideWidth = slide_width
        presentation.PageSetup.SlideHeight = slide_height

        for index, page in enumerate(pages, start=1):
            slide = presentation.Slides.Add(index, pp_layout_blank)
            left, top, width, height = _fit_within_box(page.width_pt, page.height_pt, slide_width, slide_height)
            # Вставляем страницу как единое изображение, чтобы визуально ничего не "съезжало".
            slide.Shapes.AddPicture(
                FileName=str(page.image_path),
                LinkToFile=False,
                SaveWithDocument=True,
                Left=left,
                Top=top,
                Width=width,
                Height=height,
            )

        presentation.SaveAs(str(output_ppt_path), pp_save_as_presentation)
    finally:
        if presentation is not None:
            try:
                presentation.Close()
            except Exception:
                pass
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass

    if not output_ppt_path.exists():
        raise ConversionError("PowerPoint не создал выходной .ppt файл.")


def _build_pptx_from_images(pages: Iterable[RenderedPage], output_pptx_path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Pt

    pages = list(pages)
    if not pages:
        raise ConversionError("Нет страниц для построения презентации.")

    prs = Presentation()
    prs.slide_width = Pt(pages[0].width_pt)
    prs.slide_height = Pt(pages[0].height_pt)
    blank_layout = prs.slide_layouts[6]

    slide_width_pt = pages[0].width_pt
    slide_height_pt = pages[0].height_pt

    for page in pages:
        slide = prs.slides.add_slide(blank_layout)
        left, top, width, height = _fit_within_box(
            page.width_pt, page.height_pt, slide_width_pt, slide_height_pt
        )
        slide.shapes.add_picture(
            str(page.image_path),
            Pt(left),
            Pt(top),
            width=Pt(width),
            height=Pt(height),
        )

    prs.save(str(output_pptx_path))
    if not output_pptx_path.exists():
        raise ConversionError("Не удалось сохранить промежуточный .pptx.")


def _find_soffice_binary() -> str | None:
    env_path = os.getenv("SOFFICE_PATH", "").strip().strip('"')
    if env_path and Path(env_path).exists():
        return env_path

    binary = shutil.which("soffice")
    if binary:
        return binary

    if sys.platform == "win32":
        candidates = [
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ]
        for candidate in candidates:
            if candidate.exists():
                return str(candidate)

    return None


def _convert_pptx_to_ppt_via_libreoffice(pptx_path: Path, output_ppt_path: Path) -> None:
    soffice = _find_soffice_binary()
    if not soffice:
        raise ConversionError("LibreOffice (soffice) не найден.")

    outdir = output_ppt_path.parent
    outdir.mkdir(parents=True, exist_ok=True)

    cmd = [soffice, "--headless", "--convert-to", "ppt", "--outdir", str(outdir), str(pptx_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ConversionError(
            f"LibreOffice завершился с ошибкой {proc.returncode}: "
            f"{proc.stderr.strip() or proc.stdout.strip() or 'без сообщения'}"
        )

    produced = outdir / f"{pptx_path.stem}.ppt"
    if not produced.exists():
        raise ConversionError("LibreOffice не создал .ppt файл.")

    if produced.resolve() != output_ppt_path.resolve():
        shutil.move(str(produced), str(output_ppt_path))
