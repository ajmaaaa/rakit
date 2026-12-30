import subprocess
import tarfile
import zipfile
from pathlib import Path

from PIL import Image, ImageOps

from convert import open_image, open_pdf, encode

OXIPNG = Path(__file__).parent / 'bin/oxipng'


def run(args):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, timeout=180)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace').strip()[-500:] or f'{Path(args[0]).name} gagal.')


def archive(files, dest, kind):
    used = set()
    entries = []
    for source in files:
        name = source.name
        n = 1
        while name.casefold() in used:
            n += 1
            name = f'{source.stem} ({n}){source.suffix}'
        used.add(name.casefold())
        entries.append((source, name))
    if kind == 'zip':
        with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=False) as z:
            for source, name in entries:
                z.write(source, name)
    else:
        with tarfile.open(dest, 'w:xz', preset=7, dereference=True) as tar:
            for source, name in entries:
                tar.add(source, arcname=name, recursive=False)


def pdf_candidates(source, folder, mode):
    with open_pdf(source) as doc:
        if doc.get_sigflags() > 0:
            raise ValueError('PDF bertanda tangan tidak dikompres agar tanda tangan tetap valid.')
        dest = folder / 'struktur.pdf'
        run(['/usr/bin/qpdf', '--object-streams=generate', '--recompress-flate', '--compression-level=9', source, dest])
        yield dest
        packed = folder / 'dedup.pdf'
        doc.save(packed, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True,
                 compression_effort=100, use_objstms=True)
        yield packed
        if mode != 'lossless':
            dpi, quality = (150, 90) if mode == 'balanced' else (96, 76)
            doc.rewrite_images(dpi_threshold=dpi + 20, dpi_target=dpi, quality=quality, bitonal=False)
            reduced = folder / 'gambar.pdf'
            doc.save(reduced, garbage=4, deflate=True, use_objstms=True)
            yield reduced


def image_candidates(source, folder, mode):
    with open_image(source) as image:
        kind = image.format
        if kind == 'JPEG':
            for style in ('baseline', 'progressive'):
                dest = folder / (style + '.jpg')
                flags = ['-progressive'] if style == 'progressive' else []
                run(['/usr/bin/jpegtran', '-copy', 'all', '-optimize', *flags, '-outfile', dest, source])
                yield dest
        elif kind == 'PNG':
            dest = folder / 'optimized.png'
            level = 'max' if image.width * image.height <= 4000000 else '4'
            run([OXIPNG, '-o', level, '--out', dest, source])
            if dest.exists():
                yield dest
        elif kind == 'WEBP':
            dest = folder / 'optimized.webp'
            metadata = {k: image.info[k] for k in ('exif', 'icc_profile', 'xmp') if k in image.info}
            image.save(dest, lossless=True, method=6, exact=True, **metadata)
            yield dest
        else:
            raise ValueError('Isi file harus berupa JPG, PNG atau WebP.')
        if mode != 'lossless':
            ImageOps.exif_transpose(image, in_place=True)
            if kind == 'PNG':
                dest = folder / 'palette.png'
                image.convert('RGBA').quantize(colors=256 if mode == 'balanced' else 128).save(dest, optimize=True)
            else:
                fmt = 'jpg' if kind == 'JPEG' else 'webp'
                dest = folder / ('reduced.' + fmt)
                encode(image, dest, fmt, 90 if mode == 'balanced' else 76)
            yield dest


def compress(source, folder, mode):
    generate = pdf_candidates if source.suffix.lower() == '.pdf' else image_candidates
    return min([source, *generate(source, folder, mode)], key=lambda path: path.stat().st_size)
