import json
from pathlib import Path

import gi
gi.require_version('Adw', '1')
gi.require_version('Gtk', '4.0')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from catalog import APP, BIN, CHOICES, EXPORT, INBOX, LABELS, NUMBERS, OUTBOX, TOOLS, choices

APP_ID = 'id.local.Rakit'
ICON = Path(GLib.get_user_data_dir()) / 'icons/hicolor/scalable/apps' / f'{APP_ID}.svg'
CSS = b'''
.rail { background: var(--sidebar-bg-color); color: var(--sidebar-fg-color); padding: 8px; }
.rail button { padding: 9px 12px; border-radius: 10px; }
.rail button.chosen { background: alpha(#16b5ab,.19); }
.rail button.chosen image { color: var(--accent-color); }
.rail .section { margin: 16px 12px 4px; font-weight: bold; }
.space { padding: 14px 22px; }
.drop { border: 2px dashed alpha(currentColor,.21); border-radius: 18px; background: alpha(currentColor,.018); padding: 18px 10px; }
.drop image { color: var(--accent-color); }
.file-target:drop(active), .rail button.file-target:drop(active), .queue row:drop(active) {
    background: alpha(#16b5ab,.22); outline: 2px solid var(--accent-color); outline-offset: -2px;
}
.actions { padding: 12px 20px; border-top: 1px solid var(--border-color); }
.options { padding: 14px; }
.summary { background: alpha(#13b0a0,.12); padding: 12px; border-radius: 12px; }
.rakit { --accent-bg-color: #087e77; --accent-fg-color: white; --accent-color: #15a699; }
'''


def label(text, *styles, **props):
    return Gtk.Label(label=text, xalign=0, css_classes=list(styles), **props)


def box(*widgets, vertical=False, gap=8, **props):
    widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                     spacing=gap, **props)
    for child in widgets:
        widget.append(child)
    return widget


def icon(name, size=16):
    return Gtk.Image(icon_name=name, pixel_size=size)


def button(title, callback, symbol=None, style='flat', icon_only=False):
    widget = Gtk.Button(css_classes=[style], valign=Gtk.Align.CENTER)
    if symbol and icon_only:
        widget.set_child(icon(symbol))
        widget.set_tooltip_text(title)
    elif symbol:
        widget.set_child(box(icon(symbol), label(title)))
    else:
        widget.set_label(title)
    widget.connect('clicked', lambda _: callback())
    return widget


def scroll(content):
    return Gtk.ScrolledWindow(child=content, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


def launch(path):
    Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(None)


def editor(paths=()):
    Gio.Subprocess.new([str(BIN / 'susun-pdf'), *paths], Gio.SubprocessFlags.NONE)


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Rakit Berkas', default_width=1010, default_height=745)
        self.add_css_class('rakit')
        self.output = EXPORT
        self.busy = False
        self.files = {key: [] for key in TOOLS}
        self.nav = {}
        self.settings = {}
        self.results = {}
        self.key = None
        self.toast = Adw.ToastOverlay()
        self.set_content(self.toast)
        brand = Gtk.Image.new_from_file(str(ICON))
        brand.set_pixel_size(36)
        title = box(brand, label('Rakit Berkas', 'title-3'), gap=10, margin_start=8, margin_top=5, margin_bottom=6)
        nav = box(vertical=True, gap=2)
        for group, keys in [('Alat utama', ['compress', 'archive', 'editor']),
                            ('Konversi', ['office', 'image', 'album']),
                            ('Halaman PDF', ['merge', 'split', 'extract', 'render', 'text'])]:
            nav.append(label(group, 'caption', 'section', 'dim-label'))
            for key in keys:
                if key == 'editor':
                    btn = button('Susun PDF', editor, 'view-grid-symbolic')
                    btn.set_tooltip_text('Buka editor visual untuk menyeret dan memutar halaman')
                    btn.get_child().append(icon('window-new-symbolic'))
                else:
                    tool = TOOLS[key]
                    btn = button(tool.title, lambda k=key: self.select(k), tool.icon)
                    self.nav[key] = btn
                self.file_target(btn, key)
                nav.append(btn)
        self.nav['mcp'] = button('AI & MCP', lambda: self.select('mcp'), 'network-wired-symbolic')
        self.rail = box(title, scroll(nav), Gtk.Separator(), self.nav['mcp'], vertical=True,
                        width_request=218, css_classes=['rail'])
        self.toolbar = Adw.ToolbarView()
        self.title_widget = Adw.WindowTitle(title='Rakit Berkas')
        self.header = Adw.HeaderBar(title_widget=self.title_widget)
        self.header.pack_start(button('Menu alat', self.toggle_menu, 'open-menu-symbolic', icon_only=True))
        self.toolbar.add_top_bar(self.header)
        self.choose_btn = button('Tambah file', self.choose, 'list-add-symbolic')
        self.header.pack_end(self.choose_btn)
        self.folder = button('Ubah folder tujuan', self.choose_folder, 'folder-symbolic')
        self.folder_text = self.folder.get_child().get_last_child()
        self.folder_text.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.folder_text.set_max_width_chars(20)
        self.show_folder()
        self.run_btn = button('Proses', self.run_job, style='suggested-action')
        self.run_btn.add_css_class('pill')
        self.spinner = Gtk.Spinner()
        self.status = label('', 'dim-label', 'caption', hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.footer = box(self.folder, self.status, self.spinner, self.run_btn, css_classes=['actions'])
        self.toolbar.add_bottom_bar(self.footer)
        self.toolbar.set_hexpand(True)
        self.toast.set_child(box(self.rail, Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), self.toolbar, gap=0))
        self.file_target(self.toolbar)
        self.connect('close-request', self.close_request)
        self.select('compress')

    def toggle_menu(self):
        self.rail.set_visible(not self.rail.get_visible())

    def close_request(self, *_):
        if self.busy:
            self.notice('Tunggu hingga proses selesai sebelum menutup aplikasi.')
        return self.busy

    def file_target(self, widget, key=None):
        widget.add_css_class('file-target')
        target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        target.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        target.connect('enter', lambda *_: Gdk.DragAction(0) if self.busy or (key or self.key) == 'mcp'
                       else Gdk.DragAction.COPY)
        target.connect('drop', self.drop_files, key)
        widget.add_controller(target)

    def drop_files(self, target, value, x, y, key):
        if self.busy:
            return False
        files = value.get_files()
        if key == 'editor':
            paths = [file.get_path() for file in files]
            if not all(p and Path(p).suffix.lower() == '.pdf' and Path(p).is_file() for p in paths):
                self.notice('Seret hanya file PDF lokal ke Susun PDF.')
                return False
            editor(paths)
            return True
        if key:
            self.select(key)
        return self.add(files)

    def notice(self, text):
        self.toast.add_toast(Adw.Toast(title=text, use_markup=False))

    def alert(self, title, message):
        alert = Adw.AlertDialog.new(title, message)
        alert.add_response('ok', 'Tutup')
        alert.present(self)

    def show_folder(self):
        self.folder_text.set_label('Ke: ' + (self.output.name or '/'))
        self.folder.set_tooltip_text('Ubah folder tujuan: ' + str(self.output))

    def choose_folder(self):
        dialog = Gtk.FileDialog(title='Pilih folder hasil')
        if self.output.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(self.output)))
        dialog.select_folder(self, None, self.folder_chosen)

    def folder_chosen(self, dialog, response):
        try:
            path = dialog.select_folder_finish(response).get_path()
            if path:
                self.output = Path(path)
                self.show_folder()
            else:
                self.notice('Pilih folder di perangkat ini.')
        except GLib.Error as error:
            self.dialog_error(error)

    def dialog_error(self, error):
        if not error.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
            self.alert('Tidak bisa membuka pilihan', error.message)

    def choose(self):
        tool = TOOLS[self.key]
        dialog = Gtk.FileDialog(title='Pilih satu atau beberapa file')
        if tool.types:
            filter_ = Gtk.FileFilter(name=' · '.join(tool.types).upper())
            for suffix in tool.types:
                filter_.add_suffix(suffix)
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(filter_)
            dialog.set_filters(filters)
            dialog.set_default_filter(filter_)
        dialog.open_multiple(self, None, self.chosen)

    def chosen(self, dialog, response):
        try:
            self.add(dialog.open_multiple_finish(response))
        except GLib.Error as error:
            self.dialog_error(error)

    def add(self, files):
        if self.busy or self.key == 'mcp':
            return False
        allowed = TOOLS[self.key].types
        paths = self.files[self.key]
        old = len(paths)
        invalid = []
        for item in files:
            name = item.get_path()
            if not name or not Path(name).is_file() or (allowed and Path(name).suffix.lower()[1:] not in allowed):
                invalid.append(item.get_basename())
            elif name not in paths:
                paths.append(name)
        if invalid:
            self.alert('File tidak sesuai dengan menu ini', '\n'.join(invalid[:10]))
        if len(paths) > old:
            self.refresh_files()
            return True
        if not invalid:
            self.notice('File sudah ada di daftar.')
        return False

    def select(self, key):
        if key == self.key or self.busy:
            return
        if self.key:
            self.nav[self.key].remove_css_class('chosen')
            if self.key != 'mcp':
                self.settings[self.key] = self.read_settings()
        self.key = key
        self.nav[key].add_css_class('chosen')
        self.footer.set_visible(key != 'mcp')
        self.choose_btn.set_visible(key != 'mcp')
        if key == 'mcp':
            self.title_widget.set_title('AI & MCP')
            self.toolbar.set_content(scroll(self.mcp_page()))
            return
        tool = TOOLS[key]
        self.title_widget.set_title(tool.title)
        self.run_btn.set_label({'compress': 'Kompres', 'merge': 'Gabungkan', 'archive': 'Buat arsip',
                                'split': 'Pisahkan', 'extract': 'Simpan PDF', 'text': 'Ekstrak teks'}.get(key, 'Konversi'))
        self.container = box(vertical=True, gap=15, css_classes=['space'])
        self.toolbar.set_content(scroll(self.container))
        self.container.append(label(tool.description, 'title-2', wrap=True))
        self.summary = box(vertical=True, css_classes=['summary'])
        self.container.append(self.summary)
        self.list_area = box(vertical=True)
        self.container.append(self.list_area)
        self.inputs = {}
        fields = box(gap=12)
        settings = self.settings.get(key, {})
        for opt in tool.options:
            if opt in CHOICES:
                allowed = choices(key, opt)
                field = Gtk.DropDown.new_from_strings(list(allowed.values()))
                if opt in settings:
                    field.set_selected(list(allowed).index(settings[opt]))
            elif opt in NUMBERS:
                lo, hi, default = NUMBERS[opt]
                field = Gtk.SpinButton.new_with_range(lo, hi, 1)
                field.set_value(settings.get(opt, default))
                field.set_width_chars(4)
            else:
                field = Gtk.Entry(placeholder_text='Semua · contoh 1,3-5', width_chars=10)
                field.set_text(settings.get(opt, ''))
            self.inputs[opt] = field
            fields.append(box(label(LABELS[opt], 'caption', 'dim-label'), field, vertical=True, gap=5, hexpand=True))
        if self.inputs:
            self.help = label('', 'dim-label', 'caption', wrap=True)
            self.container.append(box(fields, self.help, vertical=True, gap=10, css_classes=['card', 'options']))
            for opt in ('format', 'compression', 'archive'):
                if opt in self.inputs:
                    self.inputs[opt].connect('notify::selected', self.update_help)
            self.update_help()
        self.refresh_files(reset=False)

    def read_settings(self):
        result = {}
        for key, field in self.inputs.items():
            if key in CHOICES:
                result[key] = list(choices(self.key, key))[field.get_selected()]
            elif key in NUMBERS:
                result[key] = field.get_value_as_int()
            else:
                result[key] = field.get_text().strip()
        return result

    def update_help(self, *_):
        opts = self.read_settings()
        hints = {'album': 'Urutan daftar menentukan urutan halaman. Foto dipasang utuh tanpa dipotong.',
                 'merge': 'Nomor halaman dihitung setelah penggabungan. Kosongkan untuk mengambil semua halaman.',
                 'image': 'Isi 0 untuk mempertahankan ukuran. Transparansi menjadi putih saat menyimpan JPG atau BMP.',
                 'render': 'Resolusi lebih tinggi menghasilkan gambar lebih besar.',
                 'archive': 'ZIP mudah dibuka di banyak perangkat. TAR.XZ cocok untuk banyak file serupa.',
                 'compress': 'Hanya menyimpan hasil jika ukurannya lebih kecil. File asli tetap utuh.'}
        text = hints.get(self.key, 'Kosongkan untuk semua halaman. Rentang 5-1 membalik urutan.')
        if self.key == 'compress' and opts['compression'] != 'lossless':
            text = 'Mode ini dapat mengurangi detail gambar. Pilih tanpa penurunan kualitas untuk hasil lossless.'
        if 'quality' in self.inputs:
            self.inputs['quality'].get_parent().set_sensitive(opts['format'] in ('jpg', 'webp', 'avif'))
        self.help.set_label(text)

    def change(self, index=None, delta=None):
        files = self.files[self.key]
        if index is None:
            files.clear()
        elif delta is None:
            files.pop(index)
        else:
            dest = index + delta
            files.insert(dest, files.pop(index))
            # Keep both drag controllers alive until GTK finishes the drop.
            for pos in range(min(index, dest), max(index, dest) + 1):
                self.names[pos].set_label(Path(files[pos]).name)
                self.names[pos].set_tooltip_text(files[pos])
            self.results.pop(self.key, None)
            self.show_result()
            return
        self.refresh_files()

    def prepare_row(self, drag, x, y):
        row = drag.get_widget()
        drag.set_icon(Gtk.WidgetPaintable.new(row), int(x), int(y))
        return Gdk.ContentProvider.new_for_value(row)

    def drop_row(self, target, source, x, y):
        row = target.get_widget()
        if self.busy or source.get_parent() != row.get_parent():
            return False
        delta = row.get_index() - source.get_index()
        if delta:
            self.change(source.get_index(), delta)
        return True

    def refresh_files(self, reset=True):
        if reset:
            self.results.pop(self.key, None)
        self.show_result()
        files = self.files[self.key]
        self.run_btn.set_sensitive(bool(files))
        self.status.set_label(f'{len(files)} file' if files else 'Belum ada file')
        area = self.list_area
        self.names = []
        while area.get_first_child():
            area.remove(area.get_first_child())
        tool = TOOLS[self.key]
        if not files:
            choose = button('Pilih file', self.choose, style='suggested-action')
            choose.add_css_class('pill')
            choose.set_halign(Gtk.Align.CENTER)
            formats = '  ·  '.join(s.upper() for s in tool.types) or 'Semua jenis file lokal'
            area.append(box(icon(tool.icon, 38), label('Seret file ke sini', 'title-3', halign=Gtk.Align.CENTER),
                            label(formats, 'dim-label', 'caption', wrap=True, halign=Gtk.Align.CENTER), choose,
                            vertical=True, gap=10, css_classes=['drop']))
            return
        hint = 'Seret baris untuk mengubah urutan' if len(files) > 1 else 'Seret file lain untuk menambah'
        area.append(box(label(hint, 'heading', hexpand=True), button('Kosongkan', self.change)))
        listing = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list', 'queue'])
        for i, name in enumerate(files):
            path = Path(name)
            text = label(path.name, hexpand=True, tooltip_text=name, ellipsize=Pango.EllipsizeMode.MIDDLE)
            self.names.append(text)
            line = box(label(str(i + 1), 'dim-label'), text, gap=6, margin_start=12, margin_end=6,
                       margin_top=5, margin_bottom=5)
            if self.key in ('merge', 'album', 'archive'):
                for delta, sym, title in [(-1, 'go-up-symbolic', 'Naik'), (1, 'go-down-symbolic', 'Turun')]:
                    btn = button(title, lambda pos=i, step=delta: self.change(pos, step), sym, icon_only=True)
                    btn.set_sensitive(0 <= i + delta < len(files))
                    line.append(btn)
            line.append(button('Keluarkan dari daftar', lambda pos=i: self.change(pos), 'window-close-symbolic', icon_only=True))
            row = Gtk.ListBoxRow(child=line, activatable=False)
            if len(files) > 1:
                line.prepend(icon('list-drag-handle-symbolic'))
                line.set_cursor_from_name('grab')
                drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
                drag.connect('prepare', self.prepare_row)
                row.add_controller(drag)
                drop = Gtk.DropTarget.new(Gtk.ListBoxRow, Gdk.DragAction.MOVE)
                drop.connect('drop', self.drop_row)
                row.add_controller(drop)
            listing.append(row)
        area.append(listing)

    def run_job(self):
        if self.busy or not self.files[self.key]:
            return
        request = {'action': self.key, 'files': self.files[self.key], 'options': self.read_settings(), 'output': str(self.output)}
        flags = Gio.SubprocessFlags
        job = Gio.Subprocess.new([str(APP), 'job'], flags.STDIN_PIPE | flags.STDOUT_PIPE | flags.STDERR_PIPE)
        self.set_busy(True)
        job.communicate_utf8_async(json.dumps(request), None, self.finished)

    def set_busy(self, state):
        self.busy = state
        self.spinner.set_spinning(state)
        self.status.set_label('Memproses…' if state else f'{len(self.files[self.key])} file')
        for item in (self.rail, self.choose_btn, self.container, self.folder, self.run_btn):
            item.set_sensitive(not state)

    def finished(self, job, response):
        self.set_busy(False)
        try:
            ok, out, err = job.communicate_utf8_finish(response)
            if not out:
                self.alert('Proses gagal', err[-600:] or 'Proses dihentikan.')
                return
            result = json.loads(out)
        except (GLib.Error, ValueError) as error:
            self.alert('Gagal membaca hasil', str(error))
            return
        self.results[self.key] = result
        self.show_result()
        self.toolbar.get_content().get_vadjustment().set_value(0)
        if result['errors']:
            self.alert('Sebagian file gagal' if result['outputs'] else 'Gagal memproses file', '\n'.join(result['errors'][:8]))

    def show_result(self):
        result = self.results.get(self.key)
        self.summary.set_visible(bool(result))
        if not result:
            return
        while self.summary.get_first_child():
            self.summary.remove(self.summary.get_first_child())
        paths = result['outputs']
        before, after = result['input_bytes'], result['output_bytes']
        info = f'{len(paths)} file dibuat'
        if self.key in ('archive', 'compress', 'image') and before:
            info += f'  ·  {GLib.format_size(before)} → {GLib.format_size(after)}'
            if after < before:
                info += f'  ·  Hemat {100 * (1 - after / before):.1f}%'
        line = box(label(info, 'heading', wrap=True, hexpand=True))
        if paths:
            if len(paths) == 1:
                line.append(button('Buka', lambda: launch(paths[0])))
            line.append(button('Lihat folder', lambda: launch(Path(paths[0]).parent), 'folder-open-symbolic', icon_only=True))
        self.summary.append(line)
        if result['unchanged']:
            self.summary.append(label('Sudah optimal, tidak disalin: ' + ', '.join(result['unchanged']), wrap=True))
        if result['errors']:
            self.summary.append(label(f"{len(result['errors'])} file gagal diproses.", 'error'))

    def mcp_page(self):
        def copy_config():
            config = {'mcpServers': {'rakit': {'command': str(APP), 'args': ['mcp']}}}
            self.get_clipboard().set(json.dumps(config, indent=2))
            self.notice('Konfigurasi MCP disalin.')
        page = box(label('Gunakan Rakit dari asisten AI', 'title-2', wrap=True),
                   label('Letakkan hanya file yang boleh diproses AI di Masukan. AI bisa melihat nama dan ukuran file di kedua folder ini.', wrap=True),
                   vertical=True, gap=16, css_classes=['space'])
        for folder, subtitle in ((INBOX, 'File yang kamu sediakan untuk AI'), (OUTBOX, 'Hasil konversi AI')):
            page.append(box(icon('folder-symbolic', 28), box(label(folder.name, 'heading'),
                            label(subtitle, 'dim-label', wrap=True), vertical=True, gap=3, hexpand=True),
                            button('Buka folder', lambda f=folder: launch(f)), css_classes=['card', 'options']))
        page.append(label('Contoh: “Pakai Rakit untuk mengubah semua DOCX di Masukan ke PDF, lalu gabungkan sesuai urutan nama.”', wrap=True))
        page.append(box(label('MCP lokal · stdio', 'heading'), label(str(APP) + ' mcp', 'monospace', selectable=True, wrap=True),
                        button('Salin konfigurasi MCP', copy_config, 'edit-copy-symbolic'), vertical=True, css_classes=['card', 'options']))
        page.append(label('Tidak ada port jaringan. Hasil dari menu desktop disimpan terpisah di Ekspor kecuali kamu memilih folder lain.',
                          'dim-label', wrap=True))
        return page


class Rakit(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name('Rakit Berkas')
        provider = Gtk.CssProvider()
        provider.load_from_bytes(GLib.Bytes.new(CSS))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.get_active_window() or Window(self)
        window.present()

    def do_open(self, files, count, hint):
        self.do_activate()
        window = self.get_active_window()
        if window.busy:
            window.notice('Tunggu proses aktif selesai, lalu tambahkan file lagi.')
            return
        exts = {Path(f.get_basename()).suffix.lower()[1:] for f in files}
        key = next((k for k in ('compress', 'office', 'image') if exts.issubset(TOOLS[k].types)), 'archive')
        window.select(key)
        window.add(files)
