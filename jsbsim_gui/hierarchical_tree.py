# A Graphical User Interface for JSBSim
#
# Copyright (c) 2023-2026 Bertrand Coconnier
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

import re
import tkinter as tk
from tkinter import font as tkfont
from itertools import chain
from pathlib import Path
from typing import Callable, Literal

import numpy as np
import ttkbootstrap as ttk
from jsbsim import FGPropertyNode

from .edit_actions import SHORTCUT_MODIFIER, EditableFrame, EditAction
from .tree_node import token_with_index_match, tree_find_pattern
from .widget import TextBox


def _natural_sort_key(path: str) -> list[tuple[str, int]]:
    result = []
    for component in path.split("/"):
        m = re.match(r"^(.*)\[(\d+)\]$", component)
        if m:
            result.append((m.group(1), int(m.group(2))))
        else:
            result.append((component, -1))
    return result


class HierarchicalTree(EditableFrame):
    def __init__(
        self,
        master: tk.Widget,
        nodes: list[str],
        columns_id: list[str],
        is_open: bool = True,
    ):
        super().__init__(master)
        self._tree = ttk.Treeview(self, columns=columns_id, bootstyle="secondary[100]")
        self._tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._hidden_items: list[tuple[str, str, int]] = []
        self._num_columns = len(columns_id)
        self._token_match = lambda token, text: token in text

        style_name = self._tree.cget("style") or "Treeview"
        font_spec = ttk.Style().lookup(style_name, "font")
        self.font_size = tkfont.Font(root=self._tree, font=font_spec).actual("size") + 6
        self.create_tree_nodes(nodes, is_open)

        # Vertical scrollbar
        self._yscrollbar = ttk.Scrollbar(
            self, orient=tk.VERTICAL, command=self._tree.yview
        )
        self._yscrollbar.pack(side=tk.LEFT, fill=tk.Y)
        self._tree["yscrollcommand"] = self._yscrollbar.set
        self._tree.bind(
            f"<{SHORTCUT_MODIFIER}-c>", self._copy_selected_items_to_clipboard
        )

        self.bbox = self._tree.bbox
        self.configure_tree = self._tree.configure
        self.get_children = self._tree.get_children
        self.heading = self._tree.heading
        self.identify_row = self._tree.identify_row
        self.insert = self._tree.insert
        self.item = self._tree.item
        self.see = self._tree.see
        self.selection = self._tree.selection
        self.selection_set = self._tree.selection_set
        self.set = self._tree.set
        self.yscrollbar_set = self._yscrollbar.set

    def create_tree_nodes(self, nodes: list[str], is_open: bool = True) -> None:
        folder_icon = ttk.Icon("folder-fill", size=self.font_size, color="warning")
        for node in nodes:
            parent_id = ""
            for name in node.split("/"):
                for child_id in self._tree.get_children(parent_id):
                    if name == self._tree.item(child_id, "text"):
                        parent_id = child_id
                        break
                else:
                    parent_id = self._tree.insert(
                        parent_id,
                        tk.END,
                        text=name,
                        image=folder_icon,
                        values=[""] * self._num_columns,
                        open=is_open,
                    )

    def clear(self) -> None:
        for item in self._tree.get_children():
            self._tree.delete(item)
        self._hidden_items = []

    def move_to_top(self) -> None:
        children = self._tree.get_children()
        if children:
            self._tree.see(children[0])
            self._tree.yview_moveto(0)

    def bind(
        self,
        sequence: str | None,
        func: Callable[[tk.Event], object] | None,
        add: bool | Literal["", "+"] | None = None,
    ) -> None:
        self._tree.bind(sequence, func, add)

    def get_selected_items(self, leaf_only: bool) -> list[str]:
        tree = self._tree
        selected_items = []
        for item in tree.selection():
            name = tree.item(item, "text")
            parent = tree.parent(item)
            while parent:
                name = "/".join([tree.item(parent, "text"), name])
                parent = tree.parent(parent)

            if not (leaf_only and tree.get_children(item)):
                selected_items.append(name)

        return selected_items

    def _get_filtered_nodes(self, pattern: str, parent_id: str = "") -> list[str]:
        tree = self._tree
        return tree_find_pattern(
            parent_id,
            pattern,
            tree.get_children,
            lambda node_id: tree.item(node_id, "text"),
            self._token_match,
        )

    def filter(self, pattern: str) -> bool:
        tree = self._tree

        matching_nodes = set(self._get_filtered_nodes(pattern))
        for child_id in matching_nodes:
            tree.see(child_id)

        parent_nodes = set(tree.parent(id) for id in matching_nodes)
        parent_nodes.discard("")
        ancestry_nodes = matching_nodes

        while parent_nodes:
            ancestry_nodes = ancestry_nodes.union(parent_nodes)
            parent_nodes = set(tree.parent(id) for id in parent_nodes)
            parent_nodes.discard("")

        parents = set(tree.parent(node) for node in ancestry_nodes)
        # Don't hide the children of the matching nodes
        parents = parents.difference(matching_nodes)
        orphans = set(chain.from_iterable(tree.get_children(p) for p in parents))
        if "" not in parents:
            orphans = orphans.union(tree.get_children(""))

        for orphan_id in orphans.difference(ancestry_nodes):
            self._hidden_items.append(
                (orphan_id, tree.parent(orphan_id), tree.index(orphan_id))
            )
            tree.detach(orphan_id)

        return bool(matching_nodes)

    def unfilter(self) -> bool:
        if self._hidden_items:
            for child_params in reversed(self._hidden_items):
                self._tree.reattach(*child_params)

            self._hidden_items = []
            return True
        return False

    def collapse(self, parent_id: str = "") -> None:
        tree = self._tree
        for child_id in tree.get_children(parent_id):
            self.collapse(child_id)
            tree.item(child_id, open=False)
        tree.see(tree.get_children()[0])

    def get_id_from_path(self, path: str) -> str | None:
        parent_id = ""
        for name in path.split("/"):
            for child_id in self._tree.get_children(parent_id):
                if name == self._tree.item(child_id, "text"):
                    parent_id = child_id
                    break
            else:
                return None

        return parent_id

    def _copy_selected_items_to_clipboard(self, _event: tk.Event | None) -> str:
        self.clipboard_clear()
        for item in self.get_selected_items(False):
            self.clipboard_append(item)
        return "break"

    def apply_edit_action(self, action: EditAction) -> None:
        if action is EditAction.COPY:
            self._copy_selected_items_to_clipboard(None)
        else:
            super().apply_edit_action(action)


class CellEntry(TextBox):
    def __init__(
        self, master: tk.Widget, content: str, update_value: Callable[[str], None], **kw
    ):
        super().__init__(master, **kw)
        self.update_value = update_value
        self.insert(0, content)
        self.config(exportselection=False)
        self._select_all()
        self.focus_force()
        self.bind("<Return>", self.set_value)
        self.bind("<KP_Enter>", self.set_value)
        self.bind("<Escape>", lambda _: self.destroy())
        self.bind("<FocusOut>", lambda _: self.destroy())

    def set_value(self, _) -> None:
        self.update_value(self.get())
        self.destroy()


class SearchableTree(EditableFrame):
    def __init__(
        self, master: tk.Widget, create_tree: Callable[[tk.Widget], HierarchicalTree]
    ):
        super().__init__(master)
        self._visible_items: list[str] = []

        search_frame = ttk.Frame(self, padding=(0, 2))
        search_frame.grid(column=0, row=0, sticky=tk.EW)
        self._search_pattern = tk.StringVar()
        self._search_pattern.trace_add("write", lambda *_: self._search())
        self._search_box = TextBox(
            search_frame, textvariable=self._search_pattern, hint_message="Search"
        )
        self._search_box.grid(column=0, row=0, sticky=tk.EW)
        self.tree = create_tree(self)
        self.tree.grid(column=0, row=1, columnspan=2, sticky=tk.NSEW)

        ttk.Button(
            search_frame, text="Collapse", icon="arrows-collapse", command=self.collapse
        ).grid(column=1, row=0, padx=(2, 0))

        # Widget layout
        search_frame.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.tree.configure_tree(yscrollcommand=self._yview)

        self.apply_edit_action = self.tree.apply_edit_action

    def _yview(self, *args) -> None:
        self.tree.yscrollbar_set(*args)
        self._update_visible_items(None)

    def get_search_text(self) -> str:
        return self._search_pattern.get().strip()

    def set_search_text(self, text: str) -> None:
        self._search_pattern.set(text)
        self._search_box.icursor(tk.END)
        self._search()

    def collapse(self, parent_id: str = "") -> None:
        self.tree.collapse(parent_id)

    def focus_search(self) -> None:
        self._search_box.focus_set()

    def _search(self) -> None:
        self.tree.unfilter()
        pattern = self._search_pattern.get()
        if pattern:
            self.tree.filter(pattern)

        self.tree.move_to_top()
        self._update_visible_items(None)

    def _update_visible_items(self, _: tk.Event | None) -> None:
        self._visible_items = []
        tree = self.tree

        def enumerate_children(parent_id: str) -> None:
            children = tree.get_children(parent_id)
            if children:
                if tree.item(parent_id, "open"):
                    for child_id in children:
                        enumerate_children(child_id)
            elif tree.bbox(parent_id):
                self._visible_items.append(parent_id)

        for item in tree.get_children():
            enumerate_children(item)


class PropertyTree(SearchableTree):
    def __init__(
        self, master: tk.Widget, properties: list[FGPropertyNode], root: FGPropertyNode
    ):
        self._root = root
        self._properties: dict[str, FGPropertyNode] = {}
        super().__init__(master, lambda parent: HierarchicalTree(parent, [], ["value"]))
        self._create_property_tree(properties)

        tree = self.tree
        tree.configure_tree(displaycolumns=("value",))  # Hide the node columns
        tree.heading("#0", text="Property")
        tree.heading("value", text="Value")
        tree._token_match = token_with_index_match
        tree.bind("<Double-Button-1>", self._edit_property_value)
        self.tree.bind("<ButtonRelease-1>", self._update_visible_items, add="+")

        self.get_selected_property_names = self.tree.get_selected_items

    def reload_properties(
        self, properties: list[FGPropertyNode], root: FGPropertyNode
    ) -> None:
        self._root = root
        self._properties = {}
        self.tree.clear()
        self._create_property_tree(properties)
        self._search()

    def _create_property_tree(self, properties: list[FGPropertyNode]) -> None:
        common_root, property_pairs = self.get_unified_property_names(properties)
        sorted_properties = [pair[0] for pair in property_pairs]
        sorted_names = [pair[1] for pair in property_pairs]
        self.tree.create_tree_nodes(sorted_names, False)
        self._initialize_values(sorted_properties, sorted_names)
        self._rename_indexed_nodes()
        self._bind_ids_to_nodes("", common_root)

    def _rename_indexed_nodes(self, parent_id: str = "") -> None:
        tree = self.tree
        children = tree.get_children(parent_id)
        nchildren = len(children)
        for i, child_id in enumerate(children):
            name = tree.item(child_id, "text")
            if i + 1 < nchildren and tree.item(children[i + 1], "text") == f"{name}[1]":
                tree.item(child_id, text=f"{name}[0]")
            self._rename_indexed_nodes(child_id)

    def get_unified_property_names(
        self, properties: list[FGPropertyNode]
    ) -> tuple[FGPropertyNode, list[tuple[FGPropertyNode, str]]]:
        have_common_root = True
        raw_names = []
        root_name = self._root.get_fully_qualified_name()
        for node in properties:
            name = node.get_fully_qualified_name()
            raw_names.append(name)
            if have_common_root and not name.startswith(root_name):
                have_common_root = False

        if have_common_root:
            # Remove the root name and its trailing slash
            offset = len(root_name) + 1
            common_root = self._root
        else:
            offset = 1  # Remove the leading slash
            common_root = self._root.get_node("/")
            assert common_root is not None

        stripped_names = [name[offset:] for name in raw_names]
        pairs = sorted(
            zip(properties, stripped_names),
            key=lambda pair: _natural_sort_key(pair[1]),
        )
        return common_root, list(pairs)

    def collapse(self, parent_id: str = "") -> None:
        super().collapse(parent_id)
        self._update_visible_items(None)

    def _initialize_values(
        self, properties: list[FGPropertyNode], property_names: list[str]
    ) -> None:
        activity_icon = ttk.Icon("activity", size=self.tree.font_size, color="primary")
        tree = self.tree
        for node, pname in zip(properties, property_names):
            parent_id = self.tree.get_id_from_path(pname)
            assert parent_id is not None
            tree.set(parent_id, "value", node.get_double_value())
            tree.item(parent_id, image=activity_icon)

    def _bind_ids_to_nodes(self, parent_id: str, root: FGPropertyNode) -> None:
        tree = self.tree
        for child_id in tree.get_children(parent_id):
            name = tree.item(child_id, "text")
            node = root.get_node(name)
            assert node is not None
            self._properties[child_id] = node
            self._bind_ids_to_nodes(child_id, node)

    def _edit_property_value(self, event: tk.Event) -> None:
        tree = self.tree
        item_id = tree.identify_row(event.y)

        # Dismiss when the table header is selected
        if not item_id:
            return

        content = tree.item(item_id, "values")[0]
        # Dismiss when the cell is empty
        if content == "":
            return

        # node = self.properties[item_id]
        # Dismiss when the property is readonly
        # if not node.get_attribute(Attribute.WRITE):
        #     return

        x, y, width, height = tree.bbox(item_id, "value")
        ttk.Style().configure("Cell.TEntry", padding=0)
        cell_entry = CellEntry(
            tree,
            content,
            lambda value: self._set_value(item_id, value),
            style="Cell.TEntry",
        )
        cell_entry.place(x=x, y=y, width=width, height=height)

    def _set_value(self, item_id: str, value: str) -> None:
        try:
            v = float(value)
        except ValueError:
            ttk.Messagebox.show_error(f"'{value}' is not a number", "Error")
            return

        self._properties[item_id].set_double_value(v)
        self.update_values()

    def update_values(self, values: np.ndarray | None = None) -> None:
        tree = self.tree
        if values is None:
            for item_id in self._visible_items:
                node = self._properties[item_id]
                tree.set(item_id, "value", node.get_double_value())
        else:
            for item_id, value in zip(self._visible_items, values):
                tree.set(item_id, "value", value)

    def get_selected_properties(self) -> list[FGPropertyNode]:
        selected_prop: list[FGPropertyNode] = []
        tree = self.tree

        def enumerate_children(parent_id: str) -> None:
            children = tree.get_children(parent_id)
            if children:
                for item in children:
                    enumerate_children(item)
            else:
                selected_prop.append(self._properties[parent_id])

        for selected_item in tree.selection():
            enumerate_children(selected_item)

        return selected_prop

    def _update_visible_items(self, event: tk.Event | None) -> None:
        super()._update_visible_items(event)
        self.update_values()

    def get_visible_properties(self) -> list[FGPropertyNode]:
        return [self._properties[item_id] for item_id in self._visible_items]


class FileTree(HierarchicalTree):
    def __init__(self, master: tk.Widget, file_names: list[Path]):
        super().__init__(master, sorted(str(path) for path in file_names), [])
        self._tree.configure(show="tree", selectmode=tk.BROWSE)
        self._tree.tag_configure("modified", foreground="red")

    def create_tree_nodes(self, nodes: list[str], is_open: bool = True) -> None:
        super().create_tree_nodes(nodes, is_open)

        xml_icon = ttk.Icon("filetype-xml", size=self.font_size, color="primary")
        for node in self._get_filtered_nodes(".xml"):
            self._tree.item(node, image=xml_icon)

        csv_icon = ttk.Icon("filetype-csv", size=self.font_size, color="primary")
        for node in self._get_filtered_nodes(".csv"):
            self._tree.item(node, image=csv_icon)

    def get_id_from_path(self, path: Path) -> str | None:
        return super().get_id_from_path(str(path))

    def highlight_file(self, filepath: Path) -> None:
        item_id = self.get_id_from_path(filepath)
        assert item_id
        self._tree.item(item_id, tags=("modified",))

    def clear_highlight(self, filepath: Path) -> None:
        item_id = self.get_id_from_path(filepath)
        assert item_id
        self._tree.item(item_id, tags=())
