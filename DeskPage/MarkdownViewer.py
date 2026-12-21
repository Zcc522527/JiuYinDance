import os
import sys
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QVBoxLayout, QTextBrowser, QDialog
from markdown import markdown as md_parser

HELP_STYLE = """
<style>
  body { font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif; font-size: 13px; color: #222; line-height: 1.6; }
  h1 { font-size: 21px; color: #1f4e9a; margin: 6px 0 10px 0; }
  h2 { font-size: 17px; color: #1f4e9a; margin: 18px 0 6px 0; border-bottom: 1px solid #d5d9e0; padding-bottom: 3px; }
  h3 { font-size: 14px; color: #2c3e50; margin: 12px 0 4px 0; }
  p, li { font-size: 13px; line-height: 1.6; }
  code { background: #f1f3f6; padding: 1px 4px; border-radius: 3px; font-family: Consolas, monospace; }
  img { max-width: 100%; }
  blockquote { color: #5b6470; border-left: 3px solid #b9c0cb; margin-left: 0; padding-left: 10px; }
  table { border-collapse: collapse; }
  td, th { border: 1px solid #d5d9e0; padding: 4px 8px; }
</style>
"""


class MarkdownViewer(QDialog):
    def __init__(self, parent=None, title: str = "功能说明"):
        super().__init__(parent)
        self.setWindowTitle(title)

        self.resize(680, 620)

        self.text_browser = QTextBrowser(self)
        self.text_browser.setReadOnly(True)
        self.text_browser.setOpenExternalLinks(True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.text_browser)
        config_file: str = os.path.join('.', '_internal', 'Resources', 'Readme', 'HelpManual.md')
        if not os.path.exists(config_file):
            config_file = os.path.join(".", "Resources", "Readme", "HelpManual.md")
        if not os.path.exists(config_file):
            config_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                       "Resources", "Readme", "HelpManual.md")
        self.load_markdown(config_file)

    def load_markdown(self, file_path):
        if not os.path.exists(file_path):
            self.text_browser.setHtml("<p>没有找到帮助文件 HelpManual.md，请确认程序目录完整。</p>")
            return
        base_dir = os.path.dirname(os.path.abspath(file_path))
        base_url = QUrl.fromLocalFile(base_dir + os.sep)
        with open(file_path, 'r', encoding='utf-8') as f:
            md_content = f.read()
        html_content = md_parser(md_content, extensions=["extra", "sane_lists"])
        self.text_browser.setSearchPaths([base_dir])
        self.text_browser.document().setBaseUrl(base_url)
        self.text_browser.setHtml(HELP_STYLE + html_content)


def main():
    app = QApplication(sys.argv)
    viewer = MarkdownViewer()
    viewer.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
