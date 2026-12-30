from gi.repository import Gdk, GLib, Gtk

URI_TYPES = ('text/uri-list', 'application/x-kde4-urilist')


def install_file_drop(widget, receive, alert, enabled=None):
    # Dolphin may offer a portal token even when the transfer service is unavailable.
    # Ask for only one concrete URI type so GTK cannot prefer the portal over it.
    formats = Gdk.ContentFormats.new_for_gtype(Gdk.FileList).union_deserialize_mime_types()
    formats = formats.union(Gdk.ContentFormats.new(URI_TYPES))
    target = Gtk.DropTargetAsync.new(formats, Gdk.DragAction.COPY)
    target.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

    def finish(drop, value):
        files = value.get_files() if value else []
        accepted = bool(files) and receive(files)
        drop.finish(Gdk.DragAction.COPY if accepted else Gdk.DragAction(0))
        if not files:
            alert('File tidak diterima', 'Tidak bisa membaca daftar file. Coba seret file lokal atau gunakan tombol pilih file.')

    def decoded(_, result, drop):
        try:
            ok, value = Gdk.content_deserialize_finish(result)
        except GLib.Error:
            finish(drop, None)
        else:
            finish(drop, value if ok else None)

    def uri_stream(drop, result):
        try:
            stream, _ = drop.read_finish(result)
        except GLib.Error:
            finish(drop, None)
            return
        Gdk.content_deserialize_async(stream, 'text/uri-list', Gdk.FileList,
                                      GLib.PRIORITY_DEFAULT, None, decoded, drop)

    def native_files(drop, result):
        try:
            value = drop.read_value_finish(result)
        except GLib.Error:
            value = None
        finish(drop, value)

    def dropped(_, drop, x, y):
        if enabled and not enabled():
            return False
        offered = drop.get_formats()
        for mime in URI_TYPES:
            if offered.contain_mime_type(mime):
                drop.read_async([mime], GLib.PRIORITY_DEFAULT, None, uri_stream)
                return True
        drop.read_value_async(Gdk.FileList, GLib.PRIORITY_DEFAULT, None, native_files)
        return True

    if enabled:
        target.connect('accept', lambda _, drop: enabled() and formats.match(drop.get_formats()))
    target.connect('drop', dropped)
    widget.add_css_class('file-target')
    widget.add_controller(target)
