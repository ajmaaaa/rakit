#!/usr/bin/python3
import sys
from functools import lru_cache
from pathlib import Path

import gi
import pymupdf as pdf

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

APP_ID = 'id.local.SusunPDF'
ICON = Path(GLib.get_user_data_dir()) / 'icons/hicolor/scalable/apps' / f'{APP_ID}.svg'
CSS = b'''
.drop-area { border: 2px dashed alpha(currentColor, .23); border-radius: 22px; margin: 24px; }
.drop-area:drop(active), .target { border-color: var(--accent-bg-color); background: alpha(var(--accent-bg-color), .1); }
gridview { padding: 12px; background-color: transparent; }
gridview > child { padding: 6px; border-radius: 16px; }
gridview > child:selected { background: alpha(var(--accent-bg-color), .14); color: inherit; }
.sheet { padding: 10px; border: 2px solid transparent; }
gridview > child:selected .sheet, .sheet:drop(active) { border-color: var(--accent-bg-color); }
.sheet:drop(active) { background: alpha(var(--accent-bg-color), .2); }
.thumb { background: alpha(currentColor, .055); border-radius: 6px; padding: 8px; }
.number { font-weight: bold; background: alpha(currentColor, .08); border-radius: 7px; padding: 2px 8px; }
gridview > child:selected .number { background: var(--accent-bg-color); color: var(--accent-fg-color); }
.controls { padding: 12px; border-top: 1px solid var(--border-color); }
.hint { padding: 12px 16px 0; }
'''


class Source:
    def __init__(self, path):
        self.path = path
        self.stamp = path.stat().st_mtime_ns
        self.doc = pdf.open(path)
        if not self.doc.is_pdf or not self.doc.page_count:
            raise ValueError('Bukan PDF berisi halaman.')
        if self.doc.needs_pass:
            raise ValueError('PDF terkunci. Buka kuncinya terlebih dahulu.')


class Page(GObject.Object):
    def __init__(self, source, index):
        super().__init__()
        self.source = source
        self.index = index
        self.turn = 0

    def render(self, width, height):
        page = self.source.doc[self.index]
        rect = page.rect * pdf.Matrix(self.turn)
        scale = min(width / rect.width, height / rect.height)
        pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale).prerotate(self.turn))
        return Gdk.MemoryTexture.new(pix.width, pix.height, Gdk.MemoryFormat.R8G8B8,
                                     GLib.Bytes.new(pix.samples_mv), pix.stride)


def export_pdf(pages, path):
    # Import each document once so shared resources and internal links survive reordering.
    with pdf.open() as result:
        offsets = {}
        order = []
        for page in pages:
            source = page.source
            if source not in offsets:
                if source.path.stat().st_mtime_ns != source.stamp:
                    raise ValueError(f'{source.path.name} berubah. Tambahkan ulang PDF tersebut.')
                offsets[source] = result.page_count
                result.insert_pdf(source.doc)
            order.append(offsets[source] + page.index)
        result.select(order)
        for index, page in enumerate(pages):
            if page.turn:
                output = result[index]
                output.set_rotation(output.rotation + page.turn)
        # Exclusive creation also protects the input files and existing symlinks.
        with path.open('xb') as stream:
            try:
                result.save(stream, garbage=2, deflate=True)
                stream.flush()
            except Exception:
                path.unlink(missing_ok=True)
                raise


def button(title, action, *, icon=None, style=None):
    btn = Gtk.Button(tooltip_text=title)
    if icon:
        btn.set_icon_name(icon)
    else:
        btn.set_label(title)
    if style:
        btn.add_css_class(style)
    btn.connect('clicked', lambda _: action())
    return btn


def row(*widgets, spacing=8):
    box = Gtk.Box(spacing=spacing, valign=Gtk.Align.CENTER)
    for widget in widgets:
        box.append(widget)
    return box


def column(*widgets, spacing=8):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    for widget in widgets:
        box.append(widget)
    return box


class Tile(Gtk.Box):
    def __init__(self, window, item):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=['card', 'sheet'])
        self.window = window
        self.item = item
        self.job = 0
        self.number = Gtk.Label(css_classes=['number'])
        self.origin = Gtk.Label(hexpand=True, xalign=1, css_classes=['caption', 'dim-label'])
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, height_request=178,
                                   width_request=138, css_classes=['thumb'])
        self.filename = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=16)
        self.append(row(self.number, self.origin))
        self.append(self.picture)
        self.append(self.filename)
        drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        drag.connect('prepare', self.prepare)
        self.add_controller(drag)
        drop = Gtk.DropTarget.new(Page, Gdk.DragAction.MOVE)
        drop.connect('drop', self.drop)
        self.add_controller(drop)
        item.connect('notify::position', self.position_changed)

    def prepare(self, drag, x, y):
        drag.set_icon(Gtk.WidgetPaintable.new(self), int(x), int(y))
        return Gdk.ContentProvider.new_for_value(self.item.get_item())

    def drop(self, target, page, x, y):
        found, pos = self.window.pages.find(page)
        if found:
            self.window.move(pos, self.item.get_position())
        return found

    def position_changed(self, *_):
        self.number.set_label(str(self.item.get_position() + 1))

    def bind(self):
        page = self.item.get_item()
        self.position_changed()
        self.origin.set_label(f'Asal: {page.index + 1}')
        self.filename.set_label(page.source.path.name)
        self.filename.set_tooltip_text(str(page.source.path))
        self.job = GLib.idle_add(self.draw_preview, page)

    def draw_preview(self, page):
        self.job = 0
        try:
            self.picture.set_paintable(self.window.thumbnail(page, page.turn))
        except (RuntimeError, ValueError, ZeroDivisionError) as error:
            self.picture.set_paintable(Gtk.IconTheme.get_for_display(self.get_display()).lookup_icon(
                'image-missing-symbolic', None, 40, 1, Gtk.TextDirection.NONE, Gtk.IconLookupFlags.FORCE_SYMBOLIC))
            self.picture.set_tooltip_text(str(error))
        return GLib.SOURCE_REMOVE

    def unbind(self):
        if self.job:
            GLib.source_remove(self.job)
            self.job = 0
        self.picture.set_paintable(None)
        self.picture.set_tooltip_text(None)


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Susun PDF', default_width=994, default_height=724)
        self.pages = Gio.ListStore.new(Page)
        self.selection = Gtk.SingleSelection.new(self.pages)
        self.history = []
        self.thumbnail = lru_cache(maxsize=72)(lambda page, turn: page.render(300, 380))
        self.heading = Adw.WindowTitle(title='Susun PDF')
        self.header = Adw.HeaderBar(title_widget=self.heading)
        self.add_btn = button('Tambah PDF', self.choose)
        self.add_btn.set_child(Adw.ButtonContent(icon_name='list-add-symbolic', label='Tambah PDF'))
        self.undo_btn = button('Urungkan (Ctrl+Z)', self.undo, icon='edit-undo-symbolic')
        self.reset_btn = button('Kosongkan daftar', self.reset, icon='edit-clear-all-symbolic')
        self.save_btn = button('Simpan PDF', self.save, style='suggested-action')
        self.header.pack_start(self.add_btn)
        self.header.pack_start(self.undo_btn)
        self.header.pack_end(self.save_btn)
        self.header.pack_end(self.reset_btn)
        self.view = Adw.ToolbarView()
        self.view.add_top_bar(self.header)
        self.overlay = Adw.ToastOverlay(child=self.view)
        self.set_content(self.overlay)

        self.stack = Gtk.Stack()
        self.view.set_content(self.stack)
        art = Gtk.Image.new_from_file(str(ICON))
        art.set_pixel_size(132)
        pick = button('Pilih file PDF', self.choose, style='suggested-action')
        pick.add_css_class('pill')
        pick.set_halign(Gtk.Align.CENTER)
        pick.set_margin_top(12)
        empty = column(art, Gtk.Label(label='Gabungkan halaman PDF', css_classes=['title-1']),
                       Gtk.Label(label='Seret satu atau beberapa PDF ke sini, lalu atur urutan halamannya.',
                                 wrap=True, justify=Gtk.Justification.CENTER, css_classes=['dim-label']),
                       pick, spacing=12)
        empty.set_valign(Gtk.Align.CENTER)
        empty.set_halign(Gtk.Align.CENTER)
        panel = Gtk.CenterBox(orientation=Gtk.Orientation.VERTICAL, css_classes=['drop-area'])
        panel.set_center_widget(empty)
        panel.set_end_widget(Gtk.Label(label='Diproses di perangkat ini. File asli tidak diubah.',
                                       margin_bottom=24, css_classes=['caption', 'dim-label']))
        self.stack.add_named(panel, 'empty')

        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', lambda _, item: item.set_child(Tile(self, item)))
        factory.connect('bind', lambda _, item: item.get_child().bind())
        factory.connect('unbind', lambda _, item: item.get_child().unbind())
        self.grid = Gtk.GridView(model=self.selection, factory=factory, min_columns=1, max_columns=8)
        self.grid.connect('activate', lambda _, pos: self.preview(pos))
        scroll = Gtk.ScrolledWindow(child=self.grid, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        hint = Gtk.Label(label='Seret halaman untuk mengubah urutan. Klik dua kali untuk memperbesar.',
                         xalign=0, css_classes=['hint', 'dim-label'])
        self.stack.add_named(column(hint, scroll, spacing=0), 'pages')
        files = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        files.connect('drop', lambda _, value, x, y: self.add_files(value.get_files()))
        files.connect('enter', self.drag_enter)
        files.connect('leave', lambda _: self.stack.remove_css_class('target'))
        self.stack.add_controller(files)

        self.previous = button('Geser ke kiri', lambda: self.shift(-1), icon='go-previous-symbolic')
        self.next = button('Geser ke kanan', lambda: self.shift(1), icon='go-next-symbolic')
        arrows = row(self.previous, self.next, spacing=0)
        arrows.add_css_class('linked')
        self.destination = Gtk.Entry(width_chars=4, max_width_chars=6, max_length=10, input_purpose=Gtk.InputPurpose.DIGITS,
                                     xalign=.5, tooltip_text='Nomor posisi tujuan')
        self.destination.connect('activate', lambda _: self.jump())
        self.total = Gtk.Label(css_classes=['dim-label'])
        self.controls = row(arrows, Gtk.Label(label='Posisi'), self.destination, self.total,
                            button('Pindahkan', self.jump), Gtk.Box(hexpand=True),
                            button('Pratinjau', lambda: self.preview(self.selection.get_selected()), icon='zoom-in-symbolic'),
                            button('Putar 90°', self.rotate, icon='object-rotate-right-symbolic'),
                            button('Hapus halaman', self.remove, icon='user-trash-symbolic', style='destructive-action'))
        self.controls.add_css_class('controls')
        self.view.add_bottom_bar(self.controls)
        self.selection.connect('notify::selected', self.update_selection)
        for name, key, callback in [('add', '<Control>o', self.choose), ('save', '<Control>s', self.save),
                                    ('undo', '<Control>z', self.undo)]:
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda _, param, cb=callback: cb())
            self.add_action(action)
            app.set_accels_for_action('win.' + name, [key])
        self.refresh()

    def drag_enter(self, *_):
        self.stack.add_css_class('target')
        return Gdk.DragAction.COPY

    def alert(self, title, message):
        dialog = Adw.AlertDialog.new(title, message)
        dialog.add_response('ok', 'Tutup')
        dialog.present(self)

    def refresh(self, pos=None):
        count = len(self.pages)
        self.stack.set_visible_child_name('pages' if count else 'empty')
        self.heading.set_subtitle(f'{count} halaman' if count else '')
        self.controls.set_visible(bool(count))
        self.save_btn.set_visible(bool(count))
        self.reset_btn.set_visible(bool(count or self.history))
        self.add_btn.set_visible(bool(count))
        self.undo_btn.set_visible(bool(self.history))
        if count and pos is not None:
            self.selection.set_selected(pos)
            self.grid.scroll_to(pos, Gtk.ListScrollFlags.FOCUS, None)
        self.update_selection()

    def update_selection(self, *_):
        pos = self.selection.get_selected()
        count = len(self.pages)
        if pos < count:
            self.previous.set_sensitive(pos > 0)
            self.next.set_sensitive(pos + 1 < count)
            self.destination.set_text(str(pos + 1))
            self.total.set_label(f'dari {count}')

    def choose(self):
        only_pdf = Gtk.FileFilter(name='Dokumen PDF')
        only_pdf.add_mime_type('application/pdf')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(only_pdf)
        dialog = Gtk.FileDialog(title='Pilih file PDF', filters=filters, default_filter=only_pdf)
        dialog.open_multiple(self, None, self.chosen)

    def chosen(self, dialog, response):
        try:
            files = dialog.open_multiple_finish(response)
        except GLib.Error as error:
            if not error.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.alert('Tidak bisa membuka file', error.message)
            return
        self.add_files(files)

    def add_files(self, files):
        added, errors = [], []
        for file in files:
            path = file.get_path()
            if not path or not path.lower().endswith('.pdf'):
                errors.append(f'{file.get_basename()}: Pilih file PDF lokal.')
                continue
            try:
                source = Source(Path(path))
                added.extend(Page(source, i) for i in range(source.doc.page_count))
            except (OSError, ValueError, RuntimeError) as error:
                errors.append(f'{file.get_basename()}: {error}')
        if added:
            start = len(self.pages)
            self.history.append(('add', start, len(added)))
            self.pages.splice(start, 0, added)
            self.refresh(start)
        if errors:
            self.alert('File tidak ditambahkan', '\n'.join(errors))
        return bool(added)

    def shift(self, delta):
        pos = self.selection.get_selected()
        self.move(pos, pos + delta)

    def jump(self):
        text = self.destination.get_text().strip()
        if not text.isdecimal() or not 1 <= int(text) <= len(self.pages):
            self.overlay.add_toast(Adw.Toast(title=f'Masukkan posisi 1 sampai {len(self.pages)}.'))
            self.destination.select_region(0, -1)
            return
        self.move(self.selection.get_selected(), int(text) - 1)

    def move(self, old, new, remember=True):
        if old != new:
            if remember:
                self.history.append(('move', old, new))
            page = self.pages[old]
            self.pages.remove(old)
            self.pages.insert(new, page)
        self.refresh(new)

    def rotate(self, angle=90):
        pos = self.selection.get_selected()
        page = self.pages[pos]
        if angle == 90:
            self.history.append(('rotate', pos, None))
        page.turn = (page.turn + angle) % 360
        self.pages.items_changed(pos, 1, 1)
        self.refresh(pos)

    def remove(self):
        pos = self.selection.get_selected()
        self.history.append(('remove', pos, self.pages[pos]))
        self.pages.remove(pos)
        self.refresh(min(pos, len(self.pages) - 1))

    def undo(self):
        if not self.history:
            return
        action, pos, value = self.history.pop()
        if action == 'move':
            self.move(value, pos, remember=False)
        elif action == 'rotate':
            self.selection.set_selected(pos)
            self.rotate(-90)
        elif action == 'remove':
            self.pages.insert(pos, value)
            self.refresh(pos)
        else:
            self.pages.splice(pos, value, [])
            self.thumbnail.cache_clear()
            self.refresh(pos - 1)

    def reset(self):
        dialog = Adw.AlertDialog.new('Kosongkan daftar?', 'Urutan dan perubahan akan hilang. File asli tidak dihapus.')
        dialog.add_response('cancel', 'Batal')
        dialog.add_response('clear', 'Kosongkan')
        dialog.set_response_appearance('clear', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect('response', self.clear)
        dialog.present(self)

    def clear(self, dialog, response):
        if response == 'clear':
            self.history.clear()
            self.pages.remove_all()
            self.thumbnail.cache_clear()
            self.refresh()

    def preview(self, pos):
        page = self.pages[pos]
        try:
            picture = Gtk.Picture(paintable=page.render(1300, 1700), content_fit=Gtk.ContentFit.CONTAIN)
        except (RuntimeError, ValueError, ZeroDivisionError) as error:
            self.alert('Pratinjau gagal', str(error))
            return
        view = Adw.ToolbarView(content=picture)
        view.add_top_bar(Adw.HeaderBar())
        dialog = Adw.Dialog(title=f'{pos + 1} · {page.source.path.name} · Halaman {page.index + 1}',
                            content_width=720, content_height=880, child=view)
        dialog.present(self)

    def save(self):
        if len(self.pages):
            dialog = Gtk.FileDialog(title='Simpan sebagai PDF baru', initial_name='Gabungan.pdf')
            dialog.save(self, None, self.saved)

    def saved(self, dialog, response):
        try:
            file = dialog.save_finish(response)
        except GLib.Error as error:
            if not error.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                self.alert('Tidak bisa menyimpan', error.message)
            return
        if not file.get_path():
            self.alert('Pilih folder lokal', 'Simpan PDF di perangkat ini.')
            return
        path = Path(file.get_path())
        if path.suffix.lower() != '.pdf':
            path = path.with_name(path.name + '.pdf')
        try:
            export_pdf(self.pages, path)
        except FileExistsError:
            self.alert('Nama file sudah dipakai', 'Pilih nama baru agar file lama tidak tertimpa.')
        except (OSError, RuntimeError, ValueError) as error:
            self.alert('PDF gagal disimpan', str(error))
        else:
            toast = Adw.Toast(title=f'{len(self.pages)} halaman disimpan: {path.name}', button_label='Buka', use_markup=False)
            toast.connect('button-clicked', lambda _: Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(self))
            self.overlay.add_toast(toast)


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name('Susun PDF')
        css = Gtk.CssProvider()
        css.load_from_bytes(GLib.Bytes.new(CSS))
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        window = self.get_active_window() or Window(self)
        window.present()

    def do_open(self, files, count, hint):
        self.do_activate()
        self.get_active_window().add_files(files)


if __name__ == '__main__':
    sys.exit(Application().run(sys.argv))
