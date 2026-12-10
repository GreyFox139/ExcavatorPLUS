import os
import win32com.client
from PyQt6.QtPrintSupport import QPrinterInfo
from PyQt6.QtWidgets import QApplication
from gui.gui_dialog_window import PrintProgressDialog

_SESSION_PRINTER_NAME: str | None = None


def set_session_printer(printer_name: str | None):
    global _SESSION_PRINTER_NAME
    name = (printer_name or "").strip()
    if not name or name == "Принтер по умолчанию":
        _SESSION_PRINTER_NAME = None
    else:
        _SESSION_PRINTER_NAME = name


def get_session_printer() -> str | None:
    return _SESSION_PRINTER_NAME

def _resolve_printer_name(parent, explicit_printer: str | None) -> str | None:
    if explicit_printer:
        return explicit_printer

    widget = parent
    while widget is not None:
        get_printer = getattr(widget, "get_selected_printer", None)
        if callable(get_printer):
            return get_printer()
        get_parent = getattr(widget, "parent", None)
        widget = get_parent() if callable(get_parent) else None

    return _SESSION_PRINTER_NAME


def _set_word_printer(word, printer_name: str | None) -> bool:
    if not printer_name:
        return False

    try:
        word.ActivePrinter = printer_name
        return True
    except Exception:
        pass

    target = printer_name.lower()
    for info in QPrinterInfo.availablePrinters():
        name = info.printerName()
        if name.lower() == target or target in name.lower():
            try:
                word.ActivePrinter = name
                return True
            except Exception:
                continue

    return False


def _create_word_app():
    word = win32com.client.Dispatch("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    return word


def _print_single_file(
    word,
    file_path: str,
    copies: int,
    doc_title: str,
    progress_dialog: PrintProgressDialog,
    current_step: int,
) -> tuple[int, bool]:
    abs_path = os.path.abspath(file_path)
    if copies <= 0 or not os.path.exists(abs_path):
        return current_step, False

    doc = word.Documents.Open(
        FileName=abs_path,
        ConfirmConversions=False,
        ReadOnly=True,
        AddToRecentFiles=False,
    )
    try:
        for copy_idx in range(copies):
            if progress_dialog.was_canceled():
                return current_step, True

            current_step += 1
            status_text = (
                f"Печать документа:\n"
                f"«{doc_title}»\n"
                f"(копия {copy_idx + 1} из {copies})"
            )
            progress_dialog.update_progress(current_step, status_text)
            doc.PrintOut(Background=False)
    finally:
        doc.Close(False)

    return current_step, progress_dialog.was_canceled()


def print_batch_docx(files_info: list, parent=None, printer_name: str | None = None):
    total_steps = sum(copies for _, copies, _ in files_info if copies > 0)
    if total_steps == 0:
        return

    target_printer = _resolve_printer_name(parent, printer_name)

    progress_dialog = PrintProgressDialog(total_steps, parent)
    progress_dialog.show()
    QApplication.processEvents()

    word = None
    previous_printer = None
    printer_switched = False
    current_step = 0

    try:
        word = _create_word_app()

        if target_printer:
            previous_printer = word.ActivePrinter
            printer_switched = _set_word_printer(word, target_printer)

        for file_path, copies, doc_title in files_info:
            current_step, canceled = _print_single_file(
                word=word,
                file_path=file_path,
                copies=copies,
                doc_title=doc_title,
                progress_dialog=progress_dialog,
                current_step=current_step,
            )
            if canceled:
                break

    except Exception as e:
        print(f"❌ Ошибка пакетной печати MS Word: {e}")
    finally:
        if word is not None:
            try:
                if printer_switched and previous_printer:
                    word.ActivePrinter = previous_printer
            except Exception:
                pass
            try:
                word.Quit()
            except Exception:
                pass
            del word
        progress_dialog.close()