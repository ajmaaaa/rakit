from dataclasses import dataclass
from pathlib import Path

HOME = Path.home()
ROOT = HOME / 'Documents/Rakit'
INBOX = ROOT / 'Masukan'
OUTBOX = ROOT / 'Hasil'
EXPORT = ROOT / 'Ekspor'
BIN = HOME / '.local/bin'
APP = BIN / 'rakit'
OFFICE = ('doc', 'docx', 'rtf', 'xls', 'xlsx', 'ppt', 'pptx', 'wps', 'et', 'dps')
IMAGES = ('jpg', 'jpeg', 'png', 'webp', 'bmp', 'tif', 'tiff', 'avif', 'gif')
PDF = ('pdf',)


@dataclass(frozen=True)
class Tool:
    title: str
    description: str
    icon: str
    types: tuple
    options: tuple = ()


TOOLS = {
    'office': Tool('Office ke PDF', 'Word, Excel, PowerPoint & RTF dengan WPS', 'x-office-document-symbolic', OFFICE),
    'image': Tool('Konversi gambar', 'Ubah format, ukuran, dan kualitas', 'image-x-generic-symbolic', IMAGES,
                  ('format', 'quality', 'max_side')),
    'album': Tool('Gambar ke PDF', 'Satu album atau PDF terpisah', 'insert-image-symbolic', IMAGES,
                  ('layout', 'mode')),
    'merge': Tool('Gabung PDF', 'Satukan file sesuai urutan daftar', 'view-continuous-symbolic', PDF, ('pages', 'rotate')),
    'split': Tool('Pisah PDF', 'Bagi per halaman atau per kelompok', 'edit-cut-symbolic', PDF, ('pages', 'group')),
    'extract': Tool('Pilih halaman', 'Ambil, urutkan ulang, atau putar halaman', 'object-rotate-right-symbolic', PDF,
                    ('pages', 'rotate')),
    'render': Tool('PDF ke gambar', 'Ekspor halaman sebagai PNG, JPG, atau WebP', 'camera-photo-symbolic', PDF,
                   ('pages', 'format', 'dpi', 'quality')),
    'compress': Tool('Kompres pintar', 'Kecilkan PDF, JPG, PNG, dan WebP', 'view-restore-symbolic',
                     ('pdf', 'jpg', 'jpeg', 'png', 'webp'), ('compression',)),
    'archive': Tool('Buat arsip', 'Kemas semua jenis file tanpa kehilangan data', 'package-x-generic-symbolic', (),
                    ('archive',)),
    'text': Tool('PDF ke teks', 'Ekstrak teks yang bisa diseleksi, tanpa OCR', 'format-text-bold-symbolic', PDF, ('pages',)),
}
# The first choice is also the default in the GUI, CLI and MCP.
CHOICES = {
    'format': {'png': 'PNG', 'jpg': 'JPG', 'webp': 'WebP', 'avif': 'AVIF', 'bmp': 'BMP', 'tiff': 'TIFF'},
    'layout': {'auto': 'A4 otomatis', 'original': 'Asli · 96 dpi', 'portrait': 'A4 tegak', 'landscape': 'A4 mendatar'},
    'mode': {'combined': 'Gabungkan', 'separate': 'Per file'},
    'rotate': {0: 'Tanpa rotasi', 90: '90°', 180: '180°', 270: '270°'},
    'compression': {'lossless': 'Tanpa penurunan kualitas', 'balanced': 'Seimbang · lossy', 'small': 'Ukuran kecil · lossy'},
    'archive': {'zip': 'ZIP · kompatibel', 'tar.xz': 'TAR.XZ · padat'},
}
NUMBERS = {'quality': (1, 100, 90), 'max_side': (0, 16000, 0), 'group': (1, 100000, 1), 'dpi': (36, 600, 150)}
LABELS = {'format': 'Format', 'quality': 'Kualitas', 'max_side': 'Sisi maks. (px)', 'layout': 'Kertas',
          'mode': 'Hasil', 'pages': 'Halaman', 'group': 'Halaman per file', 'rotate': 'Putar ke kanan',
          'dpi': 'Resolusi (dpi)', 'compression': 'Kompresi', 'archive': 'Jenis arsip'}


def choices(action, key):
    if action == 'render' and key == 'format':
        return {k: CHOICES[key][k] for k in ('png', 'jpg', 'webp')}
    return CHOICES[key]


def options_for(action, provided):
    keys = TOOLS[action].options
    extra = set(provided).difference(keys)
    if extra:
        raise ValueError(f'Opsi tidak berlaku untuk {action}: ' + ', '.join(sorted(extra)))
    result = {}
    for key in keys:
        if key in CHOICES:
            allowed = choices(action, key)
            value = provided.get(key, next(iter(allowed)))
            if value not in allowed:
                raise ValueError(f'{key}: pilih salah satu dari {list(allowed)}')
        elif key in NUMBERS:
            lo, hi, default = NUMBERS[key]
            value = provided.get(key, default)
            if not isinstance(value, int) or not lo <= value <= hi:
                raise ValueError(f'{key} harus antara {lo} dan {hi}.')
        else:
            value = provided.get(key, '').strip()
        result[key] = value
    return result
