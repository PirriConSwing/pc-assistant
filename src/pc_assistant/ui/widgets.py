"""Widgets personalizados redondeados: indicadores radiales y burbujas de chat."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
import markdown as md_lib


def configure_table_columns(
    table: QTableWidget,
    stretch_col: int,
    min_section_width: int = 85,
) -> None:
    """Configura columnas sin recortes ni arrastre antinatural en la última columna."""
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setMinimumSectionSize(min_section_width)
    for col in range(table.columnCount()):
        mode = QHeaderView.ResizeMode.Stretch if col == stretch_col else QHeaderView.ResizeMode.ResizeToContents
        header.setSectionResizeMode(col, mode)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)


def render_markdown_to_html(md_text: str) -> str:
    """Convierte Markdown (títulos, listas, código y tablas) a HTML estilizado para el chat."""
    body = md_lib.markdown(
        md_text,
        extensions=["tables", "fenced_code", "nl2br", "sane_lists"],
    )
    return (
        "<style>"
        "body { color: #f4eeff; font-family: 'Segoe UI Variable Text', 'Inter', 'Segoe UI', sans-serif; "
        "font-size: 13.5px; line-height: 1.42; margin: 0; }"
        "h1, h2, h3, h4 { color: #ffd8b3; margin: 8px 0 4px 0; font-weight: 700; }"
        "h1 { font-size: 16px; } h2 { font-size: 15px; } h3 { font-size: 14px; }"
        "p { margin: 4px 0; }"
        "ul, ol { margin: 4px 0 4px 18px; padding-left: 0; }"
        "li { margin: 2px 0; }"
        "strong, b { color: #fff7ef; }"
        "a { color: #ffb36b; text-decoration: underline; }"
        "code { background-color: #140e22; color: #ffb36b; font-family: 'Cascadia Code', Consolas, monospace; "
        "padding: 1px 4px; border-radius: 4px; font-size: 12.5px; }"
        "pre { background-color: #140e22; color: #ffd8b3; border: 1px solid #3c2a60; "
        "padding: 8px; border-radius: 8px; font-family: 'Cascadia Code', Consolas, monospace; font-size: 12px; }"
        "table { border-collapse: collapse; margin: 6px 0; width: 100%; }"
        "th { background-color: #2d1f49; color: #ffd8b3; text-align: left; padding: 5px 8px; "
        "border: 1px solid #4a3575; font-weight: 700; }"
        "td { background-color: #19112b; color: #f4eeff; padding: 5px 8px; border: 1px solid #3f2d63; }"
        "</style>"
        f"<body>{body}</body>"
    )


class MarkdownBubbleBody(QTextBrowser):
    """Cuerpo de burbuja con soporte completo de Markdown y auto-ajuste de altura sin scroll interno."""

    def __init__(self, md_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setOpenExternalLinks(True)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setStyleSheet("QTextBrowser { background: transparent; border: none; padding: 0px; }")
        self.document().setDocumentMargin(2)
        self.setHtml(render_markdown_to_html(md_text))
        self._sync_height()

    def _sync_height(self) -> None:
        width = max(240, self.width() or 540)
        self.document().setTextWidth(width)
        doc_height = int(self.document().size().height()) + 6
        self.setFixedHeight(max(24, doc_height))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._sync_height()


class LoadingBanner(QFrame):
    """Banner compacto animado con barra indeterminada naranja para operaciones en curso."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("loadingBanner")
        self.setStyleSheet(
            "QFrame#loadingBanner { background-color: #24193b; border: 1px solid #ffb36b; "
            "border-radius: 12px; padding: 8px 12px; }"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        self._label = QLabel("Cargando...")
        self._label.setStyleSheet("color: #ffd8b3; font-weight: 700; font-size: 12.5px; border: none; background: transparent;")

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(8)

        layout.addWidget(self._label)
        layout.addWidget(self._bar)
        self.setAccessibleName("Indicador de carga")
        self.hide()

    def start(self, message: str) -> None:
        """Muestra el banner con el mensaje de estado y barra animada."""
        self._label.setText(message)
        self.setAccessibleDescription(message)
        self.show()

    def stop(self) -> None:
        """Oculta el banner al terminar la operación."""
        self.hide()


class RadialGauge(QWidget):
    """Indicador circular (radial) con estilo morado oscuro y naranja claro."""

    def __init__(
        self,
        title: str,
        alert_threshold: float = 85.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._value = 0.0
        self._subtitle = "--"
        self._alert_threshold = alert_threshold
        self._card_bg = "#1d1430"
        self._border_color = "#362559"
        self._track_color = "#2d1f49"
        self._accent_color = "#ffb36b"
        self._alert_color = "#ff7b7b"
        self._title_color = "#c7b8e8"
        self._value_color = "#fff7ef"
        self._subtitle_color = "#d4c8f2"
        self.setMinimumSize(175, 195)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_palette_colors(
        self,
        card_bg: str,
        border: str,
        track: str,
        accent: str,
        alert: str,
        title_color: str,
        value_color: str,
        subtitle_color: str,
    ) -> None:
        """Actualiza los colores del indicador radial al cambiar de tema."""
        self._card_bg = card_bg
        self._border_color = border
        self._track_color = track
        self._accent_color = accent
        self._alert_color = alert
        self._title_color = title_color
        self._value_color = value_color
        self._subtitle_color = subtitle_color
        self.update()

    @property
    def value(self) -> float:
        return self._value

    def set_metrics(self, percent: float, subtitle: str) -> None:
        self._value = max(0.0, min(100.0, float(percent)))
        self._subtitle = subtitle
        self.setAccessibleName(self._title)
        self.setAccessibleDescription(f"{self._title}: {self._value:.0f}% ({subtitle})")
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Tarjeta de fondo redondeada
        card_rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        painter.setBrush(QColor(self._card_bg))
        painter.setPen(QPen(QColor(self._border_color), 1.2))
        painter.drawRoundedRect(card_rect, 18, 18)

        # Título superior
        painter.setPen(QColor(self._title_color))
        title_font = QFont("Segoe UI Variable Text", 10, QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.drawText(QRectF(10, 10, self.width() - 20, 22), Qt.AlignmentFlag.AlignCenter, self._title)

        # Área del anillo radial
        diameter = min(self.width() - 56, self.height() - 82)
        diameter = max(78, diameter)
        ring_x = (self.width() - diameter) / 2
        ring_y = 38
        ring_rect = QRectF(ring_x, ring_y, diameter, diameter)

        # Pista base
        track_pen = QPen(QColor(self._track_color), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(ring_rect, 0, 360 * 16)

        # Arco de progreso
        accent_color = QColor(self._alert_color) if self._value >= self._alert_threshold else QColor(self._accent_color)
        progress_pen = QPen(accent_color, 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(progress_pen)
        span_angle = -int(round((self._value / 100.0) * 360 * 16))
        painter.drawArc(ring_rect, 90 * 16, span_angle)

        # Porcentaje central (con símbolo de alerta no cromático si supera el umbral)
        is_alert = self._value >= self._alert_threshold
        painter.setPen(QColor(self._value_color))
        val_font = QFont("Segoe UI Variable Display", 15 if is_alert else 16, QFont.Weight.Bold)
        painter.setFont(val_font)
        center_text = f"⚠ {self._value:.0f}%" if is_alert else f"{self._value:.0f}%"
        painter.drawText(ring_rect, Qt.AlignmentFlag.AlignCenter, center_text)

        # Subtítulo inferior
        painter.setPen(QColor(self._subtitle_color))
        sub_font = QFont("Segoe UI Variable Text", 9)
        painter.setFont(sub_font)
        painter.drawText(
            QRectF(10, self.height() - 34, self.width() - 20, 24),
            Qt.AlignmentFlag.AlignCenter,
            self._subtitle,
        )
        painter.end()


class ChatFeed(QScrollArea):
    """Área de conversación con burbujas claramente diferenciadas entre usuario y asistente."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._container = QWidget()
        self._container.setObjectName("chatContainer")
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(10)
        self._layout.addStretch(1)

        self.setWidget(self._container)
        self.setAccessibleName("Historial del chat")
        self._message_count = 0
        self._typing_container: QWidget | None = None
        self._typing_label: QLabel | None = None
        self._typing_base_text = "Pensando"
        self._typing_dots = 1
        self._typing_timer = QTimer(self)
        self._typing_timer.setInterval(350)
        self._typing_timer.timeout.connect(self._advance_typing_dots)

    @property
    def message_count(self) -> int:
        return self._message_count

    def add_message(self, sender: str, text: str, is_user: bool = False) -> None:
        """Añade una burbuja redondeada alineada a la derecha (usuario) o izquierda (asistente)."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)

        bubble = QFrame()
        bubble.setObjectName("userBubble" if is_user else "assistantBubble")
        bubble.setMaximumWidth(620 if is_user else 780)
        bubble.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(14, 10, 14, 10)
        b_layout.setSpacing(4)

        lbl_sender = QLabel(sender)
        lbl_sender.setObjectName("userSender" if is_user else "assistantSender")

        b_layout.addWidget(lbl_sender)
        if is_user:
            lbl_body = QLabel(text)
            lbl_body.setObjectName("userBody")
            lbl_body.setWordWrap(True)
            lbl_body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            b_layout.addWidget(lbl_body)
        else:
            md_body = MarkdownBubbleBody(text)
            b_layout.addWidget(md_body)

        if is_user:
            row.addStretch(1)
            row.addWidget(bubble)
        else:
            row.addWidget(bubble)
            row.addStretch(1)

        # Inserta justo antes del stretch final
        self._layout.insertLayout(self._layout.count() - 1, row)
        self._message_count += 1
        QTimer.singleShot(25, self._scroll_to_bottom)

    def show_typing(self, text: str = "Pensando") -> None:
        """Muestra una burbuja animada del asistente mientras genera respuesta."""
        self._typing_base_text = text.rstrip(".") or "Pensando"
        if self._typing_container is not None:
            if self._typing_label is not None:
                self._typing_label.setText(f"{self._typing_base_text}...")
            self._scroll_to_bottom()
            return

        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)

        bubble = QFrame()
        bubble.setObjectName("assistantBubble")
        bubble.setMaximumWidth(360)
        bubble.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(14, 10, 14, 10)
        b_layout.setSpacing(6)

        lbl_sender = QLabel("PC Assistant")
        lbl_sender.setObjectName("assistantSender")

        lbl_typing = QLabel(f"{self._typing_base_text}.")
        lbl_typing.setObjectName("assistantBody")

        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        bar.setFixedHeight(6)

        b_layout.addWidget(lbl_sender)
        b_layout.addWidget(lbl_typing)
        b_layout.addWidget(bar)

        row.addWidget(bubble)
        row.addStretch(1)

        self._layout.insertWidget(self._layout.count() - 1, container)
        self._typing_container = container
        self._typing_label = lbl_typing
        self._typing_dots = 1
        self._typing_timer.start()
        QTimer.singleShot(25, self._scroll_to_bottom)

    def _advance_typing_dots(self) -> None:
        if self._typing_label is None:
            return
        self._typing_dots = (self._typing_dots % 3) + 1
        self._typing_label.setText(f"{self._typing_base_text}{'.' * self._typing_dots}")

    def hide_typing(self) -> None:
        """Detiene la animación y retira la burbuja de carga del chat."""
        self._typing_timer.stop()
        if self._typing_container is not None:
            self._layout.removeWidget(self._typing_container)
            self._typing_container.deleteLater()
            self._typing_container = None
            self._typing_label = None

    def clear_messages(self) -> None:
        """Elimina todas las burbujas del chat de forma limpia."""
        self.hide_typing()
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                sub = item.layout()
                while sub.count():
                    child = sub.takeAt(0)
                    if child.widget() is not None:
                        child.widget().deleteLater()
        self._message_count = 0

    def _scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
