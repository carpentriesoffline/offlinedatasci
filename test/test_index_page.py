import sys
import urllib.parse
from pathlib import Path

import bs4

import offlinedatasci
from offlinedatasci import (
    add_lesson_index_page,
    add_top_level_index_page,
    cli,
    open_index_page,
)


def _parse_html(path: Path) -> bs4.BeautifulSoup:
    return bs4.BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")


def test_top_level_index_page_full_directory(tmp_path):
    (tmp_path / "python").mkdir()
    (tmp_path / "python" / "python-3.12.8-amd64.exe").write_text("exe", encoding="utf-8")
    (tmp_path / "python" / "python-3.12.8-macos11.pkg").write_text("pkg", encoding="utf-8")
    (tmp_path / "python" / ".hidden").write_text("skip", encoding="utf-8")

    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "R-4.5.1-win.exe").write_text("exe", encoding="utf-8")
    (tmp_path / "R" / "R-4.5.1-arm64.pkg").write_text("pkg", encoding="utf-8")

    (tmp_path / "rstudio").mkdir()
    (tmp_path / "rstudio" / "RStudio-2026.04.0-526.dmg").write_text("dmg", encoding="utf-8")

    (tmp_path / "pypi").mkdir()
    (tmp_path / "pypi" / "index.html").write_text("<html></html>", encoding="utf-8")

    (tmp_path / "miniCRAN" / "src" / "contrib").mkdir(parents=True)
    (tmp_path / "miniCRAN" / "src" / "contrib" / "PACKAGES").write_text("", encoding="utf-8")

    lesson_dir = tmp_path / "lessons" / "data-carpentry" / "python-ecology-lesson"
    lesson_dir.mkdir(parents=True)
    (lesson_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    add_lesson_index_page(tmp_path / "lessons")

    index_path = add_top_level_index_page(tmp_path)
    assert index_path == tmp_path / "index.html"
    assert index_path.is_file()

    soup = _parse_html(index_path)
    assert len(soup.find_all("head")) == 1
    assert len(soup.find_all("body")) == 1

    # Self-contained offline page: no external script/stylesheet/image URLs.
    for tag in soup.find_all(["script", "link", "img"]):
        attr = tag.get("src") or tag.get("href") or ""
        assert not attr.startswith(("http://", "https://", "//"))

    hrefs = [a["href"] for a in soup.find_all("a", href=True) if not a["href"].startswith("#")]
    expected = {
        "python/python-3.12.8-amd64.exe",
        "python/python-3.12.8-macos11.pkg",
        "R/R-4.5.1-win.exe",
        "R/R-4.5.1-arm64.pkg",
        "rstudio/RStudio-2026.04.0-526.dmg",
        "pypi/index.html",
        "miniCRAN/",
        "lessons/index.html",
        "lessons/data-carpentry/python-ecology-lesson/index.html",
    }
    assert expected.issubset(set(hrefs))
    assert "python/.hidden" not in hrefs

    # Every relative link target must resolve to an existing file or directory on disk.
    for href in hrefs:
        target = tmp_path / urllib.parse.unquote(href.rstrip("/"))
        assert target.exists(), f"Broken relative link in index.html: {href}"

    text = soup.get_text()
    assert "pip install --index-url" in text
    assert "http://<server-ip>/pypi/ <package>" in text
    assert 'install.packages("<package>"' in text
    assert 'http://<server-ip>/miniCRAN' in text
    assert "offlinedatasci open --no-browser <path>" in text
    # Escaped placeholders must not be parsed as stray HTML tags.
    assert soup.find("package") is None
    assert soup.find("server-ip") is None
    assert soup.find("path") is None


def test_top_level_index_page_partial_and_empty_directory(tmp_path):
    # Empty directory should still produce a valid landing page without crashing.
    empty_index = add_top_level_index_page(tmp_path)
    empty_soup = _parse_html(empty_index)
    assert len(empty_soup.find_all("body")) == 1
    file_links = [
        a["href"] for a in empty_soup.find_all("a", href=True) if not a["href"].startswith("#")
    ]
    assert file_links == []

    # Partial download with only Python installers and spaces in filename.
    (tmp_path / "python").mkdir()
    (tmp_path / "python" / "python 3.12 installer.exe").write_text("exe", encoding="utf-8")
    partial_index = add_top_level_index_page(tmp_path)
    partial_soup = _parse_html(partial_index)
    hrefs = [
        a["href"] for a in partial_soup.find_all("a", href=True) if not a["href"].startswith("#")
    ]
    assert hrefs == ["python/python%203.12%20installer.exe"]
    assert (tmp_path / urllib.parse.unquote(hrefs[0])).is_file()


def test_add_lesson_index_page_valid_html_multiple_sources(tmp_path):
    lessons_dir = tmp_path / "lessons"
    for source, lesson in [
        ("software-carpentry", "git-novice"),
        ("data-carpentry", "R-ecology-lesson"),
        ("data-carpentry", "python-ecology-lesson"),
    ]:
        target = lessons_dir / source / lesson
        target.mkdir(parents=True)
        (target / "index.html").write_text("<html></html>", encoding="utf-8")

    lesson_index = add_lesson_index_page(lessons_dir)
    soup = _parse_html(lesson_index)
    assert len(soup.find_all("head")) == 1
    assert len(soup.find_all("body")) == 1
    hrefs = [a["href"] for a in soup.find_all("a", href=True)]
    assert hrefs == [
        "data-carpentry/R-ecology-lesson/index.html",
        "data-carpentry/python-ecology-lesson/index.html",
        "software-carpentry/git-novice/index.html",
    ]


def test_open_index_page_and_cli_subcommands(tmp_path, monkeypatch):
    opened_urls = []
    monkeypatch.setattr(offlinedatasci.main.webbrowser, "open", lambda url: opened_urls.append(url) or True)

    index_path = open_index_page(tmp_path, open_browser=False)
    assert index_path.is_file()
    assert opened_urls == []

    open_index_page(tmp_path, open_browser=True)
    assert len(opened_urls) == 1
    assert opened_urls[0] == index_path.resolve().as_uri()

    # CLI `open --no-browser <path>`
    opened_urls.clear()
    monkeypatch.setattr(sys, "argv", ["offlinedatasci", "open", "--no-browser", str(tmp_path)])
    cli.main()
    assert opened_urls == []
    assert (tmp_path / "index.html").is_file()

    # CLI `open <path>`
    monkeypatch.setattr(sys, "argv", ["offlinedatasci", "open", str(tmp_path)])
    cli.main()
    assert len(opened_urls) == 1

    # CLI `install r <path>` dispatches download_r and refreshes index.html
    called = []
    monkeypatch.setattr(cli, "download_r", lambda path: called.append(path))
    monkeypatch.setattr(sys, "argv", ["offlinedatasci", "install", "r", str(tmp_path)])
    cli.main()
    assert called == [str(tmp_path)]
    assert (tmp_path / "index.html").is_file()


def test_html_escaping_in_filenames_and_download_all_generates_index(tmp_path, monkeypatch):
    (tmp_path / "R").mkdir()
    tricky_name = "R&D_<4.5>.exe"
    (tmp_path / "R" / tricky_name).write_text("exe", encoding="utf-8")

    # Even if every downloader raises, download_all still writes index.html.
    for fn_name in (
        "download_r",
        "download_rstudio",
        "download_r_packages",
        "download_lessons",
        "download_python",
        "download_python_packages",
    ):
        monkeypatch.setattr(
            offlinedatasci.main,
            fn_name,
            lambda _path: (_ for _ in ()).throw(RuntimeError("offline")),
        )

    offlinedatasci.download_all(tmp_path)
    index_path = tmp_path / "index.html"
    assert index_path.is_file()
    soup = _parse_html(index_path)
    links = [a for a in soup.find_all("a", href=True) if a["href"].startswith("R/")]
    assert len(links) == 1
    assert links[0].get_text(strip=True) == tricky_name
    assert (tmp_path / urllib.parse.unquote(links[0]["href"])).is_file()
