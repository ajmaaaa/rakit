import io
import re

import pymupdf as pdf
from PIL import Image, ImageOps


Image.MAX_IMAGE_PIXELS = 65_000_000
FORMATS = {'jpg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP', 'bmp': 'BMP', 'avif': 'AVIF', 'tiff': 'TIFF'}


def open_image(source):
    image = Image.open(source, formats=('JPEG', 'PNG', 'WEBP', 'AVIF', 'TIFF', 'GIF', 'BMP'))
    if getattr(image, 'n_frames', 1) != 1:
        image.close()
        raise ValueError('Gambar animasi atau multipage tidak diubah agar tidak kehilangan bingkai.')
    if image.width * image.height > Image.MAX_IMAGE_PIXELS:
        image.close()
        raise ValueError('Gambar melebihi 65 megapiksel.')
    return image


def encode(image, output, fmt, quality):
    params = {}
    if fmt in ('jpg', 'webp', 'avif'):
        params['quality'] = quality
    if fmt == 'jpg':
        params.update(optimize=True, progressive=True, subsampling=0)
    if fmt == 'png':
        params['optimize'] = True
    if fmt == 'tiff':
        params['compression'] = 'tiff_deflate'
    if fmt in ('jpg', 'bmp') and image.has_transparency_data:
        rgba = image.convert('RGBA')
        image = Image.new('RGB', rgba.size, 'white')
        image.paste(rgba, mask=rgba.getchannel('A'))
    elif image.mode not in ('RGB', 'L', 'RGBA') and not (fmt == 'png' and image.mode in ('P', 'I;16', 'LA')):
        image = image.convert('RGBA' if image.has_transparency_data else 'RGB')
    image.save(output, format=FORMATS[fmt], **params)


def convert_image(source, dest, format, max_side, quality):
    with open_image(source) as image:
        if max_side:
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        ImageOps.exif_transpose(image, in_place=True)
        encode(image, dest, format, quality)


def save_pdf(doc, dest):
    doc.save(dest, garbage=2, deflate=True, use_objstms=True)


def album(sources, dest, layout):
    with pdf.open() as doc:
        for source in sources:
            with open_image(source) as image:
                # Embed a normally oriented JPEG as-is: no second lossy encode.
                direct = image.format == 'JPEG' and image.getexif().get(274, 1) == 1
                if not direct:
                    ImageOps.exif_transpose(image, in_place=True)
                w, h = image.size
                if layout == 'original':
                    scale = min(72 / 96, 14400 / max(w, h))
                    pw, ph = max(1, w * scale), max(1, h * scale)
                    margin = 0
                else:
                    pw, ph = pdf.paper_size('a4')
                    if layout == 'landscape' or (layout == 'auto' and w > h):
                        pw, ph = ph, pw
                    margin = 24
                page = doc.new_page(width=pw, height=ph)
                target = pdf.Rect(margin, margin, pw - margin, ph - margin)
                if direct:
                    page.insert_image(target, filename=str(source))
                else:
                    with io.BytesIO() as buf:
                        encode(image, buf, 'png', 100)
                        page.insert_image(target, stream=buf)
        save_pdf(doc, dest)


def open_pdf(source):
    doc = pdf.open(source)
    if doc.needs_pass:
        doc.close()
        raise ValueError('PDF terkunci. Buka kuncinya terlebih dahulu.')
    if not doc.is_pdf or not doc.page_count:
        doc.close()
        raise ValueError('Bukan PDF yang berisi halaman.')
    return doc


def page_numbers(spec, count):
    if not spec:
        return range(count)
    result = []
    for field in spec.split(','):
        match = re.fullmatch(r'\s*(\d+)(?:\s*-\s*(\d+))?\s*', field)
        if not match:
            raise ValueError('Contoh pilihan halaman: 1,3-5,8 atau 5-1.')
        start = int(match[1])
        end = int(match[2] or start)
        if min(start, end) < 1 or max(start, end) > count:
            raise ValueError(f'Nomor halaman harus antara 1 dan {count}.')
        step = 1 if start <= end else -1
        if len(result) + abs(start - end) + 1 > 100000:
            raise ValueError('Pilihan melebihi 100.000 halaman.')
        result.extend(range(start - 1, end - 1 + step, step))
    return result


def assemble(sources, dest, pages, rotate):
    with pdf.open() as doc:
        for source in sources:
            with open_pdf(source) as part:
                doc.insert_pdf(part)
        if pages:
            doc.select(page_numbers(pages, doc.page_count))
        if rotate:
            for page in doc:
                page.set_rotation(page.rotation + rotate)
        save_pdf(doc, dest)


def export_pages(source, folder, action, pages, **options):
    with open_pdf(source) as doc:
        selected = page_numbers(pages, doc.page_count)
        if action == 'text':
            dest = folder / 'teks.txt'
            found = False
            with dest.open('w', encoding='utf-8') as out:
                for pos, index in enumerate(selected):
                    text = doc[index].get_text(sort=True)
                    if text.strip():
                        found = True
                    if pos:
                        out.write('\n\f\n')
                    out.write(text)
            if not found:
                raise ValueError('Tidak ada teks yang bisa diseleksi. PDF pindai memerlukan OCR.')
            yield dest, '-teks.txt'
            return
        group = options.get('group', 1)
        if (len(selected) + group - 1) // group > 2000:
            raise ValueError('Maksimal 2.000 file per dokumen. Batasi rentang halaman.')
        for offset in range(0, len(selected), group):
            index = selected[offset]
            if action == 'split':
                dest = folder / f'{offset}.pdf'
                with pdf.open() as part:
                    subset = selected[offset:offset + group]
                    for i, number in enumerate(subset):
                        part.insert_pdf(doc, from_page=number, to_page=number, final=int(i + 1 == len(subset)))
                    save_pdf(part, dest)
                suffix = f'-bagian-{offset // group + 1:03}.pdf' if group > 1 else f'-hal-{index + 1:03}.pdf'
            else:
                page = doc[index]
                fmt, dpi = options['format'], options['dpi']
                if page.rect.get_area() * (dpi / 72) ** 2 > Image.MAX_IMAGE_PIXELS:
                    raise ValueError('Hasil melebihi 65 megapiksel. Kurangi resolusi.')
                dest = folder / f'{offset}.{fmt}'
                pix = page.get_pixmap(dpi=dpi)
                if fmt in ('jpg', 'png'):
                    pix.save(str(dest), jpg_quality=options['quality'])
                else:
                    pix.pil_save(str(dest), format='WEBP', quality=options['quality'])
                del pix
                suffix = f'-hal-{index + 1:03}.{fmt}'
            yield dest, suffix
