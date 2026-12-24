# Keyboard shortcuts

Bindings live in [MainWindow.__init__/build_ui](../../clickless/ui.py), [ShortcutFinder](../../clickless/finder.py), and the native [WindowsObserver](../../clickless/windows.py). There is no centralized remapping registry.

## Binding inventory

| Keys | Action / handler | Scope and condition |
| --- | --- | --- |
| Ctrl+A | Add shortcut / add_shortcut | Main window |
| Ctrl+T | Open/stop Train / choose_training | Main window |
| Ctrl+B | Begin/End automatic practice / set_practice_running | Main window |
| Ctrl+I | Import / import_markdown | Main window |
| Ctrl+E | Export / export_backup | Main window |
| Ctrl+Shift+I | Undo import / undo_import | Main window |
| Ctrl+S | Settings / practice_dialog | Main window |
| Ctrl+Shift+C | Custom colors / customize | Main window |
| F1 | Help / show_help | Main window |
| Ctrl+Shift+E | Enable selected / set_selected_enabled | Main window; selected nonreference rows. A failed write restores visible boxes; see [error handling](../patterns/ERROR_HANDLING.md). |
| Ctrl+Shift+D | Disable selected / set_selected_enabled | Main window. Same failure recovery as Ctrl+Shift+E. |
| Ctrl+Shift+Delete | Delete selected / delete_selected | Main window; multi-delete confirmation |
| Ctrl+F | Focus app picker / focus_app_search | Editor window |
| Ctrl+O | Browse executable / browse_app | Editor QShortcut |
| Ctrl+Shift+N | Add category / add_category | Editor QShortcut |
| Alt+S / Alt+C | Save / cancel | Editor |
| Enter on Save | save_button.click | Focused editor Save, explicit event filter |
| Escape | `_cancel_group_drag` then `clear_main_focus` | Main window. During an application-group drag the event filter consumes Escape and does not clear focus. |
| Ctrl+Alt+Shift+S | Finder invocation | Global Windows hotkey with hook fallback |
| Up/Down | Browse matches | Finder search field |
| Escape | dismiss | Finder |
| Alt+R | Reset colors | Custom-color dialog |

## Context-sensitive Escape and capture

Editor combination recording uses Escape to cancel; Individual key mode can record Escape. An in-progress catalog group drag consumes Escape and restores the previous group order. Main-table performed search captures Escape as the searched shortcut and moves focus to search type. Train consumes Escape to skip only when the active prompt does not itself expect Escape and the event is in the prompt's app/time window. If Escape is the answer, use the Skip button to skip. There is no keyboard binding that moves an application group.

These routes cross Qt shortcut handling and the native hook; consult [event routing](../patterns/EVENT_HANDLING.md) before changing precedence. Text fields, modal dialogs and other windows may have their own standard Qt bindings. The table above is registration evidence, not a complete native conflict audit.

## Native lifecycle

RegisterHotKey uses no-repeat with Ctrl/Alt/Shift/S and allows the receiving process to request foreground. If registration is unavailable, the hook has a fallback. Observer cleanup unregisters the hotkey and removes the hook. If hook installation itself fails, monitoring and its fallback are unavailable and an error is surfaced.

Captured key labels and character sequences depend on Windows virtual-key/foreground-layout handling. There is no user shortcut-remapping UI described by the implementation.

## Verification

[Finder tests](../../tests/test_finder.py) assert keyboard lookup and repeated refocus. [Controls tests](../../tests/test_controls.py) exercise editor controls; [ImportTests.test_modifier](../../tests/test_import.py) addresses standalone modifiers.

For an affected binding, verify once inside intended scope, then in an editable field, modal dialog and another application. Check focus and conflicting capture modes. Global registration conflicts and release on exit require a controlled Windows check. Follow [test approval rules](../testing/CONVENTIONS.md).
