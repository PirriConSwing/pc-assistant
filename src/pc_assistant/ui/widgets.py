"""Widgets personalizados redondeados: indicadores radiales y burbujas de chat."""

from __future__ import annotations

from collections import deque

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabBar,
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
        self.document().documentLayout().documentSizeChanged.connect(self._sync_height)
        self._sync_height()
        QTimer.singleShot(0, self, self._sync_height)

    def _sync_height(self, _size=None) -> None:
        vw = self.viewport().width()
        width = vw if vw >= 120 else max(240, self.width() or 340)
        self.document().setTextWidth(float(width))
        doc_height = int(self.document().documentLayout().documentSize().height()) + 4
        target_h = max(24, doc_height)
        if self.height() != target_h:
            self.setFixedHeight(target_h)
            self.updateGeometry()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._sync_height()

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

    def set_message(self, message: str) -> None:
        """Actualiza el texto del banner en curso sin alterar su visibilidad."""
        self._label.setText(message)
        self.setAccessibleDescription(message)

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
        row.setContentsMargins(0, 0, 0 if is_user else 16, 0)

        bubble = QFrame()
        bubble.setObjectName("userBubble" if is_user else "assistantBubble")
        bubble.setMaximumWidth(620 if is_user else 780)
        bubble.setSizePolicy(
            QSizePolicy.Policy.Preferred if is_user else QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Maximum,
        )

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
            row.addWidget(bubble, 1)

        # Inserta justo antes del stretch final
        self._layout.insertLayout(self._layout.count() - 1, row)
        self._message_count += 1
        QTimer.singleShot(25, self, self._scroll_to_bottom)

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

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        for body in self._container.findChildren(MarkdownBubbleBody):
            body._sync_height()


def render_brand_pixmap(
    size: int = 256,
    bg_hex: str = "#1c132e",
    surface_hex: str = "#2a1c47",
    accent_hex: str = "#ffb36b",
    text_hex: str = "#f3ecff",
) -> QPixmap:
    """Dibuja un emblema vectorial minimalista (escudo + pulso de telemetría + destello IA)."""
    s = float(size)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 1. Squircle redondeado con degradado sutil
    margin = s * 0.06
    box = QRectF(margin, margin, s - 2 * margin, s - 2 * margin)
    grad = QLinearGradient(box.topLeft(), box.bottomRight())
    grad.setColorAt(0.0, QColor(surface_hex))
    grad.setColorAt(1.0, QColor(bg_hex))

    border_col = QColor(accent_hex)
    border_col.setAlpha(205)
    painter.setBrush(grad)
    painter.setPen(QPen(border_col, max(1.5, s * 0.042)))
    painter.drawRoundedRect(box, s * 0.28, s * 0.28)

    # 2. Contorno interior sutil de escudo/pantalla (protección e integridad)
    shield_col = QColor(text_hex)
    shield_col.setAlpha(42)
    shield = QPainterPath()
    shield.moveTo(s * 0.50, s * 0.21)
    shield.lineTo(s * 0.76, s * 0.30)
    shield.lineTo(s * 0.73, s * 0.58)
    shield.quadTo(s * 0.67, s * 0.75, s * 0.50, s * 0.82)
    shield.quadTo(s * 0.33, s * 0.75, s * 0.27, s * 0.58)
    shield.lineTo(s * 0.24, s * 0.30)
    shield.closeSubpath()
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(shield_col, max(1.2, s * 0.026), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(shield)

    # 3. Pulso de telemetría / optimización en color acento
    pulse = QPainterPath()
    pulse.moveTo(s * 0.22, s * 0.54)
    pulse.lineTo(s * 0.37, s * 0.54)
    pulse.lineTo(s * 0.45, s * 0.35)
    pulse.lineTo(s * 0.55, s * 0.69)
    pulse.lineTo(s * 0.63, s * 0.48)
    pulse.lineTo(s * 0.78, s * 0.48)
    painter.setPen(QPen(QColor(accent_hex), max(2.0, s * 0.072), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(pulse)

    # 4. Micro-destello IA (estrella de 4 puntas en esquina superior derecha)
    cx, cy, r = s * 0.72, s * 0.28, s * 0.095
    ir = r * 0.34
    spark = QPainterPath()
    spark.moveTo(QPointF(cx, cy - r))
    spark.lineTo(QPointF(cx + ir, cy - ir))
    spark.lineTo(QPointF(cx + r, cy))
    spark.lineTo(QPointF(cx + ir, cy + ir))
    spark.lineTo(QPointF(cx, cy + r))
    spark.lineTo(QPointF(cx - ir, cy + ir))
    spark.lineTo(QPointF(cx - r, cy))
    spark.lineTo(QPointF(cx - ir, cy - ir))
    spark.closeSubpath()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(text_hex))
    painter.drawPath(spark)

    painter.end()
    return pixmap


def create_brand_icon(
    bg_hex: str = "#1c132e",
    surface_hex: str = "#2a1c47",
    accent_hex: str = "#ffb36b",
    text_hex: str = "#f3ecff",
) -> QIcon:
    """Genera el QIcon multi-resolución unificado para ventana, barra de tareas y bandeja."""
    base = render_brand_pixmap(
        size=256,
        bg_hex=bg_hex,
        surface_hex=surface_hex,
        accent_hex=accent_hex,
        text_hex=text_hex,
    )
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        icon.addPixmap(
            base.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
    return icon


class BrandLogoWidget(QWidget):
    """Logotipo de cabecera: emblema vectorial + wordmark en dos tonos adaptable al tema."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.emblem_label = QLabel()
        self.emblem_label.setFixedSize(36, 36)
        self.emblem_label.setStyleSheet("background: transparent;")
        layout.addWidget(self.emblem_label)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(0)

        self.wordmark_label = QLabel()
        self.wordmark_label.setStyleSheet("background: transparent;")
        self.subtitle_label = QLabel("SYSTEM · NETWORK · AI")
        self.subtitle_label.setStyleSheet(
            "background: transparent; font-size: 9.5px; font-weight: 700; letter-spacing: 1.3px; color: #b8a7dc;"
        )
        text_col.addWidget(self.wordmark_label)
        text_col.addWidget(self.subtitle_label)
        layout.addLayout(text_col)

        self.set_palette_colors(
            bg_hex="#1c132e",
            surface_hex="#2a1c47",
            accent_hex="#ffb36b",
            text_hex="#f3ecff",
            muted_hex="#b8a7dc",
        )

    def set_palette_colors(
        self,
        bg_hex: str,
        surface_hex: str,
        accent_hex: str,
        text_hex: str,
        muted_hex: str,
    ) -> None:
        """Actualiza emblema y tipografía para integrarse sutilmente en el tema activo."""
        hi_res = render_brand_pixmap(
            size=96,
            bg_hex=bg_hex,
            surface_hex=surface_hex,
            accent_hex=accent_hex,
            text_hex=text_hex,
        )
        self.emblem_label.setPixmap(
            hi_res.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )
        self.wordmark_label.setText(
            f"<span style='font-size:18px; font-weight:800; color:{text_hex}; letter-spacing:-0.3px;'>PC</span> "
            f"<span style='font-size:18px; font-weight:600; color:{accent_hex}; letter-spacing:-0.2px;'>Assistant</span>"
        )
        self.subtitle_label.setStyleSheet(
            f"background: transparent; font-size: 9.5px; font-weight: 700; letter-spacing: 1.3px; color: {muted_hex};"
        )


class NetworkSparklineWidget(QWidget):
    """Tira compacta (48px) con gráfica en vivo de bajada/subida de los últimos 60s."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(48)
        self._down_samples: deque[float] = deque([0.0] * 40, maxlen=40)
        self._up_samples: deque[float] = deque([0.0] * 40, maxlen=40)
        self._peak_mbps: float = 0.0
        self._live_label = "En vivo"
        self._peak_label = "Pico"

        self._card_bg = QColor("#1d1430")
        self._border = QColor("#362559")
        self._accent = QColor("#ffb36b")
        self._secondary = QColor("#a7f3d0")
        self._text = QColor("#f3ecff")
        self._muted = QColor("#b8a7dc")

    def set_palette_colors(
        self,
        card_bg: str,
        border: str,
        accent: str,
        secondary: str,
        text: str,
        muted: str,
    ) -> None:
        self._card_bg = QColor(card_bg)
        self._border = QColor(border)
        self._accent = QColor(accent)
        self._secondary = QColor(secondary)
        self._text = QColor(text)
        self._muted = QColor(muted)
        self.update()

    def set_labels(self, live_label: str, peak_label: str) -> None:
        self._live_label = live_label
        self._peak_label = peak_label
        self.update()

    def push_sample(self, down_mbps: float, up_mbps: float) -> None:
        d = max(0.0, round(down_mbps, 2))
        u = max(0.0, round(up_mbps, 2))
        self._down_samples.append(d)
        self._up_samples.append(u)
        self._peak_mbps = max(self._peak_mbps, d, u)
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setBrush(self._card_bg)
        painter.setPen(QPen(self._border, 1.0))
        painter.drawRoundedRect(rect, 12.0, 12.0)

        readout_w = min(285.0, max(190.0, self.width() * 0.36))
        plot_rect = QRectF(14.0, 8.0, max(60.0, self.width() - readout_w - 22.0), self.height() - 16.0)

        max_val = max(1.0, max(self._down_samples), max(self._up_samples))
        n = len(self._down_samples)

        def _points(samples: deque[float]) -> list[QPointF]:
            step = plot_rect.width() / max(1, n - 1)
            pts: list[QPointF] = []
            for idx, val in enumerate(samples):
                x = plot_rect.left() + idx * step
                ratio = min(1.0, val / max_val)
                y = plot_rect.bottom() - ratio * plot_rect.height()
                pts.append(QPointF(x, y))
            return pts

        down_pts = _points(self._down_samples)
        up_pts = _points(self._up_samples)

        if len(down_pts) >= 2:
            fill_path = QPainterPath()
            fill_path.moveTo(plot_rect.left(), plot_rect.bottom())
            for pt in down_pts:
                fill_path.lineTo(pt)
            fill_path.lineTo(plot_rect.right(), plot_rect.bottom())
            fill_path.closeSubpath()

            fill_col = QColor(self._accent)
            fill_col.setAlpha(38)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill_col)
            painter.drawPath(fill_path)

            up_path = QPainterPath()
            up_path.moveTo(up_pts[0])
            for pt in up_pts[1:]:
                up_path.lineTo(pt)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(self._secondary, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(up_path)

            down_path = QPainterPath()
            down_path.moveTo(down_pts[0])
            for pt in down_pts[1:]:
                down_path.lineTo(pt)
            painter.setPen(QPen(self._accent, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(down_path)

        cur_down = self._down_samples[-1] if self._down_samples else 0.0
        cur_up = self._up_samples[-1] if self._up_samples else 0.0
        text_rect = QRectF(plot_rect.right() + 10.0, 4.0, self.width() - plot_rect.right() - 20.0, self.height() - 8.0)

        painter.setPen(self._text)
        painter.setFont(QFont("Segoe UI Variable Text", 9, QFont.Weight.DemiBold))
        painter.drawText(
            QRectF(text_rect.left(), text_rect.top(), text_rect.width(), text_rect.height() * 0.55),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"● {self._live_label}: ↓ {cur_down:.1f}  ↑ {cur_up:.1f} Mbps",
        )
        painter.setPen(self._muted)
        painter.setFont(QFont("Segoe UI Variable Text", 8))
        painter.drawText(
            QRectF(text_rect.left(), text_rect.top() + text_rect.height() * 0.5, text_rect.width(), text_rect.height() * 0.5),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{self._peak_label}: {self._peak_mbps:.1f} Mbps",
        )
        painter.end()


class ButtonHoverHintFilter(QObject):
    """Aplica cursor de mano y muestra la descripción del botón en la barra de estado al pasar el ratón."""

    def __init__(self, status_label: QLabel, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._status_label = status_label
        self._active = False
        self._saved_text = ""
        self._last_hint = ""

    def install_on_subtree(self, root: QWidget) -> None:
        """Instala el filtro en todos los botones, pestañas y desplegables descendientes de root."""
        for cls in (QPushButton, QTabBar, QComboBox):
            for widget in root.findChildren(cls):
                if isinstance(widget, (QPushButton, QTabBar)):
                    widget.setCursor(Qt.CursorShape.PointingHandCursor)
                widget.removeEventFilter(self)
                widget.installEventFilter(self)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if isinstance(obj, (QPushButton, QTabBar, QComboBox)):
            etype = event.type()
            if etype == QEvent.Type.Enter:
                if obj.isEnabled() and isinstance(obj, (QPushButton, QTabBar)):
                    obj.setCursor(Qt.CursorShape.PointingHandCursor)
                if isinstance(obj, QPushButton):
                    tip = obj.toolTip().strip()
                    if tip:
                        clean_tip = " ".join(tip.splitlines()).strip()
                        if len(clean_tip) > 140:
                            clean_tip = f"{clean_tip[:137].rstrip()}..."
                        if not self._active:
                            self._saved_text = self._status_label.text()
                        hint = f"ℹ {clean_tip}"
                        self._last_hint = hint
                        self._active = True
                        self._status_label.setText(hint)
            elif etype in (QEvent.Type.Leave, QEvent.Type.Hide, QEvent.Type.MouseButtonPress):
                if self._active:
                    if self._status_label.text() == self._last_hint:
                        self._status_label.setText(self._saved_text)
                    self._active = False
        return super().eventFilter(obj, event)
