"""Paletas de colores suaves a la vista y generador de estilos QSS redondeados."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Tokens semánticos de color para un tema completo de la aplicación."""

    key: str
    label: str
    bg: str
    surface: str
    card: str
    input_bg: str
    border: str
    text: str
    text_muted: str
    title_accent: str
    accent: str
    accent_hover: str
    accent_text: str
    alert: str
    gauge_track: str
    hover_surface: str
    disabled_bg: str
    disabled_text: str
    user_bubble_text: str
    user_sender_text: str


THEMES: dict[str, ThemePalette] = {
    "purple_orange": ThemePalette(
        key="purple_orange",
        label="Morado & Naranja",
        bg="#120d1d",
        surface="#181128",
        card="#1d1430",
        input_bg="#140e22",
        border="#352457",
        text="#f3ecff",
        text_muted="#d4c8f2",
        title_accent="#ffd8b3",
        accent="#ffb36b",
        accent_hover="#ffc48a",
        accent_text="#180f28",
        alert="#ff7b7b",
        gauge_track="#2d1f49",
        hover_surface="#291c45",
        disabled_bg="#2f2347",
        disabled_text="#9e90bf",
        user_bubble_text="#160e24",
        user_sender_text="#2b173f",
    ),
    "nordic_night": ThemePalette(
        key="nordic_night",
        label="Noche Nórdica",
        bg="#121821",
        surface="#17202b",
        card="#1d2836",
        input_bg="#111720",
        border="#2c3c4f",
        text="#ebf2fa",
        text_muted="#b8c9dc",
        title_accent="#bae6fd",
        accent="#7dd3fc",
        accent_hover="#a5e3ff",
        accent_text="#0f1722",
        alert="#fca5a5",
        gauge_track="#253447",
        hover_surface="#263445",
        disabled_bg="#222d3b",
        disabled_text="#8296ad",
        user_bubble_text="#0f1722",
        user_sender_text="#1e293b",
    ),
    "serene_forest": ThemePalette(
        key="serene_forest",
        label="Bosque Sereno",
        bg="#101915",
        surface="#15211c",
        card="#1b2b24",
        input_bg="#0e1612",
        border="#2b4539",
        text="#ecf7f1",
        text_muted="#b8d9c8",
        title_accent="#bbf7d0",
        accent="#86efac",
        accent_hover="#a7f3c2",
        accent_text="#0d1b14",
        alert="#fca5a5",
        gauge_track="#233b30",
        hover_surface="#243a30",
        disabled_bg="#1f2f28",
        disabled_text="#80a391",
        user_bubble_text="#0d1b14",
        user_sender_text="#14291e",
    ),
    "graphite_amber": ThemePalette(
        key="graphite_amber",
        label="Grafito & Ámbar",
        bg="#16161a",
        surface="#1c1c22",
        card="#23232b",
        input_bg="#131317",
        border="#383846",
        text="#f4f3ef",
        text_muted="#c9c7c0",
        title_accent="#fde6ba",
        accent="#f6c177",
        accent_hover="#fad29b",
        accent_text="#1b1814",
        alert="#f28b82",
        gauge_track="#31313c",
        hover_surface="#2d2d37",
        disabled_bg="#292932",
        disabled_text="#91909a",
        user_bubble_text="#1b1814",
        user_sender_text="#2c2419",
    ),
    "soft_daylight": ThemePalette(
        key="soft_daylight",
        label="Lavanda Clara (Día)",
        bg="#f4f2f8",
        surface="#ffffff",
        card="#ece8f4",
        input_bg="#ffffff",
        border="#cfc7e0",
        text="#1f1730",
        text_muted="#4d406b",
        title_accent="#7c3a16",
        accent="#d97742",
        accent_hover="#e58957",
        accent_text="#ffffff",
        alert="#dc2626",
        gauge_track="#dad3eb",
        hover_surface="#e2dcef",
        disabled_bg="#e5e1ee",
        disabled_text="#8a819e",
        user_bubble_text="#ffffff",
        user_sender_text="#fff4eb",
    ),
    "crimson_velvet": ThemePalette(
        key="crimson_velvet",
        label="Granate Oscuro",
        bg="#140c10",
        surface="#1c1116",
        card="#26171e",
        input_bg="#120a0e",
        border="#4a2835",
        text="#f8eef1",
        text_muted="#cfaeb9",
        title_accent="#f4b8c4",
        accent="#e06c82",
        accent_hover="#ed8599",
        accent_text="#190c11",
        alert="#ff9b71",
        gauge_track="#351e28",
        hover_surface="#341e28",
        disabled_bg="#2b1a21",
        disabled_text="#967481",
        user_bubble_text="#190c11",
        user_sender_text="#2d131d",
    ),
}


def get_theme(theme_key: str) -> ThemePalette:
    """Devuelve la paleta solicitada o 'purple_orange' si no existe."""
    return THEMES.get((theme_key or "").strip(), THEMES["purple_orange"])


def build_stylesheet(palette: ThemePalette, large_font: bool = False) -> str:
    """Genera el stylesheet QSS redondeado para la paleta y escala de fuente elegidas."""
    fs_base = "15px" if large_font else "13px"
    fs_body = "15.5px" if large_font else "13.5px"
    fs_small = "13.5px" if large_font else "12px"
    p = palette

    return f"""
QMainWindow, QDialog, QWidget {{
    background-color: {p.bg};
    color: {p.text};
    font-family: "Segoe UI Variable Text", "Inter", "Segoe UI", sans-serif;
    font-size: {fs_base};
}}
QTabWidget::pane {{
    border: 1px solid {p.border};
    border-radius: 18px;
    background-color: {p.surface};
    padding: 4px;
}}
QTabBar::tab {{
    background-color: transparent;
    color: {p.text_muted};
    border: 1.5px solid transparent;
    padding: 9px 22px;
    min-width: 116px;
    border-radius: 13px;
    margin-right: 8px;
    margin-bottom: 8px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background-color: {p.card};
    color: {p.accent};
    border: 2px solid {p.accent};
    font-weight: 800;
}}
QTabBar::tab:hover:!selected {{
    background-color: {p.hover_surface};
    border: 1.5px solid {p.border};
    color: {p.text};
}}
QTabBar::tab:focus {{
    border: 2px solid {p.accent};
}}
QPushButton {{
    background-color: {p.card};
    color: {p.text};
    border: 1.5px solid {p.border};
    border-radius: 12px;
    padding: 7px 14px;
    min-height: 22px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {p.hover_surface};
    border: 1.5px solid {p.accent};
    color: {p.text};
}}
QPushButton:pressed {{
    background-color: {p.surface};
    border: 1.5px solid {p.accent_hover};
    padding-top: 8px;
    padding-bottom: 6px;
}}
QPushButton:checked {{
    background-color: {p.hover_surface};
    color: {p.accent};
    border: 2px solid {p.accent};
    font-weight: 800;
}}
QPushButton:focus {{
    border: 2px solid {p.accent};
}}
QPushButton:disabled {{
    background-color: {p.disabled_bg};
    color: {p.disabled_text};
    border: 1.5px solid {p.disabled_bg};
}}
QPushButton#primaryBtn {{
    background-color: {p.hover_surface};
    color: {p.title_accent};
    border: 1.5px solid {p.accent};
    font-weight: 700;
}}
QPushButton#primaryBtn:hover {{
    background-color: {p.accent};
    color: {p.accent_text};
    border: 1.5px solid {p.accent_hover};
}}
QPushButton#primaryBtn:pressed {{
    background-color: {p.accent_hover};
    color: {p.accent_text};
    border: 1.5px solid {p.accent};
    padding-top: 8px;
    padding-bottom: 6px;
}}
QPushButton#primaryBtn:disabled {{
    background-color: {p.disabled_bg};
    color: {p.disabled_text};
    border: 1.5px solid {p.disabled_bg};
}}
QPushButton#secondaryBtn {{
    background-color: {p.surface};
    color: {p.text};
    border: 1.5px solid {p.border};
    font-weight: 600;
}}
QPushButton#secondaryBtn:hover {{
    background-color: {p.hover_surface};
    border: 1.5px solid {p.accent};
    color: {p.text};
}}
QPushButton#secondaryBtn:pressed {{
    background-color: {p.card};
    border: 1.5px solid {p.accent_hover};
    padding-top: 8px;
    padding-bottom: 6px;
}}
QPushButton#secondaryBtn:checked {{
    background-color: {p.hover_surface};
    color: {p.accent};
    border: 2px solid {p.accent};
    font-weight: 800;
}}
QPushButton#secondaryBtn:focus {{
    border: 2px solid {p.accent};
}}
QPushButton#chipBtn {{
    background-color: {p.card};
    color: {p.title_accent};
    border: 1px solid {p.border};
    border-radius: 14px;
    padding: 5px 12px;
    min-height: 20px;
    font-size: {fs_small};
    font-weight: 600;
}}
QPushButton#chipBtn:hover {{
    background-color: {p.hover_surface};
    border-color: {p.accent};
}}
QPushButton#chipBtn:pressed {{
    background-color: {p.surface};
    border-color: {p.accent_hover};
}}
QPushButton#disableBtn {{
    background-color: #3b1e36;
    color: #ffb3b3;
    border: 1px solid #6b2e56;
    border-radius: 10px;
    padding: 5px 12px;
    min-height: 20px;
    font-size: {fs_small};
    font-weight: 600;
}}
QPushButton#disableBtn:hover {{
    background-color: #54284b;
    border-color: #ff8a8a;
}}
QPushButton#disableBtn:pressed {{
    background-color: #2b1427;
}}
QPushButton#enableBtn {{
    background-color: #233329;
    color: #a7f3d0;
    border: 1px solid #2f5c43;
    border-radius: 10px;
    padding: 5px 12px;
    min-height: 20px;
    font-size: {fs_small};
    font-weight: 600;
}}
QPushButton#enableBtn:hover {{
    background-color: #2d4737;
    border-color: #6ee7b7;
}}
QPushButton#enableBtn:pressed {{
    background-color: #19241d;
}}
QTableWidget {{
    background-color: {p.input_bg};
    border: 1px solid {p.border};
    border-radius: 14px;
    gridline-color: {p.card};
    color: {p.text};
    padding: 4px;
    selection-background-color: {p.hover_surface};
}}
QTableWidget:focus {{
    border: 2px solid {p.accent};
}}
QHeaderView::section {{
    background-color: {p.card};
    color: {p.title_accent};
    padding: 8px;
    border: none;
    border-radius: 8px;
    font-weight: 700;
}}
QLineEdit {{
    background-color: {p.input_bg};
    border: 1px solid {p.border};
    border-radius: 14px;
    color: {p.text};
    padding: 10px 14px;
    font-size: {fs_body};
}}
QLineEdit:focus {{
    border: 1.5px solid {p.accent};
}}
QWidget#chatContainer {{
    background-color: {p.surface};
    border-radius: 14px;
}}
QFrame#userBubble {{
    background-color: {p.accent};
    border-radius: 16px;
    border-bottom-right-radius: 4px;
}}
QLabel#userSender {{
    background: transparent;
    color: {p.user_sender_text};
    font-size: 11px;
    font-weight: 700;
}}
QLabel#userBody {{
    background: transparent;
    color: {p.user_bubble_text};
    font-size: {fs_body};
    font-weight: 500;
}}
QFrame#assistantBubble {{
    background-color: {p.card};
    border: 1px solid {p.border};
    border-radius: 16px;
    border-bottom-left-radius: 4px;
}}
QLabel#assistantSender {{
    background: transparent;
    color: {p.accent};
    font-size: 11px;
    font-weight: 700;
}}
QLabel#assistantBody {{
    background: transparent;
    color: {p.text};
    font-size: {fs_body};
}}
QScrollBar:vertical {{
    background: {p.input_bg};
    width: 10px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical {{
    background: {p.border};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{
    background: {p.accent};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QProgressBar {{
    background-color: {p.input_bg};
    border: 1px solid {p.border};
    border-radius: 4px;
}}
QProgressBar::chunk {{
    background-color: {p.accent};
    border-radius: 3px;
}}
QComboBox {{
    background-color: {p.input_bg};
    border: 1px solid {p.border};
    border-radius: 10px;
    color: {p.text};
    padding: 6px 12px;
    min-height: 20px;
}}
QComboBox:focus {{
    border: 2px solid {p.accent};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: {p.card};
    color: {p.text};
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
    border: 1px solid {p.border};
}}
QToolTip {{
    background-color: {p.surface};
    color: {p.text};
    border: 1.5px solid {p.accent};
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12.5px;
}}
QPushButton#chatToggleBtn {{
    background-color: {p.card};
    color: {p.title_accent};
    border: 1.5px solid {p.border};
    border-radius: 14px;
    padding: 8px 4px;
    font-size: 12px;
    font-weight: 800;
}}
QPushButton#chatToggleBtn:hover {{
    background-color: {p.accent};
    color: {p.accent_text};
    border: 1.5px solid {p.accent};
}}
QPushButton#chatToggleBtn:pressed {{
    background-color: {p.accent_hover};
    color: {p.accent_text};
}}
QFrame#chatDrawer {{
    background-color: {p.surface};
    border: 1.5px solid {p.border};
    border-radius: 18px;
}}
QFrame#chatComposer {{
    background-color: {p.card};
    border: 1px solid {p.border};
    border-radius: 14px;
}}
QLabel#chatModelLabel {{
    color: {p.text_muted};
    font-size: {fs_small};
    font-weight: 600;
    background: transparent;
}}
QComboBox#chatModelCombo {{
    background-color: {p.surface};
    border: 1px solid {p.border};
    border-radius: 8px;
    color: {p.text};
    padding: 3px 8px;
    min-height: 18px;
    font-size: {fs_small};
}}
QComboBox#chatModelCombo:hover {{
    border-color: {p.accent};
}}
QComboBox#langCombo {{
    padding: 4px 4px 4px 10px;
    min-height: 20px;
    font-weight: 700;
}}
QComboBox#langCombo::drop-down {{
    border: none;
    width: 16px;
}}
QPushButton#chatMiniBtn {{
    background-color: {p.surface};
    color: {p.text_muted};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 4px 10px;
    min-height: 18px;
    font-size: {fs_small};
    font-weight: 600;
}}
QPushButton#chatMiniBtn:hover {{
    background-color: {p.hover_surface};
    color: {p.text};
    border-color: {p.accent};
}}
QPushButton#chatMiniBtn:pressed {{
    background-color: {p.card};
    border-color: {p.accent_hover};
}}
QFrame#presetCard {{
    background-color: {p.card};
    border: 1.5px solid {p.border};
    border-radius: 16px;
}}
QFrame#presetCard:hover {{
    border-color: {p.accent};
}}
QLabel#presetTitle {{
    background: transparent;
    color: {p.text};
    font-size: {fs_body};
    font-weight: 800;
}}
QLabel#presetDesc {{
    background: transparent;
    color: {p.text_muted};
    font-size: {fs_small};
}}
QLabel#presetBadgeBuiltin {{
    background-color: {p.surface};
    color: {p.text_muted};
    border: 1px solid {p.border};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#presetBadgeCustom {{
    background-color: {p.hover_surface};
    color: {p.accent};
    border: 1px solid {p.accent};
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#presetMetaPill {{
    background-color: {p.surface};
    color: {p.title_accent};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 3px 8px;
    font-size: 11.5px;
    font-weight: 600;
}}
QFrame#presetDivider {{
    background-color: {p.border};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QLabel#presetSectionTitle {{
    background: transparent;
    color: {p.title_accent};
    font-size: {fs_body};
    font-weight: 800;
    padding-top: 4px;
}}
"""
