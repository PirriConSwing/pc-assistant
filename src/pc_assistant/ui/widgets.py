"""Widgets personalizados redondeados: indicadores radiales y burbujas de chat."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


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
        self.setMinimumSize(175, 195)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def value(self) -> float:
        return self._value

    def set_metrics(self, percent: float, subtitle: str) -> None:
        self._value = max(0.0, min(100.0, float(percent)))
        self._subtitle = subtitle
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Tarjeta de fondo redondeada
        card_rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        painter.setBrush(QColor("#1d1430"))
        painter.setPen(QPen(QColor("#362559"), 1.2))
        painter.drawRoundedRect(card_rect, 18, 18)

        # Título superior
        painter.setPen(QColor("#c7b8e8"))
        title_font = QFont("Segoe UI Variable Text", 10, QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.drawText(QRectF(10, 10, self.width() - 20, 22), Qt.AlignmentFlag.AlignCenter, self._title)

        # Área del anillo radial
        diameter = min(self.width() - 56, self.height() - 82)
        diameter = max(78, diameter)
        ring_x = (self.width() - diameter) / 2
        ring_y = 38
        ring_rect = QRectF(ring_x, ring_y, diameter, diameter)

        # Pista base (morado apagado)
        track_pen = QPen(QColor("#2d1f49"), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(ring_rect, 0, 360 * 16)

        # Arco de progreso (naranja claro o coral en alerta)
        accent_color = QColor("#ff7b7b") if self._value >= self._alert_threshold else QColor("#ffb36b")
        progress_pen = QPen(accent_color, 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(progress_pen)
        span_angle = -int(round((self._value / 100.0) * 360 * 16))
        painter.drawArc(ring_rect, 90 * 16, span_angle)

        # Porcentaje central
        painter.setPen(QColor("#fff7ef"))
        val_font = QFont("Segoe UI Variable Display", 16, QFont.Weight.Bold)
        painter.setFont(val_font)
        painter.drawText(ring_rect, Qt.AlignmentFlag.AlignCenter, f"{self._value:.0f}%")

        # Subtítulo inferior
        painter.setPen(QColor("#b8a7dc"))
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
        self._message_count = 0

    @property
    def message_count(self) -> int:
        return self._message_count

    def add_message(self, sender: str, text: str, is_user: bool = False) -> None:
        """Añade una burbuja redondeada alineada a la derecha (usuario) o izquierda (asistente)."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)

        bubble = QFrame()
        bubble.setObjectName("userBubble" if is_user else "assistantBubble")
        bubble.setMaximumWidth(620)
        bubble.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(14, 10, 14, 10)
        b_layout.setSpacing(4)

        lbl_sender = QLabel(sender)
        lbl_sender.setObjectName("userSender" if is_user else "assistantSender")

        lbl_body = QLabel(text)
        lbl_body.setObjectName("userBody" if is_user else "assistantBody")
        lbl_body.setWordWrap(True)
        lbl_body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        b_layout.addWidget(lbl_sender)
        b_layout.addWidget(lbl_body)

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

    def _scroll_to_bottom(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
