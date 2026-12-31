# -*- coding: utf-8 -*-
#
# compare_files.py — Compare files plugin for Xed

import difflib
import locale
import os
import gettext

try:
    _ = gettext.translation('xed', localedir='/usr/local/share/locale').gettext
except FileNotFoundError:
    _ = gettext.translation('xed', localedir='/usr/share/locale').gettext

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GObject, Gtk, Xed

try:
    gi.require_version('GtkSource', '4')
    from gi.repository import GtkSource
except (ValueError, ImportError):
    try:
        gi.require_version('GtkSource', '3.0')
        from gi.repository import GtkSource
    except (ValueError, ImportError):
        GtkSource = None

UI_XML = """<ui>
  <menubar name="MenuBar">
    <menu name="ToolsMenu" action="Tools">
      <placeholder name="ToolsOps_3">
        <menuitem name="CompareWithFile" action="CompareWithFile"/>
      </placeholder>
    </menu>
  </menubar>
</ui>"""

UI_XML_DOC_ITEM = """<ui>
  <menubar name="MenuBar">
    <menu name="ToolsMenu" action="Tools">
      <placeholder name="ToolsOps_3">
        <menuitem name="CompareWithDoc" action="CompareWithDoc"/>
      </placeholder>
    </menu>
  </menubar>
</ui>"""


class CompareFilesPlugin(GObject.Object, Xed.WindowActivatable):
    __gtype_name__ = "CompareFilesPlugin"

    window = GObject.Property(type=Xed.Window)

    def __init__(self):
        GObject.Object.__init__(self)

    # --- activate -------------------------------------------------

    def do_activate(self):
        self._action_group = Gtk.ActionGroup("CompareFilesPluginActions")
        self._action_group.add_actions([
            ("CompareWithDoc", None, _("Compare with opened Document"),
             None, _("Compare active Document with other opened Document"),
             self.on_compare_with_doc),
            ("CompareWithFile", None, _("Compare with a file on disk…"),
             None, _("Compare active Document with a file on disk"),
             self.on_compare_with_file),
        ])
        manager = self.window.get_ui_manager()
        manager.insert_action_group(self._action_group, -1)
        self._ui_id = manager.add_ui_from_string(UI_XML)
        self._ui_id_doc = None
        self._sync_doc_item()

    def do_deactivate(self):
        manager = self.window.get_ui_manager()
        if self._ui_id_doc is not None:
            manager.remove_ui(self._ui_id_doc)
            self._ui_id_doc = None
        manager.remove_ui(self._ui_id)
        manager.remove_action_group(self._action_group)
        manager.ensure_update()

    def do_update_state(self):
        self._sync_doc_item()
        self._action_group.set_sensitive(
            self.window.get_active_document() is not None)

    def _sync_doc_item(self):
        manager = self.window.get_ui_manager()
        need_item = len(self.window.get_documents()) >= 2
        if need_item and self._ui_id_doc is None:
            self._ui_id_doc = manager.add_ui_from_string(UI_XML_DOC_ITEM)
        elif not need_item and self._ui_id_doc is not None:
            manager.remove_ui(self._ui_id_doc)
            self._ui_id_doc = None
        manager.ensure_update()

    # --- actions ------------------------------------------------------

    def on_compare_with_doc(self, action):
        active = self.window.get_active_document()
        if active is None:
            return
        others = [d for d in self.window.get_documents() if d is not active]
        if not others:
            other = self._pick_file()
        elif len(others) == 1:
            other = (self._doc_name(others[0]), self._doc_text(others[0]))
        else:
            picked = self._pick_document(others)
            if picked is None:
                return
            other = (self._doc_name(picked), self._doc_text(picked))
        self._show_diff((self._doc_name(active), self._doc_text(active)), other)

    def on_compare_with_file(self, action):
        active = self.window.get_active_document()
        if active is None:
            return
        other = self._pick_file()
        if other is not None:
            self._show_diff((self._doc_name(active), self._doc_text(active)), other)

    # --- select document / file -------------------------------------------

    def _pick_document(self, others):
        dlg = Gtk.Dialog(title=_("Compare with what?"), transient_for=self.window,
                         modal=True)
        dlg.add_buttons(_("Cancel"), Gtk.ResponseType.CANCEL,
                        _("Compare"), Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.add(Gtk.Label(label=_("Select opened Document:")))
        combo = Gtk.ComboBoxText()
        for doc in others:
            combo.append_text(self._doc_name(doc))
        combo.set_active(0)
        box.add(combo)
        box.show_all()
        resp = dlg.run()
        doc = None
        if resp == Gtk.ResponseType.OK and combo.get_active() >= 0:
            doc = others[combo.get_active()]
        dlg.destroy()
        return doc

    def _pick_file(self):
        dlg = Gtk.FileChooserDialog(title=_("Select file for compare"),
                                    action=Gtk.FileChooserAction.OPEN,
                                    transient_for=self.window, modal=True)
        dlg.add_buttons(_("Cancel"), Gtk.ResponseType.CANCEL,
                        _("Open"), Gtk.ResponseType.OK)
        resp = dlg.run()
        path = dlg.get_filename() if resp == Gtk.ResponseType.OK else None
        dlg.destroy()
        if not path:
            return None
        try:
            with open(path, 'rb') as f:
                data = f.read()
        except OSError as e:
            self._info(_("Could not open file: %s") % e)
            return None
        return (os.path.basename(path), self._decode(data))

    # --- misc ---------------------------------------------------

    @staticmethod
    def _decode(data):
        for enc in ('utf-8', locale.getpreferredencoding(False), 'latin-1'):
            try:
                return data.decode(enc)
            except (UnicodeDecodeError, LookupError):
                continue
        return data.decode('utf-8', errors='replace')

    @staticmethod
    def _doc_text(doc):
        return doc.get_text(doc.get_start_iter(), doc.get_end_iter(), False)

    @staticmethod
    def _doc_name(doc):
        loc = doc.get_location()
        if loc is not None:
            return loc.get_basename()
        try:
            return doc.get_short_name_for_display()
        except AttributeError:
            return "Nameless"

    def _show_diff(self, first, second):
        name1, text1 = first
        name2, text2 = second
        diff = list(difflib.unified_diff(
            text1.splitlines(keepends=True),
            text2.splitlines(keepends=True),
            fromfile=name1, tofile=name2))
        if not diff:
            self._info(_("File contents are equivalent."))
            return
        result = "".join(diff)
        if not result.endswith("\n"):
            result += "\n"
        tab = self.window.create_tab(True)
        doc = tab.get_document()
        doc.set_text(result, -1)
        if GtkSource is not None:
            lang = GtkSource.LanguageManager.get_default().get_language("diff")
            if lang is not None:
                doc.set_language(lang)
        self.window.set_active_tab(tab)


    def _info(self, message):
        dlg = Gtk.MessageDialog(transient_for=self.window, modal=True,
                                message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=message)
        dlg.run()
        dlg.destroy()
