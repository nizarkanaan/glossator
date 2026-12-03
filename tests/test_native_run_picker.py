"""Run the native import boundary against fixture files, without opening a window or starting Glossator."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _minimal_pdf(text: str) -> bytes:
    """Build a minimal valid single-page PDF with Helvetica text for PDFKit extraction tests."""
    escaped = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    stream = (f'BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET\n' if text else 'BT ET\n').encode('ascii')
    objects = [
        b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
        b'2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
        b'3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
        b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n',
        b'4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
        b'5 0 obj\n<< /Length ' + str(len(stream)).encode('ascii') + b' >>\nstream\n' + stream + b'endstream\nendobj\n',
    ]
    out = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref = len(out)
    out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode('ascii'))
    for off in offsets[1:]:
        out.extend(f'{off:010d} 00000 n \n'.encode('ascii'))
    out.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode('ascii'))
    return bytes(out)


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'the picker uses AppKit')
class NativeRunPickerTests(unittest.TestCase):
    def test_webview_import_is_intercepted_before_generic_forwarding(self):
        source = (ROOT / 'app/macos/main.swift').read_text()
        handler = source.split('    func userContentController(', 1)[1].split('    func webView(', 1)[0]
        guard = handler.index('guard allowedMethods.contains(method)')
        picker = handler.index('if method == "experiment_run_import"')
        forward = handler.index('send(["id": request["id"]')
        self.assertLess(guard, picker)
        self.assertRegex(handler[picker:forward], r'importRunRecord\(request, chooseFile: chooseRunFile\)\s+return')

    def test_writing_packet_is_intercepted_before_generic_forwarding(self):
        source = (ROOT / 'app/macos/main.swift').read_text()
        handler = source.split('    func userContentController(', 1)[1].split('    func webView(', 0)[0]
        self.assertIn('if method == "manuscript_packet_open"', handler.split('send(["id": request["id"]')[0])
        self.assertIn('if method == "experiment_exhibit_add"', handler.split('send(["id": request["id"]')[0])
        self.assertIn('if method == "manuscript_draft_audit"', handler.split('send(["id": request["id"]')[0])
        self.assertIn('if method == "corpus_import_bibtex"', handler.split('send(["id": request["id"]')[0])
        self.assertIn('if method == "corpus_pdf_attach"', handler.split('send(["id": request["id"]')[0])

    def test_user_selection_is_bounded_and_only_record_contents_reach_the_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'valid.JSON').write_text('{"summary":"résultat"}', encoding='utf-8')
            (folder / 'boundary.json').write_bytes(b' ' * (256 * 1024))
            (folder / 'large.json').write_bytes(b' ' * (256 * 1024 + 1))
            (folder / 'invalid.json').write_bytes(b'\xff')
            (folder / 'wrong.txt').write_text('{}')
            (folder / 'linked.json').symlink_to(folder / 'valid.JSON')
            (folder / 'directory.json').mkdir()
            os.mkfifo(folder / 'pipe.json')
            (folder / 'study.ZIP').write_bytes(b'PK\x03\x04\x00\xff')
            (folder / 'linked.zip').symlink_to(folder / 'study.ZIP')
            with (folder / 'large.zip').open('wb') as stream:
                stream.truncate(24 * 1024 * 1024 + 1)
            (folder / 'figure.PNG').write_bytes(b'\x89PNG\r\n\x1a\nplot')
            (folder / 'linked.png').symlink_to(folder / 'figure.PNG')
            with (folder / 'large.png').open('wb') as stream:
                stream.truncate(4 * 1024 * 1024 + 1)
            (folder / 'paper.TEX').write_text('\\section{Results}\n20 of 20 met joint.\n', encoding='utf-8')
            (folder / 'linked.tex').symlink_to(folder / 'paper.TEX')
            (folder / 'bad.md').write_bytes(b'\xff\xfe')
            with (folder / 'large.tex').open('wb') as stream:
                stream.truncate(512 * 1024 + 1)
            (folder / 'reading.BIB').write_text('@article{a, title={Attention}, year={2017}}\n', encoding='utf-8')
            (folder / 'linked.bib').symlink_to(folder / 'reading.BIB')
            (folder / 'bad.bib').write_bytes(b'\xff\xfe')
            with (folder / 'large.bib').open('wb') as stream:
                stream.truncate(2 * 1024 * 1024 + 1)
            (folder / 'paywalled.PDF').write_bytes(_minimal_pdf('Hello paywalled study'))
            (folder / 'blank.pdf').write_bytes(_minimal_pdf(''))
            (folder / 'notpdf.pdf').write_bytes(b'not a pdf at all')
            (folder / 'linked.pdf').symlink_to(folder / 'paywalled.PDF')
            with (folder / 'large.pdf').open('wb') as stream:
                stream.truncate(16 * 1024 * 1024 + 1)
            source = (ROOT / 'app/macos/main.swift').read_text()
            # Exercise the real AppDelegate with a fixture selection callback and no running application.
            before_app, bootstrap, _ = source.partition('\nlet app = NSApplication.shared\n')
            self.assertTrue(bootstrap)
            harness = (ROOT / 'tests/native/run_record_picker.swift').read_text()
            (folder / 'main.swift').write_text(before_app + '\n' + harness)
            compiler = subprocess.run(
                ['swiftc', '-swift-version', '5', '-module-cache-path', str(ROOT / 'workspace-data/swift-module-cache'),
                 str(folder / 'main.swift'), '-o', str(folder / 'picker-test')],
                capture_output=True, text=True)
            self.assertEqual(compiler.returncode, 0, compiler.stderr)
            process = subprocess.run([str(folder / 'picker-test'), str(folder)], timeout=20,
                                     capture_output=True, text=True)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertIn('Picker checks passed', process.stdout)
