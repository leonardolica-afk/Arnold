"""Vault page: personal details for forms, behind a password (core/vault.py).

First use: choose a password (twice) to create the vault. Locked: one password field. A vault from
an older version still on its published temporary password opens to a required "choose a new
password" step before any detail is shown. Unlocked: the details form, extra fields, copy buttons, the local-model
switch, password change, Lock. It locks itself after ``vault.autolock_min`` idle minutes (saving
edits first) and whenever the application closes.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLineEdit,
                               QPlainTextEdit, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from ..core.vault import FIELDS, MIN_PASSWORD, VaultError
from . import theme
from .chrome import IconButton
from .widgets import Card, ScrollColumn, button, label, page_header


class _PasswordDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Change the vault password")
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 18)
        box.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)
        self.old, self.new, self.again = QLineEdit(), QLineEdit(), QLineEdit()
        for w in (self.old, self.new, self.again):
            w.setEchoMode(QLineEdit.EchoMode.Password)
            w.setMinimumWidth(260)
        form.addRow("Current password", self.old)
        form.addRow("New password", self.new)
        form.addRow("Repeat it", self.again)
        box.addLayout(form)
        box.addWidget(label(f"At least {MIN_PASSWORD} characters. There is no recovery: a forgotten password "
                            "means the details are lost.", "faint"))
        self.error = label("", "error")
        box.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._check)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)

    def _check(self) -> None:
        if self.new.text() != self.again.text():
            self.error.setText("The new passwords differ.")
            return
        self.accept()


class VaultPage(QWidget):
    def __init__(self, services) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = services
        self.vault = services.vault
        self._dirty = False
        self._loaded = False
        self._editors: dict[str, QWidget] = {}
        self._custom_rows: list[tuple[QLineEdit, QLineEdit, QWidget]] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(*theme.PAGE)
        outer.setSpacing(12)
        outer.addWidget(page_header("Vault", "Personal details Arnold can use to fill in forms. Encrypted on this "
                                    "computer with your password; never sent to API models."))
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        # -- locked ------------------------------------------------------------------------------
        locked = QWidget()
        lv = QVBoxLayout(locked)
        lv.addStretch(1)
        card = Card(margins=24, spacing=12)
        card.setFixedWidth(500)              # centred cards get their hint width: fix it so wrapped text fits
        card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        self.lock_title = label("The vault is locked", "heading")
        card.box.addWidget(self.lock_title)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Password")
        self.password.returnPressed.connect(self._unlock)
        self.repeat = QLineEdit()                    # only when creating the vault
        self.repeat.setEchoMode(QLineEdit.EchoMode.Password)
        self.repeat.setPlaceholderText("Repeat the password")
        self.repeat.returnPressed.connect(self._unlock)
        self.btn_unlock = button("Unlock", "primary", self._unlock)
        fields = QVBoxLayout()
        fields.setSpacing(8)
        fields.addWidget(self.password)
        fields.addWidget(self.repeat)
        unlock_row = QHBoxLayout()
        unlock_row.setSpacing(10)
        unlock_row.addLayout(fields, 1)
        unlock_row.addWidget(self.btn_unlock, 0, Qt.AlignmentFlag.AlignBottom)
        card.box.addLayout(unlock_row)
        self.lock_hint = label("", "faint")
        card.box.addWidget(self.lock_hint)
        self.lock_error = label("", "error")
        self.lock_error.hide()
        card.box.addWidget(self.lock_error)
        middle = QHBoxLayout()               # (centred by an alignment, it got the height of its text at the page's width)
        middle.addStretch(1)
        middle.addWidget(card)
        middle.addStretch(1)
        lv.addLayout(middle)
        lv.addStretch(2)
        self.stack.addWidget(locked)                 # index 0

        # -- unlocked ----------------------------------------------------------------------------
        opened = QWidget()
        ov = QVBoxLayout(opened)
        ov.setContentsMargins(0, 0, 0, 0)
        ov.setSpacing(12)
        self.scroll = ScrollColumn(spacing=14)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }"
                                  " QWidget#scrollBody { background: transparent; }")
        self.scroll.box.setContentsMargins(0, 0, 14, 0)
        details = Card(margins=20, spacing=10)
        details.box.addWidget(label("About me", "heading"))
        self.form = QFormLayout()
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(10)
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        for key, text, multi in FIELDS:
            editor: QWidget
            if multi:
                editor = QPlainTextEdit()
                editor.setFixedHeight(76)
                editor.setTabChangesFocus(True)
                editor.textChanged.connect(self._changed)
            else:
                editor = QLineEdit()
                editor.textEdited.connect(self._changed)
            self._editors[key] = editor
            self.form.addRow(text, self._with_copy(editor))
        details.box.addLayout(self.form)
        self.scroll.add(details)

        custom = Card(margins=20, spacing=10)
        custom.box.addWidget(label("More fields", "heading"))
        custom.box.addWidget(label("Anything else a form may ask for (passport number, T-shirt size…).", "faint"))
        self.custom_box = QVBoxLayout()
        self.custom_box.setSpacing(8)
        custom.box.addLayout(self.custom_box)
        custom.box.addWidget(button("Add field", None, lambda: self._add_custom("", "", focus=True)), 0,
                             Qt.AlignmentFlag.AlignLeft)
        self.scroll.add(custom)

        use = Card(margins=20, spacing=10)
        use.box.addWidget(label("Use", "heading"))
        self.share = QCheckBox("Let local models read these details while the vault is unlocked "
                               "(API models never receive them)")
        self.share.setChecked(bool(self.s.config.get("vault.share_with_local", False)))
        self.share.toggled.connect(lambda on: self.s.config.set("vault.share_with_local", bool(on)))
        use.box.addWidget(self.share)
        use.box.addWidget(label("Browser tasks do not fill forms from the vault yet; copy a value with its "
                                "button instead.", "faint"))
        self.scroll.add(use)
        self.scroll.box.addStretch(1)
        ov.addWidget(self.scroll, 1)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        bar.setContentsMargins(0, 0, 64, 0)          # the round chat button stands in this corner
        self.status = label("", "faint")
        bar.addWidget(self.status, 1)
        bar.addWidget(button("Change password", None, self._change_password))
        self.btn_lock = button("Lock", None, self.lock)
        bar.addWidget(self.btn_lock)
        self.btn_save = button("Save", "primary", self.save)
        bar.addWidget(self.btn_save)
        ov.addLayout(bar)
        self.stack.addWidget(opened)                 # index 1
        renew = self._build_new_password()
        self.stack.addWidget(renew)                  # index 2: required new password (older vaults)

        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.timeout.connect(self._auto_lock)
        self.installEventFilter(self)
        for child in opened.findChildren(QWidget) + renew.findChildren(QWidget):
            child.installEventFilter(self)
        self._show_state()

    def _build_new_password(self) -> QWidget:
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.addStretch(1)
        card = Card(margins=24, spacing=12)
        card.setFixedWidth(500)
        card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum)
        card.box.addWidget(label("Choose a new password", "heading"))
        warn = label("This vault still has the public temporary password of an earlier version. Set your "
                     "own password to see and use your details.")
        warn.setStyleSheet(f"color: {theme.WARN};")
        warn.setMinimumHeight(warn.heightForWidth(500 - 2 * 24))   # wrapped lines in the fixed-width card
        card.box.addWidget(warn)
        self.new_password, self.new_repeat = QLineEdit(), QLineEdit()
        for w, hint in ((self.new_password, "New password"), (self.new_repeat, "Repeat it")):
            w.setEchoMode(QLineEdit.EchoMode.Password)
            w.setPlaceholderText(hint)
            w.returnPressed.connect(self._set_new_password)
            card.box.addWidget(w)
        card.box.addWidget(label(f"At least {MIN_PASSWORD} characters. There is no recovery: a forgotten "
                                 "password means the details are lost.", "faint"))
        self.new_error = label("", "error")
        self.new_error.hide()
        card.box.addWidget(self.new_error)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Lock", None, self.lock))
        self.btn_new_password = button("Set password", "primary", self._set_new_password)
        row.addWidget(self.btn_new_password)
        card.box.addLayout(row)
        pv.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        pv.addStretch(2)
        return page

    # -- helpers -------------------------------------------------------------------------------------
    def _with_copy(self, editor: QWidget) -> QWidget:
        holder = QWidget()
        h = QHBoxLayout(holder)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(editor, 1)
        copy = IconButton("copy", "Copy", size=QSize(30, 30))
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(_text(editor)))
        h.addWidget(copy, 0, Qt.AlignmentFlag.AlignTop)
        return holder

    def _add_custom(self, name: str, value: str, focus: bool = False) -> None:
        holder = QWidget()
        h = QHBoxLayout(holder)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        k, v = QLineEdit(name), QLineEdit(value)
        k.setPlaceholderText("Field")
        k.setMaximumWidth(220)
        v.setPlaceholderText("Value")
        for w in (k, v):
            w.textEdited.connect(self._changed)
            w.installEventFilter(self)
        remove = IconButton("close", "Remove this field", size=QSize(30, 30))
        h.addWidget(k)
        h.addWidget(self._with_copy(v), 1)
        h.addWidget(remove)
        entry = (k, v, holder)
        remove.clicked.connect(lambda: self._remove_custom(entry))
        self._custom_rows.append(entry)
        self.custom_box.addWidget(holder)
        if focus:
            k.setFocus()
            self._changed()

    def _remove_custom(self, entry) -> None:
        self._custom_rows.remove(entry)
        entry[2].deleteLater()
        self._changed()

    def _changed(self, *_a) -> None:
        self._dirty = True
        self.status.setText("Unsaved changes")
        self._poke()

    def _poke(self) -> None:
        if self.vault.unlocked:
            minutes = max(1, int(self.s.config.get("vault.autolock_min", 5) or 5))
            self._idle.start(minutes * 60_000)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self._poke()
        return False

    # -- state -----------------------------------------------------------------------------------------
    def _show_state(self) -> None:
        if self.vault.unlocked and self.vault.needs_new_password:
            self.stack.setCurrentIndex(2)    # nothing is shown until the public password is replaced
            self._poke()
        elif self.vault.unlocked:
            if not self._loaded:
                self._load()                 # once per unlock: coming back to the page keeps your edits
            self.stack.setCurrentIndex(1)
            self._poke()
        else:
            self.stack.setCurrentIndex(0)
            first = not self.vault.exists()
            self.lock_title.setText("Create your vault" if first else "The vault is locked")
            self.password.setPlaceholderText("New password" if first else "Password")
            self.repeat.setVisible(first)
            self.btn_unlock.setText("Create" if first else "Unlock")
            self.lock_hint.setText(f"Choose a password of at least {MIN_PASSWORD} characters. There is no "
                                   "recovery: a forgotten password means the details are lost." if first else "")
            self.lock_hint.setVisible(first)

    def _load(self) -> None:
        data = self.vault.data()
        for key, editor in self._editors.items():
            value = data["fields"].get(key, "")
            if isinstance(editor, QPlainTextEdit):
                editor.blockSignals(True)
                editor.setPlainText(value)
                editor.blockSignals(False)
            else:
                editor.setText(value)
        for entry in list(self._custom_rows):
            entry[2].deleteLater()
        self._custom_rows.clear()
        for item in data["custom"]:
            self._add_custom(item["label"], item["value"])
        self._dirty = False
        self._loaded = True
        self.status.setText("Unlocked · saved")

    def _collect(self) -> dict:
        fields = {key: _text(editor) for key, editor in self._editors.items()}
        custom = [{"label": k.text(), "value": v.text()} for k, v, _h in self._custom_rows if k.text().strip()]
        return {"fields": fields, "custom": custom}

    # -- actions ---------------------------------------------------------------------------------------
    def _unlock(self) -> None:
        password, again = self.password.text(), self.repeat.text()
        self.password.clear()
        self.repeat.clear()
        try:
            if self.vault.exists():
                self.vault.unlock(password)
            elif password != again:
                raise VaultError("The passwords differ.")
            else:
                self.vault.create(password)
        except VaultError as exc:
            self._lock_message(str(exc))
            return
        self._lock_message("")
        self._show_state()

    def _set_new_password(self) -> None:
        new, again = self.new_password.text(), self.new_repeat.text()
        self.new_password.clear()
        self.new_repeat.clear()
        try:
            if new != again:
                raise VaultError("The passwords differ.")
            self.vault.set_new_password(new)
        except VaultError as exc:
            self.new_error.setText(str(exc))
            self.new_error.show()
            return
        self.new_error.hide()
        self._show_state()
        self.status.setText("New password set · saved")

    def _lock_message(self, text: str) -> None:
        self.lock_error.setText(text)
        self.lock_error.setVisible(bool(text))

    def save(self) -> bool:
        if not self.vault.unlocked:
            return False
        try:
            self.vault.set_data(self._collect())
        except VaultError as exc:
            self.status.setText(str(exc))
            return False
        self._dirty = False
        self.status.setText("Saved · encrypted")
        return True

    def lock(self) -> None:
        if self.vault.unlocked and self._dirty:
            self.save()
        self.vault.lock()
        self._loaded = False
        self._idle.stop()
        for editor in self._editors.values():                 # nothing readable stays in the widgets
            editor.clear() if isinstance(editor, QPlainTextEdit) else editor.setText("")
        for entry in list(self._custom_rows):
            entry[2].deleteLater()
        self._custom_rows.clear()
        self._show_state()

    def _auto_lock(self) -> None:
        if self.vault.unlocked:
            self.lock()
            self._lock_message("Locked after a few idle minutes.")

    def _change_password(self) -> None:
        dialog = _PasswordDialog(self)
        while dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                if self._dirty:
                    self.save()
                self.vault.change_password(dialog.old.text(), dialog.new.text())
            except VaultError as exc:
                dialog.error.setText(str(exc))
                continue
            self._loaded = False
            self._show_state()
            self.status.setText("Password changed · saved")
            return

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._show_state()


def _text(editor: QWidget) -> str:
    return editor.toPlainText() if isinstance(editor, QPlainTextEdit) else editor.text()
