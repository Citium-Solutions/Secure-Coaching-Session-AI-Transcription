"""The editable transcript table: time, speaker, words and the English translation."""

from __future__ import annotations

import math

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QAbstractTextDocumentLayout, QBrush, QColor, QFont, QPalette, QTextCharFormat, QTextCursor,
                           QTextDocument, QTextOption)
from PySide6.QtWidgets import QComboBox, QPlainTextEdit, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .. import transcript as T
from . import theme

TIME, SPEAKER, TEXT, ENGLISH = range(4)
HEADERS = ["Time", "Speaker", "What was said", "English translation"]
WORD_ROLE = Qt.UserRole + 1          # (first character, end character) of the word being played, in this cell
CURRENT_ROW_BG = "#E6F1EF"
WORD_BG = "#FFE08A"                  # like a highlighter pen
SELECTED_BG = "#E3EFED"
ROW_LINE = "#F0F2F5"
PAD_X, PAD_Y = 8, 7                  # as QTableView::item in the style sheet
PENCIL = 20                          # room kept on the right for the pencil shown on the line under the mouse


class TranscriptModel(QAbstractTableModel):
    edited = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments: list[dict] = []
        self.meta: dict = {}
        self.show_english = False
        self.current_row = -1
        self.current_word: tuple[int, int] | None = None
        self.find_text = ""
        self._spans: dict[int, tuple] = {}

    def load(self, segments: list[dict], meta: dict) -> None:
        self.beginResetModel()
        self.segments, self.meta = segments, meta
        self.show_english = meta.get("language", "en") != "en" and any(s.get("translation") for s in segments)
        self.current_row = -1
        self.current_word = None
        self._spans = {}
        self.endResetModel()

    def spans(self, row: int) -> list:
        """Where each word of a line is, and when it is spoken (see transcript.word_spans). Cached."""
        if not 0 <= row < len(self.segments):
            return []
        seg = self.segments[row]
        key = (seg.get("text", ""), len(seg.get("words") or []), seg.get("start"), seg.get("end"))
        hit = self._spans.get(row)
        if hit is None or hit[0] != key:
            hit = (key, T.word_spans(seg))
            self._spans[row] = hit
        return hit[1]

    def clear(self) -> None:
        self.load([], {})

    def set_show_english(self, on: bool) -> None:
        if on != self.show_english:
            self.beginResetModel()
            self.show_english = on
            self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.segments)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else (4 if self.show_english else 3)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            if section == TEXT and self.meta:
                from ..languages import english_name
                lang = english_name(self.meta.get("language", "en"))
                hint = "  ·  double-click a line to correct it"
                return (f"What was said ({lang})" if self.show_english else "What was said") + hint
            if section == ENGLISH:
                return "English translation  ·  double-click to correct"
            return HEADERS[section]
        return None

    def label(self, seg: dict) -> str:
        return T.speaker_label(self.meta, seg.get("speaker", ""))

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        seg = self.segments[index.row()]
        col = index.column()
        if role in (Qt.DisplayRole, Qt.EditRole):
            if col == TIME:
                return T.format_ts(seg.get("start", 0))
            if col == SPEAKER:
                return seg.get("speaker", "") if role == Qt.EditRole else self.label(seg)
            if col == TEXT:
                return seg.get("text", "")
            if col == ENGLISH:
                return seg.get("translation", "")
        if role == Qt.ForegroundRole:
            if col == SPEAKER:
                return QBrush(QColor(theme.speaker_colour(self.label(seg))))
            if col == TIME:
                return QBrush(QColor(theme.MUTED))
        if role == Qt.FontRole and col == SPEAKER:
            f = QFont()
            f.setBold(True)
            return f
        if role == Qt.BackgroundRole:
            if index.row() == self.current_row:
                return QBrush(QColor(CURRENT_ROW_BG))
            if col == ENGLISH and T.translation_stale(seg):
                return QBrush(QColor(theme.WARN_BG))
            if self.find_text and col in (TEXT, ENGLISH):
                hay = seg.get("text" if col == TEXT else "translation", "") or ""
                if self.find_text.casefold() in hay.casefold():
                    return QBrush(QColor("#FFF3C4"))
        if role == WORD_ROLE:
            if col == TEXT and index.row() == self.current_row and self.current_word:
                return self.current_word
            return None
        if role == Qt.ToolTipRole:
            if col == ENGLISH and T.translation_stale(seg):
                return "This line changed after it was translated. Translate it again or correct the English."
            if col == TIME:
                return "Double-click to play from here"
            if col == TEXT:
                return "Double-click to correct. Ctrl+click a word to play from that word."
        if role == Qt.TextAlignmentRole:
            return int(Qt.AlignLeft | Qt.AlignTop)
        return None

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() in (SPEAKER, TEXT, ENGLISH):
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False
        seg = self.segments[index.row()]
        col = index.column()
        key = {SPEAKER: "speaker", TEXT: "text", ENGLISH: "translation"}.get(col)
        if key is None:
            return False
        value = value if key == "speaker" else " ".join(str(value).split())
        if seg.get(key, "") == value:
            return False
        seg[key] = value
        if key == "translation":
            seg["tr_src"] = T.text_hash(seg.get("text", ""))
        self.dataChanged.emit(self.index(index.row(), 0), self.index(index.row(), self.columnCount() - 1))
        self.edited.emit()
        return True

    def set_current_time(self, seconds: float) -> int:
        """Mark the line and the word being played at this time. Returns the line's row."""
        row = -1
        for i, s in enumerate(self.segments):
            if s.get("start", 0) <= seconds + 0.05:
                row = i
            else:
                break
        word = None
        if row >= 0:
            sp = self.spans(row)
            k = T.word_at(sp, seconds)
            if k >= 0:
                word = (sp[k][0], sp[k][1])
        if row != self.current_row:
            old, self.current_row, self.current_word = self.current_row, row, word
            for r in (old, row):
                if 0 <= r < len(self.segments):
                    self.dataChanged.emit(self.index(r, 0), self.index(r, self.columnCount() - 1))
        elif word != self.current_word:
            self.current_word = word
            self.dataChanged.emit(self.index(row, TEXT), self.index(row, TEXT), [WORD_ROLE])
        return row

    def clear_current(self) -> None:
        if self.current_row >= 0 or self.current_word:
            old, self.current_row, self.current_word = self.current_row, -1, None
            if 0 <= old < len(self.segments):
                self.dataChanged.emit(self.index(old, 0), self.index(old, self.columnCount() - 1))

    def time_of_char(self, row: int, char_pos: int) -> float | None:
        """When the word at this character position is spoken."""
        for c0, c1, t0, _t1 in self.spans(row):
            if c0 <= char_pos <= c1 or char_pos < c0:
                return t0
        sp = self.spans(row)
        return sp[-1][2] if sp else None

    def refresh(self) -> None:
        self.beginResetModel()
        self._spans = {}
        self.endResetModel()


class RowDelegate(QStyledItemDelegate):
    """Paints the model's background colour (the style sheet would otherwise hide it)."""

    def paint(self, painter, option, index):
        bg = index.data(Qt.BackgroundRole)
        if bg is not None:
            painter.fillRect(option.rect, bg)
        super().paint(painter, option, index)


class SpeakerDelegate(RowDelegate):
    def __init__(self, model: TranscriptModel, parent=None):
        super().__init__(parent)
        self.model = model

    def createEditor(self, parent, option, index):
        c = QComboBox(parent)
        for sid, lab in sorted((self.model.meta.get("speakers") or {}).items(), key=lambda kv: kv[1]):
            c.addItem(lab, sid)
        return c

    def setEditorData(self, editor, index):
        sid = index.data(Qt.EditRole)
        i = editor.findData(sid)
        editor.setCurrentIndex(max(0, i))
        editor.showPopup()

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentData(), Qt.EditRole)


class TextDelegate(RowDelegate):
    """Multi-line editor. Enter saves, Shift+Enter is ignored (lines are single paragraphs), Esc cancels."""

    def createEditor(self, parent, option, index):
        e = QPlainTextEdit(parent)
        e.setTabChangesFocus(True)
        e.installEventFilter(self)
        e.setStyleSheet("QPlainTextEdit { border: 1px solid %s; border-radius: 4px; padding: 2px; }" % theme.ACCENT)
        return e

    def setEditorData(self, editor, index):
        editor.setPlainText(index.data(Qt.EditRole) or "")
        cur = editor.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        editor.setTextCursor(cur)

    def setModelData(self, editor, model, index):
        model.setData(index, editor.toPlainText(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        r = option.rect
        r.setHeight(max(r.height(), 64))
        editor.setGeometry(r)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not (event.modifiers() & Qt.ShiftModifier):
                self.commitData.emit(obj)
                self.closeEditor.emit(obj)
                return True
            return True
        return super().eventFilter(obj, event)


class WordTextDelegate(TextDelegate):
    """The 'What was said' column: wraps like the others, and marks the word being played."""

    def _doc(self, option, index, width: int) -> QTextDocument:
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(option.font)
        to = QTextOption()
        to.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(to)
        doc.setPlainText(index.data(Qt.DisplayRole) or "")
        doc.setTextWidth(max(20, width - 2 * PAD_X - PENCIL))
        return doc

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        r = opt.rect
        bg = index.data(Qt.BackgroundRole)
        if bg is not None:
            painter.fillRect(r, bg)
        if opt.state & QStyle.State_Selected:
            painter.fillRect(r, QColor(SELECTED_BG))
        doc = self._doc(opt, index, r.width())
        word = index.data(WORD_ROLE)
        if word:
            cur = QTextCursor(doc)
            cur.setPosition(max(0, word[0]))
            cur.setPosition(min(word[1], doc.characterCount() - 1), QTextCursor.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(WORD_BG))
            cur.mergeCharFormat(fmt)
        painter.save()
        painter.translate(r.left() + PAD_X, r.top() + PAD_Y)
        ctx = QAbstractTextDocumentLayout.PaintContext()
        ctx.palette.setColor(QPalette.Text, QColor(theme.INK))
        ctx.clip = QRectF(0, 0, r.width() - 2 * PAD_X, r.height() - PAD_Y)
        doc.documentLayout().draw(painter, ctx)
        painter.restore()
        if opt.state & QStyle.State_MouseOver and opt.state & QStyle.State_Enabled:
            # A pencil on the line under the mouse: this text can be corrected.
            theme.icon("edit", theme.ACCENT, 16).paint(painter, r.right() - PENCIL + 1, r.top() + PAD_Y + 1, 16, 16)
        painter.setPen(QColor(ROW_LINE))
        painter.drawLine(r.bottomLeft(), r.bottomRight())

    def sizeHint(self, option, index):
        width = option.rect.width()
        if width <= 0 and option.widget is not None:
            width = option.widget.columnWidth(index.column())
        doc = self._doc(option, index, width)
        return QSize(int(width), int(math.ceil(doc.size().height())) + 2 * PAD_Y + 1)

    def word_line(self, view, index, word: tuple[int, int]) -> tuple[int, int] | None:
        """Top and height, inside the cell, of the line of text that holds this word."""
        opt = QStyleOptionViewItem()
        opt.font = view.font()
        doc = self._doc(opt, index, view.columnWidth(index.column()))
        doc.documentLayout()          # lay the text out
        block = doc.findBlock(word[0])
        if not block.isValid() or block.layout() is None:
            return None
        line = block.layout().lineForTextPosition(word[0] - block.position())
        if not line.isValid():
            return None
        top = doc.documentLayout().blockBoundingRect(block).top() + line.y()
        return int(top) + PAD_Y, int(math.ceil(line.height()))

    def char_at(self, view, index, pos_in_cell: QPointF) -> int:
        """The character under a point in the cell, or -1."""
        opt = QStyleOptionViewItem()
        opt.font = view.font()
        doc = self._doc(opt, index, view.columnWidth(index.column()))
        return doc.documentLayout().hitTest(QPointF(pos_in_cell.x() - PAD_X, pos_in_cell.y() - PAD_Y), Qt.FuzzyHit)
