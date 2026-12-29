"""R26-T3 (AC-13): narrowed bare excepts outside the context menu. No Tk window needed."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

class DestroyDialogTests(unittest.TestCase):
    def _stub(self):
        stub = mock.MagicMock()
        stub._connected_password = None
        stub._connected_password_for.return_value = None
        return stub

    def test_on_query_error_survives_tcl_error_on_destroy(self):
        stub = self._stub()
        dialog = mock.Mock()
        dialog.destroy.side_effect = app.tk.TclError("gone")
        with mock.patch.object(app.messagebox, "showerror") as show:
            app.DatabaseConnectorGUI.on_query_error(stub, "boom", dialog)
        show.assert_called_once()
        stub.execute_btn.config.assert_called_once()

    def test_on_list_tables_error_survives_tcl_error_on_destroy(self):
        stub = self._stub()
        dialog = mock.Mock()
        dialog.destroy.side_effect = app.tk.TclError("gone")
        with mock.patch.object(app.messagebox, "showerror") as show:
            app.DatabaseConnectorGUI.on_list_tables_error(stub, "boom", dialog)
        show.assert_called_once()
        stub.inspect_btn.config.assert_called_once()


class TreeDoubleClickTests(unittest.TestCase):
    def _tree(self, selection):
        tree = mock.MagicMock()
        tree.selection.return_value = selection
        tree.__getitem__.return_value = ("a", "b")
        tree.set.side_effect = lambda item, col: f"{item}-{col}"
        return tree

    def test_no_selection_does_not_raise_or_call(self):
        callback = mock.Mock()
        app.DatabaseConnectorGUI.on_tree_double_click(mock.Mock(), None, self._tree(()), callback)
        callback.assert_not_called()

    def test_selection_calls_callback(self):
        callback = mock.Mock()
        app.DatabaseConnectorGUI.on_tree_double_click(
            mock.Mock(), None, self._tree(("i1",)), callback
        )
        callback.assert_called_once_with(["i1-a", "i1-b"])

    def test_callback_error_is_logged(self):
        callback = mock.Mock(side_effect=RuntimeError("x"))
        with mock.patch.object(app, "log_suppressed") as log:
            app.DatabaseConnectorGUI.on_tree_double_click(
                mock.Mock(), None, self._tree(("i1",)), callback
            )
        log.assert_called_once()
        self.assertIsInstance(log.call_args.args[1], RuntimeError)


if __name__ == "__main__":
    unittest.main()
