# A Graphical User Interface for JSBSim
#
# Copyright (c) 2026 Bertrand Coconnier
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation; either version 3 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE.  See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program; if not, see <http://www.gnu.org/licenses/>

import tkinter as tk
import unittest
import sys
import os

from jsbsim_gui import edit_actions
from jsbsim_gui.menu_bar import MenuBar
from jsbsim_gui.textview import SourceCodeViewOptions, XMLSourceCodeView
from tests.gui_test_utils import reset_ttkbootstrap_style


class TestRoot(tk.Tk):
    def __init__(self):
        super().__init__()
        self.calls: list[str] = []

    def save_file(self) -> None:
        return None

    def save_all(self) -> None:
        return None

    def reload_model(self) -> None:
        return None

    def on_closing(self) -> None:
        return None

    def edit(self) -> None:
        return None

    def run(self) -> None:
        return None

    def edit_action(self, action: edit_actions.EditAction) -> None:
        self.calls.append(action.name)

    def open_find_window(self) -> None:
        return None


class TestEditMenuCommands(unittest.TestCase):
    def setUp(self):
        self.root = TestRoot()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()

    def test_edit_menu_commands_delegate_to_master_methods(self):
        menubar = MenuBar(self.root)
        edit_menu = menubar.nametowidget(menubar.entrycget("Edit", "menu"))

        for index in [0, 1, 3, 4, 5, 6, 8]:
            edit_menu.invoke(index)

        self.assertEqual(
            self.root.calls,
            ["UNDO", "REDO", "SELECT_ALL", "CUT", "COPY", "PASTE", "FIND"],
        )
        self.assertEqual(edit_menu.type(9), "separator")
        self.assertEqual(edit_menu.entrycget(10, "label"), "Options...")


class TestXMLSourceCodeViewEditActions(unittest.TestCase):
    def setUp(self):
        reset_ttkbootstrap_style()
        self.root = tk.Tk()
        self.root.withdraw()
        self.editor = XMLSourceCodeView(self.root, "<root>value</root>")
        self.editor.set_display_options(SourceCodeViewOptions())
        self.editor.grid(column=0, row=0)
        self.root.update_idletasks()

    def tearDown(self):
        self.root.destroy()

    def test_select_all_copy_cut_paste_undo_redo(self):
        if sys.platform == "darwin" and os.environ.get("GITHUB_ACTIONS") == "true":
            self.skipTest("Clipboard edit actions hang on macOS Tk in GitHub Actions")

        self.editor.focus_text()
        self.editor.apply_edit_action(edit_actions.EditAction.SELECT_ALL)
        self.editor.apply_edit_action(edit_actions.EditAction.COPY)
        self.root.update()
        self.assertEqual(self.root.clipboard_get(), "<root>value</root>")

        self.editor.apply_edit_action(edit_actions.EditAction.CUT)
        self.root.update()
        self.assertEqual(self.editor.get_content(), "")

        self.editor.apply_edit_action(edit_actions.EditAction.PASTE)
        self.root.update()
        self.assertEqual(self.editor.get_content(), "<root>value</root>")

        self.editor.apply_edit_action(edit_actions.EditAction.UNDO)
        self.root.update()
        self.assertEqual(self.editor.get_content(), "")

        self.editor.apply_edit_action(edit_actions.EditAction.REDO)
        self.root.update()
        self.assertEqual(self.editor.get_content(), "<root>value</root>")

    def test_active_line_and_line_number_are_highlighted(self):
        self.editor.new_content("<root>\n  value\n</root>")
        self.editor.move_cursor("2.1", focus=False)

        for widget in (self.editor._text, self.editor._line_numbers):
            self.assertEqual(
                tuple(map(str, widget.tag_ranges(self.editor.ACTIVE_LINE_TAG))),
                ("2.0", "3.0"),
            )
            self.assertEqual(
                widget.tag_cget(self.editor.ACTIVE_LINE_TAG, "background"),
                SourceCodeViewOptions().active_line_color,
            )

        self.assertEqual(self.editor._active_line_number_font.actual("weight"), "bold")
        self.assertEqual(
            self.editor._line_numbers.tag_cget(self.editor.ACTIVE_LINE_TAG, "font"),
            str(self.editor._active_line_number_font),
        )

        self.editor.new_content("<root/>")
        for widget in (self.editor._text, self.editor._line_numbers):
            self.assertEqual(
                tuple(map(str, widget.tag_ranges(self.editor.ACTIVE_LINE_TAG))),
                ("1.0", "2.0"),
            )

    def test_text_selection_suppresses_active_line_highlight(self):
        self.editor.new_content("<root>\n  value\n</root>")
        self.editor.select_text("value", "2.2")

        self.assertEqual(
            tuple(map(str, self.editor._text.tag_ranges(tk.SEL))),
            ("2.2", "2.7"),
        )
        self.assertNotIn(
            self.editor.ACTIVE_LINE_TAG, self.editor._text.tag_names("2.3")
        )
        self.assertEqual(
            self.editor._text.tag_cget(self.editor.ACTIVE_LINE_TAG, "background"),
            SourceCodeViewOptions().active_line_color,
        )
        self.assertEqual(
            self.editor._line_numbers.tag_cget(
                self.editor.ACTIVE_LINE_TAG, "background"
            ),
            SourceCodeViewOptions().active_line_color,
        )

        self.editor._text.tag_remove(tk.SEL, "1.0", "end")
        self.editor.move_cursor("2.1", focus=False)
        self.assertIn(self.editor.ACTIVE_LINE_TAG, self.editor._text.tag_names("2.3"))
        self.assertEqual(
            self.editor._text.tag_cget(self.editor.ACTIVE_LINE_TAG, "background"),
            SourceCodeViewOptions().active_line_color,
        )
        self.assertEqual(
            self.editor._line_numbers.tag_cget(
                self.editor.ACTIVE_LINE_TAG, "background"
            ),
            SourceCodeViewOptions().active_line_color,
        )


if __name__ == "__main__":
    unittest.main()
