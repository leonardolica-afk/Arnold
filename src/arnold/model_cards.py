"""Model cards and details panel for the Model Library Discover tab.
"""
from __future__ import annotations
from typing import Optional
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QStackedWidget, QListWidget, QListWidgetItem,
    QComboBox, QGroupBox, QProgressBar
)
from PySide6.QtCore import Qt, Signal
from .hf_listing import build_listing, format_size


class ModelCard(QFrame):
    """A single model card for the Discover results list."""
    
    clicked = Signal(str)  # Emits model_id when clicked
    
    def __init__(self, model_data: dict, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.model_data = model_data
        self.model_id = model_data.get("model_id", "")
        self.is_selected = False
        
        self.setStyleSheet(
            "ModelCard { "
            "background-color: #2b2b2b; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "} "
            "ModelCard:hover { "
            "border: 1px solid #2a82da; "
            "} "
            "ModelCard.selected { "
            "background-color: #353535; "
            "border: 1px solid #2a82da; "
            "}"
        )
        self.setFixedHeight(90)
        
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)
        
        # Monogram (simple circle with initials)
        monogram_label = QLabel(self._get_initials(model_data.get("name", "M")))
        monogram_label.setStyleSheet(
            "QLabel { "
            "background-color: #2a82da; "
            "color: white; "
            "border-radius: 16px; "
            "min-width: 32px; "
            "max-width: 32px; "
            "min-height: 32px; "
            "max-height: 32px; "
            "padding: 4px; "
            "font-size: 14px; "
            "font-weight: bold; "
            "}"
        )
        monogram_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(monogram_label)
        
        # Text content
        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        
        # Name (strongest text)
        name_label = QLabel(model_data.get("name", "Unknown Model"))
        name_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #C8C8C8;")
        text_layout.addWidget(name_label)
        
        # Publisher
        publisher = model_data.get("publisher", "Unknown")
        if publisher == "Not provided":
            publisher = "–"
        publisher_label = QLabel(f"by {publisher}")
        publisher_label.setStyleSheet("font-size: 12px; color: #A0A0A0;")
        text_layout.addWidget(publisher_label)
        
        main_layout.addLayout(text_layout)
        
        # Metadata badges
        meta_layout = QHBoxLayout()
        meta_layout.setSpacing(8)
        
        # Downloads
        downloads = model_data.get("downloads", "Not provided")
        if downloads != "Not provided" and downloads is not None:
            downloads_label = QLabel(f"↓ {downloads}")
            downloads_label.setStyleSheet("font-size: 12px; color: #A0A0A0;")
            meta_layout.addWidget(downloads_label)
        
        # Likes
        likes = model_data.get("likes", "Not provided")
        if likes != "Not provided" and likes is not None:
            likes_label = QLabel(f"♥ {likes}")
            likes_label.setStyleSheet("font-size: 12px; color: #A0A0A0;")
            meta_layout.addWidget(likes_label)
        
        meta_layout.addStretch()
        main_layout.addLayout(meta_layout)
        
        self._update_selected_state()
    
    def _get_initials(self, name: str) -> str:
        """Get initials from model name for monogram."""
        words = name.split()
        if len(words) >= 2:
            return (words[0][0] + words[-1][0]).upper()
        return name[:2].upper() if name else "M"
    
    def _update_selected_state(self) -> None:
        """Update visual state based on selection."""
        if self.is_selected:
            self.setProperty("selected", True)
            self.style().polish(self)
        else:
            self.setProperty("selected", False)
            self.style().polish(self)
    
    def setSelected(self, selected: bool) -> None:
        """Set selection state."""
        self.is_selected = selected
        self._update_selected_state()
    
    def mousePressEvent(self, event) -> None:
        """Handle click on card."""
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.model_id)
        super().mousePressEvent(event)


class DetailsPanel(QFrame):
    """Details panel shown next to results list."""

    download_requested = Signal(str, str, dict)  # repo_id, revision, file_info

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._last_model_id: Optional[str] = None
        self._current_mode: str = "model"  # "model" or "files"
        self.setStyleSheet(
            "DetailsPanel { "
            "background-color: #2b2b2b; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "}"
        )
        self.setMinimumWidth(300)

        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(20, 20, 20, 20)
        self.main_layout.setSpacing(16)

        # Placeholder content
        self.title_label = QLabel("Select a model")
        self.title_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #C8C8C8;")
        self.title_label.setWordWrap(True)
        self.main_layout.addWidget(self.title_label)

        self.subtitle_label = QLabel("Details will appear here")
        self.subtitle_label.setStyleSheet("font-size: 14px; color: #A0A0A0;")
        self.subtitle_label.setWordWrap(True)
        self.main_layout.addWidget(self.subtitle_label)

        # Separator
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.HLine)
        self.separator.setStyleSheet("border: 1px solid #3c3c3c;")
        self.main_layout.addWidget(self.separator)

        # Metadata scroll area - will be filled dynamically
        self._scroll_area = None
        self._metadata_container = None
        self.metadata_layout = None

        self.main_layout.addStretch()

        # Use button (currently disabled)
        self.use_btn = QPushButton("Use in Chat")
        self.use_btn.setEnabled(False)
        self.use_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #353535; "
            "color: #C8C8C8; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 10px 20px; "
            "}"
            "QPushButton:hover { background-color: #3c3c3c; }"
            "QPushButton:disabled { color: #777777; border-color: #444444; }"
        )
        self.use_btn.setFixedHeight(36)
        self.main_layout.addWidget(self.use_btn)

        # Error indicator - tiny red triangle with exclamation mark in bottom right
        error_status_layout = QHBoxLayout()
        error_status_layout.setContentsMargins(0, 0, 0, 5)
        error_status_layout.addStretch()
        
        self.error_indicator_btn = QPushButton()
        self.error_indicator_btn.setVisible(False)
        self.error_indicator_btn.setFixedWidth(24)
        self.error_indicator_btn.setFixedHeight(24)
        self.error_indicator_btn.setStyleSheet(
            "QPushButton { "
            "background-color: transparent; "
            "color: #ff6b6b; "
            "border: 2px solid #ff6b6b; "
            "font-size: 12px; "
            "font-weight: bold; "
            "padding: 0px; "
            "}"
            "QPushButton:hover { "
            "background-color: rgba(255, 107, 107, 0.1); "
            "}"
        )
        self.error_indicator_btn.setText("⚠")
        self.error_indicator_btn.setToolTip("View error log")
        error_status_layout.addWidget(self.error_indicator_btn)
        
        self.main_layout.addLayout(error_status_layout)

    def _rebuild_metadata_section(self) -> None:
        """Completely rebuild the metadata section with fresh widgets."""
        # Remove old scroll area if it exists
        if self._scroll_area is not None:
            self._scroll_area.setParent(None)
            self._scroll_area.deleteLater()

        # Create new metadata container and layout
        self._metadata_container = QWidget()
        self._metadata_container.setStyleSheet("background-color: transparent;")
        self.metadata_layout = QVBoxLayout(self._metadata_container)
        self.metadata_layout.setSpacing(8)
        self.metadata_layout.setContentsMargins(0, 0, 0, 0)

        # Create new scroll area
        self._scroll_area = QScrollArea()
        self._scroll_area.setWidget(self._metadata_container)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area.setMaximumHeight(200)
        self._scroll_area.setStyleSheet(
            "QScrollArea { background-color: transparent; border: none; }"
            "QScrollBar:vertical { width: 10px; background-color: #252525; }"
            "QScrollBar::handle:vertical { background-color: #404040; border-radius: 5px; }"
            "QScrollBar::handle:vertical:hover { background-color: #505050; }"
        )

        # Insert scroll area after separator
        self.main_layout.insertWidget(3, self._scroll_area)

    def set_model(self, model_data: dict) -> None:
        """Display details for a model."""
        model_id = model_data.get("model_id", "")

        # If clicking the same model, don't rebuild unless we were in files mode
        if model_id == self._last_model_id and self._current_mode == "model":
            return

        self._last_model_id = model_id
        self._current_mode = "model"

        name = model_data.get("name", "Unknown Model")
        publisher = model_data.get("publisher", "Not provided")
        if publisher == "Not provided":
            publisher = "–"

        self.title_label.setText(name)
        self.subtitle_label.setText(f"by {publisher}  •  {model_data.get('repo_id', 'N/A')}")

        # Show separator when displaying model details
        self.separator.show()

        # Rebuild metadata section with fresh widgets
        self._rebuild_metadata_section()

        # Add metadata fields
        self._add_metadata_row("Repository", model_data.get("repo_id", "Not provided"))
        self._add_metadata_row("Model ID", model_data.get("model_id", "Not provided"))

        downloads = model_data.get("downloads", "Not provided")
        if downloads != "Not provided" and downloads is not None:
            self._add_metadata_row("Downloads", str(downloads))

        likes = model_data.get("likes", "Not provided")
        if likes != "Not provided" and likes is not None:
            self._add_metadata_row("Likes", str(likes))

        tags = model_data.get("tags", [])
        if tags:
            self._add_metadata_row("Tags", ", ".join(tags))

        description = model_data.get("description", "")
        if description:
            desc_label = QLabel(description)
            desc_label.setWordWrap(True)
            desc_label.setStyleSheet("font-size: 14px; color: #C8C8C8;")
            self.metadata_layout.addWidget(desc_label)

        # Store model data for potential file listing
        self._current_model_data = model_data
    
    def _add_metadata_row(self, label: str, value: str) -> None:
        """Add a row to the metadata grid."""
        row = QHBoxLayout()
        row.setSpacing(8)
        
        label_widget = QLabel(label + ":")
        label_widget.setStyleSheet("font-size: 12px; color: #A0A0A0; font-weight: 600;")
        label_widget.setMinimumWidth(80)
        row.addWidget(label_widget)
        
        value_widget = QLabel(value if value else "Not provided")
        value_widget.setStyleSheet("font-size: 12px; color: #C8C8C8;")
        value_widget.setWordWrap(True)
        row.addWidget(value_widget, 1)
        
        self.metadata_layout.addLayout(row)
    
    def clear(self) -> None:
        """Clear the panel to placeholder state."""
        self.title_label.setText("Select a model")
        self.subtitle_label.setText("Details will appear here")
        self.separator.show()
        self._last_model_id = None
        self._current_mode = "model"
        self._rebuild_metadata_section()

    def set_model_files(
        self,
        repo_id: str,
        revision: str,
        files: list[dict],
        skipped: dict,
    ) -> None:
        """Display file list for a model repository."""
        self._current_mode = "files"
        self._last_repo_id = repo_id

        # Hide separator when showing files
        self.separator.hide()

        # Rebuild metadata section with fresh widgets for files
        self._rebuild_metadata_section()

        # Show a header for the files section
        files_header = QLabel("Available GGUF Files")
        files_header.setStyleSheet("font-size: 14px; font-weight: bold; color: #C8C8C8;")
        self.metadata_layout.addWidget(files_header)

        # Back button to return to model details
        back_btn = QPushButton("← Back to Details")
        back_btn.setStyleSheet(
            "QPushButton { "
            "background-color: transparent; "
            "color: #2a82da; "
            "border: none; "
            "font-size: 12px; "
            "}"
            "QPushButton:hover { color: #5aa0fa; text-decoration: underline; }"
        )
        back_btn.setCursor(Qt.PointingHandCursor)
        back_btn.clicked.connect(lambda *_: self._restore_model_details())
        self.metadata_layout.addWidget(back_btn)

        if not files:
            no_files = QLabel("No GGUF files found in this repository.")
            no_files.setStyleSheet("font-size: 13px; color: #A0A0A0;")
            self.metadata_layout.addWidget(no_files)
            self._file_list = None
            self._repo_id = repo_id
            self._revision = revision
            self._files = []
            return

        # File selection list
        self._file_list = QListWidget()
        self._file_list.setStyleSheet(
            "QListWidget { "
            "background-color: #1e1e1e; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "padding: 8px; "
            "}"
        )

        for file_info in files:
            item = QListWidgetItem(f"{file_info['name']}  ({file_info['size_text']})")
            item.setData(Qt.UserRole, file_info)
            self._file_list.addItem(item)

        self._file_list.itemSelectionChanged.connect(self._on_file_selected)
        self.metadata_layout.addWidget(self._file_list)

        # File filter row - store reference to file_list for lambdas
        filter_layout = QHBoxLayout()

        size_filter = QComboBox()
        size_filter.addItem("Any size")
        size_filter.addItem("<= 4 GiB")
        size_filter.addItem("> 4 GiB and <= 8 GiB")
        size_filter.addItem("> 8 GiB")

        # Fix lambda closure issue - use default argument
        size_filter.currentIndexChanged.connect(lambda idx, flt=size_filter, fl=self._file_list: self._filter_files(fl, flt.currentText()))
        filter_layout.addWidget(QLabel("Max size:"))
        filter_layout.addWidget(size_filter)

        clear_btn = QPushButton("Clear filters")
        clear_btn.setStyleSheet(
            "QPushButton { background-color: transparent; color: #A0A0A0; border: 1px solid #3c3c3c; border-radius: 4px; padding: 4px 8px; }"
            "QPushButton:hover { background-color: #353535; }"
        )
        # Fix lambda closure issue
        clear_btn.clicked.connect(lambda *_: self._clear_file_filters(self._file_list, size_filter))
        filter_layout.addWidget(clear_btn)

        filter_layout.addStretch()
        self.metadata_layout.addLayout(filter_layout)

        # Download action button (disabled until file selected)
        self._download_btn = QPushButton("Download")
        self._download_btn.setEnabled(False)
        self._download_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #10a37f; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "padding: 10px 20px; "
            "font-weight: bold; "
            "}"
            "QPushButton:hover { background-color: #128c6e; }"
            "QPushButton:disabled { background-color: #3c3c3c; color: #777777; }"
        )
        self._download_btn.setFixedHeight(36)
        self._download_btn.clicked.connect(self._on_download_clicked)
        self.metadata_layout.addWidget(self._download_btn)

        self._repo_id = repo_id
        self._revision = revision
        self._files = files

    def _restore_model_details(self) -> None:
        """Restore model details view from file list."""
        if hasattr(self, '_current_model_data') and self._current_model_data:
            self.set_model(self._current_model_data)

    def _on_file_selected(self) -> None:
        """Handle file selection change."""
        # Enable download button when a file is selected
        self._download_btn.setEnabled(True)

    def _on_download_clicked(self) -> None:
        """Handle download button click."""
        if hasattr(self, '_file_list') and self._file_list:
            selected_items = self._file_list.selectedItems()
            if selected_items:
                file_info = selected_items[0].data(Qt.UserRole)
                self.download_requested.emit(self._repo_id, self._revision, file_info)

    def _filter_files(self, file_list: QListWidget, max_size: str) -> None:
        """Filter file list by size."""
        for i in range(file_list.count()):
            item = file_list.item(i)
            file_info = item.data(Qt.UserRole)
            size = file_info.get('size')
            
            if max_size == "Any size":
                item.setHidden(False)
            elif max_size == "<= 4 GiB":
                item.setHidden(size is None or size > 4 * 1024**3)
            elif max_size == "> 4 GiB and <= 8 GiB":
                item.setHidden(size is None or size <= 4 * 1024**3 or size > 8 * 1024**3)
            elif max_size == "> 8 GiB":
                item.setHidden(size is None or size <= 8 * 1024**3)

    def _clear_file_filters(self, file_list: QListWidget, size_filter: QComboBox) -> None:
        """Clear file filters."""
        size_filter.setCurrentIndex(0)
        for i in range(file_list.count()):
            file_list.item(i).setHidden(False)

    def clear_files(self) -> None:
        """Clear file list and reset to model details."""
        # Rebuild metadata section to clear it properly
        self._rebuild_metadata_section()
        
        self._download_btn = None
        self._files = []
        self._repo_id = ""
        self._revision = ""

    def show_error(self, error_message: str) -> None:
        """Show error indicator and log error details."""
        self.error_indicator.setVisible(True)
        self.error_indicator_btn.setVisible(True)
        
        # Log the error
        if hasattr(self, '_error_log_text'):
            current_log = self._error_log_text.text()
            if current_log == "No errors yet.":
                self._error_log_text.setText(f"Error: {error_message}")
            else:
                self._error_log_text.setText(f"{current_log}\n\nError: {error_message}")

    def get_selected_file(self) -> Optional[dict]:
        """Get the currently selected file from the list."""
        if not hasattr(self, '_files') or not self._files:
            return None
        return None  # File selection handled in main.py via card selection

    def _toggle_error_log(self) -> None:
        """Toggle error log panel visibility."""
        if self._error_log_panel.isVisible():
            self._error_log_panel.setVisible(False)
        else:
            self._error_log_panel.setVisible(True)

    def _show_error_log(self) -> None:
        """Show error log details."""
        self._error_log_panel.setVisible(True)

    def clear(self) -> None:
        """Clear the panel to placeholder state."""
        self.title_label.setText("Select a model")
        self.subtitle_label.setText("Details will appear here")
        self.separator.show()
        self._last_model_id = None
        self._current_mode = "model"
        self._rebuild_metadata_section()
        self.error_indicator.setVisible(False)
        self.error_indicator_btn.setVisible(False)
        self._error_log_panel.setVisible(False)


class DownloadedModelCard(QFrame):
    """A card widget for models displayed in the Downloaded tab."""

    use_clicked = Signal(dict)
    remove_clicked = Signal(str)

    def __init__(self, model_data: dict, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.model_data = model_data
        self.local_path = model_data.get("local_path", "")

        self.setStyleSheet(
            "DownloadedModelCard { "
            "background-color: #2b2b2b; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "} "
            "DownloadedModelCard:hover { "
            "border: 1px solid #505050; "
            "}"
        )
        self.setFixedHeight(80)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(12)

        # Monogram
        name = model_data.get("name", model_data.get("filename", "Local Model"))
        initials = name[:2].upper() if name else "LM"
        monogram_label = QLabel(initials)
        monogram_label.setStyleSheet(
            "QLabel { "
            "background-color: #2a82da; "
            "color: white; "
            "border-radius: 16px; "
            "min-width: 32px; "
            "max-width: 32px; "
            "min-height: 32px; "
            "max-height: 32px; "
            "font-size: 14px; "
            "font-weight: bold; "
            "}"
        )
        monogram_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(monogram_label)

        # Content info
        info_layout = QVBoxLayout()
        info_layout.setSpacing(2)

        name_label = QLabel(name)
        name_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #C8C8C8;")
        info_layout.addWidget(name_label)

        repo_id = model_data.get("repo_id", "Local File")
        filename = model_data.get("filename", "")
        sub_text = f"{repo_id} • {filename}" if filename and repo_id != "Local File" else (filename or repo_id)
        sub_label = QLabel(sub_text)
        sub_label.setStyleSheet("font-size: 11px; color: #A0A0A0;")
        info_layout.addWidget(sub_label)

        path_label = QLabel(self.local_path)
        path_label.setStyleSheet("font-size: 10px; color: #777777;")
        info_layout.addWidget(path_label)

        main_layout.addLayout(info_layout, 1)

        # Buttons layout
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self.use_btn = QPushButton("Use in Chat")
        self.use_btn.setCursor(Qt.PointingHandCursor)
        self.use_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #2a82da; "
            "color: white; "
            "border: none; "
            "border-radius: 4px; "
            "padding: 6px 14px; "
            "font-weight: bold; "
            "}"
            "QPushButton:hover { background-color: #3290ed; }"
            "QPushButton:pressed { background-color: #1f68b3; }"
        )
        self.use_btn.clicked.connect(lambda *_: self.use_clicked.emit(self.model_data))
        btn_layout.addWidget(self.use_btn)

        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setCursor(Qt.PointingHandCursor)
        self.remove_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #4a2e2e; "
            "color: #ff9e9e; "
            "border: 1px solid #6b3a3a; "
            "border-radius: 4px; "
            "padding: 6px 12px; "
            "font-weight: bold; "
            "}"
            "QPushButton:hover { background-color: #613333; color: #ffbebe; border-color: #8c4343; }"
            "QPushButton:pressed { background-color: #3b2222; }"
        )
        self.remove_btn.clicked.connect(lambda *_: self.remove_clicked.emit(self.local_path))
        btn_layout.addWidget(self.remove_btn)

        main_layout.addLayout(btn_layout)


class DownloadJobCard(QFrame):
    """A card widget for displaying a download job in the Downloads tab.
    
    Shows download progress, allows cancelling/retrying, and displays
    brief error messages. Detailed errors go to the sidebar.
    
    States: idle → starting → downloading → complete / failed / cancelled
    """
    
    cancelled = Signal(str)  # Job ID for cancellation
    retried = Signal(dict)  # Job data for retry
    show_error = Signal(str, str)  # Job ID, error_kind for sidebar
    
    # Color scheme for different states
    STATE_COLORS = {
        "idle": "#3c3c3c",
        "starting": "#2a82da",
        "downloading": "#2a82da",
        "complete": "#2d7d2d",
        "failed": "#8c4343",
        "cancelled": "#5a5a5a",
    }
    
    def __init__(self, job, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.job = job
        self.setFixedHeight(100)
        
        self.setStyleSheet(
            "DownloadJobCard { "
            f"background-color: #2b2b2b; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 4px; "
            "} "
            "DownloadJobCard:hover { "
            "border: 1px solid #505050; "
            "}"
        )
        
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(6)
        
        # Top row: filename and state
        top_row = QHBoxLayout()
        top_row.setSpacing(12)
        
        # Monogram with state indicator
        self.monogram = QLabel(job.filename[:2].upper() if job.filename else "DL")
        self.monogram.setStyleSheet(
            "QLabel { "
            f"background-color: {self.STATE_COLORS[job.state]}; "
            "color: white; "
            "border-radius: 16px; "
            "min-width: 32px; "
            "max-width: 32px; "
            "min-height: 32px; "
            "max-height: 32px; "
            "font-size: 12px; "
            "font-weight: bold; "
            "}"
        )
        self.monogram.setAlignment(Qt.AlignCenter)
        top_row.addWidget(self.monogram)
        
        # Filename label
        self.filename_label = QLabel(job.filename)
        self.filename_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #C8C8C8;")
        top_row.addWidget(self.filename_label, 1)
        
        # State label
        self.state_label = QLabel(job.state.upper())
        self.state_label.setStyleSheet(
            f"font-size: 10px; font-weight: bold; color: {self.STATE_COLORS[job.state]};"
        )
        top_row.addWidget(self.state_label)
        
        main_layout.addLayout(top_row)
        
        # Second row: repo info and progress
        info_row = QHBoxLayout()
        info_row.setSpacing(12)
        
        # Repo info
        repo_text = f"{job.repo_id} • {job.revision}"
        self.repo_label = QLabel(repo_text)
        self.repo_label.setStyleSheet("font-size: 11px; color: #A0A0A0;")
        info_row.addWidget(self.repo_label, 1)
        
        # Progress label
        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("font-size: 11px; color: #2a82da;")
        info_row.addWidget(self.progress_label)
        
        main_layout.addLayout(info_row)
        
        # Progress bar (indeterminate if no size known)
        self.progress_bar = QProgressBar()
        self.progress_bar.setStyleSheet(
            "QProgressBar { "
            "background-color: #1e1e1e; "
            "border: 1px solid #3c3c3c; "
            "border-radius: 2px; "
            "height: 4px; "
            "text-align: center; "
            "} "
            "QProgressBar::chunk { "
            "background-color: #2a82da; "
            "border-radius: 2px; "
            "}"
        )
        self.progress_bar.setFixedHeight(4)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)
        
        # Third row: action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        
        # Action button (changes based on state)
        self.action_btn = QPushButton()
        self.action_btn.setCursor(Qt.PointingHandCursor)
        self.action_btn.setStyleSheet(
            "QPushButton { "
            "background-color: #3c3c3c; "
            "color: #C8C8C8; "
            "border: 1px solid #505050; "
            "border-radius: 4px; "
            "padding: 4px 12px; "
            "font-size: 11px; "
            "}"
            "QPushButton:hover { background-color: #505050; }"
        )
        self._update_action_button()
        btn_row.addWidget(self.action_btn)
        
        btn_row.addStretch(1)
        
        main_layout.addLayout(btn_row)
        
        # Connect signals
        job.state_changed.connect(self._on_state_changed)
        job.progress_changed.connect(self._on_progress_changed)
        
        # Initial state update
        self._update_state_display()
    
    def _safe_disconnect(self, signal) -> None:
        """Safely disconnect a signal, ignoring errors if not connected."""
        try:
            signal.disconnect()
        except (RuntimeError, TypeError, SystemError):
            # RuntimeError: Signal was deleted or never connected
            # TypeError: Signal has no disconnect method (unexpected)
            # SystemError: PySide6 raises this when disconnecting a signal with no connections
            pass

    def _update_action_button(self) -> None:
        """Update the action button based on current state."""
        # First disconnect any existing connections to avoid duplicate callbacks
        self._safe_disconnect(self.action_btn.clicked)
        
        if self.job.state in ("idle", "starting", "downloading"):
            self.action_btn.setText("Cancel")
            self.action_btn.clicked.connect(self._on_cancel)
        elif self.job.state in ("failed", "cancelled"):
            self.action_btn.setText("Retry")
            self.action_btn.clicked.connect(self._on_retry)
        elif self.job.state == "complete":
            self.action_btn.setText("Remove")
            self.action_btn.clicked.connect(self._on_remove)
        else:
            self.action_btn.setText("")
    
    def _on_cancel(self) -> None:
        """Handle cancel button click."""
        self.cancelled.emit(self.job.job_id)
    
    def _on_retry(self) -> None:
        """Handle retry button click."""
        job_data = {
            "repo_id": self.job.repo_id,
            "revision": self.job.revision,
            "filename": self.job.filename,
            "size": self.job.size,
        }
        self.retried.emit(job_data)
    
    def _on_remove(self) -> None:
        """Handle remove button click for completed jobs."""
        # Emit signal to remove this card
        self.setParent(None)
    
    def _on_state_changed(self, state: str) -> None:
        """Handle job state changes."""
        self._update_state_display()
        self._update_action_button()
    
    def _on_progress_changed(self, percent: int) -> None:
        """Handle progress changes."""
        self.progress_bar.setValue(percent)
        if self.job.size and self.job.size > 0:
            downloaded = format_size(self.job.bytes_downloaded)
            total = format_size(self.job.size)
            self.progress_label.setText(f"{percent}% ({downloaded}/{total})")
        else:
            self.progress_label.setText(f"{percent}%")
    
    def _update_state_display(self) -> None:
        """Update visual elements based on job state."""
        # Update state label
        self.state_label.setText(self.job.state.upper())
        
        # Update state label color
        color = self.STATE_COLORS.get(self.job.state, "#3c3c3c")
        self.state_label.setStyleSheet(f"font-size: 10px; font-weight: bold; color: {color};")
        
        # Update monogram color
        self.monogram.setStyleSheet(
            f"QLabel {{ "
            f"background-color: {color}; "
            "color: white; "
            "border-radius: 16px; "
            "min-width: 32px; "
            "max-width: 32px; "
            "min-height: 32px; "
            "max-height: 32px; "
            "font-size: 12px; "
            "font-weight: bold; "
            "}}"
        )
        
        # Update progress bar visibility
        if self.job.state == "downloading":
            self.progress_bar.setVisible(True)
            self.progress_label.setVisible(True)
        elif self.job.state in ("starting", "idle"):
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, 0)  # Indeterminate
            self.progress_label.setVisible(False)
        elif self.job.state in ("failed", "cancelled"):
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_label.setText("Cancelled" if self.job.state == "cancelled" else "Failed")
            self.progress_label.setVisible(True)
        else:  # complete
            self.progress_bar.setVisible(True)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
            self.progress_label.setText("Complete")
            self.progress_label.setVisible(True)
        
        # Update action button
        self._update_action_button()
