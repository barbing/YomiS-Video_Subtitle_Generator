from __future__ import annotations


def build_stylesheet() -> str:
    return """
    QWidget {
        background-color: transparent;
        color: #e6edf7;
        font-family: "Segoe UI";
        font-size: 10pt;
    }
    QMainWindow, QWidget#appRoot, QWidget#mainPanel {
        background-color: #0d1420;
    }
    QLabel {
        background-color: transparent;
    }
    QLabel#brandTitle {
        font-size: 24pt;
        font-weight: 700;
        color: #ffffff;
    }
    QLabel#sectionTitle {
        font-size: 12pt;
        font-weight: 600;
        color: #f3f7ff;
    }
    QFrame#sidebar {
        background-color: #152033;
        border: 1px solid #24354b;
        border-radius: 18px;
    }
    QFrame#panel {
        background-color: #152033;
        border: 1px solid #24354b;
        border-radius: 18px;
    }
    QMenuBar {
        background-color: #0f1826;
        color: #e6edf7;
    }
    QMenuBar::item {
        background-color: transparent;
        padding: 6px 10px;
    }
    QMenuBar::item:selected {
        background-color: #1a2739;
        border-radius: 6px;
    }
    QLineEdit, QComboBox, QPlainTextEdit, QTableWidget {
        background-color: #0f1826;
        border: 1px solid #2d435f;
        border-radius: 10px;
        padding: 6px;
        selection-background-color: #2d7df6;
    }
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTableWidget:focus {
        border: 1px solid #3d5d83;
    }
    QComboBox::drop-down {
        border: none;
        width: 24px;
    }
    QPushButton {
        background-color: #2d7df6;
        color: white;
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        font-weight: 600;
    }
    QPushButton:hover {
        background-color: #4892ff;
    }
    QPushButton:disabled {
        background-color: #506175;
        color: #b8c3d1;
    }
    QPushButton#secondaryButton {
        background-color: #1a2739;
        border: 1px solid #2d435f;
    }
    QPushButton#stopButton {
        background-color: #6e2633;
        border: 1px solid #a84458;
    }
    QPushButton#stopButton:hover {
        background-color: #8a3040;
    }
    QProgressBar {
        background-color: #0f1826;
        border: 1px solid #29405c;
        border-radius: 10px;
        text-align: center;
        min-height: 20px;
    }
    QProgressBar::chunk {
        background-color: #2ec5ff;
        border-radius: 9px;
    }
    QHeaderView::section {
        background-color: #1a2739;
        border: none;
        padding: 8px;
        color: #d9e5f5;
        font-weight: 600;
    }
    QTableWidget {
        gridline-color: #22354b;
    }
    QTableWidget::item:selected {
        background-color: #22477d;
    }
    QScrollArea {
        border: none;
        background-color: transparent;
    }
    QScrollBar:vertical {
        background: transparent;
        width: 10px;
        margin: 10px 2px 10px 2px;
    }
    QScrollBar::handle:vertical {
        background: #31445d;
        min-height: 36px;
        border-radius: 5px;
    }
    QScrollBar::handle:vertical:hover {
        background: #3b5678;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
        border: none;
        background: transparent;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: transparent;
    }
    QScrollBar:horizontal {
        background: transparent;
        height: 10px;
        margin: 2px 10px 2px 10px;
    }
    QScrollBar::handle:horizontal {
        background: #31445d;
        min-width: 36px;
        border-radius: 5px;
    }
    QScrollBar::handle:horizontal:hover {
        background: #3b5678;
    }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
        width: 0px;
        border: none;
        background: transparent;
    }
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
        background: transparent;
    }
    QSplitter::handle {
        background: transparent;
    }
    QSplitter::handle:horizontal {
        width: 8px;
    }
    QSplitter::handle:vertical {
        height: 8px;
    }
    """
