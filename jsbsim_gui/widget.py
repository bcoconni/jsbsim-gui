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
import sys
from typing import Callable

import ttkbootstrap as ttk

from .edit_actions import EditAction, EditableFrame, SHORTCUT_MODIFIER


def widget_is_descendant(widget: tk.Misc | None, container: tk.Widget | None) -> bool:
    if not (widget and container):
        return False

    return str(widget).startswith(str(container))


class AutoClearLabel(ttk.Label):
    def __init__(self, master: tk.Tk, **kw):
        super().__init__(master, **kw)
        self._clear_timer_id: str | None = None
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self and self._clear_timer_id is not None:
            self.after_cancel(self._clear_timer_id)
            self._clear_timer_id = None

    def set_text(self, message: str, duration_ms=2000) -> None:
        if self._clear_timer_id is not None:
            self.after_cancel(self._clear_timer_id)

        self.config(text=message)
        self._clear_timer_id = self.after(duration_ms, self._clear_text)

    def _clear_text(self):
        self.config(text="")
        self._clear_timer_id = None


class LabeledWidget(EditableFrame):
    def __init__(self, master: tk.Widget, label: str, foldable: bool = False):
        super().__init__(master)
        self.widget: EditableFrame | None = None
        self._folded = False
        if foldable:
            ttk.Style().configure("Foldable.TButton", anchor=tk.W)
            self._label = ttk.Button(
                self,
                text=label,
                icon="chevron-down",
                style="Foldable.TButton",
                command=self._toggle_widget,
            )
            self._label.grid(column=0, row=0, sticky=tk.NSEW)
        else:
            self._label = ttk.Label(self, text=label, anchor=tk.CENTER)
            self._label.grid(column=0, row=0, sticky=tk.NSEW, ipady=5)
        self._label.columnconfigure(0, weight=1)

    @property
    def folded(self):
        return self._folded

    def set_widget(self, widget: EditableFrame) -> None:
        self.widget = widget
        self.widget.grid(column=0, row=1, sticky=tk.NSEW)
        if self._folded:
            self.widget.grid_remove()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

    def set_label(self, label: str) -> None:
        self._label.config(text=label)

    def _toggle_widget(self) -> None:
        if self.widget is None:
            return

        if self._folded:
            self.widget.grid()
            self._label.config(icon="chevron-down")
            self.event_generate("<<LabeledWidgetUnfold>>")
        else:
            self.widget.grid_remove()
            self._label.config(icon="chevron-right")
            self.event_generate("<<LabeledWidgetFold>>")

        self._folded = not self._folded

    def apply_edit_action(self, action: EditAction) -> None:
        if self.widget is not None:
            self.widget.apply_edit_action(action)


class TextBox(ttk.Entry):
    def __init__(self, master: tk.Widget, hint_message: str = "", **kw):
        if hint_message and "textvariable" not in kw:
            kw["textvariable"] = tk.StringVar(master)
        super().__init__(master, bootstyle="secondary", **kw)
        self.bind(f"<{SHORTCUT_MODIFIER}-a>", self._select_all)
        if hint_message:
            # The hint is a label laid over the entry so that the entry content
            # (and its textvariable) never contains the default text.
            self._hint = ttk.Label(
                self,
                text=hint_message,
                bootstyle="secondary[400]",
                anchor=tk.W,
                cursor="xterm",
            )
            self._hint.bind("<Button-1>", lambda _: self.focus_set())
            self._textvariable = kw["textvariable"]
            self._trace_id = self._textvariable.trace_add("write", self._update_hint)
            self._has_focus = False
            self.bind("<FocusIn>", self._on_focus_in, add="+")
            self.bind("<FocusOut>", self._on_focus_out, add="+")
            self.bind("<Destroy>", self._on_destroy, add="+")
            self._update_hint()

    def _update_hint(self, *_) -> None:
        if self.get() or self._has_focus:
            self._hint.place_forget()
        else:
            self._hint.place(x=2, y=2, relwidth=1.0, width=-4, relheight=1.0, height=-4)

    def _on_focus_in(self, *_) -> None:
        self._has_focus = True
        self._hint.place_forget()

    def _on_focus_out(self, *_) -> None:
        self._has_focus = False
        self._update_hint()

    def _on_destroy(self, event: tk.Event) -> None:
        if event.widget is self:
            self._textvariable.trace_remove("write", self._trace_id)

    def _select_all(self, *_) -> str:
        self.selection_range(0, tk.END)
        # Return break to interrupt the default key binding.
        return "break"


class ColorChooser(ttk.Frame):
    def __init__(
        self,
        master: tk.Widget,
        label: str,
        color: str,
        on_color_changed: Callable[[str], None],
        **kw,
    ):
        super().__init__(master, **kw)
        self._label = label
        self._color = color
        self._on_color_changed = on_color_changed

        cursor_name = "pointinghand" if sys.platform == "darwin" else "hand2"
        ttk.Label(self, text=label).grid(row=0, column=0, sticky=tk.W)
        self.swatch = tk.Canvas(
            self,
            width=36,
            height=18,
            background=color,
            relief="solid",
            highlightthickness=1,
            cursor=cursor_name,
        )
        self.swatch.grid(row=0, column=1)
        self.swatch.bind("<Button-1>", lambda _event: self.choose_color())

        self.hex_label = ttk.Label(self, text=color, width=9)
        self.hex_label.grid(row=0, column=2)

        ttk.Button(self, text="Choose...", command=self.choose_color).grid(
            row=0, column=3
        )
        self.grid_columnconfigure(0, weight=1)

    def set_color(self, color: str) -> None:
        self._color = color
        self.swatch.configure(background=color)
        self.hex_label.configure(text=color)

    def choose_color(self) -> None:
        label = self._label[0].upper() + self._label[1:]
        chosen = ttk.ColorChooserDialog(
            parent=self, title=f"Choose {label} Color", initialcolor=self._color
        )
        chosen.show()
        if chosen.result:
            color = chosen.result.hex
            self.set_color(color)
            self._on_color_changed(color)
