import os
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from unicodedata import name

from PIL import Image, ImageOps
from PyQt6.QtCore import QThread, pyqtSignal


def is_han(char):
    return len(char) == 1 and name(char, '').startswith('CJK ')


def executable():
    installed = shutil.which('tesseract')
    if installed:
        return installed
    root = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))
    program = root / 'Tesseract-OCR' / 'tesseract.exe'
    return str(program) if program.is_file() else None


def run(program, args, data=None):
    root = Path(__file__).resolve().parents[1]
    if (root / '.ocr-data' / 'chi_tra.traineddata').is_file():
        # Some Windows Tesseract builds cannot parse non-ASCII absolute paths.
        args = [*args, '--tessdata-dir', '.ocr-data']
    output = subprocess.run([program, *args], cwd=root, input=data, capture_output=True,
                            timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if output.returncode:
        raise ValueError(output.stderr.decode('utf-8', errors='replace').strip())
    return output.stdout.decode('utf-8', errors='replace')


def recognize(program, crop):
    gray = ImageOps.autocontrast(crop.convert('L'))
    gray = ImageOps.invert(gray)
    gray = ImageOps.contain(gray, (180,180), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    ImageOps.expand(gray, border=12, fill=255).save(buffer, 'PNG')
    result = run(program, ['stdin','stdout','-l','chi_tra','--psm','10'], buffer.getvalue())
    chars = [char for char in result if is_han(char)]
    return chars[0] if len(chars) == 1 else ''


class RecognitionJob(QThread):
    progress = pyqtSignal(int)

    def __init__(self, program, image, boxes, parent):
        super().__init__(parent)
        self.program = program
        self.image = image
        self.boxes = boxes
        self.results = []
        self.error = None

    def run(self):
        try:
            if 'chi_tra' not in run(self.program, ['--list-langs']).splitlines():
                raise ValueError('Tesseract 缺少繁体中文语言数据 chi_tra。')
            for index, box in enumerate(self.boxes, 1):
                if self.isInterruptionRequested():
                    return
                self.results.append(recognize(self.program, self.image.crop(box)))
                self.progress.emit(index)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            self.error = str(error)
