import errno
import os
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile

from PIL import Image
import pymupdf

from catalog import BIN, TOOLS, options_for
from convert import album, assemble, convert_image, export_pages, open_pdf
from packing import archive, compress, run

pymupdf.set_messages(stream=sys.stderr)


def publish(source, folder, name):
    # Only complete outputs are visible; link() never replaces an existing file.
    stem, ext = os.path.splitext(name)
    if name.endswith('.tar.xz'):
        stem, ext = name[:-7], '.tar.xz'
    index = 1
    while True:
        target = folder / (name if index == 1 else f'{stem} ({index}){ext}')
        try:
            try:
                os.link(source, target)
            except OSError as error:
                if error.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.EXDEV):
                    raise
                # FAT volumes do not support hard links.
                with source.open('rb') as src, target.open('xb') as out:
                    try:
                        shutil.copyfileobj(src, out)
                        out.flush()
                    except Exception:
                        target.unlink(missing_ok=True)
                        raise
            return target
        except FileExistsError:
            index += 1


def generate(action, sources, work, opt):
    src = sources[0]
    stem = src.stem
    dest = work / 'result.pdf'
    if action == 'office':
        run([BIN / 'wps-to-pdf', src, dest])
        with open_pdf(dest):
            pass
        yield dest, stem + '.pdf'
    elif action == 'image':
        fmt = opt['format']
        dest = work / f'result.{fmt}'
        convert_image(src, dest, **opt)
        yield dest, f'{stem}.{fmt}'
    elif action == 'album':
        album(sources, dest, opt['layout'])
        yield dest, 'Album.pdf' if len(sources) > 1 else stem + '.pdf'
    elif action in ('merge', 'extract'):
        assemble(sources, dest, **opt)
        yield dest, 'Gabungan.pdf' if action == 'merge' else stem + '-pilihan.pdf'
    elif action in ('render', 'split', 'text'):
        for path, suffix in export_pages(src, work, action, **opt):
            yield path, stem + suffix
    elif action == 'archive':
        kind = opt['archive']
        dest = work / ('archive.' + kind)
        archive(sources, dest, kind)
        yield dest, ('Arsip' if len(sources) > 1 else stem) + '.' + kind
    elif action == 'compress':
        best = compress(src, work, opt['compression'])
        if best != src:
            yield best, stem + '-ringkas' + src.suffix.lower()


def process(action, files, output, options):
    opts = options_for(action, options)
    folder = Path(output).absolute()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    paths = [Path(f).absolute() for f in files]
    if not paths:
        raise ValueError('Pilih minimal satu file.')
    combined = action in ('merge', 'archive') or (action == 'album' and opts['mode'] == 'combined')
    batches = [paths] if combined else ([p] for p in paths)
    result = {'outputs': [], 'unchanged': [], 'errors': [], 'input_bytes': 0, 'output_bytes': 0}
    for batch in batches:
        try:
            for src in batch:
                if not src.is_file():
                    raise ValueError(f'File tidak ditemukan: {src.name}')
                allowed = TOOLS[action].types
                if allowed and src.suffix.lower()[1:] not in allowed:
                    raise ValueError(f'Tipe file tidak didukung: {src.name}')
            size = sum(p.stat().st_size for p in batch)
            with tempfile.TemporaryDirectory(prefix='.rakit-', dir=folder) as tmp:
                generated = list(generate(action, batch, Path(tmp), opts))
                if not generated:
                    result['unchanged'].append(batch[0].name)
                    result['output_bytes'] += size
                for source, name in generated:
                    source.chmod(0o600)
                    target = publish(source, folder, name)
                    result['outputs'].append(str(target))
                    result['output_bytes'] += target.stat().st_size
                result['input_bytes'] += size
        except (OSError, RuntimeError, ValueError, OverflowError, Image.DecompressionBombError,
                subprocess.TimeoutExpired, pymupdf.mupdf.FzErrorBase) as error:
            result['errors'].append(f'{batch[0].name}: {error}')
    return result
