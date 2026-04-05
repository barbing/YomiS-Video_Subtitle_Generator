from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot, QSettings, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QComboBox,
    QMenu,
)

from app.config import APP_NAME, APP_VERSION, DEFAULT_DEVICE_MODE, DEFAULT_WHISPER_MODEL_ID
from app.constants import DEVICE_OPTIONS, LANGUAGE_OPTIONS, VIDEO_EXTENSIONS, WHISPER_MODEL_OPTIONS, language_name
from app.models import AppSettings, BatchSummary, JobStatus, MediaJob, SourceLanguageMode
from app.services.batch import BatchRunner
from app.services.model_manager import WhisperDownloadWorker, WhisperModelManager


class BatchWorker(QObject):
    batch_started = Signal(int)
    job_created = Signal(object)
    job_updated = Signal(object)
    preview_ready = Signal(object)
    progress_changed = Signal(int, int)
    log_message = Signal(str)
    completed = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.runner = BatchRunner()

    @Slot()
    def run(self) -> None:
        try:
            summary = self.runner.run(
                self.settings,
                on_log=self.log_message.emit,
                on_batch_started=self.batch_started.emit,
                on_job_created=self.job_created.emit,
                on_job_updated=self.job_updated.emit,
                on_progress=self.progress_changed.emit,
                on_preview_ready=self.preview_ready.emit,
            )
            self.completed.emit(summary)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self.finished.emit()

    def cancel(self) -> None:
        self.runner.cancel()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1440, 920)
        self.ui_settings = QSettings()

        self.worker_thread: QThread | None = None
        self.worker: BatchWorker | None = None
        self.download_thread: QThread | None = None
        self.download_worker: WhisperDownloadWorker | None = None
        self.model_manager = WhisperModelManager()
        self.model_prompt_shown = False
        self.job_rows: dict[str, int] = {}
        self.job_cache: dict[str, MediaJob] = {}
        self.batch_total = 0
        self.current_translation_enabled = False
        self.run_controls: list[QWidget] = []

        self._build_ui()
        self._build_menu()
        self._connect_signals()
        self._restore_ui_settings()
        self._refresh_model_status()
        self._sync_preview_columns()
        QTimer.singleShot(0, self._maybe_prompt_model_download)

    def _build_menu(self) -> None:
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        self.menuBar().addAction(exit_action)

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(0)

        shell_splitter = QSplitter(Qt.Horizontal)
        shell_splitter.setChildrenCollapsible(False)
        shell_splitter.addWidget(self._build_sidebar_scroll())
        shell_splitter.addWidget(self._build_main_panel())
        shell_splitter.setStretchFactor(0, 0)
        shell_splitter.setStretchFactor(1, 1)
        shell_splitter.setSizes([340, 1060])
        root_layout.addWidget(shell_splitter)
        self.setCentralWidget(root)

    def _build_sidebar_scroll(self) -> QWidget:
        sidebar_scroll = QScrollArea()
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sidebar_scroll.setFrameShape(QFrame.NoFrame)
        sidebar_scroll.setMinimumWidth(290)
        sidebar_scroll.setMaximumWidth(420)
        sidebar_scroll.setWidget(self._build_sidebar())
        return sidebar_scroll

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(20, 22, 20, 22)
        layout.setSpacing(16)

        brand = QLabel("YS")
        brand.setAlignment(Qt.AlignCenter)
        brand.setStyleSheet("font-size: 28pt; font-weight: 800; color: #2ec5ff;")
        title = QLabel(APP_NAME)
        title.setObjectName("brandTitle")
        subtitle = QLabel("Batch video subtitle generation with local Whisper transcription or English translation.")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #9fb0c5;")

        layout.addWidget(brand)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(8)

        layout.addWidget(self._group_title("Input / Output"))
        self.input_dir_edit = QLineEdit()
        self.input_dir_edit.setPlaceholderText("Select a video file or a folder that contains videos")
        self.input_button = QPushButton("Browse Input")
        self.input_button.setObjectName("secondaryButton")
        self.input_button.clicked.connect(self._browse_input_path)

        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("Choose where generated SRT files should go")
        output_button = QPushButton("Browse Output")
        output_button.setObjectName("secondaryButton")
        output_button.clicked.connect(self._browse_output_dir)

        layout.addWidget(self.input_dir_edit)
        layout.addWidget(self.input_button)
        layout.addWidget(self.output_dir_edit)
        layout.addWidget(output_button)

        layout.addSpacing(8)
        layout.addWidget(self._group_title("Speech"))
        self.source_language_combo = QComboBox()
        self.source_language_combo.addItem("Auto-detect", None)
        for code, name in LANGUAGE_OPTIONS:
            self.source_language_combo.addItem(name, code)

        self.target_language_combo = QComboBox()
        self.target_language_combo.addItem("Match source (no translation)", "")
        self.target_language_combo.addItem("Translate to English", "en")

        self.model_combo = QComboBox()
        for label, value in WHISPER_MODEL_OPTIONS:
            self.model_combo.addItem(label, value)
        current_index = self.model_combo.findData(DEFAULT_WHISPER_MODEL_ID)
        if current_index >= 0:
            self.model_combo.setCurrentIndex(current_index)

        self.device_combo = QComboBox()
        for code, name in DEVICE_OPTIONS:
            self.device_combo.addItem(name, code)
        self.device_combo.setCurrentText(next(name for code, name in DEVICE_OPTIONS if code == DEFAULT_DEVICE_MODE))

        layout.addWidget(self._labeled_row("Source Language", self.source_language_combo))
        layout.addWidget(self._labeled_row("Target Language", self.target_language_combo))
        layout.addWidget(self._labeled_row("Whisper Model", self.model_combo))
        layout.addWidget(self._labeled_row("Device", self.device_combo))

        translation_note = QLabel("The app prefers the local `models/whisper` snapshot when it exists.")
        translation_note.setWordWrap(True)
        translation_note.setStyleSheet("color: #8da0b9;")
        layout.addWidget(translation_note)

        self.model_status_label = QLabel()
        self.model_status_label.setWordWrap(True)
        self.model_status_label.setStyleSheet("color: #8da0b9;")
        self.model_download_button = QPushButton("Download / Repair Local Whisper")
        self.model_download_button.setObjectName("secondaryButton")
        self.model_download_progress = QProgressBar()
        self.model_download_progress.setRange(0, 100)
        self.model_download_progress.setValue(0)
        self.model_download_progress.setVisible(False)
        layout.addWidget(self.model_status_label)
        layout.addWidget(self.model_download_button)
        layout.addWidget(self.model_download_progress)

        self.start_button = QPushButton("Start Batch")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("stopButton")
        self.stop_button.setEnabled(False)
        self.reset_defaults_button = QPushButton("Reset Defaults")
        self.reset_defaults_button.setObjectName("secondaryButton")

        layout.addWidget(self.start_button)
        layout.addWidget(self.stop_button)
        layout.addWidget(self.reset_defaults_button)

        note = QLabel("Output is always flat: duplicate video names become `name_2.srt`, `name_3.srt`, and so on.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #8da0b9;")
        layout.addWidget(note)
        layout.addStretch(1)
        self.run_controls = [
            self.input_dir_edit,
            self.output_dir_edit,
            self.source_language_combo,
            self.target_language_combo,
            self.model_combo,
            self.device_combo,
            self.input_button,
            output_button,
            self.reset_defaults_button,
        ]
        return sidebar

    def _build_main_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("mainPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        summary_panel = QFrame()
        summary_panel.setObjectName("panel")
        summary_layout = QGridLayout(summary_panel)
        summary_layout.setContentsMargins(20, 18, 20, 18)
        summary_layout.setHorizontalSpacing(24)
        summary_layout.setVerticalSpacing(10)

        summary_layout.addWidget(self._group_title("Batch Progress"), 0, 0, 1, 2)
        self.batch_status_label = QLabel("Idle")
        self.batch_count_label = QLabel("0 files queued")
        self.batch_progress = QProgressBar()
        self.batch_progress.setRange(0, 100)
        self.batch_progress.setValue(0)

        summary_layout.addWidget(self.batch_status_label, 1, 0)
        summary_layout.addWidget(self.batch_count_label, 1, 1, alignment=Qt.AlignRight)
        summary_layout.addWidget(self.batch_progress, 2, 0, 1, 2)
        layout.addWidget(summary_panel)

        content_splitter = QSplitter(Qt.Vertical)
        content_splitter.setChildrenCollapsible(False)

        self.job_table = QTableWidget(0, 6)
        self.job_table.setHorizontalHeaderLabels(["File", "Status", "Language", "Progress", "Output", "Error"])
        self.job_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.job_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.job_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.job_table.verticalHeader().setVisible(False)
        self.job_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.job_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.job_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.job_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.job_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.job_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.job_table.setMinimumHeight(180)

        jobs_panel = self._wrapped_panel("Jobs", self.job_table)
        content_splitter.addWidget(jobs_panel)

        bottom_splitter = QSplitter(Qt.Horizontal)
        bottom_splitter.setChildrenCollapsible(False)

        self.preview_title = QLabel("No file selected")
        self.preview_title.setStyleSheet("font-weight: 600; color: #dfe8f5;")
        self.preview_table = QTableWidget(0, 4)
        self.preview_table.setHorizontalHeaderLabels(["Start", "End", "Final Text", "Source Text"])
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.preview_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        preview_panel = self._wrapped_panel("Subtitle Preview", self.preview_table, self.preview_title)
        preview_panel.setMinimumHeight(220)
        bottom_splitter.addWidget(preview_panel)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(1000)
        log_panel = self._wrapped_panel("Live Log", self.log_output)
        log_panel.setMinimumHeight(220)
        bottom_splitter.addWidget(log_panel)

        bottom_splitter.setStretchFactor(0, 1)
        bottom_splitter.setStretchFactor(1, 1)
        bottom_splitter.setSizes([520, 520])

        content_splitter.addWidget(bottom_splitter)
        content_splitter.setStretchFactor(0, 3)
        content_splitter.setStretchFactor(1, 2)
        content_splitter.setSizes([430, 320])

        layout.addWidget(content_splitter, 1)
        return panel

    def _connect_signals(self) -> None:
        self.start_button.clicked.connect(self.start_batch)
        self.stop_button.clicked.connect(self.stop_batch)
        self.reset_defaults_button.clicked.connect(self._reset_ui_defaults)
        self.model_download_button.clicked.connect(self._start_model_download)
        self.job_table.itemSelectionChanged.connect(self._show_selected_job_preview)
        self.target_language_combo.currentIndexChanged.connect(self._sync_preview_columns)

    @staticmethod
    def _group_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionTitle")
        return label

    def _wrapped_panel(self, title: str, widget: QWidget, extra_header: QWidget | None = None) -> QWidget:
        panel = QFrame()
        panel.setObjectName("panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(self._group_title(title))
        if extra_header:
            layout.addWidget(extra_header)
        layout.addWidget(widget)
        return panel

    def _labeled_row(self, label_text: str, widget: QWidget) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        label = QLabel(label_text)
        label.setStyleSheet("color: #9fb0c5; font-weight: 600;")
        layout.addWidget(label)
        layout.addWidget(widget)
        return container

    def _browse_input_path(self) -> None:
        menu = QMenu(self)
        menu.addAction("Browse Video File...", self._browse_input_file)
        menu.addAction("Browse Folder...", self._browse_input_dir)
        menu.exec(self.input_button.mapToGlobal(self.input_button.rect().bottomLeft()))

    def _browse_input_file(self) -> None:
        extensions = " ".join(f"*{suffix}" for suffix in sorted(VIDEO_EXTENSIONS))
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            str(Path.cwd()),
            f"Video Files ({extensions});;All Files (*.*)",
        )
        if file_path:
            self.input_dir_edit.setText(file_path)
            if not self.output_dir_edit.text().strip():
                self.output_dir_edit.setText(str(Path(file_path).parent / "subtitles"))

    def _browse_input_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select Video Folder")
        if directory:
            self.input_dir_edit.setText(directory)
            if not self.output_dir_edit.text().strip():
                self.output_dir_edit.setText(str(Path(directory) / "subtitles"))

    def _browse_output_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if directory:
            self.output_dir_edit.setText(directory)

    def _sync_preview_columns(self) -> None:
        self.current_translation_enabled = bool(self.target_language_combo.currentData())
        self.preview_table.setColumnHidden(3, not self.current_translation_enabled)

    def _build_settings(self) -> AppSettings:
        input_dir_text = self.input_dir_edit.text().strip()
        output_dir_text = self.output_dir_edit.text().strip()
        if not input_dir_text:
            raise ValueError("Select an input video file or folder first.")
        if not output_dir_text:
            raise ValueError("Select an output folder first.")

        source_language = self.source_language_combo.currentData()
        source_mode = SourceLanguageMode.AUTO if source_language is None else SourceLanguageMode.MANUAL

        return AppSettings(
            input_dir=Path(input_dir_text),
            output_dir=Path(output_dir_text),
            source_language_mode=source_mode,
            source_language_override=source_language,
            target_language=self.target_language_combo.currentData() or None,
            model_id=self.model_combo.currentData(),
            device_mode=self.device_combo.currentData(),
        )

    def _restore_ui_settings(self) -> None:
        self.input_dir_edit.setText(self.ui_settings.value("ui/input_path", "", str))
        self.output_dir_edit.setText(self.ui_settings.value("ui/output_dir", "", str))
        self._set_combo_value(self.source_language_combo, self.ui_settings.value("ui/source_language", None))
        self._set_combo_value(self.target_language_combo, self.ui_settings.value("ui/target_language", ""))
        self._set_combo_value(self.model_combo, self.ui_settings.value("ui/model_id", DEFAULT_WHISPER_MODEL_ID))
        self._set_combo_value(self.device_combo, self.ui_settings.value("ui/device_mode", DEFAULT_DEVICE_MODE))

        geometry = self.ui_settings.value("ui/window_geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

    def _persist_ui_settings(self) -> None:
        self.ui_settings.setValue("ui/input_path", self.input_dir_edit.text().strip())
        self.ui_settings.setValue("ui/output_dir", self.output_dir_edit.text().strip())
        self.ui_settings.setValue("ui/source_language", self.source_language_combo.currentData())
        self.ui_settings.setValue("ui/target_language", self.target_language_combo.currentData())
        self.ui_settings.setValue("ui/model_id", self.model_combo.currentData())
        self.ui_settings.setValue("ui/device_mode", self.device_combo.currentData())
        self.ui_settings.setValue("ui/window_geometry", self.saveGeometry())
        self.ui_settings.sync()

    def _reset_ui_defaults(self) -> None:
        self.input_dir_edit.clear()
        self.output_dir_edit.clear()
        self._set_combo_value(self.source_language_combo, None)
        self._set_combo_value(self.target_language_combo, "")
        self._set_combo_value(self.model_combo, DEFAULT_WHISPER_MODEL_ID)
        self._set_combo_value(self.device_combo, DEFAULT_DEVICE_MODE)
        self._sync_preview_columns()
        self._persist_ui_settings()

    def _refresh_model_status(self) -> None:
        self.model_status_label.setText(self.model_manager.status_text())
        self.model_download_button.setText(
            "Repair Local Whisper" if self.model_manager.model_dir.exists() else "Download Local Whisper"
        )

    def _maybe_prompt_model_download(self) -> None:
        if self.model_prompt_shown or self.model_manager.is_complete():
            return
        self.model_prompt_shown = True
        answer = QMessageBox.question(
            self,
            "Local Whisper Missing",
            (
                "The local Whisper snapshot is missing or incomplete.\n\n"
                "Download the required files to `models/whisper` now?"
            ),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer == QMessageBox.Yes:
            self._start_model_download()

    @Slot()
    def _start_model_download(self) -> None:
        if self.download_thread is not None:
            return

        self.model_download_progress.setVisible(True)
        self.model_download_progress.setRange(0, 100)
        self.model_download_progress.setValue(0)
        self.model_download_button.setEnabled(False)
        self.model_status_label.setText("Preparing local Whisper download...")
        self.log_output.appendPlainText("Preparing local Whisper download...")

        self.download_thread = QThread(self)
        self.download_worker = WhisperDownloadWorker(self.model_manager)
        self.download_worker.moveToThread(self.download_thread)

        self.download_thread.started.connect(self.download_worker.run)
        self.download_worker.progress_changed.connect(self.model_download_progress.setValue)
        self.download_worker.status_changed.connect(self._on_model_download_status)
        self.download_worker.finished.connect(self._on_model_download_finished)
        self.download_worker.finished.connect(self.download_thread.quit)
        self.download_worker.finished.connect(self.download_worker.deleteLater)
        self.download_thread.finished.connect(self.download_thread.deleteLater)
        self.download_thread.finished.connect(self._cleanup_model_download_worker)
        self.download_thread.start()

    @staticmethod
    def _set_combo_value(combo: QComboBox, value) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    @Slot()
    def start_batch(self) -> None:
        if self.worker_thread is not None:
            return
        if not self.model_manager.missing_required_files() and self.model_combo.currentData() == "models/whisper":
            self._refresh_model_status()

        try:
            settings = self._build_settings()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Settings", str(exc))
            return

        if not settings.input_dir.exists():
            QMessageBox.warning(self, "Invalid Input Path", f"Input path does not exist:\n{settings.input_dir}")
            return
        if settings.model_id == "models/whisper" and self.model_manager.missing_required_files():
            QMessageBox.warning(
                self,
                "Local Whisper Incomplete",
                (
                    "The local Whisper snapshot is incomplete.\n"
                    "Use 'Download / Repair Local Whisper' first, or switch the model dropdown to the Hugging Face entry."
                ),
            )
            return

        self._reset_run_state()
        self.current_translation_enabled = settings.translation_enabled
        self._sync_preview_columns()
        self._persist_ui_settings()
        self.batch_status_label.setText("Preparing batch...")
        self.log_output.appendPlainText(f"Starting batch from {settings.input_dir}")
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self._set_run_controls_enabled(False)

        self.worker_thread = QThread(self)
        self.worker = BatchWorker(settings)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.run)
        self.worker.batch_started.connect(self._on_batch_started)
        self.worker.job_created.connect(self._on_job_created)
        self.worker.job_updated.connect(self._on_job_updated)
        self.worker.preview_ready.connect(self._on_preview_ready)
        self.worker.progress_changed.connect(self._on_progress_changed)
        self.worker.log_message.connect(self.log_output.appendPlainText)
        self.worker.completed.connect(self._on_completed)
        self.worker.failed.connect(self._on_failed)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker_thread.finished.connect(self._cleanup_worker)
        self.worker_thread.start()

    @Slot()
    def stop_batch(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.log_output.appendPlainText("Stop requested. The current file will stop at the next safe checkpoint.")
            self.stop_button.setEnabled(False)

    @Slot(int)
    def _on_batch_started(self, total_jobs: int) -> None:
        self.batch_total = total_jobs
        self.batch_count_label.setText(f"{total_jobs} files queued")
        self.batch_status_label.setText("Batch running")

    @Slot(object)
    def _on_job_created(self, job: MediaJob) -> None:
        row = self.job_table.rowCount()
        self.job_table.insertRow(row)
        self.job_rows[str(job.source_path)] = row
        self.job_cache[str(job.source_path)] = job
        for column in range(self.job_table.columnCount()):
            self.job_table.setItem(row, column, QTableWidgetItem(""))
        self._fill_job_row(row, job)

    @Slot(object)
    def _on_job_updated(self, job: MediaJob) -> None:
        key = str(job.source_path)
        row = self.job_rows.get(key)
        if row is None:
            return
        self.job_cache[key] = job
        self._fill_job_row(row, job)

        if self.job_table.currentRow() == row:
            self._populate_preview(job)

    def _fill_job_row(self, row: int, job: MediaJob) -> None:
        values = [
            job.display_name,
            job.status.value,
            language_name(job.detected_language),
            f"{int(job.progress * 100)}%",
            job.output_path.name,
            job.error,
        ]
        for column, value in enumerate(values):
            item = self.job_table.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                self.job_table.setItem(row, column, item)
            item.setText(value)
            if column == 0:
                item.setData(Qt.UserRole, str(job.source_path))
            if column == 1:
                item.setForeground(self._status_brush(job.status))

    @Slot(object)
    def _on_preview_ready(self, job: MediaJob) -> None:
        if self.job_table.currentRow() < 0:
            row = self.job_rows.get(str(job.source_path))
            if row is not None:
                self.job_table.selectRow(row)
        elif self.job_table.currentRow() == self.job_rows.get(str(job.source_path)):
            self._populate_preview(job)

    @Slot(int, int)
    def _on_progress_changed(self, finished_jobs: int, total_jobs: int) -> None:
        if total_jobs <= 0:
            return
        self.batch_progress.setValue(int((finished_jobs / total_jobs) * 100))
        self.batch_status_label.setText(f"Processed {finished_jobs} of {total_jobs} files")

    @Slot(object)
    def _on_completed(self, summary: BatchSummary) -> None:
        self.batch_progress.setValue(100 if summary.total_jobs else 0)
        self.batch_status_label.setText(
            f"Done: {summary.completed_jobs} complete, {summary.failed_jobs} failed, {summary.cancelled_jobs} cancelled"
        )
        self.log_output.appendPlainText("Batch finished.")

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self.batch_status_label.setText("Batch failed before processing started")
        self.log_output.appendPlainText(f"Batch failed: {message}")
        QMessageBox.critical(self, "Batch Failed", message)

    @Slot()
    def _cleanup_worker(self) -> None:
        self.worker = None
        self.worker_thread = None
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self._set_run_controls_enabled(True)
        self.model_download_button.setEnabled(self.download_thread is None)

    def _reset_run_state(self) -> None:
        self.job_rows.clear()
        self.job_cache.clear()
        self.job_table.setRowCount(0)
        self.preview_table.setRowCount(0)
        self.preview_title.setText("No file selected")
        self.batch_progress.setValue(0)
        self.batch_total = 0
        self.batch_count_label.setText("0 files queued")
        self.log_output.clear()

    def _show_selected_job_preview(self) -> None:
        row = self.job_table.currentRow()
        if row < 0:
            return
        source_item = self.job_table.item(row, 0)
        if not source_item:
            return
        source_path = source_item.data(Qt.UserRole)
        if source_path in self.job_cache:
            self._populate_preview(self.job_cache[source_path])

    def _populate_preview(self, job: MediaJob) -> None:
        self.preview_title.setText(job.display_name)
        self.preview_table.setRowCount(0)
        for segment in job.segment_list:
            row = self.preview_table.rowCount()
            self.preview_table.insertRow(row)
            values = [
                self._format_seconds(segment.start_sec),
                self._format_seconds(segment.end_sec),
                segment.final_text,
                segment.source_text,
            ]
            for column, value in enumerate(values):
                self.preview_table.setItem(row, column, QTableWidgetItem(value))

    @staticmethod
    def _format_seconds(seconds: float) -> str:
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        millis = int((seconds - int(seconds)) * 1000)
        return f"{minutes:02d}:{secs:02d}.{millis:03d}"

    @staticmethod
    def _status_brush(status: JobStatus):
        from PySide6.QtGui import QColor, QBrush

        color_map = {
            JobStatus.PENDING: QColor("#9fb0c5"),
            JobStatus.RUNNING: QColor("#2ec5ff"),
            JobStatus.COMPLETED: QColor("#35d07f"),
            JobStatus.FAILED: QColor("#ff7b8b"),
            JobStatus.CANCELLED: QColor("#f3c969"),
        }
        return QBrush(color_map[status])

    def _set_run_controls_enabled(self, enabled: bool) -> None:
        for widget in self.run_controls:
            widget.setEnabled(enabled)
        if self.download_thread is None:
            self.model_download_button.setEnabled(enabled)

    @Slot(str)
    def _on_model_download_status(self, status: str) -> None:
        self.model_status_label.setText(status)
        self.log_output.appendPlainText(status)

    @Slot(bool, str)
    def _on_model_download_finished(self, success: bool, message: str) -> None:
        if success:
            self.model_download_progress.setValue(100)
            self._refresh_model_status()
            self.log_output.appendPlainText(message)
            self._set_combo_value(self.model_combo, "models/whisper")
        else:
            self.model_status_label.setText(message)
            self.log_output.appendPlainText(f"Local Whisper download failed: {message}")
            QMessageBox.warning(self, "Whisper Download Failed", message)

    @Slot()
    def _cleanup_model_download_worker(self) -> None:
        self.download_worker = None
        self.download_thread = None
        self.model_download_button.setEnabled(True)
        self._refresh_model_status()

    def closeEvent(self, event) -> None:
        if self.download_worker:
            self.download_worker.request_cancel()
        if self.worker:
            self.worker.cancel()
        self._persist_ui_settings()
        super().closeEvent(event)


def launch() -> QApplication:
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.show()
    return app
